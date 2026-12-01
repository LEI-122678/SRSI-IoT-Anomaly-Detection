"""Bounded synthetic loopback timing. No datasets, models or external endpoints."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256, shake_128
from importlib.metadata import version
from itertools import product
import json
from multiprocessing import get_context
from multiprocessing.connection import wait
import os
from pathlib import Path
import platform
import random
import socket
import ssl
import statistics
from struct import Struct
from time import perf_counter, monotonic
import traceback

from src.evaluation.communication_lab.analysis import quantile
from src.evaluation.communication_lab.contracts import CLIENTS
from src.evaluation.communication_lab.trust import context, provision
from src.evaluation.communication_lab.wire import (
    CountedStream, HOST, MAX_PAYLOAD, TIMEOUT, TlsStream, read_exact,
)

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/phase_5b_latency.json"
HEADER = Struct("!IHH")
ACK = b"\x01"
SOURCE_FILES = (
    "configs/phase_5b_latency.json",
    "src/evaluation/phase_5b_latency.py",
    "src/evaluation/communication_lab/wire.py",
    "src/evaluation/communication_lab/trust.py",
    "src/evaluation/communication_lab/analysis.py",
    "src/evaluation/communication_lab/contracts.py",
    "src/federated/communication_identity.py",
)

def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(value, out, indent=2, allow_nan=False)
        out.write("\n")

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def validate_config(c):
    if (c["host"] != HOST or c["timeout_seconds"] != TIMEOUT or c["blocks"] != 5
            or c["payload_bytes"] != [15492, 20612, 36100] or c["concurrency"] != [1, 5]
            or c["transports"] != ["tcp", "mtls"] or c["warmup_rounds"] != 2
            or c["measured_rounds"] != 20 or c["minimum_gap_ms"] != 10
            or c["minimum_blocks"] != 4 or c["stage1_nodelay"] is not False
            or not HEADER.size < c["stage2_split_at"] < min(c["payload_bytes"])
            or c["backlog"] != 5 or any(not 4096 <= c[key] <= 262144 for key in
            ("requested_send_buffer_bytes", "requested_receive_buffer_bytes"))):
        raise ValueError("Unexpected fixed Phase 5B protocol")

def make_plan(c):
    validate_config(c)
    rng = random.Random(c["order_seed"])
    plans = {}
    low, _, high = c["payload_bytes"]
    for stage, cells in (
        (1, list(product(c["payload_bytes"], c["transports"], c["concurrency"], (1,), (c["stage1_nodelay"],)))),
        (2, list(product((low, high), ("mtls",), (5,), (1, 2), (False, True)))),
    ):
        rows = []
        for block in range(1, c["blocks"] + 1):
            order = cells.copy()
            rng.shuffle(order)
            for size, transport, clients, writes, nodelay in order:
                rows.append(dict(stage=stage, block=block, order=len(rows)+1,
                                 payload_bytes=size, transport=transport, clients=clients,
                                 writes=writes, nodelay=nodelay))
        plans[str(stage)] = rows
    return plans

def payload(size, block, rnd, client):
    if not 1 <= size <= MAX_PAYLOAD:
        raise ValueError("Payload limit")
    return shake_128(f"phase-5b/{block}/{rnd}/{client}".encode()).digest(size)

def pack(size, block, rnd, client):
    return HEADER.pack(size, rnd, client) + payload(size, block, rnd, client)

def oracle(frame, size, block, rnd, client):
    if len(frame) != size + HEADER.size or HEADER.unpack_from(frame) != (size, rnd, client):
        raise ValueError("Frame header differs from the fixed oracle")
    if frame[HEADER.size:] != payload(size, block, rnd, client):
        raise ValueError("Payload differs from the fixed oracle")

def configure_socket(raw, c, on):
    pairs = (("send_buffer_bytes", socket.SOL_SOCKET, socket.SO_SNDBUF, c["requested_send_buffer_bytes"]),
             ("receive_buffer_bytes", socket.SOL_SOCKET, socket.SO_RCVBUF, c["requested_receive_buffer_bytes"]),
             ("nodelay", socket.IPPROTO_TCP, socket.TCP_NODELAY, int(on)))
    for _, level, option, requested in pairs:
        raw.setsockopt(level, option, requested)
    effective = {label: raw.getsockopt(level, option) for label, level, option, _ in pairs}
    if effective["nodelay"] != int(on):
        raise ValueError("Operating system did not apply TCP_NODELAY")
    return effective

class Records:
    """Summarize outer TLS headers without retaining ciphertext or plaintext."""
    def __init__(self):
        self.header = bytearray()
        self.pending = 0
        self.lengths = []

    def feed(self, chunk):
        view = memoryview(chunk)
        while view:
            if self.pending:
                consumed = min(self.pending, len(view))
                self.pending -= consumed
                view = view[consumed:]
                continue
            consumed = min(5 - len(self.header), len(view))
            self.header.extend(view[:consumed])
            view = view[consumed:]
            if len(self.header) == 5:
                self.pending = int.from_bytes(self.header[3:5], "big")
                if not 1 <= self.pending <= 16640:
                    raise ValueError("Invalid observed TLS record length")
                self.lengths.append((self.header[0], self.pending))
                self.header.clear()

    def summary(self):
        if self.pending or self.header:
            raise ValueError("Incomplete TLS record accounting")
        return {"count": len(self.lengths), "bytes": sum(5+n for _, n in self.lengths),
                "outer_types": {str(t): sum(t == typ for typ, _ in self.lengths)
                                for t in sorted({typ for typ, _ in self.lengths})}}

class Flow(CountedStream):
    def __init__(self, raw, tls):
        super().__init__(raw)
        self.writes = self.reads = 0
        self.records_tx = Records() if tls else None
        self.records_rx = Records() if tls else None

    def send(self, data):
        super().send(data)
        self.writes += 1
        if self.records_tx is not None:
            self.records_tx.feed(data)

    def recv(self, n):
        block = super().recv(n)
        self.reads += 1
        if self.records_rx is not None:
            self.records_rx.feed(block)
        return block

    def measurements(self):
        return dict(tx=self.tx, rx=self.rx, socket_write_calls=self.writes,
                    socket_read_calls=self.reads,
                    tls_tx=None if self.records_tx is None else self.records_tx.summary(),
                    tls_rx=None if self.records_rx is None else self.records_rx.summary())

def receive(stream, n):
    calls = 0
    data = bytearray()
    while len(data) < n:
        chunk = stream.recv(n - len(data))
        calls += 1
        if not chunk:
            raise EOFError("Incomplete diagnostic frame")
        data.extend(chunk)
    return data, calls

def endpoint(raw, tls, server):
    flow = Flow(raw, tls is not None)
    if tls is None:
        return flow, flow, None
    stream = TlsStream(flow, tls, server=server)
    started = perf_counter()
    stream.handshake()
    return flow, stream, perf_counter() - started

def receive_server(raw, address, tls, roster, c, case, rnd):
    with raw:
        if address[0] != HOST:
            raise ValueError("Unexpected peer address")
        settings = configure_socket(raw, c, case["nodelay"])
        flow, stream, handshake = endpoint(raw, tls, True)
        started = perf_counter()
        size = case["payload_bytes"]
        frame, reads = receive(stream, HEADER.size + size)
        receive_s = perf_counter() - started
        _, _, client = HEADER.unpack_from(frame)
        if not 0 <= client < case["clients"]:
            raise ValueError("Outside the synthetic client set")
        if tls is not None and roster.get(stream.fingerprint()) != CLIENTS[client]:
            raise ssl.SSLCertVerificationError("Unexpected participant at server")
        oracle(frame, size, case["block"], rnd, client)
        started = perf_counter()
        stream.send(ACK)
        response_s = perf_counter() - started
        if tls is not None:
            stream.finish()
        return dict(client=client, receive_s=receive_s, response_s=response_s, handshake_s=handshake,
                    app_reads=reads, app_writes=1, **flow.measurements(), **settings)

def server(pipe, barrier, c, case, bundle):
    tls = context(bundle, "server") if bundle else None
    roster = {} if bundle is None else {v.tls_fingerprint: v.client for v in bundle["roster"]}
    del bundle
    results = []
    workers = case["clients"]
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener, ThreadPoolExecutor(max_workers=workers) as pool:
        listener.bind((HOST, 0))
        listener.listen(c["backlog"])
        listener.settimeout(TIMEOUT)
        pipe.send(("ready", listener.getsockname()[1]))
        for rnd in range(1, c["warmup_rounds"] + c["measured_rounds"] + 1):
            barrier.wait(timeout=35)
            started = perf_counter()
            futures = []
            for _ in range(workers):
                raw, address = listener.accept()
                futures.append(pool.submit(receive_server, raw, address, tls, roster, c, case, rnd))
            rows = sorted((job.result() for job in futures), key=lambda row: row["client"])
            if [r["client"] for r in rows] != list(range(workers)):
                raise ValueError("Duplicate or missing endpoint receipt")
            if rnd > c["warmup_rounds"]:
                results.append(dict(round=rnd, active_s=perf_counter()-started, endpoints=rows))
    return results

def client(pipe, barrier, c, case, index, bundle, port):
    name = CLIENTS[index]
    tls = context(bundle, name) if bundle else None
    pin = bundle["server_fingerprint"] if bundle else None
    del bundle
    rows = []
    for rnd in range(1, c["warmup_rounds"] + c["measured_rounds"] + 1):
        frame = pack(case["payload_bytes"], case["block"], rnd, index)
        splits = [frame] if case["writes"] == 1 else [frame[:c["stage2_split_at"]], frame[c["stage2_split_at"]:]]
        barrier.wait(timeout=35)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            settings = configure_socket(raw, c, case["nodelay"])
            raw.settimeout(TIMEOUT)
            started = perf_counter()
            raw.connect((HOST, port))
            connect_s = perf_counter() - started
            flow, stream, handshake = endpoint(raw, tls, False)
            if tls is not None and (stream.fingerprint() != pin or stream.ssl.version() != "TLSv1.3"):
                raise ssl.SSLCertVerificationError("Unexpected loopback server")
            sending = perf_counter()
            for chunk in splits:
                stream.send(chunk)
            send_s = perf_counter() - sending
            waiting = perf_counter()
            ack, reads = receive(stream, 1)
            received = perf_counter()
            if ack != ACK:
                raise ValueError("Unexpected acknowledgment")
            if tls is not None:
                stream.finish()
            if rnd > c["warmup_rounds"]:
                rows.append(dict(client=index, round=rnd, connect_s=connect_s, handshake_s=handshake,
                                 send_s=send_s, wait_s=received-waiting, latency_s=received-started,
                                 app_reads=reads, app_writes=len(splits), **flow.measurements(), **settings))
    return rows

def worker(fn, pipe, args):
    try:
        pipe.send(("result", fn(pipe, *args)))
    except Exception as exc:
        frames = traceback.extract_tb(exc.__traceback__)
        pipe.send(("failure", dict(exception=type(exc).__name__, detail=str(exc),
                                  operation=[f"{Path(f.filename).name}:{f.lineno}:{f.name}" for f in frames])))
        raise SystemExit(1)
    finally:
        pipe.close()

def validate_exchange(c, case, rows):
    for row in rows:
        client, server = row["client"], row["server"]
        if (client["tx"], client["rx"]) != (server["rx"], server["tx"]):
            raise ValueError("Direction counters differ")
        if any(end["nodelay"] != int(case["nodelay"]) for end in (client, server)):
            raise ValueError("Endpoint option differs")
        if client["app_writes"] != case["writes"]:
            raise ValueError("Unexpected application write count")
        if case["transport"] == "tcp":
            if client["tx"] != case["payload_bytes"] + HEADER.size or client["rx"] != 1:
                raise ValueError("Unexpected plain TCP flow volume")
        else:
            for end in (client, server):
                for key in ("tx", "rx"):
                    if end[key] != end["tls_" + key]["bytes"]:
                        raise ValueError("TLS record lengths differ from the counted flow")

def session(c, case, output, pilot=False):
    institute = get_context("spawn")
    barrier = institute.Barrier(case["clients"] + 1)
    server_bundle, bundles = provision("C0" if case["transport"] == "tcp" else "C1")
    processes = {}
    received = {}
    errors = []

    def start(name, fn, args):
        parent, child = institute.Pipe(duplex=False)
        proc = institute.Process(target=worker, args=(fn, child, args), name=name)
        proc.start()
        child.close()
        processes[name] = (proc, parent)
        return parent

    def read_message(name, pipe):
        try:
            kind, data = pipe.recv()
        except EOFError:
            errors.append(dict(process=name, exception="EOFError", detail="Worker closed the reporting pipe"))
            raise
        if kind == "failure":
            errors.append(dict(process=name, **data))
            raise RuntimeError(f"Worker failed: {name}")
        return kind, data

    started = perf_counter()
    try:
        conn = start("server", server, (barrier, c, case, server_bundle))
        if not conn.poll(35):
            raise TimeoutError("Server readiness")
        kind, port = read_message("server", conn)
        if kind != "ready":
            raise ValueError("Unexpected readiness message")
        for idx in range(case["clients"]):
            start(f"client-{idx}", client, (barrier, c, case, idx, bundles[CLIENTS[idx]], port))
        pending = {pipe: name for name, (_, pipe) in processes.items()}
        deadline = monotonic() + 35 + (c["warmup_rounds"] + c["measured_rounds"]) * (TIMEOUT + 1)
        while pending:
            ready = wait(pending, max(0, deadline - monotonic()))
            if not ready:
                raise TimeoutError("Session result deadline")
            for pipe in ready:
                name = pending.pop(pipe)
                kind, rows = read_message(name, pipe)
                if kind != "result":
                    raise ValueError("Unexpected worker message")
                received[name] = rows
        for proc, _ in processes.values():
            proc.join(5)
            if proc.exitcode != 0:
                raise RuntimeError(f"Unclean worker exit: {proc.name}")
        target = range(c["warmup_rounds"] + 1, c["warmup_rounds"] + c["measured_rounds"] + 1)
        if any([r["round"] for r in series] != list(target) for series in received.values()):
            raise ValueError("Worker rounds differ from protocol")
        joined = []
        for idx, row in enumerate(received["server"]):
            for srv in row["endpoints"]:
                cli = received[f"client-{srv['client']}"][idx]
                joined.append(dict(round=row["round"], client=cli, server=srv))
        validate_exchange(c, case, joined)
        write_json(output, dict(case=case, pilot=pilot, warmup=c["warmup_rounds"],
                                rounds=[{"round": r["round"], "active_s": r["active_s"]}
                                        for r in received["server"]],
                                contributions=joined, oracle_verified=True, timeout_s=TIMEOUT,
                                elapsed_s=perf_counter()-started,
                                processes={name: p.exitcode for name, (p, _) in processes.items()}))
    except Exception as exc:
        for name, (proc, pipe) in processes.items():
            if name in received or not pipe.poll():
                continue
            try:
                kind, data = pipe.recv()
                if kind == "failure":
                    errors.append(dict(process=name, **data))
            except EOFError:
                pass
        before = {name: p.exitcode for name, (p, _) in processes.items()}
        for p, _ in processes.values():
            if p.is_alive():
                p.terminate()
            p.join(5)
            if p.is_alive():
                p.kill()
                p.join(5)
        write_json(output.with_suffix(".failure.json"), dict(case=case, pilot=pilot,
                   supervisor=dict(exception=type(exc).__name__, detail=str(exc)),
                   worker_errors=errors, worker_results_received=sorted(received),
                   exits_before_cleanup=before, exits_after_cleanup={n: p.exitcode for n, (p, _) in processes.items()},
                   host=HOST, timeout_s=TIMEOUT))
        raise
    finally:
        for p, pipe in processes.values():
            pipe.close()
            if not p.is_alive():
                p.close()

def summarize(sample):
    rows = sample["contributions"]
    client = [r["client"] for r in rows]
    server = [r["server"] for r in rows]
    n = len(rows)
    latency = [j["latency_s"] * 1000 for j in client]
    stats = dict(latency_ms=statistics.median(latency), p95_ms=quantile(latency, .95),
                 throughput_contrib_s=n/sum(r["active_s"] for r in sample["rounds"]),
                 contributions=n, measured_rounds=len(sample["rounds"]),
                 elapsed_s=sample["elapsed_s"], frame_bytes=sample["case"]["payload_bytes"] + HEADER.size)
    for label, values, fields in (
        ("client", client, ("connect_s", "handshake_s", "send_s", "wait_s")),
        ("server", server, ("receive_s", "handshake_s", "response_s")),
    ):
        for field in fields:
            usable = [v[field] * 1000 for v in values if v[field] is not None]
            stats[f"{label}_{field.removesuffix('_s')}_ms"] = statistics.median(usable) if usable else None
    for field in ("tx", "rx"):
        stats[f"flow_client_{field}_bytes"] = sum(x[field] for x in client)
        stats[f"flow_client_{field}_bytes_per_contribution"] = statistics.mean(x[field] for x in client)
    return {**sample["case"], **stats}

def gap_rows(rows):
    by_cell = {(r["block"], r["payload_bytes"], r["transport"], r["clients"], r["writes"], r["nodelay"]): r
               for r in rows}
    pairs = []
    for key, low in sorted(by_cell.items()):
        block, size, transport, clients, writes, nodelay = key
        if size != 15492:
            continue
        for high_size in (20612, 36100):
            high = by_cell.get((block, high_size, transport, clients, writes, nodelay))
            if high:
                pairs.append(dict(block=block, smaller=size, larger=high_size,
                                  transport=transport, clients=clients, writes=writes, nodelay=nodelay,
                                  latency_difference_ms=low["latency_ms"]-high["latency_ms"],
                                  receive_difference_ms=low["server_receive_ms"]-high["server_receive_ms"]))
    return pairs

def reproduction(pairs, c):
    primary = [r for r in pairs if r["larger"] == 36100 and r["transport"] == "mtls" and r["clients"] == 5]
    if sorted(r["block"] for r in primary) != list(range(1, c["blocks"]+1)):
        raise ValueError("Primary contrast requires exactly five blocks")
    hits = sum(r["latency_difference_ms"] > c["minimum_gap_ms"] for r in primary)
    return dict(reproduced=hits >= c["minimum_blocks"] and
                all(r["latency_difference_ms"] > 0 for r in primary),
                threshold_exceedances=hits, positive_blocks=sum(r["latency_difference_ms"] > 0 for r in primary),
                primary=primary)

def associations(pairs, c):
    by_cell = {(r["block"], r["writes"], r["nodelay"]): r for r in pairs}
    effects = []
    for factor, before, after in (
        ("split_without_nodelay", (1,False), (2,False)),
        ("split_with_nodelay", (1,True), (2,True)),
        ("nodelay_one_write", (1,False), (1,True)),
        ("nodelay_two_writes", (2,False), (2,True)),
    ):
        blocks = []
        for block in range(1, c["blocks"]+1):
            ref, mod = by_cell[(block,*before)], by_cell[(block,*after)]
            initial, final = ref["latency_difference_ms"], mod["latency_difference_ms"]
            r0, r1 = ref["receive_difference_ms"], mod["receive_difference_ms"]
            meets = initial > 0 and abs(final) < initial/2 and r0 > 0 and abs(r1) < r0
            blocks.append(dict(block=block, original_ms=initial, altered_ms=final,
                               original_receive_ms=r0, altered_receive_ms=r1, meets=meets))
        effects.append(dict(factor=factor, supported=sum(b["meets"] for b in blocks) >= c["minimum_blocks"],
                            blocks=blocks))
    return effects

def runtime():
    if platform.system() != "Linux" or "wsl2" not in platform.release().lower():
        raise RuntimeError("The approved runtime is WSL2")
    thread_env = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")
    if any(os.environ.get(k) != "1" for k in thread_env) or os.environ.get("SSLKEYLOGFILE"):
        raise RuntimeError("Expected fixed CPU threads and no TLS key logging")
    return dict(python=platform.python_version(), system="WSL2", kernel=platform.release(),
                openssl=ssl.OPENSSL_VERSION, libraries={n:version(n) for n in
                ("numpy", "cryptography", "torch", "flwr", "psutil", "matplotlib")},
                numeric_threads=1, device="CPU")

def run_stage(c, root, cases):
    phase = root / f"stage-{cases[0]['stage']}"
    phase.mkdir()
    rows = []
    for case in cases:
        target = phase / f"{case['order']:03d}.json"
        session(c, case, target)
        rows.append(summarize(json.loads(target.read_bytes())))
        print(f"Etapa {case['stage']}: {case['order']}/{len(cases)}", flush=True)
    write_json(root / f"stage-{cases[0]['stage']}-summary.json", rows)
    return rows

def execute(c, root):
    environment = runtime()
    root.mkdir(exist_ok=False)
    plan = make_plan(c)
    write_json(root / "plan.json", plan)
    write_json(root / "protocol.json", c)
    write_json(root / "runtime.json", environment)
    write_json(root / "pre-run-manifest.json", {
        "sources": {name: digest(ROOT/name) for name in SOURCE_FILES},
        "configuration": {n: digest(root/n) for n in ("plan.json", "protocol.json", "runtime.json")},
    })
    pilot = root / "pilot"
    pilot.mkdir()
    c_pilot = {**c, "warmup_rounds": 1, "measured_rounds": 2}
    for number, (size, transport, clients, writes) in enumerate(((15492,"tcp",1,1),(36100,"mtls",5,2)), 1):
        case = dict(stage=0, block=0, order=number, payload_bytes=size,
                    transport=transport, clients=clients, writes=writes, nodelay=False)
        session(c_pilot, case, pilot / f"{number:03d}.json", pilot=True)
    rows = run_stage(c, root, plan["1"])
    result = reproduction(gap_rows(rows), c)
    write_json(root / "decision.json", result)
    if result["reproduced"]:
        rows2 = run_stage(c, root, plan["2"])
        write_json(root / "stage-2-associations.json", associations(gap_rows(rows2), c))
    write_json(root / "run-status.json", {"stage_1": len(rows),
               "stage_2": len(plan["2"]) if result["reproduced"] else 0, "status": "complete"})

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    execute(json.loads(CONFIG.read_bytes()), args.output)

if __name__ == "__main__":
    main()

