"""Provision only per-process credentials through inherited local pipes."""

from dataclasses import dataclass

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from src.federated.communication_identity import Authority, Identity, tls_context

from .contracts import CLIENTS


@dataclass(frozen=True)
class TrustedPeer:
    client: str
    tls_fingerprint: str
    signing_public: bytes


def provision(mode):
    if mode == "C0":
        return None, dict.fromkeys(CLIENTS)
    ca = Authority()
    server = ca.issue("server", server=True)
    leaves = {client:ca.issue(client) for client in CLIENTS}
    root = ca.certificate.public_bytes(serialization.Encoding.DER)

    def identity(leaf):
        return {
            "tls_certificate":leaf.certificate.public_bytes(serialization.Encoding.DER),
            "tls_private":leaf.tls_key.private_bytes(serialization.Encoding.DER,
                serialization.PrivateFormat.PKCS8,serialization.NoEncryption()),
        }

    roster = tuple(TrustedPeer(name,leaf.fingerprint,leaf.signing_key.public_key().public_bytes_raw())
                   for name,leaf in leaves.items())
    server_bundle = {"root":root,"own":identity(server),"roster":roster}
    bundles = {name:{"root":root,"own":identity(leaf),"server_fingerprint":server.fingerprint}
               for name,leaf in leaves.items()}
    if mode == "C2":
        for name,leaf in leaves.items():
            bundles[name]["signing_private"] = leaf.signing_key.private_bytes_raw()
    return server_bundle,bundles


def context(bundle,name):
    own = bundle["own"]
    # The v1 context builder requires an Identity object. The placeholder stays
    # local and is unrelated to the application's registered signing keys.
    identity = Identity(name,serialization.load_der_private_key(own["tls_private"],password=None),
                        x509.load_der_x509_certificate(own["tls_certificate"]),Ed25519PrivateKey.generate())
    return tls_context(x509.load_der_x509_certificate(bundle["root"]),identity,server=name=="server")


def public_registry(roster):
    if len(roster) != len(CLIENTS) or {p.client for p in roster} != set(CLIENTS):
        raise ValueError("Invalid trusted roster")
    if len({p.tls_fingerprint for p in roster}) != len(roster):
        raise ValueError("Duplicate certificate fingerprint")
    return ({p.tls_fingerprint:p.client for p in roster},
            {p.client:Ed25519PublicKey.from_public_bytes(p.signing_public) for p in roster})
