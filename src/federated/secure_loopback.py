"""Loopback-only mTLS transport and one-session acceptance state."""

from dataclasses import dataclass
import socket
import ssl
from threading import Lock
from time import monotonic, perf_counter
from uuid import uuid4

from src.federated.communication_envelope import (
    MAX_HEADER, MAX_ROUNDS, PREFIX, Rejected, decode_contribution, parse_header, verify,
)
from src.federated.communication_identity import HOST, SERVER, peer_fingerprint
from src.federated.contribution_validation import Contribution, validate_contribution


TIMEOUT = 2.0


@dataclass(frozen=True)
class Result:
    code: str
    tls: str | None = None
    authenticated_client: str | None = None
    declared_client: str | None = None
    verification_seconds: float | None = None
    structural_seconds: float | None = None

    @property
    def accepted(self):
        return self.code == "accepted"


class RoundInbox:
    """Atomic accept-once decisions in one fresh session, with no resume."""

    def __init__(self, contract, identities):
        if set(identities) != set(dict(contract.client_examples)) or any(
            key != identity.name for key, identity in identities.items()
        ):
            raise ValueError("The trust registry must match the five contracted clients")
        self.peers = {identity.fingerprint: name for name, identity in identities.items()}
        if len(self.peers) != len(identities):
            raise ValueError("Certificates must be distinct")
        self.signers = {name: identity.signing_key.public_key() for name, identity in identities.items()}
        self.session = uuid4().hex
        self._contract = contract
        self._message_ids = set()
        self._accepted = {}
        self._lock = Lock()

    def snapshot(self):
        with self._lock:
            return self._contract.round_id, frozenset(self._message_ids), tuple(self._accepted)

    def advance(self, contract):
        with self._lock:
            previous = self._contract
            if (contract.round_id != previous.round_id + 1 or contract.round_id > MAX_ROUNDS
                    or contract.architecture != previous.architecture
                    or contract.client_examples != previous.client_examples
                    or contract.tensors != previous.tensors):
                raise ValueError("Advance exactly one round with the same trusted contract")
            self._contract = contract
            self._accepted.clear()

    def contributions(self):
        """Hand off independent copies of validated synthetic contributions."""
        with self._lock:
            return tuple(Contribution(c.client_id, c.round_id, c.architecture,
                                      {name: tensor.clone() for name, tensor in c.tensors.items()},
                                      c.num_examples) for c in self._accepted.values())

    def accept(self, client, header, payload, tls):
        declared = header["sender"]
        if client != declared:
            return Result("identity_mismatch", tls, client, declared)
        started = perf_counter()
        try:
            verify(header, payload, self.signers[client])
        except Rejected as error:
            return Result(str(error), tls, client, declared, perf_counter() - started)
        validated = perf_counter() - started
        with self._lock:
            if header["recipient"] != SERVER:
                code = "wrong_recipient"
            elif header["session"] != self.session:
                code = "wrong_session"
            elif header["round"] != self._contract.round_id:
                code = "wrong_round"
            elif header["message"] in self._message_ids:
                code = "repeated_message"
            elif client in self._accepted:
                code = "duplicate_contribution"
            else:
                contribution = decode_contribution(header, payload)
                started = perf_counter()
                decision = validate_contribution(contribution, self._contract, self._accepted.keys())
                duration = perf_counter() - started
                if not decision.accepted:
                    return Result(decision.issues[0].code, tls, client, declared, validated, duration)
                self._message_ids.add(header["message"])
                self._accepted[client] = contribution
                return Result("accepted", tls, client, declared, validated, duration)
        return Result(code, tls, client, declared, validated)


def read_exact(channel, size, deadline):
    parts = bytearray()
    while len(parts) < size:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError("frame deadline")
        channel.settimeout(remaining)
        block = channel.recv(size - len(parts))
        if not block:
            raise EOFError("short frame")
        parts.extend(block)
    return bytes(parts)


class LoopbackServer:
    def __init__(self, context, inbox):
        if (context.protocol != ssl.PROTOCOL_TLS_SERVER or context.verify_mode != ssl.CERT_REQUIRED
                or context.minimum_version != ssl.TLSVersion.TLSv1_3
                or context.maximum_version != ssl.TLSVersion.TLSv1_3):
            raise ValueError("Strict server mTLS context required")
        self.context, self.inbox = context, inbox
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.listener.bind((HOST, 0))
            self.listener.listen(5)
            self.listener.settimeout(TIMEOUT)
        except OSError:
            self.listener.close()
            raise

    @property
    def port(self):
        return self.listener.getsockname()[1]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.listener.close()

    def serve_one(self):
        try:
            raw, address = self.listener.accept()
        except TimeoutError:
            return Result("accept_timeout")
        with raw:
            if address[0] != HOST:
                return Result("not_loopback")
            raw.settimeout(TIMEOUT)
            try:
                channel = self.context.wrap_socket(raw, server_side=True)
            except ssl.SSLError:
                return Result("tls_rejected")
            except (TimeoutError, OSError):
                return Result("transport_error")
            with channel:
                tls = channel.version()
                client = self.inbox.peers.get(peer_fingerprint(channel))
                if client is None:
                    result = Result("unregistered_certificate", tls)
                else:
                    result = self._read(channel, client, tls)
                try:
                    channel.settimeout(TIMEOUT)
                    channel.sendall(b"\x01" if result.accepted else b"\x00")
                except OSError:
                    # Acceptance commits before the acknowledgement. A lost
                    # acknowledgement must not allow the same contribution twice.
                    pass
                return result

    def _read(self, channel, client, tls):
        deadline = monotonic() + TIMEOUT
        try:
            size, = PREFIX.unpack(read_exact(channel, PREFIX.size, deadline))
            if not 1 <= size <= MAX_HEADER:
                raise Rejected("size_limit")
            header = parse_header(read_exact(channel, size, deadline))
            if header["sender"] != client:
                return Result("identity_mismatch", tls, client, header["sender"])
            payload = read_exact(channel, header["length"], deadline)
            return self.inbox.accept(client, header, payload, tls)
        except Rejected as error:
            return Result(str(error), tls, client)
        except TimeoutError:
            return Result("frame_timeout", tls, client)
        except (EOFError, OSError):
            return Result("interrupted_frame", tls, client)


def send(context, port, server_fingerprint, wire, *, disconnect=False):
    """Client-side transfer of one frame to the trusted loopback service."""
    if (context.protocol != ssl.PROTOCOL_TLS_CLIENT or not context.check_hostname
            or context.verify_mode != ssl.CERT_REQUIRED
            or context.minimum_version != ssl.TLSVersion.TLSv1_3
            or context.maximum_version != ssl.TLSVersion.TLSv1_3):
        raise ValueError("Strict client TLS context required")
    start = perf_counter()
    with socket.create_connection((HOST, port), timeout=TIMEOUT) as raw:
        with context.wrap_socket(raw, server_hostname=HOST) as channel:
            if peer_fingerprint(channel) != server_fingerprint:
                raise ssl.SSLCertVerificationError("Unexpected loopback server certificate")
            duration = perf_counter() - start
            channel.sendall(wire)
            if disconnect:
                return None, duration
            return read_exact(channel, 1, monotonic() + TIMEOUT) == b"\x01", duration
