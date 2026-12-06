"""Validate explicitly provisioned destinations for restricted evaluation outputs."""

import os
import stat
import subprocess
from pathlib import Path

# Only the current account and SYSTEM may have allow entries. Require inheritable
# full control for the current account so newly created artefacts retain the protection.
_WINDOWS_ACL = """
$ErrorActionPreference = 'Stop'
try {
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $path = $env:SRSI_PRIVATE_ACL_TARGET
    try { $acl = [IO.Directory]::GetAccessControl($path) } catch { exit 46 }
    $owner = $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value
    if ($owner -eq 'S-1-5-32-544' -and $owner -ne $sid) { exit 40 }
    if ($owner -ne $sid) { exit 41 }
    if (-not $acl.AreAccessRulesProtected) { exit 42 }
    $rights = [Security.AccessControl.FileSystemRights]::FullControl
    $inherit = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    $usable = $false
    foreach ($rule in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        $id = $rule.IdentityReference.Value
        if ($rule.IsInherited -or $rule.AccessControlType -ne 'Allow') { exit 44 }
        if ($id -ne $sid -and $id -ne 'S-1-5-18') { exit 43 }
        if ($id -eq $sid -and ($rule.FileSystemRights -band $rights) -eq $rights -and
            ($rule.InheritanceFlags -band $inherit) -eq $inherit -and
            $rule.PropagationFlags -eq 'None') { $usable = $true }
    }
    if (-not $usable) { exit 45 }
    exit 0
} catch { exit 47 }
"""


def _is_redirect(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _check_windows_acl(path: Path) -> None:
    try:
        local = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True)
        if path == local or not path.is_relative_to(local):
            raise ValueError("Use um diretório dedicado nesta conta, sob LocalAppData")
        if any(_is_redirect(local_path) for local_path in (local, *local.parents)):
            raise ValueError("A localização do perfil não pode conter pontos de redirecionamento")
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        checked = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_ACL],
            env={**os.environ, "SRSI_PRIVATE_ACL_TARGET": str(path)},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False,
        )
    except (KeyError, OSError, subprocess.SubprocessError) as error:
        raise ValueError("Não foi possível verificar a ACL do destino privado") from error
    if checked.returncode:
        reason = {
            40: "owner_administrators",
            41: "owner_other",
            42: "inheritance_enabled",
            43: "unauthorized_identity",
            44: "unexpected_ace",
            45: "insufficient_owner_permissions",
            46: "acl_unreadable",
            47: "acl_check_exception",
        }.get(checked.returncode, "powershell_failed")
        raise ValueError(f"ACL privada inválida [{reason}]")


def validate_private_directory(path: Path, repository: Path, *, empty: bool = False) -> Path:
    """Return a private existing directory after validating this platform's rules."""
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Use o caminho absoluto direto para um diretório privado existente")
    try:
        for folder in (path, *path.parents):
            if _is_redirect(folder):
                raise ValueError("O destino ou um ascendente contém symlink ou junction")
            if os.path.lexists(folder / ".git") or (
                (folder / "HEAD").is_file() and (folder / "objects").is_dir()
                and (folder / "refs").is_dir()
            ):
                raise ValueError("O destino deve ficar fora de qualquer árvore Git")
        resolved = path.resolve(strict=True)
        if resolved.is_relative_to(repository.resolve()):
            raise ValueError("O destino deve ficar fora do repositório")
        if not resolved.is_dir() or (empty and any(resolved.iterdir())):
            raise ValueError("O destino privado deve ser um diretório existente e vazio")
        if os.name == "nt":
            _check_windows_acl(resolved)
        elif os.name == "posix":
            info = resolved.stat()
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise ValueError("O destino privado deve pertencer ao operador e ter modo 0700")
            for ancestor in resolved.parents:
                permissions = ancestor.stat().st_mode
                if permissions & 0o022 and not permissions & stat.S_ISVTX:
                    raise ValueError("Um ascendente do destino privado permite escrita por terceiros")
        else:
            raise ValueError("Plataforma sem verificação de permissões implementada")
    except OSError as error:
        raise ValueError("Não foi possível verificar o destino privado") from error
    return resolved


def validate_empty_private_output(path: Path, repository: Path) -> Path:
    """Validate that ``path`` is an existing, empty, platform-restricted private directory."""
    return validate_private_directory(path, repository, empty=True)
