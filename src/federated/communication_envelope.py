"""Bounded deterministic wire representation for synthetic contributions."""

from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
import json
from math import prod
import re
from struct import Struct
from time import perf_counter
from uuid import uuid4

from cryptography.exceptions import InvalidSignature
import numpy as np
import torch

from src.federated.contribution_validation import Contribution


VERSION = 1
MAX_HEADER = 4096
MAX_PAYLOAD = 32768
MAX_TENSORS = 16
MAX_ROUNDS = 1024
PREFIX = Struct("!I")
DOMAIN = b"SRSI synthetic contribution v1\x00"
DTYPES = {"f32": (np.dtype("<f4"), torch.float32), "f64": (np.dtype("<f8"), torch.float64)}
FIELDS = {"version", "session", "round", "sender", "recipient", "architecture", "examples",
          "tensors", "length", "message", "digest", "signature"}


class Rejected(ValueError):
    """Stable local reason code for an invalid message."""


@dataclass(frozen=True)
class Encoded:
    wire: bytes
    logical_bytes: int
    signature_seconds: float


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def validate_header(header):
    if not isinstance(header, dict) or set(header) != FIELDS:
        raise Rejected("malformed_header")
    if type(header["version"]) is not int or header["version"] != VERSION:
        raise Rejected("protocol_version")
    for field in ("round", "examples", "length"):
        if type(header[field]) is not int or header[field] < 1:
            raise Rejected("malformed_header")
    if header["round"] > MAX_ROUNDS or header["examples"] > 2**31 - 1 or header["length"] > MAX_PAYLOAD:
        raise Rejected("size_limit")
    for field in ("sender", "recipient", "architecture"):
        if not isinstance(header[field], str) or re.fullmatch(r"[A-Za-z0-9._-]{1,48}", header[field]) is None:
            raise Rejected("malformed_header")
    for field, size in (("session", 32), ("message", 32), ("digest", 64), ("signature", 128)):
        if not isinstance(header[field], str) or re.fullmatch(f"[0-9a-f]{{{size}}}", header[field]) is None:
            raise Rejected("malformed_header")
    entries = header["tensors"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_TENSORS:
        raise Rejected("tensor_metadata")
    total = 0
    names = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"name", "shape", "dtype"}:
            raise Rejected("tensor_metadata")
        name, shape, dtype = entry["name"], entry["shape"], entry["dtype"]
        if (not isinstance(name, str) or re.fullmatch(r"[A-Za-z0-9._-]{1,64}", name) is None or name in names
                or not isinstance(dtype, str) or dtype not in DTYPES
                or not isinstance(shape, list) or len(shape) > 4
                or any(type(d) is not int or not 1 <= d <= MAX_PAYLOAD for d in shape)):
            raise Rejected("tensor_metadata")
        names.add(name)
        total += prod(shape) * DTYPES[dtype][0].itemsize
        if total > MAX_PAYLOAD:
            raise Rejected("size_limit")
    if total != header["length"]:
        raise Rejected("payload_length")


def signing_bytes(header):
    return DOMAIN + canonical({key: value for key, value in header.items() if key != "signature"})


def parse_header(data):
    if not 1 <= len(data) <= MAX_HEADER:
        raise Rejected("size_limit")
    try:
        header = json.loads(data.decode("ascii"))
        validate_header(header)
        if canonical(header) != data:
            raise Rejected("noncanonical_header")
    except Rejected:
        raise
    except (ValueError, RecursionError):
        raise Rejected("malformed_header") from None
    return header


def encode(contribution, session, recipient, signing_key, *, message=None):
    entries, chunks = [], []
    total = 0
    if not 1 <= len(contribution.tensors) <= MAX_TENSORS:
        raise Rejected("tensor_metadata")
    for name, tensor in contribution.tensors.items():
        tags = [key for key, (_, kind) in DTYPES.items() if kind == tensor.dtype]
        if not tags or tensor.device.type != "cpu" or tensor.layout != torch.strided:
            raise Rejected("tensor_metadata")
        dtype = tags[0]
        total += tensor.numel() * DTYPES[dtype][0].itemsize
        if total > MAX_PAYLOAD:
            raise Rejected("size_limit")
        entries.append({"name": name, "shape": list(tensor.shape), "dtype": dtype})
        chunks.append(tensor.detach().numpy().astype(DTYPES[dtype][0], copy=False).tobytes(order="C"))
    payload = b"".join(chunks)
    header = {
        "version": VERSION, "session": session, "round": contribution.round_id,
        "sender": contribution.client_id, "recipient": recipient, "architecture": contribution.architecture,
        "examples": contribution.num_examples, "tensors": entries, "length": len(payload),
        "message": uuid4().hex if message is None else message, "digest": sha256(payload).hexdigest(), "signature": "0"*128,
    }
    validate_header(header)
    protected = signing_bytes(header)
    start = perf_counter()
    header["signature"] = signing_key.sign(protected).hex()
    sign_time = perf_counter() - start
    packed = canonical(header)
    if len(packed) > MAX_HEADER:
        raise Rejected("size_limit")
    return Encoded(PREFIX.pack(len(packed)) + packed + payload, len(payload), sign_time)


def verify(header, payload, public_key):
    if len(payload) != header["length"]:
        raise Rejected("payload_length")
    if not compare_digest(header["digest"], sha256(payload).hexdigest()):
        raise Rejected("content_digest")
    try:
        public_key.verify(bytes.fromhex(header["signature"]), signing_bytes(header))
    except InvalidSignature:
        raise Rejected("signature") from None


def decode_contribution(header, payload):
    tensors = {}
    offset = 0
    for entry in header["tensors"]:
        dtype, _ = DTYPES[entry["dtype"]]
        shape = entry["shape"]
        count = prod(shape)
        array = np.frombuffer(payload, dtype=dtype, count=count, offset=offset)
        tensors[entry["name"]] = torch.from_numpy(array.astype(dtype.newbyteorder("="), copy=True).reshape(shape))
        offset += count * dtype.itemsize
    return Contribution(header["sender"], header["round"], header["architecture"], tensors, header["examples"])
