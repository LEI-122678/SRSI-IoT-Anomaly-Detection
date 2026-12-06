"""Maintenance regressions on small artificial fixtures."""

import os
from pathlib import Path

import pytest
import torch

from src.evaluation.checkpoints import load_model_checkpoint
from src.evaluation.historical_integrity import read_source, sha256, source_status
from src.evaluation.private_output import validate_empty_private_output


def test_checkpoint_retains_tensor_values(tmp_path):
    model = torch.nn.Linear(2, 1)
    checkpoint = tmp_path / "synthetic.pt"
    torch.save({"model_state_dict": model.state_dict(), "epoch": 1}, checkpoint)
    restored = torch.nn.Linear(2, 1)
    data = load_model_checkpoint(checkpoint, restored)
    restored.load_state_dict(data["model_state_dict"])
    sample = torch.tensor([[2.0, 3.0]])
    torch.testing.assert_close(restored(sample), model(sample), rtol=0, atol=0)


@pytest.mark.parametrize("kind", ["top", "state", "keys", "shape", "dtype", "truncated"])
def test_checkpoint_contract_refuses_invalid_fixture(tmp_path, kind):
    model = torch.nn.Linear(2, 1)
    state = model.state_dict()
    fixtures = {
        "top": [],
        "state": {"model_state_dict": []},
        "keys": {"model_state_dict": {"weight": state["weight"]}},
        "shape": {"model_state_dict": {**state, "weight": torch.zeros(1, 3)}},
        "dtype": {"model_state_dict": {**state, "weight": state["weight"].double()}},
    }
    output = tmp_path / "invalid.pt"
    if kind == "truncated":
        output.write_bytes(b"fixture")
    else:
        torch.save(fixtures[kind], output)
    with pytest.raises(ValueError, match="checkpoint|Checkpoint|state_dict|Tensor"):
        load_model_checkpoint(output, model)


def test_integrity_distinguishes_representations():
    lf, crlf = b"first\nsecond\n", b"first\r\nsecond\r\n"
    rules = {"lf_sha256": sha256(lf), "crlf_sha256": sha256(crlf)}
    assert source_status(lf, sha256(lf)) == "exact"
    assert source_status(lf, sha256(crlf), text_representations=rules) == "line-endings"
    assert source_status(crlf, sha256(lf), text_representations=rules) == "line-endings"
    assert source_status(lf, sha256(crlf)) == "different"
    assert source_status(b"first\r\nsecond\n", sha256(crlf), text_representations=rules) == "different"
    assert source_status(b"first\nother\n", sha256(crlf), text_representations=rules) == "different"
    binary = b"\x00\n"
    other = b"\x00\r\n"
    assert source_status(binary, sha256(other), text_representations={"lf": sha256(binary),
                                                                     "crlf": sha256(other)}) == "different"


def test_integrity_distinguishes_missing_and_pinned_history(tmp_path):
    assert read_source(tmp_path, "absent.txt") is None
    assert source_status(None, sha256(b"data")) == "missing"
    assert source_status(None, sha256(b"data"), intentionally_unavailable=True) == "not-distributed"
    with pytest.raises(ValueError, match="Invalid manifest path"):
        read_source(tmp_path, "../escape")
    assert source_status(b"new", sha256(b"old"), maintenance_sha256=sha256(b"new"),
                         historical_bytes=b"old") == "historical"
    assert source_status(b"other", sha256(b"old"), maintenance_sha256=sha256(b"new"),
                         historical_bytes=b"old") == "different"


def test_private_destination_fail_closed_before_data(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    with pytest.raises(ValueError, match="repositório"):
        validate_empty_private_output(repository, repository)
    with pytest.raises(ValueError, match="validar|verificar"):
        validate_empty_private_output(tmp_path / "missing", repository)
    with pytest.raises(ValueError, match="absoluto"):
        validate_empty_private_output(Path("relative"), repository)
    output = tmp_path / "run"
    output.mkdir()
    (output / "prior-result").touch()
    with pytest.raises(ValueError, match="vazio"):
        validate_empty_private_output(output, repository)
    (tmp_path / ".git").touch()
    with pytest.raises(ValueError, match="Git"):
        validate_empty_private_output(output, repository)


@pytest.mark.skipif(os.name != "posix", reason="Verificação do modo 0700 em Linux/WSL2")
def test_private_posix_permissions_and_redirect(tmp_path):
    output = tmp_path / "run"
    output.mkdir(mode=0o700)
    assert validate_empty_private_output(output, tmp_path / "repo") == output
    output.chmod(0o755)
    with pytest.raises(ValueError, match="0700"):
        validate_empty_private_output(output, tmp_path / "repo")
    alias = tmp_path / "alias"
    alias.symlink_to(output, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        validate_empty_private_output(alias, tmp_path / "repo")


@pytest.mark.parametrize("module,output", [
    ("compare_centralized_federated_gru", "v2b_gru_centralized_vs_federated.csv"),
    ("compare_centralized_federated_models", "v2b_centralized_vs_federated_models.csv"),
])
def test_legacy_comparison_refuses_replace_before_reading(tmp_path, monkeypatch, module, output):
    import importlib
    import sys

    compared = importlib.import_module(f"src.evaluation.{module}")
    (tmp_path / output).write_bytes(b"frozen")
    monkeypatch.setattr(sys, "argv", [module, "--output-dir", str(tmp_path)])
    monkeypatch.setattr(compared, "load_validation", lambda: pytest.fail("Validation data opened"))
    with pytest.raises(FileExistsError, match="output-dir"):
        compared.main()
    assert (tmp_path / output).read_bytes() == b"frozen"


def test_historical_imports_do_not_write_or_set_threads(monkeypatch):
    import importlib

    original = Path.mkdir
    root = Path(__file__).resolve().parents[1]

    def check(path, *args, **kwargs):
        if path.resolve().is_relative_to(root):
            pytest.fail(f"Directory created on import: {path.name}")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", check)
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    monkeypatch.delenv("MKL_NUM_THREADS", raising=False)
    for name in ("src.preprocessing.create_v2_minute_features", "src.training.train_v2c",
                 "src.evaluation.compare_models", "src.federated.train_fedavg_gru",
                 "src.federated.run_flower_simulation_v2c_final"):
        importlib.reload(importlib.import_module(name))
    assert "OMP_NUM_THREADS" not in os.environ
    assert "MKL_NUM_THREADS" not in os.environ


@pytest.fixture
def windows_acl_directory(tmp_path, monkeypatch):
    """Provision only a temporary destination and check the fixture's owner."""
    import subprocess

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    output = tmp_path / "private"
    output.mkdir()
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    setup = """$ErrorActionPreference = 'Stop'
    try {
        $path = $env:SRSI_PRIVATE_ACL_TARGET
        $variant = $env:SRSI_TEST_ACL_VARIANT
        $identity = [Security.Principal.WindowsIdentity]::GetCurrent().User
        $acl = [IO.Directory]::GetAccessControl($path)
        $acl.SetOwner($identity)
        $acl.SetAccessRuleProtection($variant -ne 'inheritance', $false)
        foreach ($rule in @($acl.GetAccessRules($true, $false, [Security.Principal.SecurityIdentifier]))) {
            $acl.RemoveAccessRuleSpecific($rule)
        }
        $inherit = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
        $rights = if ($variant -eq 'permissions') { 'ReadAndExecute' } else { 'FullControl' }
        $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
            $identity, $rights, $inherit, 'None', 'Allow'))
        if ($variant -eq 'identity') {
            $administrators = [Security.Principal.SecurityIdentifier]::new('S-1-5-32-544')
            $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
                $administrators, 'ReadAndExecute', $inherit, 'None', 'Allow'))
        }
        [IO.Directory]::SetAccessControl($path, $acl)
        $saved = [IO.Directory]::GetAccessControl($path)
        if ($saved.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $identity.Value) { exit 51 }
        if ($saved.AreAccessRulesProtected -ne ($variant -ne 'inheritance')) { exit 52 }
        $bits = [Security.AccessControl.FileSystemRights]$rights
        $own = @($saved.GetAccessRules($true, $false, [Security.Principal.SecurityIdentifier]) |
            Where-Object { $_.IdentityReference.Value -eq $identity.Value -and
                ($_.FileSystemRights -band $bits) -eq $bits -and
                ($_.InheritanceFlags -band $inherit) -eq $inherit -and
                $_.PropagationFlags -eq 'None' -and $_.AccessControlType -eq 'Allow' })
        if ($own.Count -eq 0) { exit 53 }
        exit 0
    } catch { exit 54 }
    """

    def provision(variant):
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command", setup],
            env={**os.environ, "SRSI_PRIVATE_ACL_TARGET": str(output), "SRSI_TEST_ACL_VARIANT": variant},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False,
        )
        assert result.returncode == 0, f"Falha na preparação da fixture de ACL [{result.returncode}]"
        return output

    return output, provision


@pytest.mark.skipif(os.name != "nt", reason="Verificação da ACL nativa Windows")
def test_windows_acl_provisioning(tmp_path, windows_acl_directory):
    output, provision = windows_acl_directory
    with pytest.raises(ValueError, match="ACL"):
        validate_empty_private_output(output, tmp_path / "repo")
    assert validate_empty_private_output(provision("valid"), tmp_path / "repo") == output


@pytest.mark.skipif(os.name != "nt", reason="Verificação da ACL nativa Windows")
@pytest.mark.parametrize(("variant", "reason"), [
    ("inheritance", "inheritance_enabled"),
    ("identity", "unauthorized_identity"),
    ("permissions", "insufficient_owner_permissions"),
])
def test_windows_acl_rejects_insecure_descriptor(tmp_path, windows_acl_directory, variant, reason):
    _, provision = windows_acl_directory
    with pytest.raises(ValueError, match=reason):
        validate_empty_private_output(provision(variant), tmp_path / "repo")


@pytest.mark.parametrize(("exit_code", "reason"), [
    (40, "owner_administrators"),
    (41, "owner_other"),
    (44, "unexpected_ace"),
    (46, "acl_unreadable"),
    (47, "acl_check_exception"),
    (1, "powershell_failed"),
])
def test_windows_acl_rejection_diagnostics(tmp_path, monkeypatch, exit_code, reason):
    from src.evaluation import private_output

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    monkeypatch.setattr(private_output.subprocess, "run",
                        lambda *args, **kwargs: private_output.subprocess.CompletedProcess([], exit_code))
    with pytest.raises(ValueError, match=reason):
        private_output._check_windows_acl(tmp_path / "synthetic")


def test_windows_acl_execution_failure_is_fail_closed(tmp_path, monkeypatch):
    from src.evaluation import private_output

    def unavailable(*args, **kwargs):
        raise OSError("synthetic execution error")

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    monkeypatch.setattr(private_output.subprocess, "run", unavailable)
    with pytest.raises(ValueError, match="Não foi possível verificar a ACL"):
        private_output._check_windows_acl(tmp_path / "synthetic")


def test_5d2_output_reservation_is_exclusive_before_loading_data(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from src.evaluation import phase_5d2_learning as learning

    root = tmp_path / "synthetic"
    root.mkdir()
    monkeypatch.setattr(learning, "os", SimpleNamespace(name="nt"))
    # The ACL is covered separately. Simulate two callers that both validated an empty path.
    monkeypatch.setattr(learning, "validate_empty_private_output", lambda path, repo: path)
    calls = []

    def stop_after_reservation():
        assert (root / ".phase-5d2-in-progress").is_file()
        calls.append(True)
        raise RuntimeError("interrompido antes dos dados")

    monkeypatch.setattr(learning.d, "protocol", stop_after_reservation)
    monkeypatch.setattr(learning, "load_development_data", lambda *args: pytest.fail("Dataset opened"))
    with pytest.raises(RuntimeError, match="antes dos dados"):
        learning.run(root)
    with pytest.raises(FileExistsError):
        learning.run(root)
    assert calls == [True]


def test_public_json_configs_are_valid_utf8_and_finite():
    import json

    configs_dir = Path(__file__).resolve().parents[1] / "configs"
    config_files = sorted(configs_dir.glob("*.json"))
    assert config_files

    def reject_nonfinite(constant):
        raise ValueError(f"Non-finite JSON constant: {constant}")

    for path in config_files:
        parsed = json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=reject_nonfinite,
        )
        assert isinstance(parsed, dict) and parsed, path.name
