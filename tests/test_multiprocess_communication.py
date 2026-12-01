from hashlib import sha256
import socket
import ssl
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest

from src.evaluation.communication_lab import analysis, trust, wire
from src.evaluation.communication_lab.conformance import observe
from src.evaluation.communication_lab.contracts import CLIENTS, PARAMETERS, definitions, values
from src.evaluation.communication_lab.runner import run_session
from src.federated import communication_identity


@pytest.fixture(scope="module")
def contracts():
    return definitions()


@pytest.mark.parametrize("architecture,tensors",[("gru",6),("lstm",6),("transformer",19)])
def test_historical_definitions_and_wire_roundtrip(contracts,architecture,tensors):
    expected = contracts[architecture]
    assert len(expected["tensors"]) == tensors
    assert expected["parameters"] == PARAMETERS[architecture]
    assert expected["buffers"] == [] and expected["logical_bytes"] == 4*PARAMETERS[architecture]
    arrays = values(expected,123,1,CLIENTS[0])
    frame, count = wire.prepare("C1",architecture,expected,uuid4().hex,1,CLIENTS[0],arrays)
    size, = wire.PREFIX.unpack_from(frame)
    offset = wire.PREFIX.size+size
    header = wire.parse(frame[wire.PREFIX.size:offset],"C1",architecture,expected)
    result = wire.decode(expected,frame[offset:])
    assert header["length"] == count["logical_bytes"]
    assert {k:v.tobytes() for k,v in result.items()} == {k:v.tobytes() for k,v in arrays.items()}


def test_defensive_limits():
    wire.check_sizes(8192,65536,32)
    for values_ in [(8193,65536,32),(8192,65537,32),(8192,65536,33),(0,1,1)]:
        with pytest.raises(wire.Refused,match="size_limit"):
            wire.check_sizes(*values_)
    assert wire.MAX_PAYLOAD > 36100


def test_private_provisioning_and_temporary_cleanup(monkeypatch,tmp_path):
    server, clients = trust.provision("C2")
    assert set(server)=={"root","own","roster"}
    assert all(set(p.__dict__)=={"client","tls_fingerprint","signing_public"} for p in server["roster"])
    for peer in server["roster"]:
        client = clients[peer.client]
        assert set(client)=={"root","own","server_fingerprint","signing_private"}
        assert client["signing_private"] != peer.signing_public
        assert sha256(client["own"]["tls_certificate"]).hexdigest()==peer.tls_fingerprint
        assert client["own"]["tls_private"] != server["own"]["tls_private"]
    assert len({c["own"]["tls_private"] for c in clients.values()})==5
    def temporary(**kw):
        return TemporaryDirectory(dir=tmp_path,**kw)
    monkeypatch.setattr(communication_identity,"TemporaryDirectory",temporary)
    monkeypatch.setenv("SSLKEYLOGFILE",str(tmp_path/"not-created"))
    ctx = trust.context(server,"server")
    assert ctx.keylog_filename is None and not list(tmp_path.iterdir())


def test_tcp_timeout_and_no_tls_fallback(monkeypatch):
    monkeypatch.setattr(wire,"TIMEOUT",.08)
    server,_ = trust.provision("C1")
    tls = trust.context(server,"server")
    a,b = socket.socketpair()
    with a,b:
        secure = wire.TlsStream(wire.CountedStream(a),tls,server=True)
        b.sendall(b"not a TLS handshake")
        with pytest.raises(ssl.SSLError):
            secure.handshake()
    a,b = socket.socketpair()
    with a,b:
        with pytest.raises(TimeoutError):
            wire.read_exact(wire.CountedStream(a),1)


def test_concurrent_conformance():
    rows = observe()
    assert len(rows)==7
    assert rows[0]["decisions"]==["accepted","duplicate"]
    assert all(r["state_unchanged"] for r in rows[1:6])


def test_six_processes_aggregate_and_reconcile(contracts):
    row = run_session("transformer",contracts["transformer"],"C2",42,1,0,5)
    assert row["processes_joined"] and len(set(row["pids"].values()))==6
    assert row["rss"]["simultaneous_samples"] > 0
    assert row["rounds"][0]["max_aggregate_error"] <= 5e-7
    summary = analysis.summarize_session(dict(row,repetition=1,execution_index=1))
    assert summary["contributions"]==5
    assert summary["mean_bytes"]["logical_bytes"]==36100
    assert summary["mean_bytes"]["client_tx"] > summary["mean_bytes"]["frame_bytes"]
    assert summary["mean_bytes"]["client_rx"] > 1
    assert summary["rates"]["measured_rounds"]["contributions"] > 0
    assert analysis.quantile([1,2,3],.95) == pytest.approx(2.9)
