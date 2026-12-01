"""Run the registered synthetic loopback conformance battery without training."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from hashlib import sha256
from importlib.metadata import version
import argparse
import json
from pathlib import Path
import platform
import ssl
from statistics import median

from cryptography.hazmat.backends.openssl import backend
import torch

from src.federated.communication_envelope import (
    MAX_HEADER, MAX_PAYLOAD, MAX_ROUNDS, MAX_TENSORS, PREFIX, canonical, encode, parse_header,
)
from src.federated.communication_identity import CLIENTS, HOST, SERVER, Authority, tls_context
from src.federated.contribution_validation import Contribution, RoundContract, TensorSpec
from src.federated.secure_loopback import LoopbackServer, RoundInbox, TIMEOUT, send


ROOT = Path(__file__).resolve().parents[2]
CONFIG = "configs/phase_4a1_communication.json"
SOURCES = (
    CONFIG, "src/federated/communication_identity.py", "src/federated/communication_envelope.py",
    "src/federated/secure_loopback.py", "src/evaluation/run_communication_conformance.py",
    "src/federated/contribution_validation.py", "tests/test_secure_communication.py",
)


def make_contract(round_id=1):
    return RoundContract(round_id, "synthetic", tuple((name, 8) for name in CLIENTS), (
        TensorSpec("weights", (2, 2), torch.float32), TensorSpec("bias", (2,), torch.float64),
    ))


def load_config():
    plan = json.loads((ROOT / CONFIG).read_bytes())
    expected = (HOST, "TLSv1.3", TIMEOUT, MAX_HEADER, MAX_PAYLOAD, MAX_TENSORS, MAX_ROUNDS)
    actual = tuple(plan[key] for key in ("host", "tls", "timeout_seconds", "max_header_bytes",
                                       "max_payload_bytes", "max_tensors", "max_rounds"))
    contract = make_contract()
    assert plan["protocol"] == "phase-4a1-secure-communication-v1"
    assert actual == expected and plan["architecture"] == contract.architecture
    assert {count for _, count in contract.client_examples} == {plan["examples_per_client"]}
    assert plan["tensors"] == [
        {"name": spec.name, "shape": list(spec.shape), "dtype": tag}
        for spec, tag in zip(contract.tensors, ("f32", "f64"), strict=True)
    ]
    identifiers = [case["id"] for case in plan["cases"]]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Repeated case in the preregistered plan")
    return plan


def example(name, round_id=1):
    return Contribution(name, round_id, "synthetic", {
        "weights": torch.tensor([[1., 2.], [3., 4.]], dtype=torch.float32),
        "bias": torch.tensor([.25, -.25], dtype=torch.float64),
    }, 8)


def split_frame(wire):
    size, = PREFIX.unpack_from(wire)
    boundary = PREFIX.size + size
    return parse_header(wire[PREFIX.size:boundary]), wire[boundary:]


def altered(wire, **fields):
    header, payload = split_frame(wire)
    return frame(canonical({**header, **fields}), payload)


def frame(header, payload):
    return PREFIX.pack(len(header)) + header + payload


def exchange(server, context, fingerprint, wire, *, interrupted=False):
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(server.serve_one)
        try:
            ack, duration = send(context, server.port, fingerprint, wire, disconnect=interrupted)
            client_error = None
        except (OSError, EOFError) as error:
            ack, duration, client_error = None, None, type(error).__name__
        return future.result(timeout=3 * TIMEOUT), ack, duration, client_error


def build_cases(inbox, clients):
    named = {name: example(name) for name in clients}
    zero, one = CLIENTS[:2]

    def packet(name, *, value=None, session=None, recipient=SERVER, signing=None, message=None):
        return encode(named[name] if value is None else value, inbox.session if session is None else session,
                      recipient, clients[signing or name].signing_key, message=message)

    initial = packet(zero)
    baseline = packet(one)
    first_id = split_frame(initial.wire)[0]["message"]
    nonfinite = dict(named[one].tensors, bias=torch.tensor([float("nan"), 0.], dtype=torch.float64))
    wrong_shape = dict(named[one].tensors, weights=named[one].tensors["weights"].reshape(4))
    header, content = split_frame(baseline.wire)
    cases = {f"valid_{index}": (name, packet(name)) for index, name in enumerate(CLIENTS)}
    cases["valid_0"] = (zero, initial)
    cases.update({
        "repeated_message": (zero, initial),
        "duplicate_contribution": (zero, packet(zero)),
        **{case: (one, baseline) for case in (
            "missing_client_certificate", "untrusted_client_certificate", "expired_client_certificate",
            "unregistered_client_certificate", "wrong_server_san",
        )},
        "identity_mismatch": (one, packet(zero)),
        "wrong_signing_key": (one, packet(one, signing=zero)),
        "changed_payload": (one, replace(baseline, wire=baseline.wire[:-1] + bytes([baseline.wire[-1] ^ 1]))),
        "changed_metadata": (one, replace(baseline, wire=altered(baseline.wire, examples=9))),
        "wrong_session": (one, packet(one, session="0"*32)),
        "wrong_recipient": (one, packet(one, recipient="other-server")),
        "future_round": (one, packet(one, value=example(one, 2))),
        "invalid_shape": (one, packet(one, value=replace(named[one], tensors=wrong_shape))),
        "nonfinite_tensor": (one, packet(one, value=replace(named[one], tensors=nonfinite))),
        "wrong_architecture": (one, packet(one, value=replace(named[one], architecture="other"))),
        "wrong_examples": (one, packet(one, value=replace(named[one], num_examples=9))),
        "noncanonical_header": (one, replace(baseline, wire=frame(canonical(header)+b" ", content))),
        "oversized_header": (one, replace(baseline, wire=PREFIX.pack(MAX_HEADER+1), logical_bytes=0)),
        "interrupted_frame": (one, replace(baseline, wire=baseline.wire[:-1], logical_bytes=len(content)-1)),
        "old_round": (zero, initial),
        "reused_id_new_round": (zero, packet(zero, value=example(zero, 2), message=first_id)),
        "valid_new_round": (zero, packet(zero, value=example(zero, 2))),
    })
    return cases


def observe(plan):
    ca = Authority()
    server = ca.issue(SERVER, server=True)
    clients = {name: ca.issue(name) for name in CLIENTS}
    inbox = RoundInbox(make_contract(), clients)
    contexts = {name: tls_context(ca.certificate, identity) for name, identity in clients.items()}
    special = {
        "missing_client_certificate": tls_context(ca.certificate),
        "untrusted_client_certificate": tls_context(ca.certificate, Authority().issue("client-1")),
        "expired_client_certificate": tls_context(ca.certificate, ca.issue("client-1", expired=True)),
        "unregistered_client_certificate": tls_context(ca.certificate, ca.issue("client-1")),
    }
    wrong_san = ca.issue(SERVER, server=True, server_ip="127.0.0.2")
    cases = build_cases(inbox, clients)
    if set(cases) != {case["id"] for case in plan["cases"]}:
        raise ValueError("The fixed battery and its registered cases differ")
    rows = []
    with LoopbackServer(tls_context(ca.certificate, server, server=True), inbox) as endpoint:
        for expected in plan["cases"]:
            name = expected["id"]
            if name == "old_round":
                inbox.advance(make_contract(2))
            previous = inbox.snapshot()
            client, packet = cases[name]
            context = special.get(name, contexts[client])
            interrupted = name == "interrupted_frame"
            if name == "wrong_server_san":
                with LoopbackServer(tls_context(ca.certificate, wrong_san, server=True), inbox) as invalid_endpoint:
                    result, ack, duration, error = exchange(invalid_endpoint, context, wrong_san.fingerprint, packet.wire)
            else:
                result, ack, duration, error = exchange(endpoint, context, server.fingerprint, packet.wire,
                                                        interrupted=interrupted)
            server_code = result.code
            if (name == "wrong_server_san" and error == "SSLCertVerificationError"
                    and server_code in {"tls_rejected", "transport_error"}):
                # The client is the certificate verifier. The server may
                # observe the TLS alert or the peer closing the socket.
                result = replace(result, code="server_identity_rejected")
            unchanged = previous == inbox.snapshot()
            registered = result.authenticated_client is not None
            if (result.code != expected["expected"] or registered != expected["registered_channel"]
                    or unchanged == result.accepted or (result.accepted and ack is not True)
                    or (not result.accepted and ack is True)):
                raise RuntimeError(f"Conformance failed for {name}: {result.code}, {ack}, {error}")
            rows.append({
                "case": name, "expected": expected["expected"], "registered_channel_expected": expected["registered_channel"],
                **asdict(result), "server_code": server_code, "client_acknowledged": ack,
                "client_error_class": error, "state_unchanged": unchanged,
                "connection_seconds": duration, "signature_seconds": packet.signature_seconds if result.accepted else None,
                "logical_bytes_prepared": packet.logical_bytes, "encoded_bytes_prepared": len(packet.wire),
            })
    if len(inbox.contributions()) != 1:
        raise RuntimeError("Only one contribution is expected in the second round")
    identities = [server, *clients.values()]
    public = {
        "scope": "public_experimental_certificate_metadata_only",
        "root_valid_until_utc": ca.certificate.not_valid_after_utc.isoformat(),
        "identities": [{
            "identity": i.name, "purpose": "serverAuth" if i.name == SERVER else "clientAuth",
            "tls_certificate_sha256": i.fingerprint,
            "valid_from_utc": i.certificate.not_valid_before_utc.isoformat(),
            "valid_until_utc": i.certificate.not_valid_after_utc.isoformat(),
        } for i in identities],
    }
    return rows, public


def summarize(rows):
    accepted = [row for row in rows if row["code"] == "accepted"]
    rejected = [row for row in rows if row["code"] != "accepted"]
    registered = [row for row in rows if row["authenticated_client"] is not None]
    declarations = [row for row in rows if row["declared_client"] is not None]
    return {
        "total": len(rows),
        "registered_channels": {"observed": len(registered), "expected": sum(r["registered_channel_expected"] for r in rows)},
        "invalid_channels_refused": {
            "observed": sum(not r["registered_channel_expected"] and r["authenticated_client"] is None for r in rows),
            "expected": sum(not r["registered_channel_expected"] for r in rows),
        },
        "conforming_accepted": {"observed": len(accepted), "expected": sum(r["expected"] == "accepted" for r in rows)},
        "nonconforming_rejected": {"observed": len(rejected), "expected": sum(r["expected"] != "accepted" for r in rows)},
        "false_rejections": sum(r["code"] != "accepted" and r["expected"] == "accepted" for r in rows),
        "false_acceptances": sum(r["code"] == "accepted" and r["expected"] != "accepted" for r in rows),
        "unchanged_on_rejection": {"observed": sum(r["state_unchanged"] for r in rejected), "expected": len(rejected)},
        "identity_matches": {"observed": sum(r["authenticated_client"] == r["declared_client"] for r in declarations),
                             "observed_declarations": len(declarations)},
        "registered_tls_versions": sorted({r["tls"] for r in registered}),
    }


def telemetry(rows):
    accepted = [row for row in rows if row["code"] == "accepted"]
    data = {}
    for field in ("connection_seconds", "signature_seconds", "verification_seconds", "structural_seconds",
                  "logical_bytes_prepared", "encoded_bytes_prepared"):
        values = [r[field] for r in accepted]
        data[field] = {"n": len(values), "median": median(values), "min": min(values), "max": max(values)}
    return {"scope": "sequential_synthetic_accepted_cases_only", "medians_and_ranges": data,
            "network_bytes_measured": False, "independent_processes": False}


def runtime():
    return {"python": platform.python_version(), "system": platform.system(),
            "ssl_openssl": ssl.OPENSSL_VERSION, "cryptography_openssl": backend.openssl_version_text(),
            **{name: version(name) for name in ("cryptography", "numpy", "torch", "flwr")}}


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(output):
    if output.exists():
        raise FileExistsError("Output must be new")
    plan = load_config()
    rows, public = observe(plan)
    output.mkdir(exist_ok=False)
    (output / "configuration.json").write_bytes((ROOT / CONFIG).read_bytes())
    for name, value in (("cases", rows), ("summary", summarize(rows)), ("telemetry", telemetry(rows)),
                        ("public_certificates", public), ("runtime", runtime())):
        save_json(output / f"{name}.json", value)
    (output / "README.md").write_text(
        "# Fase 4A.1 · Conformidade de comunicações em loopback\n\n"
        "A bateria usa exclusivamente mensagens e certificados experimentais. "
        "`cases.json` contém uma decisão por caso. Os tempos e tamanhos em `telemetry.json` "
        "referem-se aos casos aceites, sem captura de tráfego. A informação dos certificados é pública "
        "e descritiva. Nenhuma chave, mensagem assinada ou payload é arquivado.\n",
        encoding="utf-8", newline="\n",
    )
    save_json(output / "manifest.json", {
        "scope": "synthetic_loopback_only", "source_sha256": {name: digest(ROOT / name) for name in SOURCES},
        "artifacts_sha256": {p.name: digest(p) for p in sorted(output.iterdir()) if p.is_file()},
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output)


if __name__ == "__main__":
    main()
