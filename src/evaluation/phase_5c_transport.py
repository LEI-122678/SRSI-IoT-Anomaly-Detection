"""Authenticated loopback adapter for the Flower message boundary."""
from hashlib import sha256
from hmac import compare_digest
import socket
import ssl
from struct import Struct
from time import monotonic, perf_counter
from uuid import uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from src.evaluation.communication_lab.trust import context
from src.evaluation.communication_lab.wire import CountedStream, HOST, TIMEOUT, TlsStream, read_exact
from src.evaluation.secagg_conformance import transport as flower
from src.federated.communication_identity import Authority

STAGES = tuple(flower.Stage.all())
CLOSE = len(STAGES)
ROUND = 1
VERSION = 1
ZERO = bytes(16)
HEADER = Struct("!B16sIBBB16s16sI32s")
SIGNATURE_BYTES = 64
LIMIT = flower.MAX_MESSAGE_BYTES
PUBLIC_WEIGHTS = (8,12,16,20,24)
DOMAIN = b"SRSI phase-5c signed Flower frame v1\0"

class Refused(ValueError):
    """Fixed rejection codes appropriate for diagnostic summaries."""

def credentials():
    authority = Authority()
    root = authority.certificate.public_bytes(serialization.Encoding.DER)
    leaves = {n:authority.issue("server" if n == 0 else f"client-{n}", server=n==0)
              for n in (0,*flower.NODES)}

    def own(leaf):
        return {"root":root,"own":{
            "tls_certificate":leaf.certificate.public_bytes(serialization.Encoding.DER),
            "tls_private":leaf.tls_key.private_bytes(serialization.Encoding.DER,
                serialization.PrivateFormat.PKCS8,serialization.NoEncryption())},
            "signing":leaf.signing_key.private_bytes_raw()}

    peers = {n:(leaf.fingerprint,leaf.signing_key.public_key().public_bytes_raw())
             for n,leaf in leaves.items()}
    server = {**own(leaves[0]),"peers":{n:peers[n] for n in flower.NODES}}
    clients = {n:{**own(leaves[n]),"peers":{0:peers[0]}} for n in flower.NODES}
    return server, clients

def encode(session, sender, recipient, stage, reply, body, signing):
    if len(body) > LIMIT or (stage == CLOSE) != (not body):
        raise Refused("size")
    token = uuid4().bytes
    started = perf_counter()
    meta = HEADER.pack(VERSION,session,ROUND,stage,sender,recipient,token,reply,len(body),sha256(body).digest())
    digest_s = perf_counter()-started
    started = perf_counter()
    signature = signing.sign(DOMAIN+meta)
    return meta+signature+body, token, perf_counter()-started, digest_s

def authenticate(meta, signature, session, sender, recipient, stages, reply, seen, key):
    version, sid, rnd, stage, src, dst, token, reply_to, size, content = HEADER.unpack(meta)
    if version != VERSION or sid != session or rnd != ROUND:
        raise Refused("context")
    if src != sender or dst != recipient:
        raise Refused("identity")
    if stage not in stages:
        raise Refused("stage")
    if reply_to != reply or token == ZERO:
        raise Refused("correlation")
    if size > LIMIT or (stage == CLOSE) != (not size):
        raise Refused("size")
    if token in seen:
        raise Refused("repeat")
    try:
        key.verify(signature,DOMAIN+meta)
    except InvalidSignature:
        raise Refused("signature") from None
    return stage, token, size, content

def validate_body(body, expected):
    if not compare_digest(sha256(body).digest(),expected):
        raise Refused("digest")

def public_message(body, sender, recipient, stage, response):
    try:
        message = flower.unpack(body)
    except (ValueError,TypeError) as error:
        raise Refused("protobuf") from error
    meta = message.metadata
    if ((meta.src_node_id,meta.dst_node_id,meta.run_id,meta.group_id,meta.message_type)
            != (sender,recipient,1,str(ROUND),"train") or message.has_error()):
        raise Refused("metadata")
    records = message.content.config_records
    if flower.RECORD_KEY_CONFIGS not in records:
        raise Refused("record")
    record = records[flower.RECORD_KEY_CONFIGS]
    if response:
        arrays = message.content.array_records
        if any(arrays.values()):
            raise Refused("individual_records")
        # Flower 1.44 clears the FitRes array contents but preserves its empty
        # placeholder and the public weight/status during masked collection.
        metrics = message.content.metric_records
        if stage == 2:
            if set(arrays)!={"fitres.parameters"} or set(metrics)!={"fitres.num_examples"}:
                raise Refused("fitres_metadata")
            fit = flower.compat.recorddict_to_fitres(message.content,keep_input=True)
            if (fit.num_examples!=PUBLIC_WEIGHTS[sender-1] or fit.metrics or fit.parameters.tensors
                    or fit.status.code!=flower.Code.OK):
                raise Refused("fitres_metadata")
        elif arrays or metrics:
            raise Refused("individual_records")
    elif record.get(flower.Key.STAGE) != STAGES[stage]:
        raise Refused("flower_stage")
    return message

def socket_option(raw):
    raw.settimeout(TIMEOUT)
    raw.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    if raw.getsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY)!=1:
        raise Refused("nodelay")

class Channel:
    def __init__(self, raw, tls, session, own, bundle, server):
        self.raw = raw
        self.counted = CountedStream(raw)
        self.stream = TlsStream(self.counted,tls,server=server)
        started = perf_counter()
        self.stream.handshake()
        self.handshake_s = perf_counter()-started
        if self.stream.ssl.version()!="TLSv1.3":
            raise Refused("tls")
        pin = self.stream.fingerprint()
        peers = [(n,key) for n,(fingerprint,key) in bundle["peers"].items() if fingerprint==pin]
        if len(peers)!=1:
            raise Refused("certificate")
        self.peer, key = peers[0]
        if not server and self.peer!=0:
            raise Refused("peer")
        self.key = Ed25519PublicKey.from_public_bytes(key)
        self.signing = Ed25519PrivateKey.from_private_bytes(bundle["signing"])
        self.own = own
        self.session = session
        self.seen = set()
        self.sent = []
        self.received = []

    def reset_deadline(self):
        self.counted.end = monotonic()+TIMEOUT

    def send(self, stage, body, reply=ZERO):
        self.reset_deadline()
        data, token, seconds, digest_s = encode(self.session,self.own,self.peer,stage,reply,body,self.signing)
        before = self.counted.tx
        self.stream.send(data)
        self.sent.append(dict(stage=stage,protobuf=len(body),frame=len(data),
                              flow=self.counted.tx-before,sign_s=seconds,digest_s=digest_s))
        return token

    def receive(self, stages, reply=ZERO):
        self.reset_deadline()
        before = self.counted.rx
        meta = read_exact(self.stream,HEADER.size)
        signature = read_exact(self.stream,SIGNATURE_BYTES)
        started = perf_counter()
        stage, token, size, digest = authenticate(meta,signature,self.session,self.peer,self.own,
                                                   stages,reply,self.seen,self.key)
        seconds = perf_counter()-started
        body = read_exact(self.stream,size)
        started = perf_counter()
        validate_body(body,digest)
        digest_s = perf_counter()-started
        message = None if stage==CLOSE else public_message(body,self.peer,self.own,stage,self.own==0)
        # One reader per authenticated connection. Commit the token only after all checks.
        self.seen.add(token)
        self.received.append(dict(stage=stage,protobuf=size,frame=HEADER.size+SIGNATURE_BYTES+size,
                                  flow=self.counted.rx-before,verify_s=seconds,digest_s=digest_s))
        return stage,token,message

    def finish(self):
        self.reset_deadline()
        self.stream.finish()

    def meters(self):
        return dict(sent=self.sent,received=self.received,tx=self.counted.tx,rx=self.counted.rx,
                    handshake_s=self.handshake_s,nodelay=True)

def tls_for(bundle, node):
    return context(bundle,"server" if node==0 else f"client-{node}")

