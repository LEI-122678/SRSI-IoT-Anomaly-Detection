"""Loopback worker entry points and atomic acceptance for Phase 4A.2."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
import socket
import ssl
from threading import Lock
from time import perf_counter
from uuid import uuid4

import numpy as np
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .contracts import CLIENTS, WEIGHTS, reference, values
from .trust import context, public_registry
from .wire import (
    HOST, MAX_HEADER, PREFIX, TIMEOUT, CountedStream, Refused, TlsStream, authenticate,
    connect, decode, parse, prepare, read_exact,
)

BARRIER_TIMEOUT = 35
ATOL = 5e-7


class Inbox:
    def __init__(self, architecture, metadata, session, mode, roster):
        self.architecture, self.metadata, self.session, self.mode = architecture, metadata, session, mode
        self.peers, self.keys = public_registry(roster) if mode != "C0" else ({},{})
        self.lock = Lock()
        self.ids = set()
        self.accepted = {}
        self.contract = None

    def begin(self, contract):
        with self.lock:
            self.contract = contract
            self.accepted = {}

    def snapshot(self):
        with self.lock:
            return frozenset(self.ids), tuple(sorted(self.accepted))

    def submit(self,h,arrays,verification_seconds,decode_seconds):
        from src.federated.contribution_validation import Contribution, validate_contribution
        import torch

        acquired = perf_counter()
        values_torch = {name:torch.from_numpy(a) for name,a in arrays.items()}
        with self.lock:
            if h["session"] != self.session:
                raise Refused("wrong_session")
            if h["round"] != self.contract.round_id:
                raise Refused("wrong_round")
            if h["message"] in self.ids or h["sender"] in self.accepted:
                raise Refused("duplicate")
            entry = Contribution(h["sender"], h["round"], h["architecture"], values_torch, h["examples"])
            started = perf_counter()
            decision = validate_contribution(entry,self.contract)
            structure = perf_counter()-started
            if not decision.accepted:
                raise Refused(decision.issues[0].code)
            self.accepted[h["sender"]] = entry
            self.ids.add(h["message"])
        return {"verification":verification_seconds,"deserialization":decode_seconds,
                "structural_validation":structure,"acceptance":perf_counter()-acquired-structure}


def serve_connection(raw, address, tls, inbox):
    with raw:
        if address[0] != HOST:
            raise RuntimeError("Unexpected peer address")
        counted = CountedStream(raw)
        stream = counted
        handshake = 0.0
        client = None
        try:
            if tls is not None:
                stream = TlsStream(counted,tls,server=True)
                started = perf_counter()
                stream.handshake()
                handshake = perf_counter()-started
                client = inbox.peers.get(stream.fingerprint())
                if client is None:
                    raise Refused("unregistered_certificate")
            started = perf_counter()
            size, = PREFIX.unpack(read_exact(stream,PREFIX.size))
            if not 1 <= size <= MAX_HEADER:
                raise Refused("size_limit")
            header = parse(read_exact(stream,size),inbox.mode,inbox.architecture,inbox.metadata)
            if client is not None and client != header["sender"]:
                raise Refused("identity")
            client = header["sender"]
            payload = read_exact(stream,header["length"])
            reception = perf_counter()-started
            verification = 0.0
            if inbox.mode == "C2":
                started = perf_counter()
                authenticate(header,payload,inbox.keys[client])
                verification = perf_counter()-started
            started = perf_counter()
            arrays = decode(inbox.metadata,payload)
            decoding = perf_counter()-started
            data = inbox.submit(header,arrays,verification,decoding)
        except (Refused, EOFError, TimeoutError, OSError) as exc:
            reason = str(exc) if isinstance(exc,Refused) else type(exc).__name__
            try:
                stream.send(b"\0")
                if tls is not None:
                    stream.finish()
            except (OSError, EOFError):
                pass
            return {"client":client,"status":reason}
        started = perf_counter()
        stream.send(b"\x01")
        response = perf_counter()-started
        if tls is not None:
            stream.finish()
        return {"client":client,"status":"accepted","receiving":reception,"response":response,
                "server_handshake":handshake,"server_rx":counted.rx,"server_tx":counted.tx,**data}


def client_exchange(tls,pin,port,frame):
    started = perf_counter()
    with connect(port) as raw:
        tcp = perf_counter()-started
        counted = CountedStream(raw)
        stream = counted
        handshake = 0.0
        if tls is not None:
            stream = TlsStream(counted,tls,server=False)
            check = perf_counter()
            stream.handshake()
            if stream.fingerprint() != pin or stream.ssl.version() != "TLSv1.3":
                raise ssl.SSLCertVerificationError("Unexpected loopback server")
            handshake = perf_counter()-check
        begin_send = perf_counter()
        stream.send(frame)
        sending = perf_counter()-begin_send
        wait = perf_counter()
        ack = read_exact(stream,1)
        receiving = perf_counter()-wait
        latency = perf_counter()-started
        if tls is not None:
            stream.finish()
    return {"ack":ack==b"\x01","tcp":tcp,"tls_handshake":handshake,"sending":sending,
            "awaiting_response":receiving,"latency":latency,"client_tx":counted.tx,"client_rx":counted.rx}


def phase_contract(architecture,metadata,round_id):
    import torch

    from src.federated.contribution_validation import RoundContract, TensorSpec

    return RoundContract(round_id,architecture,tuple(zip(CLIENTS,WEIGHTS,strict=True)),
                         tuple(TensorSpec(t["name"],tuple(t["shape"]),torch.float32) for t in metadata["tensors"]))


def verify_round(inbox,seed):
    import torch

    from src.federated.contribution_validation import aggregate_round

    entries = [inbox.accepted[c] for c in CLIENTS]
    expected_inputs = [values(inbox.metadata,seed,inbox.contract.round_id,c) for c in CLIENTS]
    for entry, generated in zip(entries,expected_inputs,strict=True):
        if tuple(entry.tensors) != tuple(generated):
            raise ValueError("Incorrect tensor names")
        for key,a in generated.items():
            received = entry.tensors[key].numpy()
            if a.dtype != received.dtype or a.shape != received.shape or a.tobytes() != received.tobytes():
                raise ValueError("Tensor transfer changed the source bytes")
    weighted = reference(expected_inputs)
    zeros = {n:torch.zeros_like(t) for n,t in entries[0].tensors.items()}
    outcome = aggregate_round(inbox.contract,zeros,entries)
    if outcome.status != "completed" or not all(d.accepted for d in outcome.decisions):
        raise ValueError("Aggregation failed")
    error = max(float(np.max(np.abs(outcome.state[name].numpy()-oracle))) for name,oracle in weighted.items())
    if error > ATOL:
        raise ValueError("Aggregation differs from the independent oracle")
    return error


def server_worker(pipe, barrier, architecture, metadata, mode, seed, rounds, warmup, workers):
    start = perf_counter()
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    bundle = pipe.recv()
    ssl_context = None if bundle is None else context(bundle,"server")
    session = uuid4().hex
    inbox = Inbox(architecture,metadata,session,mode,() if bundle is None else bundle["roster"])
    del bundle
    results = []
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener, ThreadPoolExecutor(max_workers=workers) as pool:
        listener.bind((HOST,0))
        listener.listen(len(CLIENTS))
        listener.settimeout(TIMEOUT)
        pipe.send((listener.getsockname()[1],session,os.getpid(),perf_counter()-start))
        for round_id in range(1,rounds+warmup+1):
            inbox.begin(phase_contract(architecture,metadata,round_id))
            barrier.wait(timeout=BARRIER_TIMEOUT)
            started = perf_counter()
            futures = []
            try:
                for _ in CLIENTS:
                    raw, address = listener.accept()
                    futures.append(pool.submit(serve_connection,raw,address,ssl_context,inbox))
                rows = [job.result(timeout=TIMEOUT+1) for job in futures]
            finally:
                # The executor closes before the listener and waits for
                # every accepted connection's deadline and context exit.
                pass
            transport = perf_counter()-started
            counts = {row["client"] for row in rows if row["status"]=="accepted"}
            if counts != set(CLIENTS):
                raise ValueError("A benchmark round was not fully accepted")
            checked = perf_counter()
            error = verify_round(inbox,seed)
            if round_id > warmup:
                results.append({"round":round_id,"active_seconds":transport,"round_seconds":perf_counter()-started,
                                "oracle_seconds":perf_counter()-checked,"max_aggregate_error":error,"server_rows":rows})
    pipe.send(results)


def client_worker(pipe, barrier, architecture, metadata, mode, seed, rounds, warmup, client):
    start = perf_counter()
    port, session, bundle = pipe.recv()
    tls = None if bundle is None else context(bundle,client)
    pin = None if bundle is None else bundle["server_fingerprint"]
    signer = Ed25519PrivateKey.from_private_bytes(bundle["signing_private"]) if mode=="C2" else None
    del bundle
    pipe.send((os.getpid(),perf_counter()-start))
    rows = []
    for round_id in range(1,rounds+warmup+1):
        prepare_start = perf_counter()
        arrays = values(metadata,seed,round_id,client)
        tensor_seconds = perf_counter()-prepare_start
        packet, sizes = prepare(mode,architecture,metadata,session,round_id,client,arrays,signer)
        barrier.wait(timeout=BARRIER_TIMEOUT)
        measured = client_exchange(tls,pin,port,packet)
        if not measured["ack"]:
            raise ValueError("Valid contribution was rejected")
        if round_id > warmup:
            rows.append({"round":round_id,"client":client,"tensor_preparation":tensor_seconds,**sizes,**measured})
    pipe.send(rows)
