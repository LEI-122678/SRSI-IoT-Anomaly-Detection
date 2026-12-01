"""Run a small synthetic demonstration of the integrated Flower SecAgg+ transport."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
from importlib.metadata import version
import json
from math import prod
from multiprocessing import get_context
from multiprocessing.connection import wait
import os
from pathlib import Path
import platform
from random import Random
import socket
import ssl
from time import perf_counter
from traceback import extract_tb
from types import SimpleNamespace
from uuid import uuid4

import numpy as np

from src.evaluation.secagg_conformance import reference
from src.evaluation.secagg_conformance import transport as flower
from src.evaluation.phase_5c_transport import (
    CLOSE, HEADER, HOST, LIMIT, PUBLIC_WEIGHTS, SIGNATURE_BYTES, STAGES, TIMEOUT,
    Channel, Refused, credentials, socket_option, tls_for,
)

ROOT = reference.ROOT
CONFIG = ROOT/"configs/phase_5c_integrated.json"
WEIGHTS = list(PUBLIC_WEIGHTS)
FILES = (
    "configs/phase_5c_integrated.json",
    "src/evaluation/phase_5c_integrated.py",
    "src/evaluation/phase_5c_transport.py",
    "src/evaluation/secagg_conformance/transport.py",
    "src/evaluation/secagg_conformance/reference.py",
    "src/evaluation/communication_lab/trust.py",
    "src/evaluation/communication_lab/wire.py",
    "src/evaluation/communication_lab/contracts.py",
    "src/federated/communication_identity.py",
    "results/security/communication-phase-4a2r2-wsl-v1/contracts.json",
)

def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(value,out,indent=2,allow_nan=False)
        out.write("\n")

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def config():
    c = json.loads(CONFIG.read_bytes())
    fixed = {"flower":"1.44.0","host":HOST,"nodelay":True,"socket_timeout_seconds":TIMEOUT,
             "max_protobuf_bytes":LIMIT,"threads":1,"models":list(reference.PARAMETERS)}
    if any(c[k]!=v for k,v in fixed.items()) or c["numerical"]!={**reference.NUMERICAL_FIELDS,"weights":WEIGHTS}:
        raise ValueError("Unexpected integrated protocol")
    expected = {"D0":{"stage":"none","drop":[]},"D1":{"stage":STAGES[2],"drop":[4,5]},
                "D2":{"stage":STAGES[3],"drop":[4,5]}}
    refusal = {"below_upload":{"stage":STAGES[2],"drop":[3,4,5]},
               "below_final":{"stage":STAGES[3],"drop":[3,4,5]}}
    if c["availability"]!=expected or c["refusals"]!=refusal:
        raise ValueError("Unexpected availability schedule")
    return c

def design(c):
    def item(model, scenario, seed, availability, accepted=True):
        return dict(model=model,scenario=scenario,seed=seed,profile="ordinary",accepted=accepted,**availability)
    matrix = [item(m,s,c["matrix_seed"],a) for m in c["models"] for s,a in c["availability"].items()]
    Random(c["matrix_seed"]).shuffle(matrix)
    return dict(pilot=[item("gru","D0",c["pilot_seed"],c["availability"]["D0"])],matrix=matrix,
                conformance=[item("gru",s,c["conformance_seed"],a,False) for s,a in c["refusals"].items()])

def metadata():
    data = json.loads(reference.CONTRACTS.read_bytes())
    for name, count in reference.PARAMETERS.items():
        spec = data[name]
        if (spec["parameters"] != count or spec["logical_bytes"] != 4*count or spec["buffers"]
                or sum(prod(t["shape"]) for t in spec["tensors"]) != count
                or any(t["dtype"]!="f32" for t in spec["tensors"])):
            raise ValueError("Historical public contract mismatch")
    return data

class AuthenticatedGrid:
    def __init__(self, channels, availability):
        self.channels = channels
        self.availability = availability
        self.stages = []

    def send_and_receive(self, messages, *, timeout=None):
        stage = len(self.stages)
        started = perf_counter()
        if timeout != reference.NUMERICAL_FIELDS["timeout_seconds"] or not messages:
            raise ValueError("Unexpected workflow deadline or empty stage")
        if stage >= len(STAGES) or any(
            msg.content.config_records[flower.RECORD_KEY_CONFIGS][flower.Key.STAGE]!=STAGES[stage]
            for msg in messages
        ):
            raise Refused("workflow_stage")
        pending, missing, replies = {}, [], []
        requested = sorted(msg.metadata.dst_node_id for msg in messages)
        if sorted(set(requested))!=requested or not set(requested)<=set(self.channels):
            raise Refused("workflow_recipient")
        unavailable = self.availability["drop"] if STAGES[stage]==self.availability["stage"] else ()
        for message in messages:
            node = message.metadata.dst_node_id
            if node in unavailable:
                missing.append(node)
                replies.append(flower.Message(flower.Error(1,"synthetic unavailable"),reply_to=message))
            else:
                pending[node] = self.channels[node].send(stage,flower.pack(message))
        bytes_to = bytes_from = frame_to = frame_from = 0
        for node, token in pending.items():
            if perf_counter()-started >= timeout:
                raise TimeoutError("Workflow stage deadline")
            channel = self.channels[node]
            _,_,reply = channel.receive((stage,),token)
            replies.append(reply)
            bytes_to += channel.sent[-1]["protobuf"]
            bytes_from += channel.received[-1]["protobuf"]
            frame_to += channel.sent[-1]["frame"]
            frame_from += channel.received[-1]["frame"]
        if perf_counter()-started >= timeout:
            raise TimeoutError("Workflow stage deadline")
        self.stages.append(dict(stage=STAGES[stage],requested_ids=requested,responded_ids=sorted(pending),
                               controlled_unavailable_ids=sorted(missing),protobuf_to=bytes_to,
                               protobuf_from=bytes_from,frame_to=frame_to,frame_from=frame_from,
                               plaintext_array_records=0,exchange_seconds=perf_counter()-started))
        return replies

def rss_bytes():
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024

def serve(pipe, tensors, settings, availability, sid, bundle):
    # This signature deliberately excludes any client input, synthetic data seed or auditor reference.
    flower.TaskIdentity.run_id = 1
    flower.TaskIdentity.task_id = 1
    flower.TaskIdentity.node_id = 0
    tls = tls_for(bundle,0)
    with ExitStack() as stack:
        listener = stack.enter_context(socket.socket(socket.AF_INET,socket.SOCK_STREAM))
        listener.bind((HOST,0))
        listener.listen(5)
        listener.settimeout(TIMEOUT)
        pipe.send(("ready",listener.getsockname()[1]))
        channels = {}
        for _ in reference.NODES:
            raw,address = listener.accept()
            stack.enter_context(raw)
            if address[0]!=HOST:
                raise Refused("peer_address")
            socket_option(raw)
            chan = Channel(raw,tls,sid,0,bundle,True)
            if chan.peer in channels:
                raise Refused("duplicate_connection")
            channels[chan.peer] = chan
        if sorted(channels)!=list(reference.NODES):
            raise Refused("roster")
        grid = AuthenticatedGrid(channels,availability)
        zeros = [np.zeros(t["shape"],np.float32) for t in tensors]
        state = flower.RecordDict({
            flower.MAIN_CONFIGS_RECORD:flower.ConfigRecord({flower.WorkflowKey.CURRENT_ROUND:1}),
            flower.MAIN_PARAMS_RECORD:flower.compat.parameters_to_arrayrecord(flower.ndarrays_to_parameters(zeros),True),
        })
        manager = flower.SimpleClientManager()
        for node in reference.NODES:
            manager.register(SimpleNamespace(cid=str(node),node_id=node))
        strategy = flower.AggregateOnly(settings["weights"])
        legacy = flower.LegacyContext(flower.Context(1,0,{},state,{}),strategy=strategy,client_manager=manager)
        workflow = flower.SecAggPlusWorkflow(
            num_shares=settings["shares"],reconstruction_threshold=settings["threshold"],
            max_weight=float(settings["max_weight"]),clipping_range=float(settings["clipping_range"]),
            quantization_range=settings["quantization_range"],modulus_range=settings["modulus_range"],
            timeout=settings["timeout_seconds"])
        started = perf_counter()
        workflow(grid,legacy)
        workflow_s = perf_counter()-started
        result = None if strategy.result is None else flower.parameters_to_ndarrays(strategy.result)
        record = legacy.state.array_records[flower.MAIN_PARAMS_RECORD]
        observed = flower.parameters_to_ndarrays(flower.compat.arrayrecord_to_parameters(record,True))
        if not all(np.array_equal(a,b) for a,b in zip(observed,zeros if result is None else result,strict=True)):
            raise ValueError("Unexpected server state")
        for chan in channels.values():
            chan.send(CLOSE,b"")
            chan.finish()
        return dict(aggregate=None if result is None else [x.tolist() for x in result],
                    committed=result is not None,contributors=list(strategy.contributors),
                    state_unchanged=result is None,stages=grid.stages,workflow_s=workflow_s,
                    channels={n:chan.meters() for n,chan in channels.items()},rss_bytes=rss_bytes())

def contribute(_pipe, node, tensors, seed, weight, max_weight, sid, bundle, port):
    local = flower.Context(run_id=1,node_id=node,node_config={},state=flower.RecordDict(),run_config={})
    tls = tls_for(bundle,node)

    def evaluate(message,_context):
        vectors = reference.synthetic(tensors,seed,node,"ordinary",weight/max_weight)
        if any(list(a.shape)!=t["shape"] or a.dtype!=np.float32 or not np.isfinite(a).all()
               for a,t in zip(vectors,tensors,strict=True)):
            raise ValueError("Synthetic input failed the client contract")
        fit = flower.FitRes(flower.Status(flower.Code.OK,""),flower.ndarrays_to_parameters(vectors),weight,{})
        return flower.Message(flower.compat.fitres_to_recorddict(fit,keep_input=False),reply_to=message)

    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as raw:
        socket_option(raw)
        started = perf_counter()
        raw.connect((HOST,port))
        connect_s = perf_counter()-started
        chan = Channel(raw,tls,sid,node,bundle,False)
        next_stage = 0
        while True:
            stage,token,request = chan.receive((next_stage,CLOSE) if next_stage<CLOSE else (CLOSE,))
            if stage==CLOSE:
                chan.finish()
                break
            reply = flower.secaggplus_mod(request,local,evaluate)
            chan.send(stage,flower.pack(reply),token)
            next_stage += 1
        return dict(connection_s=connect_s,rss_bytes=rss_bytes(),**chan.meters())

def child(pipe, target, args):
    with pipe:
        try:
            pipe.send(("result",target(pipe,*args)))
        except Exception as exc:
            fields = {"exception":type(exc).__name__,"operation":[f"{x.name}:{x.lineno}"
                      for x in extract_tb(exc.__traceback__)]}
            if isinstance(exc,Refused):
                fields["validation_code"] = str(exc)
            print(f"{target.__name__}: {fields}",flush=True)
            pipe.send(("failure",fields))
            raise SystemExit(1)

def workers(tensors, settings, case, sid):
    spawn = get_context("spawn")
    server_bundle, clients = credentials()
    jobs = {}
    received = {}
    failures = {}

    def launch(role, fn, args):
        parent, receiver = spawn.Pipe(duplex=False)
        proc = spawn.Process(target=child,name=role,args=(receiver,fn,args))
        proc.start()
        receiver.close()
        jobs[parent]=(role,proc)
        return parent

    def reported(pipe, expected):
        role,_ = jobs[pipe]
        value, data = pipe.recv()
        if value != expected:
            details = data if value=="failure" else {}
            raise RuntimeError(f"{role}: {value} {details}")
        return data

    started = perf_counter()
    try:
        availability = {k:case[k] for k in ("stage","drop")}
        pipe = launch("server",serve,(tensors,settings,availability,sid,server_bundle))
        if not pipe.poll(25):
            raise TimeoutError("Server startup deadline")
        port = reported(pipe,"ready")
        for node in reference.NODES:
            launch(f"client-{node}",contribute,(node,tensors,case["seed"],settings["weights"][node-1],
                                               settings["max_weight"],sid,clients[node],port))
        pending = set(jobs)
        while pending:
            ready = wait(pending,timeout=45)
            if not ready:
                raise TimeoutError("Integrated result deadline")
            for pipe in ready:
                pending.remove(pipe)
                role,_ = jobs[pipe]
                try:
                    received[role] = reported(pipe,"result")
                except (RuntimeError,EOFError) as error:
                    failures[role] = str(error) or type(error).__name__
        if failures:
            raise RuntimeError(f"Integrated worker failures: {failures}")
        exits = {}
        for role,proc in jobs.values():
            proc.join(5)
            exits[role]=proc.exitcode
        if any(value!=0 for value in exits.values()):
            raise RuntimeError("Workers did not close normally")
        elapsed = perf_counter()-started
    finally:
        for pipe,(role,proc) in jobs.items():
            pipe.close()
            if proc.is_alive():
                proc.terminate()
            proc.join(5)
            if proc.is_alive():
                proc.kill()
                proc.join()
            proc.close()
    return received,exits,elapsed

def recheck_flow(server, clients):
    assert set(server)==set(reference.NODES)
    for node,s in server.items():
        c = clients[node]
        if (s["tx"],s["rx"]) != (c["rx"],c["tx"]) or not (s["nodelay"] and c["nodelay"]):
            raise ValueError("TCP counters or socket setting mismatch")
        for destination, source in ((s,c),(c,s)):
            left = [(x["stage"],x["protobuf"],x["frame"]) for x in source["sent"]]
            right = [(x["stage"],x["protobuf"],x["frame"]) for x in destination["received"]]
            if left!=right or any(f!=p+HEADER.size+SIGNATURE_BYTES for _,p,f in left):
                raise ValueError("Framing counters mismatch")

def session(tensors, settings, case):
    sid = uuid4().bytes
    outcomes, exits, elapsed = workers(tensors,settings,case,sid)
    server = outcomes["server"]
    clients = {node:outcomes[f"client-{node}"] for node in reference.NODES}
    recheck_flow(server["channels"],clients)
    actual = server.pop("aggregate")
    projection, clear, clipped = reference.oracle(tensors,{**settings,"seed":case["seed"]},case)
    stages = server["stages"]
    uploaded = stages[2]["responded_ids"]
    final = stages[3]["responded_ids"] if len(stages)==4 else []
    if (server["committed"]!=case["accepted"] or server["state_unchanged"]==case["accepted"]
            or uploaded!=projection["uploaded_ids"] or
            (len(stages)==4 and final!=projection["unmask_survivor_ids"])
            or any(stage["plaintext_array_records"] for stage in stages)
            or (actual is not None)!=case["accepted"]):
        raise ValueError("Wrong result, availability or clear-array boundary")
    error_clear = error_clipped = value = None
    if actual is not None:
        if server["contributors"]!=uploaded:
            raise ValueError("Wrong contributor set")
        arrays = [np.asarray(a,np.float64) for a in actual]
        if any(list(a.shape)!=t["shape"] or not np.isfinite(a).all() for a,t in zip(arrays,tensors,strict=True)):
            raise ValueError("Invalid aggregate")
        error_clear = reference.error_metrics(arrays,clear)
        error_clipped = reference.error_metrics(arrays,clipped)
        if error_clipped["max_abs"]>projection["rounding_tolerance"]:
            raise ValueError("Aggregate exceeds the fixed numerical tolerance")
        value = {"l2":reference.norm(arrays),"first_coordinate":float(arrays[0].flat[0])}
    channels = server.pop("channels")
    totals = {
        "logical_uploaded":4*sum(prod(t["shape"]) for t in tensors)*len(uploaded),
        "protobuf_to":sum(s["protobuf_to"] for s in stages),"protobuf_from":sum(s["protobuf_from"] for s in stages),
        "frame_to":sum(s["frame_to"] for s in stages),"frame_from":sum(s["frame_from"] for s in stages),
        "tcp_to":sum(s["tx"] for s in channels.values()),"tcp_from":sum(s["rx"] for s in channels.values()),
    }
    return dict(case=case,session=sid.hex(),**server,uploaded=uploaded,final=final,oracle_verified=True,
                aggregate_projection=value,error_vs_clear=error_clear,error_vs_clipped=error_clipped,
                weight_sum=projection["weight_sum"],clipped_coordinates=projection["clipped_coordinates"],
                tolerance=projection["rounding_tolerance"],cost=totals,client_metrics=clients,
                server_channels=channels,elapsed_s=elapsed,worker_exits=exits,auditor_rss_bytes=rss_bytes())

def runtime():
    if "wsl2" not in platform.release().lower() or version("flwr")!="1.44.0":
        raise RuntimeError("WSL2 and Flower 1.44.0 are required")
    if os.getenv("SSLKEYLOGFILE") or any(os.getenv(v)!="1" for v in
       ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS")):
        raise RuntimeError("Use one numerical thread and disable TLS key logging")
    return dict(platform="WSL2",kernel=platform.release(),python=platform.python_version(),openssl=ssl.OPENSSL_VERSION,
                packages={p:version(p) for p in ("flwr","numpy","torch","cryptography")},numeric_threads=1)

def run(root, demo=False):
    c = config()
    environment = runtime()
    design_ = design(c)
    if demo:
        design_ = {"demo":[design_["pilot"][0]]}
    contract = metadata()
    root.mkdir(exist_ok=False)
    for name,value in (("runtime.json",environment),("configuration.json",c),("plan.json",design_)):
        write_json(root/name,value)
    write_json(root/"pre-run-manifest.json",{
        "source_sha256":{n:digest(ROOT/n) for n in FILES},
        "artifacts_sha256":{n:digest(root/n) for n in ("configuration.json","runtime.json","plan.json")},
    })
    for name, cases in design_.items():
        target = root/name
        target.mkdir()
        for index,case in enumerate(cases,1):
            path = target/f"{index:02d}-{case['model']}-{case['scenario']}.json"
            try:
                row = session(contract[case["model"]]["tensors"],c["numerical"],case)
            except Exception as exc:
                report = str(exc) if isinstance(exc,RuntimeError) else None
                write_json(target/"failure.json",dict(case=case,exception=type(exc).__name__,status="halted",
                         diagnostic=report))
                raise
            write_json(path,row)
            print(f"{name} {case['model']}/{case['scenario']} {row['session'][:8]} · "
                  f"mTLS/Ed25519 {len(row['server_channels'])}/5 · "
                  f"vetores {len(row['uploaded'])} · finais {len(row['final'])} · "
                  f"{'oráculo verificado' if row['committed'] else 'recusa e estado preservado'}",flush=True)
            if demo:
                for stage in row["stages"]:
                    print(f"{stage['stage']} · {len(stage['responded_ids'])} respostas autenticadas")
                print(f"Agregado sintético: norma L2 {row['aggregate_projection']['l2']:.6f}; "
                      f"erro máximo {row['error_vs_clipped']['max_abs']:.3g}; "
                      "servidor, cinco clientes e auditor concluíram.")
    write_json(root/"manifest.json",{"source_sha256":{n:digest(ROOT/n) for n in FILES},
               "artifacts_sha256":{p.relative_to(root).as_posix():digest(p)
                                   for p in sorted(root.rglob("*")) if p.is_file()}})

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--mode",choices=("matrix","demo"),default="demo")
    args = parser.parse_args()
    run(args.output,args.mode=="demo")

if __name__=="__main__":
    main()

