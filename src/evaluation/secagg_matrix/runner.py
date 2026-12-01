"""Execute frozen paired sessions, with an explicit pilot gate."""

import argparse
from hashlib import sha256
import json
from multiprocessing import get_context
import os
from pathlib import Path
from threading import Event, Lock, Thread
from time import perf_counter

import numpy as np
import psutil

from src.evaluation.secagg_conformance import reference
from src.evaluation.secagg_conformance.runner import write_json
from src.evaluation.secagg_conformance.transport import MAX_MESSAGE_BYTES

from . import protocol
from .workers import client_entry, server_entry


def independent_workers(tensors,numeric,c):
    ctx = get_context("spawn")
    go = ctx.Event()
    durations = ctx.Array("d",[-1.]*5,lock=False)
    receive,report = ctx.Pipe(duplex=False)
    all_pipes = [receive,report]
    server_ends = {}
    jobs, ready_events = {},{}
    stop, lock = Event(),Lock()
    peaks, simultaneous = {},{}
    samples = 0
    snapshot_ready = {}
    own = psutil.Process()
    started = perf_counter()

    def launch(role, target, args):
        ready = ctx.Event()
        child = ctx.Process(target=target,args=(ready,go,*args))
        child.start()
        jobs[role] = child
        ready_events[role] = ready

    def snapshot(include_auditor=False):
        nonlocal samples,simultaneous
        with lock:
            observed = {}
            for role,job in jobs.items():
                try:
                    observed[role] = psutil.Process(job.pid).memory_info().rss
                except (psutil.NoSuchProcess,psutil.ZombieProcess):
                    pass
            for role,value in observed.items():
                peaks[role] = max(peaks.get(role,0),value)
            if len(observed)==6:
                samples += 1
                if sum(observed.values())>sum(simultaneous.values()):
                    simultaneous = observed
            if include_auditor:
                snapshot_ready.update(observed,auditor=own.memory_info().rss)

    def monitor():
        while not stop.wait(protocol.RSS_INTERVAL):
            snapshot()

    thread = None
    try:
        for i in reference.NODES:
            server_side,client_side = ctx.Pipe()
            server_ends[i] = server_side
            all_pipes.extend((server_side,client_side))
            launch(f"client-{i}",client_entry,(durations,c["method"],client_side,i,tensors,c["seed"],
                   c["profile"],numeric["weights"][i-1],numeric["max_weight"]))
            client_side.close()
        launch("server",server_entry,(c["method"],server_ends,report,tensors,numeric,
                                      {k:c[k] for k in ("stage","drop")}))
        report.close()
        for pipe in server_ends.values():
            pipe.close()
        thread = Thread(target=monitor)
        thread.start()
        for event in ready_events.values():
            if not event.wait(25):
                raise TimeoutError("Worker startup deadline")
        snapshot(include_auditor=True)
        setup_seconds = perf_counter()-started
        go.set()
        if not receive.poll(75):
            raise TimeoutError("No protocol report")
        outcome = json.loads(receive.recv_bytes(MAX_MESSAGE_BYTES))
        before_joins = perf_counter()
        for j in jobs.values():
            j.join(10)
        if any(j.exitcode!=0 for j in jobs.values()) or len({j.pid for j in jobs.values()})!=6:
            raise RuntimeError("One of the six processes did not exit cleanly")
        shutdown_wait = perf_counter()-before_joins
        total = perf_counter()-started
    finally:
        stop.set()
        if thread:
            thread.join()
        for pipe in all_pipes:
            pipe.close()
        for job in jobs.values():
            if job.is_alive():
                job.terminate()
            job.join(5)
            if job.is_alive():
                job.kill()
                job.join()
            job.close()
    if not samples or len(peaks)!=6 or len(snapshot_ready)!=7:
        raise RuntimeError("Memory sample lacks a worker")
    return {**outcome,"process_count":6,"workers_joined":True,
            "startup_seconds":setup_seconds,"shutdown_wait_seconds":shutdown_wait,"total_seconds":total,
            "local_generation_seconds":{str(i):durations[i-1] if durations[i-1]>=0 else None for i in reference.NODES},
            "memory":{"rss_ready_bytes":snapshot_ready,"rss_peak_worker_bytes":peaks,
                      "rss_peak_simultaneous_workers_bytes":sum(simultaneous.values()),
                      "all_workers_samples":samples,"interval_seconds":protocol.RSS_INTERVAL}}


def session(metadata,p,c):
    tensors = metadata[c["model"]]["tensors"]
    numerical = p["numeric"]
    result = independent_workers(tensors,numerical,c)
    received = result.pop("aggregate")
    is_accepted = received is not None
    if is_accepted!=c["accepted"] or result["server_state_unchanged"]==is_accepted:
        raise RuntimeError("Unexpected protocol outcome")
    # Oracle is evaluated only in the auditor after stopping the workers.
    before_oracle = perf_counter()
    projection,expected,clipped = reference.oracle(tensors,{**numerical,"seed":c["seed"]},c)
    audit_seconds = perf_counter()-before_oracle
    stages = result["stages"]
    upload = stages[0] if c["method"]=="fedavg" else stages[2]
    final = stages[3] if len(stages)==4 else None
    if upload["responded_ids"]!=projection["uploaded_ids"] or (
        final is not None and final["responded_ids"]!=projection["unmask_survivor_ids"]
    ):
        raise RuntimeError("Availability differs from the predeclared case")
    if c["method"]=="secaggplus" and any(s["plaintext_array_records"] for s in stages):
        raise RuntimeError("Unexpected data exposure")
    if c["method"]=="fedavg" and upload["plaintext_array_records"]!=len(projection["uploaded_ids"]):
        raise RuntimeError("FedAvg did not receive all of its clear arrays")
    for s in stages:
        for a,b in (("protobuf_to_workers","protobuf_to_worker"),("protobuf_from_workers","protobuf_from_worker")):
            if s[a]!=sum(n[b] for n in s["participants"].values()):
                raise RuntimeError("Byte totals disagree with per-participant meters")
    error_clear = error_clipped = None
    if is_accepted:
        if result["contributors"]!=projection["uploaded_ids"]:
            raise RuntimeError("Wrong set of contributors")
        arrays = [np.asarray(a,np.float64) for a in received]
        if len(arrays)!=len(tensors) or any(list(a.shape)!=t["shape"] or not np.isfinite(a).all()
                                           for a,t in zip(arrays,tensors,strict=True)):
            raise ValueError("Invalid aggregate tensor")
        error_clear = reference.error_metrics(arrays,expected)
        error_clipped = reference.error_metrics(arrays,clipped)
        # FedAvg reference is scaled for the finite artificial inputs and f32
        # operations. The secure workflow uses the representation-specific bound.
        bound = 16*np.finfo(np.float32).eps if c["method"]=="fedavg" else projection["rounding_tolerance"]
        check = error_clear if c["method"]=="fedavg" else error_clipped
        if check["max_abs"]>bound:
            raise ValueError("The fixed numerical tolerance was exceeded")
    to_workers = sum(s["protobuf_to_workers"] for s in stages)
    from_workers = sum(s["protobuf_from_workers"] for s in stages)
    logical = 4*sum(int(np.prod(t["shape"])) for t in tensors)*len(projection["uploaded_ids"])
    return {"case":c,"accepted":is_accepted,"uploaded":len(projection["uploaded_ids"]),
            "unmask_survivors":None if final is None else len(final["responded_ids"]),
            "abort_stage":None if is_accepted else stages[-1]["stage"],"logical_contribution_bytes":logical,
            "error_vs_weighted_fedavg":error_clear,"error_vs_clipped_reference":error_clipped,
            "oracle_seconds":audit_seconds,"oracle":projection,"protobuf_to_workers":to_workers,
            "protobuf_from_workers":from_workers,"protobuf_total":to_workers+from_workers,**result}


def run(root, stage):
    for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"]="1"
    p = protocol.plan()
    if stage=="pilot":
        root.mkdir(exist_ok=False)
        (root/"configuration.json").write_bytes(protocol.CONFIG.read_bytes())
        write_json(root/"runtime.json",protocol.version_record())
        write_json(root/"contracts.json",reference.contracts())
    else:
        gate = json.loads((root/"pilot/complete.json").read_bytes())
        if gate!={"sessions":6} or (root/"pilot/failure.json").exists():
            raise ValueError("A successful pilot is required")
        if (root/"configuration.json").read_bytes()!=protocol.CONFIG.read_bytes():
            raise ValueError("The protocol changed after the pilot")
    metadata = json.loads((root/"contracts.json").read_bytes())
    directory = root/stage
    directory.mkdir(exist_ok=False)
    design = protocol.cases(p,stage)
    for index,c in enumerate(design,1):
        name = protocol.case_id(index,c)
        try:
            row = session(metadata,p,c)
            write_json(directory/(name+".json"),dict(row,execution_index=index))
        except BaseException as exc:
            write_json(directory/"failure.json",{"case":name,"error_type":type(exc).__name__})
            raise
        print(f"{stage} {name}: {'completed' if row['accepted'] else 'correctly refused'}",flush=True)
    write_json(directory/"complete.json",{"sessions":len(design)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--stage",required=True,choices=("pilot","complement","matrix"))
    opt = parser.parse_args()
    run(opt.root,opt.stage)


if __name__=="__main__":
    main()
