"""Run prespecified diagnostics, stability gates and separate protocol cohorts."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import platform
from random import Random
import shutil

from src.evaluation.communication_lab import analysis, runner

from .extension import BACKLOGS, trial


ROOT = runner.ROOT
CONFIG = ROOT/"configs/phase_4a2r2_stability.json"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def batch(root,name,desired,contracts,*,trace,stop_on_failure):
    folder = root/name
    folder.mkdir(exist_ok=False)
    summaries = []
    for index,(architecture,mode,seed,rounds,backlog) in enumerate(desired,1):
        key = f"{index:02d}-{architecture}-{mode}-b{backlog}"
        raw,summary = trial(folder/key,architecture,contracts[architecture],mode,seed,rounds,backlog,trace=trace)
        if raw is not None:
            measured = analysis.summarize_session(dict(raw,repetition=index,execution_index=index))
            summary["measured_rounds"] = measured["rounds"]
            summary["aggregate_max_abs_error"] = measured["max_aggregate_error"]
            summary["byte_counts_reconciled"] = True
            summary["tcp_max_seconds"] = max(v["tcp"] for row in raw["rounds"] for v in row["contributions"])
            summary["latency_median_ms"] = measured["latency_median_ms"]
        summaries.append(summary)
        print(f"{name} {key}: {'completed' if summary['completed'] else 'failed'}",flush=True)
        if stop_on_failure and raw is None:
            break
    runner.write_json(folder/"summary.json",{
        "planned":len(desired),"observed":len(summaries),"passed":sum(v["completed"] for v in summaries),
        "trials":summaries,
    })


def diagnose(root):
    root.mkdir(exist_ok=False)
    p = runner.read(CONFIG)
    contracts = runner.definitions()
    runner.verify_contracts(contracts)
    runner.write_json(root/"runtime.json",runner.runtime())
    runner.write_json(root/"contracts.json",contracts)
    shutil.copyfile(CONFIG,root/"protocol.json")
    initial = p["initial"]
    schedule = [(initial["architecture"],initial["mode"],initial["seed"],initial["rounds"],initial["backlog"])]
    batch(root,"original",schedule*initial["replications"],contracts,trace=True,stop_on_failure=False)
    q = p["queue"]
    rng = Random(q["order_seed"])
    desired = []
    for _ in range(q["replications"]):
        choices = list(q["backlogs"])
        rng.shuffle(choices)
        desired.extend(("transformer","C0",initial["seed"],q["rounds"],x) for x in choices)
    batch(root,"queue",desired,contracts,trace=True,stop_on_failure=False)
    all_rows = runner.read(root/"queue"/"summary.json")["trials"]
    success = {n:sum(r["requested_backlog"]==n and r["completed"] for r in all_rows) for n in BACKLOGS}
    original = runner.read(root/"original"/"summary.json")
    available = [n for n in BACKLOGS if success[n]==q["replications"] and (n!=5 or original["passed"]==original["planned"])]
    selected = min(available,default=None)
    runner.write_json(root/"selection.json",{"selected_for_stability":selected,"queue_completed_by_backlog":success,
                     "control_original_passed":original["passed"],"control_original_planned":original["planned"],
                     "trace_overhead_present":True,"selection_code":"smallest_zero_failures_candidate"})
    if selected is not None:
        transfer = [(a,m,initial["seed"],p["transfer"]["rounds"],selected) for a,m in p["transfer"]["cases"]]
        batch(root,"transfer",transfer,contracts,trace=True,stop_on_failure=True)


def stable(root):
    p = runner.read(CONFIG)
    assert runner.read(root/"protocol.json")==p
    selection = runner.read(root/"selection.json")["selected_for_stability"]
    if selection is None:
        raise ValueError("No candidate passed the diagnostic battery")
    t = runner.read(root/"transfer"/"summary.json")
    if t["planned"]!=t["passed"]:
        raise ValueError("The transfer check did not pass")
    rng = Random(p["stability"]["order_seed"])
    desired = []
    for seed in p["stability"]["seeds"]:
        block = [(a,m,seed,p["stability"]["rounds"],selection) for a in runner.ARCHITECTURES for m in runner.MODES]
        rng.shuffle(block)
        desired.extend(block)
    batch(root,"stability",desired,runner.read(root/"contracts.json"),trace=False,stop_on_failure=True)


def matrix(root, output, prior, recovered):
    base = runner.plan()
    p = runner.read(CONFIG)
    stability = runner.read(root/"stability"/"summary.json")
    chosen = runner.read(root/"selection.json")["selected_for_stability"]
    if stability["passed"]!=p["stability"]["required_completed"]:
        raise ValueError("Stability gate did not pass")
    original_platform = runner.read(prior/"runtime.json")
    actual = runner.runtime()
    same_runtime = all(actual.get(k)==v for k,v in original_platform.items() if k!="available_at_start")
    resume = chosen==5 and same_runtime and platform.system()=="Windows"
    output.mkdir(exist_ok=False)
    shutil.copyfile(runner.CONFIG,output/"configuration.json")
    shutil.copyfile(root/"contracts.json",output/"contracts.json")
    runner.write_json(output/"runtime.json",actual)
    runner.write_json(output/"transport-profile.json",{"protocol":p["protocol"],"requested_backlog":chosen,
        "operating_system":platform.system(),"original_prefix_included":resume,"stability_trials":stability["passed"],
        "protocol_sha256":digest(CONFIG),"timeout_seconds":5,"workers":5})
    contracts = runner.read(output/"contracts.json")
    schedule = runner.ordering(base)
    folder = output/"matrix"
    folder.mkdir(exist_ok=False)
    logs = output/"attempts"
    logs.mkdir(exist_ok=False)
    if resume:
        m = runner.read(prior/"manifest.json")
        for index,(a,m_mode,rep,_) in enumerate(schedule[:15],1):
            ident=f"{index:02d}-{a}-{m_mode}-r{rep}.json"
            source = prior/"matrix"/ident if index<=14 else recovered/"recovery"/ident
            expected = (m["artifacts_sha256"]["matrix/"+ident] if index<=14
                        else runner.read(recovered/"recovery"/"status.json")["new_session_sha256"])
            if digest(source)!=expected:
                raise ValueError("Original prefix integrity failed")
            shutil.copyfile(source,folder/ident)
    start = 16 if resume else 1
    for index,(a,m,rep,seed) in enumerate(schedule[start-1:],start):
        ident=f"{index:02d}-{a}-{m}-r{rep}"
        row,outcome = trial(logs/ident,a,contracts[a],m,seed,base["rounds"],chosen,trace=False)
        if row is None:
            runner.write_json(folder/"interrupted.json",outcome)
            print(f"matrix {ident}: interrupted",flush=True)
            return
        row.update(repetition=rep,execution_index=index)
        analysis.summarize_session(row)
        runner.write_json(folder/(ident+".json"),row)
        print(f"matrix {ident}: completed",flush=True)
    runner.write_json(folder/"complete.json",{"sessions":27})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--stage",choices=("diagnostic","stability","matrix"),required=True)
    for name in ("output","prior","recovered"):
        parser.add_argument("--"+name,type=Path)
    opt = parser.parse_args()
    for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        os.environ[name]="1"
    os.environ["PYTHONDONTWRITEBYTECODE"]="1"
    if opt.stage=="diagnostic":
        diagnose(opt.root)
    elif opt.stage=="stability":
        stable(opt.root)
    else:
        matrix(opt.root,opt.output,opt.prior,opt.recovered)


if __name__=="__main__":
    main()
