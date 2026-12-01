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


@pytest.mark.skipif(os.name != "nt", reason="Verificação da ACL nativa Windows")
def test_windows_acl_provisioning(tmp_path, monkeypatch):
    import subprocess

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    output = tmp_path / "private"
    output.mkdir()
    with pytest.raises(ValueError, match="ACL"):
        validate_empty_private_output(output, tmp_path / "repo")
    executable = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    setup = """$ErrorActionPreference = 'Stop'
    $path = $env:SRSI_PRIVATE_ACL_TARGET
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl = [IO.Directory]::GetAccessControl($path)
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($rule in @($acl.Access)) { $acl.RemoveAccessRuleSpecific($rule) }
    $inherit = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
        $identity, 'FullControl', $inherit, 'None', 'Allow'))
    [IO.Directory]::SetAccessControl($path, $acl)
    """
    subprocess.run([str(executable), "-NoProfile", "-NonInteractive", "-Command", setup],
                   env={**os.environ, "SRSI_PRIVATE_ACL_TARGET": str(output)}, check=True)
    assert validate_empty_private_output(output, tmp_path / "repo") == output
