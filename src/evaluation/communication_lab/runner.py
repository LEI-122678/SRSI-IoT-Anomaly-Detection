"""Orchestrate one server and five independent clients per laboratory session."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from multiprocessing import get_context
import os
from pathlib import Path
import platform
from random import Random
import ssl
from threading import Event, Thread
from time import perf_counter

from cryptography.hazmat.backends.openssl import backend
import psutil

from .contracts import ARCHITECTURES, CLIENTS, WEIGHTS, definitions, values
from .trust import provision
from .wire import MAX_HEADER, MAX_PAYLOAD, MAX_TENSORS, MODES, prepare
from .workers import ATOL, client_worker, server_worker

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT/"configs/phase_4a2_multiprocess.json"
INTERVAL = .02


def write_json(path,value):
    with path.open("x",encoding="utf-8",newline="\n") as out:
        json.dump(value,out,indent=2,allow_nan=False)
        out.write("\n")


def read(path):
    return json.loads(path.read_bytes())


def plan():
    p = read(CONFIG)
    if (p["host"],p["modes"],p["architectures"],p["client_weights"],p["max_header"],p["max_payload"],
        p["max_tensors"],p["aggregate_atol"],p["memory_sample_seconds"],p["thread_limit"]) != (
            "127.0.0.1",list(MODES),list(ARCHITECTURES),list(WEIGHTS),MAX_HEADER,MAX_PAYLOAD,MAX_TENSORS,ATOL,INTERVAL,1):
        raise ValueError("The fixed design differs from the implementation")
    if (p["protocol"],p["seeds"],p["order_seed"],p["rounds"],p["warmup"],p["workers"],p["pilot_rounds"],
        p["comparison_rounds"]) != ("phase-4a2-multiprocess-v2",[42,123,2026],4813,20,2,5,2,5):
        raise ValueError("The registered schedule was changed")
    return p


def ordering(p):
    rng = Random(p["order_seed"])
    result = []
    for repetition,seed in enumerate(p["seeds"],1):
        block = [(model,mode,repetition,seed) for model in ARCHITECTURES for mode in MODES]
        rng.shuffle(block)
        result.extend(block)
    return result


def memory(pids, stop, result):
    processes = {role:psutil.Process(pid) for role,pid in pids.items()}
    while True:
        batch = {}
        for role,process in processes.items():
            try:
                rss = process.memory_info().rss
            except (psutil.NoSuchProcess,psutil.ZombieProcess):
                continue
            batch[role] = rss
            result["peak"][role] = max(result["peak"].get(role,0),rss)
        if len(batch)==len(pids):
            result["simultaneous_samples"] += 1
            if sum(batch.values()) > sum(result["peak_simultaneous"].values()):
                result["peak_simultaneous"] = batch
        if stop.wait(INTERVAL):
            return


def fetch(pipe, seconds):
    if not pipe.poll(seconds):
        raise TimeoutError("A local process failed to report by its deadline")
    return pipe.recv()


def run_session(architecture,metadata,mode,seed,rounds,warmup,workers):
    ctx = get_context("spawn")
    barrier = ctx.Barrier(6)
    server_bundle, client_bundles = provision(mode)
    stop = Event()
    sampler = None
    rss = {"peak":{},"peak_simultaneous":{},"simultaneous_samples":0}
    pids, started, processes, control, setup = {}, {}, {}, {}, {}
    lifecycle_start = perf_counter()
    session_rows = None

    def spawn(role, fn, *args):
        parent, child = ctx.Pipe()
        task = ctx.Process(target=fn,args=(child,barrier,architecture,metadata,mode,seed,rounds,warmup,*args))
        started[role] = perf_counter()
        try:
            task.start()
        except BaseException:
            parent.close()
            raise
        finally:
            child.close()
        processes[role], control[role], pids[role] = task,parent,task.pid

    try:
        spawn("server",server_worker,workers)
        for name in CLIENTS:
            spawn(name,client_worker,name)
        sampler = Thread(target=memory,args=(pids,stop,rss))
        sampler.start()
        control["server"].send(server_bundle)
        del server_bundle
        port, session, server_pid, setup["server"] = fetch(control["server"],45)
        if pids["server"] != server_pid:
            raise RuntimeError("Server PID mismatch")
        start_to_ready = {"server":perf_counter()-started["server"]}
        for name in CLIENTS:
            control[name].send((port,session,client_bundles.pop(name)))
        for name in CLIENTS:
            pid, setup[name] = fetch(control[name],45)
            if pids[name] != pid:
                raise RuntimeError("Client PID mismatch")
            start_to_ready[name] = perf_counter()-started[name]
        server_rows = fetch(control["server"],max(60,rounds*8))
        client_rows = {name:fetch(control[name],15) for name in CLIENTS}
        for job in processes.values():
            job.join(10)
        if any(job.exitcode != 0 for job in processes.values()):
            raise RuntimeError("A worker did not end successfully")
        if len(set(pids.values()))!=6 or any(len(rows)!=rounds for rows in client_rows.values()) or len(server_rows)!=rounds:
            raise RuntimeError("Missing or repeated workers or rounds")
        if set(rss["peak"]) != set(pids) or not rss["simultaneous_samples"]:
            raise RuntimeError("No complete simultaneous RSS observations")
        session_rows = []
        for i,row in enumerate(server_rows):
            server_by_client = {item["client"]:item for item in row.pop("server_rows")}
            row["contributions"] = []
            for name in CLIENTS:
                client = client_rows[name][i]
                server = server_by_client[name]
                if (client["round"] != row["round"] or not client["ack"] or server["status"]!="accepted"
                        or client["client_tx"]!=server["server_rx"] or client["client_rx"]!=server["server_tx"]):
                    raise RuntimeError("Client/server byte accounting or outcomes differ")
                row["contributions"].append({**client,**server})
            session_rows.append(row)
    finally:
        if session_rows is None and processes:
            barrier.abort()
        for job in processes.values():
            if job.is_alive():
                job.terminate()
            job.join(10)
            if job.is_alive():
                job.kill()
                job.join(10)
        for pipe in control.values():
            pipe.close()
        stop.set()
        if sampler is not None:
            sampler.join()
        if any(job.is_alive() for job in processes.values()):
            raise RuntimeError("A worker remains alive")
        for job in processes.values():
            job.close()
    return {
        "architecture":architecture,"mode":mode,"seed":seed,"measured_rounds":rounds,"warmup_rounds":warmup,
        "workers":workers,"distinct_worker_processes":len(set(pids.values())),
        "pids":pids,"worker_setup_seconds":setup,"launch_to_ready_report_seconds":start_to_ready,
        "startup_seconds":max((started[role]-lifecycle_start)+start_to_ready[role] for role in pids),
        "total_seconds":perf_counter()-lifecycle_start,"processes_joined":True,
        "rss":rss,"rounds":session_rows,
    }


def runtime():
    result = {name:version(name) for name in ("numpy","torch","cryptography","flwr","psutil","matplotlib")}
    result.update(python=platform.python_version(),system=platform.system(),ssl=ssl.OPENSSL_VERSION,
                  cryptography_openssl=backend.openssl_version_text(),logical_cpus=psutil.cpu_count(),
                  memory_total=psutil.virtual_memory().total,available_at_start=psutil.virtual_memory().available)
    return result


def verify_contracts(contracts):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    for arch,metadata in contracts.items():
        client = CLIENTS[0]
        synthetic = values(metadata,42,1024,client)
        sizes = {}
        for mode in MODES:
            signer = Ed25519PrivateKey.generate() if mode=="C2" else None
            _,sizes[mode] = prepare(mode,arch,metadata,"f"*32,1024,client,synthetic,signer)
        metadata["maximum_header_bytes"] = {mode:unit["header_bytes"] for mode,unit in sizes.items()}


def run_stage(root, phase):
    for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    p = plan()
    if phase == "pilot":
        root.mkdir(exist_ok=False)
        (root/"configuration.json").write_bytes(CONFIG.read_bytes())
        contracts = definitions()
        verify_contracts(contracts)
        write_json(root/"contracts.json",contracts)
        write_json(root/"runtime.json",runtime())
        destination = root/"pilot"
        desired = [("transformer",mode,1,3079,p["pilot_rounds"],p["workers"]) for mode in MODES]
    else:
        if not (root/"pilot"/"complete.json").is_file() or (root/"pilot"/"failure.json").exists():
            raise ValueError("A completed pilot is required")
        if read(root/"configuration.json") != p:
            raise ValueError("The fixed configuration changed after the pilot")
        contracts = read(root/"contracts.json")
        destination = root/phase
        if phase == "matrix":
            desired = [(a,m,i,s,p["rounds"],p["workers"]) for a,m,i,s in ordering(p)]
        else:
            desired = [("transformer","C2",i,3907,p["comparison_rounds"],workers)
                       for i,workers in enumerate((1,5),1)]
    destination.mkdir(exist_ok=False)
    for position,(arch,mode,rep,seed,rounds,workers) in enumerate(desired,1):
        ident = f"{position:02d}-{arch}-{mode}-r{rep}"
        try:
            result = run_session(arch,contracts[arch],mode,seed,rounds,p["warmup"],workers)
            write_json(destination/(ident+".json"),dict(result,repetition=rep,execution_index=position))
        except BaseException as exc:
            write_json(destination/"failure.json",{"session":ident,"error_class":type(exc).__name__})
            raise
        print(f"{phase} {ident}: {rounds} rounds accepted",flush=True)
    write_json(destination/"complete.json",{"sessions":len(desired)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--phase",required=True,choices=("pilot","matrix","comparison"))
    args = parser.parse_args()
    run_stage(args.output,args.phase)


if __name__ == "__main__":
    main()
