"""Run the 18 authorized CPU inference workers on artificial inputs only."""
import argparse
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

import psutil

from src.evaluation import phase_5d2_design as d

SOURCES = ("configs/phase_5d2_definitive.json","src/evaluation/phase_5d2_design.py",
           "src/evaluation/phase_5d2_inference.py","src/models/factory.py",
           "src/models/gru.py","src/models/lstm.py","src/models/transformer.py")
MODULE = "src.evaluation.phase_5d2_inference"

def summarize(samples_ns,batch,cpu_ns,wall_ns):
    if (len(samples_ns)!=100 or min(samples_ns)<=0 or wall_ns<=0 or cpu_ns<0 or
            batch not in (1,32)):
        raise ValueError("Invalid benchmark measurement")
    windows = len(samples_ns)*batch
    return dict(calls=len(samples_ns),windows=windows,wall_seconds=wall_ns/1e9,
                cpu_seconds=cpu_ns/1e9,cpu_one_core_percent=100*cpu_ns/wall_ns,
                median_batch_ms=statistics.median(samples_ns)/1e6,
                p95_batch_ms=statistics.quantiles(samples_ns,n=100,method="inclusive")[94]/1e6,
                amortized_window_ms=wall_ns/1e6/windows,windows_per_second=windows*1e9/wall_ns)

def worker(case,settings,path):
    setup = time.perf_counter_ns()
    import torch

    from src.models.factory import initialize_model

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    proc = psutil.Process()
    before = proc.memory_info().rss
    start_model = time.perf_counter_ns()
    net = initialize_model(case["model"],42).eval()
    model_init_s = (time.perf_counter_ns()-start_model)/1e9
    after = proc.memory_info().rss
    parameters = sum(p.numel() for p in net.parameters() if p.requires_grad)
    buffers = tuple(net.buffers())
    parameter_bytes = sum(p.numel()*p.element_size() for p in net.parameters())
    if parameters!=d.COUNTS[case["model"]] or any(p.device.type!="cpu" for p in net.parameters()):
        raise ValueError("Unexpected artificial benchmark model")
    start_data = time.perf_counter_ns()
    generator = torch.Generator(device="cpu").manual_seed(settings["input_seed"])
    x = torch.rand((case["batch"],*settings["window"]),generator=generator,dtype=torch.float32)
    input_seconds = (time.perf_counter_ns()-start_data)/1e9
    samples = [0]*settings["measured"]
    with torch.inference_mode():
        warmup = time.perf_counter_ns()
        for _ in range(settings["warmup"]):
            result = net(x)
        warmup_seconds = (time.perf_counter_ns()-warmup)/1e9
        if result.shape!=(case["batch"],) or not torch.isfinite(result).all():
            raise ValueError("Benchmark output outside the contract")
        cpu_start = time.process_time_ns()
        wall_start = time.perf_counter_ns()
        for i in range(len(samples)):
            started = time.perf_counter_ns()
            net(x)
            samples[i] = time.perf_counter_ns()-started
        wall = time.perf_counter_ns()-wall_start
        cpu = time.process_time_ns()-cpu_start
    final = proc.memory_info()
    peak = final.peak_wset
    if peak < max(before,after,final.rss):
        raise ValueError("OS memory peak inconsistent")
    clocks = {k:dict(resolution_seconds=time.get_clock_info(k).resolution,
                     implementation=time.get_clock_info(k).implementation)
              for k in ("perf_counter","process_time")}
    d.write(path,dict(case=case,parameters=parameters,parameter_bytes=parameter_bytes,
        buffers=len(buffers),buffer_elements=sum(b.numel() for b in buffers),
        torch_threads=torch.get_num_threads(),interop_threads=torch.get_num_interop_threads(),
        rss_before_model_bytes=before,rss_after_model_bytes=after,rss_after_forward_bytes=final.rss,
        rss_process_peak_bytes=peak,rss_init_delta_bytes=after-before,rss_peak_above_before_bytes=peak-before,
        model_init_s=model_init_s,input_generation_s=input_seconds,warmup_s=warmup_seconds,
        worker_inside_seconds=(time.perf_counter_ns()-setup)/1e9,clocks=clocks,samples_ns=samples,
        warmup_calls=settings["warmup"],**summarize(samples,case["batch"],cpu,wall)))

def execute(root):
    c = d.protocol()
    plan = d.inference_plan(c)
    root.mkdir(exist_ok=False)
    d.write(root/"plan.json",plan)
    d.write(root/"runtime.json",d.runtime_metadata())
    manifest = dict(source_sha256={n:d.digest(d.ROOT/n) for n in SOURCES},
                    artifacts_sha256={n:d.digest(root/n) for n in ("plan.json","runtime.json")})
    d.write(root/"pre-run.json",manifest)
    observed = []
    for index,_ in enumerate(plan,1):
        output = root/f"{index:02}.json"
        before_load = psutil.cpu_percent(interval=.15)
        started = time.perf_counter()
        try:
            subprocess.run([sys.executable,"-B","-m",MODULE,"--output",str(output),
                            "--worker",str(index)],cwd=d.ROOT,check=True)
            in_wall = time.perf_counter()-started
        except subprocess.CalledProcessError as error:
            d.write(root/"failure.json",dict(index=index,error=type(error).__name__,returncode=error.returncode))
            raise
        observed.append(dict(order=index,launch_to_exit_seconds=in_wall,background_cpu_before_percent=before_load,
                             background_cpu_after_percent=psutil.cpu_percent(interval=.15),exit_code=0))
        print(f"Inferência artificial: {index}/18",flush=True)
    d.write(root/"processes.json",observed)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--worker",type=int)
    args = parser.parse_args()
    if os.name!="nt":
        raise RuntimeError("The fixed reference benchmark uses Windows")
    for key in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        if os.environ.get(key)!="1":
            raise RuntimeError("A single numerical thread is required")
    if args.worker is None:
        execute(args.output)
    else:
        c = d.protocol()
        cases = d.inference_plan(c)
        if not 1<=args.worker<=len(cases):
            raise ValueError("Unknown frozen benchmark process")
        worker(cases[args.worker-1],c["inference"],args.output)

if __name__=="__main__":
    main()

