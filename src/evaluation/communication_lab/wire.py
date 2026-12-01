"""Bounded v2 framing and per-connection TCP payload accounting."""

from hashlib import sha256
from hmac import compare_digest
import json
from math import prod
import re
import socket
import ssl
from struct import Struct
from time import monotonic, perf_counter
from uuid import uuid4

from cryptography.exceptions import InvalidSignature
import numpy as np

from .contracts import CLIENTS, DTYPE, WEIGHTS

HOST = "127.0.0.1"
MODES = ("C0", "C1", "C2")
MAX_HEADER = 8192
MAX_PAYLOAD = 65536
MAX_TENSORS = 32
TIMEOUT = 5.0
PREFIX = Struct("!I")
DOMAIN = b"SRSI synthetic multiprocess contribution v2\0"
FIELDS = {"version","session","round","message","sender","recipient","architecture","examples","length","tensors"}


class Refused(ValueError):
    """Protocol rejection with a fixed reason code."""


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def protected(header):
    return DOMAIN + canonical({k: v for k, v in header.items() if k != "signature"})


def prepare(mode, architecture, contract, session, round_id, client, arrays, signer=None):
    if mode not in MODES or (mode == "C2") != (signer is not None):
        raise ValueError("Fixed laboratory mode and matching signer required")
    start = perf_counter()
    payload = b"".join(arrays[t["name"]].astype(DTYPE,copy=False).tobytes() for t in contract["tensors"])
    h = {"version":2,"session":session,"round":round_id,"message":uuid4().hex,"sender":client,
         "recipient":"server","architecture":architecture,"examples":WEIGHTS[CLIENTS.index(client)],
         "length":len(payload),"tensors":[{k:v for k,v in t.items() if k != "kind"} for t in contract["tensors"]]}
    signing = digest = 0.0
    if mode == "C2":
        started = perf_counter()
        h["digest"] = sha256(payload).hexdigest()
        digest = perf_counter()-started
        message = protected(h)
        started = perf_counter()
        h["signature"] = signer.sign(message).hex()
        signing = perf_counter()-started
    header = canonical(h)
    check_sizes(len(header),len(payload),len(h["tensors"]))
    return PREFIX.pack(len(header))+header+payload, {
        "serialization":perf_counter()-start-signing-digest, "signature":signing, "digest_generation":digest,
        "header_bytes":len(header),"frame_bytes":PREFIX.size+len(header)+len(payload),"logical_bytes":len(payload),
    }


def check_sizes(header_size, payload_size, tensor_count):
    if not (1 <= header_size <= MAX_HEADER and 1 <= payload_size <= MAX_PAYLOAD and 1 <= tensor_count <= MAX_TENSORS):
        raise Refused("size_limit")


def parse(raw, mode, architecture, contract):
    if not 1 <= len(raw) <= MAX_HEADER:
        raise Refused("size_limit")
    try:
        h = json.loads(raw.decode("ascii"))
        fields = FIELDS | ({"digest", "signature"} if mode == "C2" else set())
        if not isinstance(h,dict) or set(h) != fields or canonical(h) != raw:
            raise Refused("header")
    except Refused:
        raise
    except (ValueError, RecursionError):
        raise Refused("header") from None
    if h["version"] != 2 or type(h["version"]) is not int or type(h["round"]) is not int or not 1 <= h["round"] <= 1024:
        raise Refused("protocol")
    if type(h["examples"]) is not int or type(h["length"]) is not int or not isinstance(h["tensors"],list):
        raise Refused("header")
    check_sizes(len(raw),h["length"],len(h["tensors"]))
    tokens = [("session",32),("message",32)]
    if mode == "C2":
        tokens += [("digest",64),("signature",128)]
    for name,length in tokens:
        if not isinstance(h[name],str) or not re.fullmatch(f"[0-9a-f]{{{length}}}",h[name]):
            raise Refused("header")
    expected = [{k:v for k,v in t.items() if k != "kind"} for t in contract["tensors"]]
    if (h["architecture"] != architecture or canonical(h["tensors"]) != canonical(expected)
            or h["length"] != contract["logical_bytes"]):
        raise Refused("contract")
    if h["sender"] not in CLIENTS or h["recipient"] != "server":
        raise Refused("identity")
    return h


def authenticate(h, payload, signer):
    if not compare_digest(h["digest"], sha256(payload).hexdigest()):
        raise Refused("digest")
    try:
        signer.verify(bytes.fromhex(h["signature"]),protected(h))
    except InvalidSignature:
        raise Refused("signature") from None


def decode(contract,payload):
    result = {}
    offset = 0
    for t in contract["tensors"]:
        count = prod(t["shape"])
        array = np.frombuffer(payload, dtype=DTYPE, offset=offset, count=count)
        result[t["name"]] = array.reshape(t["shape"]).copy()
        offset += array.nbytes
    return result


class CountedStream:
    """Count octets accepted by sendall or delivered by recv on this socket."""

    def __init__(self, raw):
        self.raw = raw
        self.tx = self.rx = 0
        self.end = monotonic()+TIMEOUT

    def _deadline(self):
        remaining = self.end - monotonic()
        if remaining <= 0:
            raise TimeoutError("connection deadline")
        self.raw.settimeout(remaining)

    def send(self,data):
        self._deadline()
        self.raw.sendall(data)
        self.tx += len(data)

    def recv(self,n):
        self._deadline()
        block = self.raw.recv(n)
        self.rx += len(block)
        return block


class TlsStream:
    """Expose the SSLObject application stream over a counted TCP stream."""

    def __init__(self, transport, context, *, server):
        if (context.verify_mode != ssl.CERT_REQUIRED or context.minimum_version != ssl.TLSVersion.TLSv1_3
                or context.maximum_version != ssl.TLSVersion.TLSv1_3 or (not server and not context.check_hostname)):
            raise ValueError("Fixed mutual TLS 1.3 context required")
        self.transport = transport
        self.incoming, self.outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        self.ssl = context.wrap_bio(self.incoming,self.outgoing,server_side=server,
                                    server_hostname=None if server else HOST)

    def _flush(self):
        while self.outgoing.pending:
            self.transport.send(self.outgoing.read())

    def _call(self, fn, *args):
        while True:
            try:
                result = fn(*args)
            except ssl.SSLWantReadError:
                self._flush()
                block = self.transport.recv(65536)
                if not block:
                    raise EOFError("TLS stream closed")
                self.incoming.write(block)
            except ssl.SSLWantWriteError:
                self._flush()
            else:
                self._flush()
                return result

    def handshake(self):
        self._call(self.ssl.do_handshake)

    def send(self,data):
        view = memoryview(data)
        while view:
            view = view[self._call(self.ssl.write,view):]

    def recv(self,n):
        return self._call(self.ssl.read,n)

    def finish(self):
        self._call(self.ssl.unwrap)

    def fingerprint(self):
        return sha256(self.ssl.getpeercert(binary_form=True)).hexdigest()


def read_exact(stream,n):
    result = bytearray()
    while len(result) < n:
        chunk = stream.recv(n-len(result))
        if not chunk:
            raise EOFError("incomplete frame")
        result.extend(chunk)
    return bytes(result)


def connect(port):
    return socket.create_connection((HOST,port),timeout=TIMEOUT)
