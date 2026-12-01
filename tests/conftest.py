"""Name supported test selections while retaining the historical test layouts."""

import importlib

import pytest

COMMUNICATION = {
    "test_communication_stability.py", "test_multiprocess_communication.py",
    "test_phase_5b_latency.py", "test_phase_5c_integrated.py",
    "test_secagg_conformance.py", "test_secagg_matrix.py", "test_secure_communication.py",
}
DP = {
    "test_privacy_matrix.py", "test_privacy_matrix_consolidation.py", "test_privacy_pilot.py",
    "test_record_privacy.py", "test_synthetic_membership.py", "test_synthetic_pattern_audit.py",
}
FAST = {
    "test_environment.py", "test_models.py", "test_phase_5a_consolidation.py",
    "test_phase_5e_safety.py",
}
ARCHIVE_ONLY = {
    "test_review_uses_standard_sha256_for_every_file",
    "test_packaged_manifest_excludes_private_material",
}


def pytest_addoption(parser):
    parser.addoption("--require-dp-runtime", action="store_true",
                     help="Fail at startup if the audited secure DP stack is missing")


def pytest_configure(config):
    if config.getoption("--require-dp-runtime"):
        try:
            importlib.import_module("opacus")
            extension = importlib.import_module("torchcsprng")
        except (ImportError, OSError) as error:
            raise pytest.UsageError("Secure DP requires Opacus and the WSL2 torchcsprng build") from error
        if getattr(extension, "git_version", None) != "78c1bd0576ce4666be5f611cc1c6733b6c022ccd":
            raise pytest.UsageError("Unexpected torchcsprng source revision for the historical DP suite")


def pytest_collection_modifyitems(items):
    for item in items:
        filename = item.path.name
        name = getattr(item, "originalname", None) or item.name.split("[")[0]
        if name == "test_private_reconciliation_and_preservation_without_model_access":
            item.add_marker(pytest.mark.private)
        elif name in ARCHIVE_ONLY:
            item.add_marker(pytest.mark.review_zip)
        else:
            item.add_marker(pytest.mark.public)
        if filename in COMMUNICATION:
            item.add_marker(pytest.mark.communication)
        if filename in DP:
            item.add_marker(pytest.mark.dp_runtime)
        if filename in FAST:
            item.add_marker(pytest.mark.fast)
        if filename == "test_phase_5e_safety.py":
            item.add_marker(pytest.mark.maintenance)
        if any(term in name for term in ("manifest", "archived", "historical", "reconciliation")):
            item.add_marker(pytest.mark.historical)
