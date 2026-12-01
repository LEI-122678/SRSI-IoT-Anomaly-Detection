"""Distinguish exact, explicitly authorized and unavailable historical sources."""

import hashlib
import json
from pathlib import Path
import re


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_status(
    data: bytes | None,
    expected: str,
    *,
    text_representations: dict[str, str] | None = None,
    sanitized: dict[str, str] | None = None,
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
    if (sanitized is not None and actual == sanitized["sha256"]
            and expected == sanitized["historical_manifest_sha256"]):
        return "sanitized"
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
PHASE_5A_SANITIZATION = "configs/phase_5a_sanitized_sources.json"


def sanitized_bytes(original: bytes, field: str) -> bytes:
    """Apply one authorized substitution while preserving every other byte except EOLs."""
    if field == "checkpoint":
        location = json.loads(original)[field]
        if not re.fullmatch(r"(?:[A-Za-z]:[\\/]|/).+[\\/][^\\/]+\.pt", location):
            raise ValueError("Invalid historical checkpoint location")
        basename = re.split(r"[/\\]", location)[-1]
        previous = json.dumps(location).encode()
        replacement = json.dumps("<CHECKPOINT_DIR>/" + basename).encode()
    elif field == "private_run_root":
        matches = re.findall(rb"/var/tmp/srsi-[A-Za-z0-9._-]+(?=/)", original)
        if len(matches) != 1:
            raise ValueError("Expected one historical private run root")
        previous, replacement = matches[0], b"<PRIVATE_RUN_DIR>"
    else:
        raise ValueError("Unsupported sanitization field")
    if original.count(previous) != 1:
        raise ValueError("Ambiguous historical field representation")
    return original.replace(previous, replacement).replace(b"\r\n", b"\n")


def verify_sanitization(original: bytes, public: bytes, entry: dict[str, str]) -> bool:
    """Verify historical bytes, the public digest and the complete transformation."""
    return (sha256(original) == entry["historical_blob_sha256"]
            and sha256(public) == entry["sha256"]
            and public == sanitized_bytes(original, entry["field"]))


def phase_5a_source_statuses(root: Path, manifest: dict, rules: dict) -> dict[str, str]:
    catalog = json.loads((root / PHASE_5A_SANITIZATION).read_bytes())
    expected = manifest["source_sha256"]
    entries = catalog["entries"]
    if (catalog["version"] != 1 or catalog["manifest"] != rules["manifest"]
            or not entries.keys() <= expected.keys()):
        raise ValueError("Invalid Phase 5A sanitization catalog")
    return {
        name: source_status(read_source(root, name), digest,
                            text_representations=rules["text"].get(name),
                            sanitized=entries.get(name))
        for name, digest in expected.items()
    }


def phase_5a_artifact(root: Path, name: str, aliases: dict[str, str]) -> bytes:
    """Read the published copy or its registered canonical counterpart."""
    raw = read_source(root, f"{PHASE_5A_DIRECTORY}/{name}")
    if raw is None and name in aliases:
        raw = read_source(root, aliases[name])
    if raw is None:
        raise FileNotFoundError(f"Missing Phase 5A artifact: {name}")
    return raw


def phase_5a_artifact_status(root: Path, name: str, expected: str,
                             aliases: dict[str, str]) -> str:
    raw = read_source(root, f"{PHASE_5A_DIRECTORY}/{name}")
    if raw is not None or name not in aliases:
        return source_status(raw, expected)
    status = source_status(read_source(root, aliases[name]), expected)
    return "canonical-alias" if status == "exact" else status
