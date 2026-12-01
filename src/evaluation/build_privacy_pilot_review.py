"""Build the allowlisted review evidence without copying private pilot artefacts."""

import json
import os
from pathlib import Path
import runpy
import sys

from src.evaluation.audit_privacy_pilot import audit
from src.federated.run_privacy_pilot import ROOT, digest, project_budget, read_plan, run, write_json


def main():
    out, internal = map(Path,sys.argv[1:])
    os.umask(0o077)
    out.mkdir(exist_ok=False)
    cfg,plan=read_plan()
    for mode,private in (("control",False),("dp",True)):
        audit(internal/mode,private,cfg,plan)
    assert all((internal/name).is_file() and (internal/name).stat().st_mode&0o777==0o600
               for name in ("comparison.json","report.md"))
    fixture=runpy.run_path("tests/test_privacy_pilot.py")["fixture"]
    synth=[]
    for model,private in (("gru",True),("lstm",True),("transformer",True),("gru",False)):
        schedule,slots,validation=fixture(model)
        directory=internal/f"synthetic-{model}-{'dp' if private else 'control'}"
        m=run(schedule,slots,validation,directory,private=private,scope="synthetic")
        history=json.loads((directory/"history.json").read_bytes())
        budgets=json.loads((directory/"budgets.json").read_bytes())
        synth.append({"architecture":model,"mode":m["mode"],"rounds":m["rounds"],
                      "clients":5,"local_sessions":m["local_sessions"],"validation":history,
                      "budgets":budgets,"secure_sampling":m["secure_sampling"],"secure_noise":m["secure_noise"]})
    write_json(out/"synthetic_integration.json",synth)
    write_json(out/"administrative_audit.json",{
        "scope":"audit_attestation_only",
        "control_and_dp_archives_verified_locally":True,"rounds_per_run":20,"clients":5,
        "local_sessions_per_run":100,"optimization_steps_per_run":11000,"assessments_per_run":21,
        "planned_sigma":plan.noise_multiplier,"planned_delta":plan.delta,"planned_sample_rate":plan.public_sample_rate,
        "planned_steps_per_client":2200,
        "rdp_projection":{str(s):project_budget([s],2200,plan.public_sample_rate,plan.delta) for s in (.8,1.2,2.)},
        "rdp_projection_for_27_overlapping_runs":project_budget([.8,1.2,2.]*9,2200,plan.public_sample_rate,plan.delta),
        "realized_budget_matches_projection_for_all_five_dp_clients":True,
        "strict_local_selected_and_final_state_validation":True,
        "checkpoint_exports":0,"reserved_ip_evaluations":0,"private_validation_metrics_exported":False})
    sources=("configs/phase_3a2a_pilot.json","docs/experiments/phase-3a-release-policy.md",
             "src/federated/privacy_pilot_client.py","src/federated/run_privacy_pilot.py",
             "src/evaluation/audit_privacy_pilot.py","src/evaluation/build_privacy_pilot_review.py",
             "tests/test_privacy_pilot.py")
    write_json(out/"manifest.json",{"status":"completed","scope":"synthetic_and_administrative_only",
               "source_sha256":{n:digest(ROOT/n) for n in sources},
               "artifact_sha256":{p.name:digest(p) for p in out.iterdir()}})
    print("Review evidence contains only synthetic data and allowlisted administrative checks.")


if __name__ == '__main__':
    main()
