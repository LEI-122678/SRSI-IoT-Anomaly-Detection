"""Run the Phase 3C fixed public probe study in isolated synthetic workers."""

import argparse
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from statistics import mean, stdev
import subprocess
import sys
from time import perf_counter, sleep

import psutil
import torch

from src.evaluation.run_synthetic_membership import digest, write_json
from src.evaluation.synthetic_pattern_evaluation import experiment, references
from src.federated.run_privacy_matrix import runtime_guard

ROOT=Path(__file__).resolve().parents[2]
CONFIG="configs/phase_3c_reconstruction.json"
FACTORS={
    "protocol":"phase-3c-public-pattern-exposure-v1","model":"gru","seeds":[42,123,2026,3089,4813],
    "sigma":[0,1.2,2],"slots":96,"holdout":96,"expected_batch":8,"rounds":3,"clipping":1,
    "learning_rate":.05,"delta":.0001,"signal_amplitude":3,"noise_std":.65,"probe_contexts":24,
    "training_agreement":.75,"processes":4,"threads":1,"memory_floor_gib":2.5,
}
METRICS=("validation_accuracy","validation_bce","class_contrast","correlated_axis_contrast",
         "unused_axis_contrast","correlated_axis_share","unused_axis_share","mae","mse","cosine","epsilon")


def read_plan():
    config=json.loads((ROOT/CONFIG).read_bytes())
    if config!=FACTORS:
        raise ValueError("Phase 3C requires the registered synthetic factors")
    return config


def work(config,directory,tasks):
    runtime_guard()
    torch.set_num_threads(config["threads"])
    torch.set_num_interop_threads(1)
    directory.mkdir(exist_ok=False)
    write_json(directory/"results.json",[experiment(config,seed,sigma) for seed,sigma in tasks])


def execute(config,scratch,jobs):
    count=config["processes"]
    memory=psutil.virtual_memory()
    if memory.available < config["memory_floor_gib"] * 2**30:
        raise RuntimeError("The fixed four-worker study needs the declared memory headroom")
    if len(jobs)<count or len(set(jobs))!=len(jobs):
        raise ValueError("Jobs must be distinct and fill all configured workers")
    scratch.mkdir(exist_ok=False)
    params={**os.environ,"OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1",
            "MKL_NUM_THREADS":"1","PYTHONDONTWRITEBYTECODE":"1"}
    processes=[]
    peak=0
    start=perf_counter()
    try:
        for i in range(count):
            directory=scratch/f"worker-{i+1}"
            call=[sys.executable,"-B","-m","src.evaluation.run_synthetic_pattern_audit",
                "--worker","--output",str(directory),"--tasks",json.dumps(jobs[i::count])]
            child=subprocess.Popen(call,cwd=ROOT,env=params,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            processes.append((child,directory))
        while True:
            active=[child for child,_ in processes if child.poll() is None]
            rss=0
            for child in active:
                try:
                    rss+=psutil.Process(child.pid).memory_info().rss
                except (psutil.NoSuchProcess,psutil.ZombieProcess):
                    pass
            peak=max(peak,rss)
            if not active:
                break
            sleep(.03)
        elapsed=perf_counter()-start
        if any(child.returncode for child,_ in processes):
            raise RuntimeError("A synthetic worker failed")
        result=[row for _,d in processes for row in json.loads((d/"results.json").read_bytes())]
        if len(result)!=len(jobs) or {(r["public_seed"],r["sigma"]) for r in result}!=set(jobs):
            raise RuntimeError("Missing or repeated synthetic result")
        return sorted(result,key=lambda r:(r["sigma"],r["public_seed"])),{
            "processes":count,"threads_per_process":config["threads"],"jobs":len(jobs),
            "jobs_by_worker":[len(jobs[i::count]) for i in range(count)],
            "makespan_seconds":elapsed,"peak_summed_worker_rss_bytes":peak,
            "available_bytes_before_start":memory.available,"logical_cpus_visible":psutil.cpu_count(),
            "worker_paths_distinct":True,"all_workers_completed":True}
    finally:
        for child,_ in processes:
            if child.poll() is None:
                child.terminate()
            child.wait()


def metrics_summary(values):
    return {"mean":mean(values),"sample_std":stdev(values) if len(values)>1 else None,
            "minimum":min(values),"maximum":max(values),"defined":len(values)} if values else None


def summarize(rows,config):
    groups=[]
    for sigma in config["sigma"]:
        group=[r for r in rows if r["sigma"]==sigma]
        if {r["public_seed"] for r in group}!=set(config["seeds"]) or len(group)!=len(config["seeds"]):
            raise ValueError("Each condition needs five individual seeds")
        groups.append({"sigma":sigma,"n":len(group),"metrics":{
            field:metrics_summary([r[field] for r in group if r[field] is not None]) for field in METRICS}})
    a={(r["public_seed"],r["sigma"]):r for r in rows}
    pairs=[]
    for sigma in config["sigma"][1:]:
        differences={field:[] for field in ("mae","mse","cosine","correlated_axis_share",
                                            "unused_axis_share","validation_accuracy_pp")}
        for seed in config["seeds"]:
            dp,control=a[seed,sigma],a[seed,0]
            for field,samples in differences.items():
                key="validation_accuracy" if field.endswith("_pp") else field
                if dp[key] is not None and control[key] is not None:
                    samples.append((dp[key]-control[key])*(100 if field.endswith("_pp") else 1))
        pairs.append({"sigma":sigma,"comparison":"candidate_minus_control_same_public_seed",
                      "metrics":{k:metrics_summary(v) for k,v in differences.items()}})
    return {"conditions":groups,"paired":pairs}


def run(destination,scratch):
    if destination.exists() or scratch.exists():
        raise FileExistsError("Output and workspace paths must be new")
    config=read_plan()
    public=references(config)
    destination.mkdir(exist_ok=False)
    (destination/"configuration.json").write_bytes((ROOT/CONFIG).read_bytes())
    write_json(destination/"references.json",public)
    jobs=[(seed,sigma) for sigma in config["sigma"] for seed in config["seeds"]]
    result,telemetry=execute(config,scratch,jobs)
    summary=summarize(result,config)
    write_json(destination/"synthetic_results.json",result)
    write_json(destination/"summary.json",summary)
    write_json(destination/"telemetry.json",telemetry)
    from src.evaluation.plot_synthetic_patterns import figures
    figures(destination,summary,public)
    (destination/"README.md").write_text(
        "# Fase 3C · Padrões artificiais públicos\n\n"
        "Cada linha é um resumo de uma execução. As matrizes em references.json são a base pública "
        "pré-definida e não representam exemplos recuperados. Não se arquivam pesos, exemplos ou "
        "respostas individuais. A telemetria descreve o lote concorrente, sem comparação de tempos entre condições.\n",
        encoding="utf-8",newline="\n")
    sources=(CONFIG,"src/evaluation/synthetic_pattern_inputs.py","src/evaluation/synthetic_pattern_evaluation.py",
             "src/evaluation/run_synthetic_pattern_audit.py","src/evaluation/plot_synthetic_patterns.py",
             "src/evaluation/synthetic_membership_privacy.py","src/federated/privacy_pilot_client.py",
             "src/models/privacy_variants.py","tests/test_synthetic_pattern_audit.py")
    write_json(destination/"manifest.json",{"status":"completed","scope":"fixed_public_synthetic_patterns_only",
        "runs":len(result),"source_sha256":{n:digest(ROOT/n) for n in sources},
        "artifacts_sha256":{p.relative_to(destination).as_posix():digest(p)
                            for p in sorted(destination.rglob("*")) if p.is_file()},
        "environment":{"python":platform.python_version(),"kernel":platform.release(),
                       "versions":{n:version(n) for n in ("torch","opacus","torchcsprng","psutil","matplotlib")}}})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--scratch",type=Path)
    parser.add_argument("--worker",action="store_true")
    parser.add_argument("--tasks")
    args=parser.parse_args()
    if args.worker:
        work(read_plan(),args.output,json.loads(args.tasks))
    else:
        if args.scratch is None:
            parser.error("--scratch is required")
        run(args.output,args.scratch)
        print("Public synthetic pattern study completed.")


if __name__=="__main__":
    main()
