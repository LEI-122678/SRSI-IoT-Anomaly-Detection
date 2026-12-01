"""Continue the frozen communication matrix once, in a new directory."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil

from src.evaluation.communication_lab import analysis, runner


def resume(prior, diagnostic, output):
    reports = runner.read(diagnostic/"summary.json")
    controlled, *probes = reports
    if (len(probes)!=4 or controlled["coordinator_exception"]!="EOFError"
            or controlled["first_worker_operation_error"]["exception"]!="TimeoutError"
            or not controlled["all_workers_joined"]
            or any(row["coordinator_exception"] is not None or not row["all_workers_joined"]
                   or row["completed_rounds"]!=10 or set(row["worker_exitcodes"].values())!={0} for row in probes)):
        raise ValueError("The diagnostic gate did not pass")
    m = runner.read(prior/"manifest.json")
    for n,h in m["source_sha256"].items():
        if sha256((runner.ROOT/n).read_bytes()).hexdigest()!=h:
            raise ValueError("The original experiment source changed")
    for n,h in m["artifacts_sha256"].items():
        if sha256((prior/n).read_bytes()).hexdigest()!=h:
            raise ValueError("The partial experiment changed")
    p = runner.plan()
    if runner.read(prior/"configuration.json")!=p:
        raise ValueError("The original plan changed")
    old_runtime = runner.read(prior/"runtime.json")
    new_runtime = runner.runtime()
    # Available capacity is recorded again. Interpreter, libraries, OS,
    # logical CPU count, and physical memory must match.
    keys = set(old_runtime)-{"available_at_start"}
    if any(old_runtime[k]!=new_runtime[k] for k in keys):
        raise ValueError("The benchmark environment differs")
    folder = prior/"matrix"
    schedule = runner.ordering(p)
    names = [f"{i:02d}-{a}-{mode}-r{k}" for i,(a,mode,k,_) in enumerate(schedule,1)]
    if {n.stem for n in folder.glob("[0-9][0-9]-*.json")}!=set(names[:14]):
        raise ValueError("Exactly the original 14 sessions must be present")
    if runner.read(folder/"recovery_failure.json")["session"]!=names[14]:
        raise ValueError("The recorded final interruption is not session 15")
    for name,(architecture,mode,rep,seed) in zip(names[:14],schedule[:14],strict=True):
        row = runner.read(folder/(name+".json"))
        if (row["architecture"],row["mode"],row["repetition"],row["seed"])!=(architecture,mode,rep,seed):
            raise ValueError("A prior session differs from the original schedule")
        analysis.summarize_session(row)
    output.mkdir(exist_ok=False)
    target = output/"matrix"
    target.mkdir()
    history = output/"interruption-history"
    history.mkdir()
    for name in ("failure.json","recovery.json","recovery_failure.json","halt.json"):
        shutil.copyfile(folder/name,history/name)
    for name in ("configuration.json","runtime.json","contracts.json"):
        shutil.copyfile(prior/name,output/name)
    for name in ("pilot","comparison"):
        shutil.copytree(prior/name,output/name)
    for name in names[:14]:
        path = name+".json"
        shutil.copyfile(folder/path,target/path)
        assert sha256((target/path).read_bytes()).hexdigest()==m["artifacts_sha256"]["matrix/"+path]
    runner.write_json(output/"recovery-runtime.json",new_runtime)
    runner.write_json(output/"recovery-plan.json",{
        "prior_sessions_preserved":14, "begin_at":15, "transport_unchanged":True,
        "max_attempts_per_remaining_session":1,"order":names[14:],
    })
    contracts = runner.read(output/"contracts.json")
    for index,(architecture,mode,rep,seed) in enumerate(schedule[14:],15):
        name = names[index-1]
        runner.write_json(history/(name+"-attempt.json"),{"session":name,"attempt":1,"status":"started"})
        try:
            row = runner.run_session(architecture,contracts[architecture],mode,seed,p["rounds"],p["warmup"],p["workers"])
            row.update(repetition=rep,execution_index=index)
            analysis.summarize_session(row)
            runner.write_json(target/(name+".json"),row)
            runner.write_json(history/(name+"-outcome.json"),{"session":name,"status":"completed"})
        except BaseException as exc:
            runner.write_json(history/(name+"-outcome.json"),{
                "session":name,"status":"interrupted","coordinator_exception":type(exc).__name__})
            raise
        print(f"{name}: 20 measured rounds accepted",flush=True)
    runner.write_json(target/"complete.json",{"sessions":27})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior","diagnostic","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    o = parser.parse_args()
    resume(o.prior,o.diagnostic,o.output)


if __name__=="__main__":
    main()
