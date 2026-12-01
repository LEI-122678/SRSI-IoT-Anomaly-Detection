from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
import json
import socket
import ssl
from time import monotonic

import pytest
import torch

from src.evaluation import run_communication_conformance as lab
from src.federated.communication_envelope import (
    MAX_HEADER, MAX_PAYLOAD, Rejected, canonical, decode_contribution, encode, parse_header, verify,
)
from src.federated.communication_identity import CLIENTS, HOST, SERVER, Authority, tls_context
from src.federated.secure_loopback import LoopbackServer, RoundInbox, read_exact, send


@pytest.fixture
def trust():
    ca = Authority()
    clients = {name: ca.issue(name) for name in CLIENTS}
    return ca, clients


def test_strict_tls_context_and_ephemeral_files(tmp_path, monkeypatch, trust):
    from tempfile import TemporaryDirectory
    from src.federated import communication_identity

    ca, clients = trust
    locations = []

    def tracked(**options):
        temporary = TemporaryDirectory(dir=tmp_path, **options)
        locations.append(temporary.name)
        return temporary

    monkeypatch.setattr(communication_identity, "TemporaryDirectory", tracked)
    monkeypatch.setenv("SSLKEYLOGFILE", str(tmp_path / "forbidden-keylog"))
    server_context = tls_context(ca.certificate, ca.issue(SERVER, server=True), server=True)
    client_context = tls_context(ca.certificate, clients[CLIENTS[0]])
    for context in (server_context, client_context):
        assert context.minimum_version == context.maximum_version == ssl.TLSVersion.TLSv1_3
        assert context.verify_mode == ssl.CERT_REQUIRED and context.keylog_filename is None
        assert context.verify_flags & ssl.VERIFY_X509_STRICT
    assert client_context.check_hostname and not client_context.hostname_checks_common_name
    assert server_context.num_tickets == 0
    assert len(locations) == 2 and list(tmp_path.iterdir()) == []


def test_loopback_listener_and_reject_unsafe_configuration(trust):
    ca, clients = trust
    server = ca.issue(SERVER, server=True)
    inbox = RoundInbox(lab.make_contract(), clients)
    context = tls_context(ca.certificate, server, server=True)
    with LoopbackServer(context, inbox) as endpoint:
        assert endpoint.listener.getsockname() == (HOST, endpoint.port)
    context.verify_mode = ssl.CERT_NONE
    with pytest.raises(ValueError, match="mTLS"):
        LoopbackServer(context, inbox)
    unsafe = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    unsafe.check_hostname = False
    unsafe.verify_mode = ssl.CERT_NONE
    with pytest.raises(ValueError, match="Strict client"):
        send(unsafe, 1, server.fingerprint, b"")


def test_authenticated_binding_and_content(trust):
    _, clients = trust
    identity = clients[CLIENTS[0]]
    inbox = RoundInbox(lab.make_contract(), clients)
    source = lab.example(identity.name)
    packet = encode(source, inbox.session, SERVER, identity.signing_key)
    header, payload = lab.split_frame(packet.wire)
    assert header["digest"] == sha256(payload).hexdigest()
    assert packet.logical_bytes == 32
    verify(header, payload, identity.signing_key.public_key())
    with pytest.raises(Rejected, match="signature"):
        verify(dict(header, round=2), payload, identity.signing_key.public_key())
    with pytest.raises(Rejected, match="content_digest"):
        verify(header, bytes(len(payload)), identity.signing_key.public_key())
    decoded = decode_contribution(header, payload)
    assert decoded.client_id == source.client_id and decoded.num_examples == source.num_examples
    for name in source.tensors:
        torch.testing.assert_close(decoded.tensors[name], source.tensors[name])


def test_server_pin_checked_before_any_frame(trust):
    ca, clients = trust
    server = ca.issue(SERVER, server=True)
    inbox = RoundInbox(lab.make_contract(), clients)
    context = tls_context(ca.certificate, clients[CLIENTS[0]])
    previous = inbox.snapshot()
    with LoopbackServer(tls_context(ca.certificate, server, server=True), inbox) as endpoint:
        result, ack, _, error = lab.exchange(endpoint, context, "0" * 64, b"")
    assert error == "SSLCertVerificationError" and ack is None
    assert result.code == "interrupted_frame" and inbox.snapshot() == previous


def test_read_deadline_applies_to_incomplete_frame():
    a, b = socket.socketpair()
    with a, b:
        a.sendall(b"x")
        with pytest.raises(TimeoutError):
            read_exact(b, 2, monotonic() + 0.05)


def test_noncanonical_invalid_type_and_length(trust):
    _, clients = trust
    who = CLIENTS[0]
    inbox = RoundInbox(lab.make_contract(), clients)
    header, _ = lab.split_frame(encode(lab.example(who), inbox.session, SERVER, clients[who].signing_key).wire)
    with pytest.raises(Rejected, match="noncanonical_header"):
        parse_header(canonical(header)+b" ")
    with pytest.raises(Rejected, match="malformed_header"):
        parse_header(canonical(dict(header, examples=True)))
    with pytest.raises(Rejected, match="size_limit"):
        parse_header(canonical(dict(header, length=MAX_PAYLOAD+1)))
    with pytest.raises(Rejected, match="payload_length"):
        parse_header(canonical(dict(header, length=1)))
    with pytest.raises(Rejected, match="size_limit"):
        parse_header(b" "* (MAX_HEADER+1))
    invalid = replace(lab.example(who), tensors={"big": torch.zeros(MAX_PAYLOAD//4+1)})
    with pytest.raises(Rejected, match="size_limit"):
        encode(invalid, inbox.session, SERVER, clients[who].signing_key)


def test_atomic_unique_acceptance_and_returned_copy(trust):
    _, clients = trust
    who = CLIENTS[0]
    inbox = RoundInbox(lab.make_contract(), clients)
    header, payload = lab.split_frame(encode(lab.example(who), inbox.session, SERVER, clients[who].signing_key).wire)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(inbox.accept, who, header, payload, "TLSv1.3") for _ in range(2)]
        assert sorted(f.result().code for f in results) == ["accepted", "repeated_message"]
    exposed, = inbox.contributions()
    exposed.tensors["weights"].zero_()
    assert inbox.contributions()[0].tensors["weights"][0,0].item() == 1.
    assert inbox.snapshot()[2] == (who,)


def test_session_and_round_separation(trust):
    _, clients = trust
    who = CLIENTS[0]
    inbox = RoundInbox(lab.make_contract(), clients)
    other = RoundInbox(lab.make_contract(), clients)
    header, payload = lab.split_frame(encode(lab.example(who), inbox.session, SERVER, clients[who].signing_key).wire)
    before = other.snapshot()
    assert other.accept(who, header, payload, "TLSv1.3").code == "wrong_session"
    assert other.snapshot() == before
    assert inbox.accept(who, header, payload, "TLSv1.3").accepted
    with pytest.raises(ValueError, match="Advance exactly"):
        inbox.advance(lab.make_contract(3))
    inbox.advance(lab.make_contract(2))
    before = inbox.snapshot()
    assert not inbox.contributions()
    assert inbox.accept(who, header, payload, "TLSv1.3").code == "wrong_round"
    assert inbox.snapshot() == before


def test_preregistered_loopback_battery_artifacts(tmp_path):
    destination = tmp_path / "conformance"
    lab.run(destination)
    expected = lab.load_config()["cases"]
    rows = json.loads((destination / "cases.json").read_bytes())
    summary = json.loads((destination / "summary.json").read_bytes())
    assert [(r["case"],r["code"]) for r in rows] == [(r["id"],r["expected"]) for r in expected]
    assert summary["registered_tls_versions"] == ["TLSv1.3"]
    assert summary["false_rejections"] == summary["false_acceptances"] == 0
    assert summary["unchanged_on_rejection"] == {"observed": 23, "expected": 23}
    manifest = json.loads((destination / "manifest.json").read_bytes())
    assert len(manifest["artifacts_sha256"]) == 7
    for f,h in manifest["artifacts_sha256"].items():
        contents = (destination / f).read_bytes()
        assert sha256(contents).hexdigest() == h
        assert b"PRIVATE KEY-----" not in contents and b"CLIENT_RANDOM" not in contents
    checkpoint = (destination / "manifest.json").read_bytes()
    with pytest.raises(FileExistsError):
        lab.run(destination)
    assert (destination / "manifest.json").read_bytes() == checkpoint
