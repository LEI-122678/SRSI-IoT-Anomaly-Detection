"""Distinguish exact, explicitly authorized and unavailable historical sources."""

import hashlib
from pathlib import Path


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_status(
    data: bytes | None,
    expected: str,
    *,
    text_representations: dict[str, str] | None = None,
    maintenance_sha256: str | None = None,
    historical_bytes: bytes | None = None,
    intentionally_unavailable: bool = False,
) -> str:
    if data is None:
        return "not-distributed" if intentionally_unavailable else "missing"
    actual = sha256(data)
    if actual == expected:
        return "exact"
    if text_representations is not None:
        variants = set(text_representations.values())
        lf = data.replace(b"\r\n", b"\n")
        crlf = lf.replace(b"\n", b"\r\n")
        if (b"\x00" not in lf and b"\r" not in lf and data in (lf, crlf)
                and lf != crlf and variants == {sha256(lf), sha256(crlf)}
                and expected in variants):
            try:
                lf.decode("utf-8-sig")
            except UnicodeDecodeError:
                pass
            else:
                return "line-endings"
    if (actual == maintenance_sha256 and historical_bytes is not None
            and sha256(historical_bytes) == expected):
        return "historical"
    return "different"


def read_source(root: Path, name: str) -> bytes | None:
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts or relative.drive:
        raise ValueError(f"Invalid manifest path: {name}")
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Manifest path escapes repository: {name}")
    return path.read_bytes() if path.is_file() else None


PHASE_5A_DIRECTORY = "results/security/phase-5a-evidence-v1"
PHASE_5A_POLICY = "configs/phase_5a_source_representations.json"


def phase_5a_artifact(root: Path, name: str, aliases: dict[str, str]) -> bytes:
    """Read the published copy or its registered canonical counterpart."""
    raw = read_source(root, f"{PHASE_5A_DIRECTORY}/{name}")
    if raw is None and name in aliases:
        raw = read_source(root, aliases[name])
    if raw is None:
        raise FileNotFoundError(f"Missing Phase 5A artifact: {name}")
    return raw
