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
    $acl = [IO.Directory]::GetAccessControl($path)
    $owner = $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value
    if ($owner -ne $sid -or -not $acl.AreAccessRulesProtected) { exit 1 }
    $rights = [Security.AccessControl.FileSystemRights]::FullControl
    $inherit = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    $usable = $false
    foreach ($rule in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        $id = $rule.IdentityReference.Value
        if ($rule.IsInherited -or $rule.AccessControlType -ne 'Allow' -or
            ($id -ne $sid -and $id -ne 'S-1-5-18')) { exit 1 }
        if ($id -eq $sid -and ($rule.FileSystemRights -band $rights) -eq $rights -and
            ($rule.InheritanceFlags -band $inherit) -eq $inherit -and
            $rule.PropagationFlags -eq 'None') { $usable = $true }
    }
    if (-not $usable) { exit 1 }
    exit 0
} catch { exit 1 }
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
        raise ValueError("ACL privada inválida: use uma ACL própria da conta, com herança desativada")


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
    return validate_private_directory(path, repository, empty=True)
