"""Fixed defensive conformance cases for the versioned local receiver."""

from concurrent.futures import ThreadPoolExecutor
import socket
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .contracts import CLIENTS, definitions, values
from .trust import context, provision
from .wire import HOST, MAX_HEADER, PREFIX, TIMEOUT, prepare
from .workers import Inbox, client_exchange, phase_contract, serve_connection


def observe():
    metadata = definitions()["transformer"]
    architecture = "transformer"
    session = uuid4().hex
    server, clients = provision("C2")
    inbox = Inbox(architecture,metadata,session,"C2",server["roster"])
    inbox.begin(phase_contract(architecture,metadata,1))
    server_tls = context(server,"server")
    zero,one = CLIENTS[:2]
    peers = {name:context(clients[name],name) for name in (zero,one)}

    def packet(name,round_id,session_id=session):
        sign = Ed25519PrivateKey.from_private_bytes(clients[name]["signing_private"])
        return prepare("C2",architecture,metadata,session_id,round_id,name,
                       values(metadata,42,round_id,name),sign)[0]

    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener, ThreadPoolExecutor(max_workers=5) as pool:
        listener.bind((HOST,0))
        listener.listen(5)
        listener.settimeout(TIMEOUT)
        port = listener.getsockname()[1]

        def server_receive():
            raw,address = listener.accept()
            return serve_connection(raw,address,server_tls,inbox)

        def exchange(client,data):
            return client_exchange(peers[client],clients[client]["server_fingerprint"],port,data)

        first = packet(zero,1)
        header_bytes, = PREFIX.unpack_from(first)
        declaration = first[:PREFIX.size+header_bytes]
        # Two simultaneous senders of the same legitimate laboratory frame.
        receivers = [pool.submit(server_receive) for _ in range(2)]
        senders = [pool.submit(exchange,zero,first) for _ in range(2)]
        decisions = sorted(job.result()["status"] for job in receivers)
        acks = sum(job.result()["ack"] for job in senders)
        if decisions != ["accepted","duplicate"] or acks != 1:
            raise RuntimeError("Concurrent acceptance did not admit exactly one contribution")
        rows = [{"case":"simultaneous_same_frame","decisions":decisions,"accepted":acks}]
        for name,client,data,expected in (
            ("repeated",zero,first,"duplicate"),
            ("identity_mismatch",one,declaration,"identity"),
            ("other_session",one,packet(one,1,"f"*32),"wrong_session"),
            ("other_round",one,packet(one,2),"wrong_round"),
            ("header_limit",one,PREFIX.pack(MAX_HEADER+1),"size_limit"),
        ):
            before = inbox.snapshot()
            future = pool.submit(server_receive)
            ack = exchange(client,data)["ack"]
            result = future.result()
            if ack or result["status"]!=expected or inbox.snapshot()!=before:
                raise RuntimeError(f"Conformance failed: {name}")
            rows.append({"case":name,"observed":result["status"],"expected":expected,"state_unchanged":True})
        inbox.begin(phase_contract(architecture,metadata,2))
        future = pool.submit(server_receive)
        ack = exchange(one,packet(one,2))["ack"]
        result = future.result()
        if not ack or result["status"]!="accepted":
            raise RuntimeError("A valid next-round contribution failed")
        rows.append({"case":"valid_next_round","observed":result["status"],"expected":"accepted"})
    return rows
