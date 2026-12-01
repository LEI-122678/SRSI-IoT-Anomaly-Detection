"""Export fixed-schedule mathematics and an allowlisted administrative attestation."""

import argparse
import json
import os
from pathlib import Path
import sys

from src.evaluation.audit_privacy_pilot import contents
from src.federated.run_privacy_matrix import (
    MATRIX_CONFIG, STATUS, administrative_review, composition, planned_entries,
)
from src.federated.run_privacy_pilot import ROOT, digest, project_budget, protected_root, write_json

SOURCES=(
    MATRIX_CONFIG.as_posix(),"src/federated/run_privacy_matrix.py",
    "src/evaluation/consolidate_privacy_matrix.py","src/evaluation/plot_privacy_matrix.py",
    "src/evaluation/build_privacy_matrix_review.py","tests/test_privacy_matrix.py",
    "tests/test_privacy_matrix_consolidation.py",
)


def verify_consolidated(root):
    directory=root/"consolidated"
    m=contents(directory/"manifest.json")
    files={p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}
    if m["audited_runs"]!=36 or m["scope"]!="owner_only" or m["status"]!="completed":
        raise ValueError("Invalid restricted consolidation")
    if files!=set(m["artifacts_sha256"])|{"manifest.json"}:
        raise ValueError("A consolidated file is missing or unexpected")
    for n,h in m["artifacts_sha256"].items():
        p=directory/n
        if not p.is_file() or p.is_symlink() or p.stat().st_mode&0o777!=0o600 or digest(p)!=h:
            raise ValueError("Consolidated artefact did not pass hash and permissions check")
    figs=directory/"figures"
    if len(list(figs.glob("*.pdf")))!=10 or len(list(figs.glob("*.png")))!=10:
        raise ValueError("Wrong number of local figures")


def build(matrix_root,destination,*,blocked=False):
    matrix=json.loads((ROOT/MATRIX_CONFIG).read_bytes())
    rows=planned_entries(matrix)
    delta=matrix["composition"]["delta"]
    kwargs={"steps":2200,"q":1/110,"delta":delta}
    projection={"scope":"independent_of_data","rounds":20,"steps_per_client":2200,"sample_rate":1/110,
        "delta_global":delta,"epsilon_limit":matrix["composition"]["epsilon_limit"],
        "individual":{str(s):project_budget([s],**kwargs) for s in (.8,1.2,2.)},
        "all_planned_dp":composition(rows,**kwargs,limit=matrix["composition"]["epsilon_limit"])}
    state=contents(matrix_root/"matrix-status.json") if (matrix_root/"matrix-status.json").is_file() else {}
    ledger=contents(matrix_root/STATUS)["records"] if (matrix_root/STATUS).is_file() else []
    label="blocked" if blocked else "completed"
    status=administrative_review(label,ledger)
    if not blocked:
        if state!={"status":"completed","completed":36} or status["completed_dp_runs"]!=27:
            raise ValueError("The reviewed matrix is incomplete")
        verify_consolidated(matrix_root)
        status.update({"paired_dp_vs_control":27,"paired_historical":9,"paired_dp_levels":27,
                       "restricted_figure_pairs_verified":10})
    status.update({"checkpoint_exports":0,"private_validation_metrics_exported":False})
    destination.mkdir(mode=0o700,exist_ok=False)
    write_json(destination/"matrix-plan.json",{"scope":"fixed_plan","rows":rows})
    write_json(destination/"rdp-projections.json",projection)
    write_json(destination/"administrative-audit.json",status)
    write_json(destination/"manifest.json",{"scope":"administrative_and_public_schedule_only",
               "status":label,"source_sha256":{n:digest(ROOT/n) for n in SOURCES},
               "artifact_sha256":{p.name:digest(p) for p in sorted(destination.iterdir())}})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--blocked",action="store_true")
    args=parser.parse_args()
    os.umask(0o077)
    try:
        protected_root(args.output)
        build(args.matrix,args.output,blocked=args.blocked)
    except Exception:
        sys.exit("Administrative review failed. No private results were exported.")
    print("The review export contains administrative evidence and schedule-only projections.")


if __name__=="__main__":
    main()
