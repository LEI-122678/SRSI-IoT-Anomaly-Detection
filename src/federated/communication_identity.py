"""Ephemeral identities for the loopback transport laboratory."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from ipaddress import IPv4Address
from pathlib import Path
import ssl
import sys
from tempfile import TemporaryDirectory

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


HOST = "127.0.0.1"
SERVER = "server"
CLIENTS = tuple(f"client-{index}" for index in range(5))


@dataclass(frozen=True)
class Identity:
    name: str
    tls_key: ec.EllipticCurvePrivateKey
    certificate: x509.Certificate
    signing_key: ed25519.Ed25519PrivateKey

    @property
    def fingerprint(self):
        return self.certificate.fingerprint(hashes.SHA256()).hex()


def subject(name):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])


def key_usage(authority):
    return x509.KeyUsage(
        digital_signature=not authority, content_commitment=False, key_encipherment=False,
        data_encipherment=False, key_agreement=False, key_cert_sign=authority,
        crl_sign=authority, encipher_only=False, decipher_only=False,
    )


class Authority:
    def __init__(self):
        now = datetime.now(timezone.utc)
        self._key = ec.generate_private_key(ec.SECP256R1())
        name = subject("SRSI loopback laboratory CA")
        self.certificate = (
            x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(self._key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(key_usage(True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(self._key.public_key()), critical=False)
            .sign(self._key, hashes.SHA256())
        )

    def issue(self, name, *, server=False, expired=False, server_ip=HOST):
        now = datetime.now(timezone.utc)
        key = ec.generate_private_key(ec.SECP256R1())
        purposes = [ExtendedKeyUsageOID.SERVER_AUTH if server else ExtendedKeyUsageOID.CLIENT_AUTH]
        names = [x509.UniformResourceIdentifier(f"urn:srsi:loopback:{name}")]
        if server:
            names.append(x509.IPAddress(IPv4Address(server_ip)))
        cert = (
            x509.CertificateBuilder().subject_name(subject(name))
            .issuer_name(self.certificate.subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=10 if expired else 2))
            .not_valid_after(now - timedelta(minutes=1) if expired else now + timedelta(hours=4))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(key_usage(False), critical=True)
            .add_extension(x509.ExtendedKeyUsage(purposes), critical=True)
            .add_extension(x509.SubjectAlternativeName(names), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self._key.public_key()), critical=False)
            .sign(self._key, hashes.SHA256())
        )
        return Identity(name, key, cert, ed25519.Ed25519PrivateKey.generate())


def tls_context(authority, identity=None, *, server=False):
    if not ssl.HAS_TLSv1_3:
        raise RuntimeError("The laboratory requires TLS 1.3")
    if server and identity is None:
        raise ValueError("A server certificate is mandatory")
    if sys.platform == "win32" and sys.version_info < (3, 13):
        raise RuntimeError("Windows protected temporary directories require Python 3.13 or later")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.verify_flags |= ssl.VERIFY_X509_STRICT
    context.options |= ssl.OP_NO_TICKET
    if server:
        context.num_tickets = 0
    else:
        context.check_hostname = True
        context.hostname_checks_common_name = False
    context.load_verify_locations(cadata=authority.public_bytes(serialization.Encoding.PEM).decode("ascii"))
    if identity is not None:
        # TemporaryDirectory inherits mkdtemp's owner-only directory creation.
        # ssl loads PEM eagerly. Signing and certification authority keys stay in memory.
        with TemporaryDirectory(prefix="srsi-loopback-") as directory:
            cert = Path(directory) / "certificate.pem"
            key = Path(directory) / "tls.pem"
            cert.write_bytes(identity.certificate.public_bytes(serialization.Encoding.PEM))
            key.write_bytes(identity.tls_key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
            ))
            context.load_cert_chain(cert, key)
    return context


def peer_fingerprint(channel):
    cert = channel.getpeercert(binary_form=True)
    return sha256(cert).hexdigest() if cert else None
