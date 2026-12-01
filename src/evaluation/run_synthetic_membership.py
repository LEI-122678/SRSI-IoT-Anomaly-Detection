"""Run the preregistered synthetic study and an isolated CPU benchmark."""

import argparse
from collections import defaultdict
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from statistics import mean, median, stdev
import subprocess
import sys
from time import perf_counter, sleep

import psutil
import torch

from src.evaluation.synthetic_membership_privacy import experiment
from src.federated.run_privacy_matrix import runtime_guard

ROOT=Path(__file__).resolve().parents[2]
CONFIG="configs/phase_3b_membership.json"
MEASURES=("train_accuracy","validation_accuracy","accuracy_gap","train_bce","validation_bce",
          "bce_gap","loss_tv","random_tv_mean","random_tv_q95","epsilon","elapsed_seconds")


def read_plan():
    config=json.loads((ROOT/CONFIG).read_bytes())
    if (config["protocol"]!="phase-3b-synthetic-membership-v1" or config["model"]!="gru"
            or config["slots"]!=96 or config["holdout"]!=96 or config["expected_batch"]!=8
            or config["rounds"]!=3 or config["clipping"]!=1 or config["learning_rate"]!=.05
            or config["regimes"]!=["signal","random_labels"] or config["sigma"]!=[0,1.2,2]
            or config["seeds"]!=[42,123,2026,3089,4813]
            or config["benchmark"]["settings"]!=[
                {"processes":1,"threads":1},{"processes":1,"threads":2},
                {"processes":1,"threads":4},{"processes":4,"threads":1}]
            or config["benchmark"]["jobs"]!=4 or config["benchmark"]["repetitions"]!=2
            or config["benchmark"]["selection"]!="minimum_median_makespan"
            or config["signal_shift"]!=1 or config["delta"]!=1e-4 or config["null_replicates"]!=512
            or config["loss_bins"]!=[0,.4,.6,.7,.8,1,1.5,2]):
        raise ValueError("The study must run the fixed synthetic protocol")
    return config


def write_json(path,value):
    with path.open("x",encoding="utf-8",newline="\n") as file:
        json.dump(value,file,ensure_ascii=False,indent=2,allow_nan=False)
        file.write("\n")


def work(config,directory,tasks,threads,mode):
    if mode not in {"bench","science"} or threads not in {1,2,4}:
        raise ValueError("Unexpected worker mode")
    runtime_guard()
    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    directory.mkdir(exist_ok=False)
    results=[experiment(config,*task,benchmark=mode=="bench") for task in tasks]
    if mode=="bench":
        results=[{"elapsed_seconds":item["elapsed_seconds"],"steps":item["steps"]} for item in results]
    write_json(directory/"results.json",results)


def execute_batch(directory,tasks,processes,threads,mode):
    directory.mkdir(exist_ok=False)
    groups=[tasks[i::processes] for i in range(processes)]
    children=[]
    started=perf_counter()
    max_rss=0
    opts={**os.environ,"OMP_NUM_THREADS":str(threads),"MKL_NUM_THREADS":str(threads),
          "OPENBLAS_NUM_THREADS":str(threads),"PYTHONDONTWRITEBYTECODE":"1"}
    try:
        for i,group in enumerate(groups):
            target=directory/f"worker-{i+1}"
            child=subprocess.Popen([sys.executable,"-B","-m","src.evaluation.run_synthetic_membership",
                "--worker","--output",str(target),"--threads",str(threads),"--mode",mode,
                "--tasks",json.dumps(group)],cwd=ROOT,env=opts,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            children.append((child,target))
        while True:
            active=[child for child,_ in children if child.poll() is None]
            rss=0
            for child in active:
                try:
                    rss+=psutil.Process(child.pid).memory_info().rss
                except (psutil.NoSuchProcess,psutil.ZombieProcess):
                    pass
            max_rss=max(max_rss,rss)
            if not active:
                break
            sleep(.03)
        elapsed=perf_counter()-started
        if any(child.returncode!=0 for child,_ in children):
            raise RuntimeError("A synthetic worker failed")
        results=[item for _,target in children for item in json.loads((target/"results.json").read_bytes())]
        if len(results)!=len(tasks):
            raise RuntimeError("Synthetic worker results are incomplete")
        return results, {"makespan_seconds":elapsed,"peak_summed_rss_bytes":max_rss,
                         "jobs":len(tasks),"processes":processes,"threads_per_process":threads}
    finally:
        for child,_ in children:
            if child.poll() is None:
                child.terminate()
            child.wait()


def benchmark(config,scratch):
    tasks=[(seed,"signal",1.2) for seed in config["seeds"][:4]]
    settings=config["benchmark"]["settings"]
    observations=[]
    for rep,order in ((1,settings),(2,list(reversed(settings)))):
        for setting in order:
            p,t=setting["processes"],setting["threads"]
            result,stats=execute_batch(scratch/f"bench-{rep}-{p}-{t}",tasks,p,t,"bench")
            if {r["steps"] for r in result}!={config["slots"]//config["expected_batch"]}:
                raise RuntimeError("Benchmark workload changed")
            observations.append({**stats,"repetition":rep,"job_seconds":[r["elapsed_seconds"] for r in result],
                                 "all_jobs_completed":True})
    groups=[]
    for setting in settings:
        p,t=setting["processes"],setting["threads"]
        trials=[r for r in observations if (r["processes"],r["threads_per_process"])==(p,t)]
        groups.append({"processes":p,"threads_per_process":t,
            "median_makespan_seconds":median(r["makespan_seconds"] for r in trials),
            "median_job_seconds":median(v for r in trials for v in r["job_seconds"]),
            "peak_summed_rss_bytes":max(r["peak_summed_rss_bytes"] for r in trials)})
    winner=min(groups,key=lambda row:row["median_makespan_seconds"])
    return {"observations":observations,"summary":groups,"selected":winner,"thermal_stability_verified":False,
            "eight_processes_tested":False,"memory_snapshot_bytes":psutil.virtual_memory().available,
            "logical_cpus_visible":psutil.cpu_count(),"cpu_platform":platform.machine(),
            "policy":"No eight-process trial when thermal stability cannot be verified."}


def aggregate(rows):
    groups=defaultdict(list)
    for row in rows:
        groups[row["regime"],row["sigma"]].append(row)
    result=[]
    for (regime,sigma),items in sorted(groups.items()):
        stats={}
        for metric in MEASURES:
            values=[item[metric] for item in items if item[metric] is not None]
            stats[metric]=None if not values else {
                "mean":mean(values),"sample_std":stdev(values) if len(values)>1 else None,
                "min":min(values),"max":max(values)}
        result.append({"regime":regime,"sigma":sigma,"n":len(items),"metrics":stats})
    return result


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(output,scratch):
    if output.exists() or scratch.exists():
        raise FileExistsError("Synthetic output or workspace already exists")
    config=read_plan()
    output.mkdir(exist_ok=False)
    scratch.mkdir(exist_ok=False)
    bench=benchmark(config,scratch)
    selected=bench["selected"]
    jobs=[(seed,regime,sigma) for regime in config["regimes"] for sigma in config["sigma"] for seed in config["seeds"]]
    result,telemetry=execute_batch(scratch/"science",jobs,selected["processes"],
                                  selected["threads_per_process"],"science")
    result.sort(key=lambda x:(x["regime"],x["sigma"],x["public_seed"]))
    if len({(r["regime"],r["sigma"],r["public_seed"]) for r in result})!=len(jobs):
        raise RuntimeError("Duplicate or missing scientific runs")
    summary=aggregate(result)
    (output/"configuration.json").write_bytes((ROOT/CONFIG).read_bytes())
    write_json(output/"synthetic_results.json",result)
    write_json(output/"summary.json",summary)
    write_json(output/"benchmark.json",bench)
    write_json(output/"telemetry.json",telemetry)
    from src.evaluation.plot_synthetic_membership import figures
    figures(output,summary,bench)
    (output/"README.md").write_text(
        "# Fase 3B · Verificação defensiva sintética\n\n"
        "Cada linha científica resume dois grupos artificiais. Nenhum exemplo, rótulo, score individual, "
        "checkpoint ou estado de gerador é arquivado. A referência aleatória é a redistribuição "
        "dos totais por intervalo, com os tamanhos dos grupos fixos.\n",
        encoding="utf-8",newline="\n")
    sources=(CONFIG,"src/evaluation/run_synthetic_membership.py","src/evaluation/synthetic_membership_privacy.py",
             "src/evaluation/plot_synthetic_membership.py","src/federated/privacy_pilot_client.py",
             "src/federated/record_privacy.py","src/models/privacy_variants.py","tests/test_synthetic_membership.py")
    write_json(output/"manifest.json",{"status":"completed","scope":"generated_synthetic_groups_only",
        "runs":len(result),"source_sha256":{n:digest(ROOT/n) for n in sources},
        "artifacts_sha256":{p.relative_to(output).as_posix():digest(p) for p in sorted(output.rglob("*")) if p.is_file()},
        "environment":{"python":platform.python_version(),"kernel":platform.release(),
                       "versions":{n:version(n) for n in ("torch","opacus","torchcsprng","numpy","psutil","matplotlib")}}})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--scratch",type=Path)
    parser.add_argument("--worker",action="store_true")
    parser.add_argument("--threads",type=int)
    parser.add_argument("--mode")
    parser.add_argument("--tasks")
    args=parser.parse_args()
    if args.worker:
        work(read_plan(),args.output,json.loads(args.tasks),args.threads,args.mode)
    else:
        if args.scratch is None:
            parser.error("--scratch is required")
        run(args.output,args.scratch)
        print("Synthetic-only study completed.")


if __name__=="__main__":
    main()
