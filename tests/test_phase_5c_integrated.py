import io
import json
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

pytest.importorskip("flwr")
from src.evaluation import phase_5c_integrated as lab
from src.evaluation import phase_5c_transport as net

RESULTS = lab.ROOT/"results/security/phase-5c-secagg-v1"

def request(stage=0, client=1):
    f = net.flower
    f.TaskIdentity.run_id = 1
    f.TaskIdentity.task_id = 1
    f.TaskIdentity.node_id = 0
    content = f.RecordDict({f.RECORD_KEY_CONFIGS:f.ConfigRecord({f.Key.STAGE:net.STAGES[stage]})})
    return f.Message(content=content,dst_node_id=client,message_type="train",group_id="1")

def split(packet):
    head = net.HEADER.size
    return packet[:head],packet[head:head+net.SIGNATURE_BYTES]

def test_design_and_parameters():
    c = lab.config()
    plan = lab.design(c)
    assert len(plan["pilot"])==1 and len(plan["matrix"])==9 and len(plan["conformance"])==2
    assert {(p["model"],p["scenario"]) for p in plan["matrix"]}=={
        (m,s) for m in c["models"] for s in ("D0","D1","D2")}
    assert {n:lab.metadata()[n]["parameters"] for n in c["models"]}=={
        "gru":3873,"lstm":5153,"transformer":9025}
    assert (c["numerical"]["shares"],c["numerical"]["threshold"]) == (5,3)

def test_credentials_are_scoped_and_distinct():
    server, clients = net.credentials()
    assert set(server["peers"]) == set(clients)
    assert all(set(bundle["peers"])=={0} for bundle in clients.values())
    assert len({bundle["signing"] for bundle in [server,*clients.values()]})==6
    assert len({bundle["own"]["tls_private"] for bundle in [server,*clients.values()]})==6
    for node,bundle in clients.items():
        server_pub = Ed25519PrivateKey.from_private_bytes(server["signing"]).public_key().public_bytes_raw()
        own_pub = Ed25519PrivateKey.from_private_bytes(bundle["signing"]).public_key().public_bytes_raw()
        assert bundle["peers"][0][1] == server_pub
        assert server["peers"][node][1] == own_pub

@pytest.mark.parametrize("reason",["context","identity","stage","correlation","signature","repeat"])
def test_envelope_rejects_mismatches_without_state_update(reason):
    private = Ed25519PrivateKey.generate()
    sid = uuid4().bytes
    packet,token,*_ = net.encode(sid,0,1,0,net.ZERO,b"fixture",private)
    meta,sig = split(packet)
    current = {token} if reason=="repeat" else set()
    original = current.copy()
    if reason=="signature":
        sig=Ed25519PrivateKey.generate().sign(net.DOMAIN+meta)
    with pytest.raises(net.Refused,match=reason):
        net.authenticate(meta,sig,uuid4().bytes if reason=="context" else sid,
                         2 if reason=="identity" else 0,1,(1,) if reason=="stage" else (0,),
                         uuid4().bytes if reason=="correlation" else net.ZERO,current,private.public_key())
    assert current == original

@pytest.mark.parametrize("body,stage",[(b"x"*(net.LIMIT+1),0),(b"",0),(b"x",net.CLOSE)])
def test_explicit_bounds(body,stage):
    with pytest.raises(net.Refused,match="size"):
        net.encode(uuid4().bytes,0,1,stage,net.ZERO,body,Ed25519PrivateKey.generate())

def test_receiver_commits_only_valid_message():
    private = Ed25519PrivateKey.generate()
    sid = uuid4().bytes
    original = net.flower.pack(request())
    packet,token,*_ = net.encode(sid,0,1,0,net.ZERO,original,private)
    channel = net.Channel.__new__(net.Channel)
    channel.session,channel.peer,channel.own = sid,0,1
    channel.key,channel.seen,channel.received = private.public_key(),set(),[]
    channel.counted = type("Count",(),{"rx":0})()

    def install(data):
        channel.stream = io.BytesIO(data)
        channel.stream.recv = channel.stream.read

    install(packet[:-1]+bytes([packet[-1]^1]))
    with pytest.raises(net.Refused,match="digest"):
        channel.receive((0,))
    assert not channel.seen
    install(packet)
    assert channel.receive((0,))[:2] == (0,token)
    install(packet)
    with pytest.raises(net.Refused,match="repeat"):
        channel.receive((0,))
    assert channel.seen=={token}

def test_public_metadata_rejects_wrong_stage_or_recipient():
    raw = net.flower.pack(request())
    assert net.public_message(raw,0,1,0,False).metadata.dst_node_id==1
    with pytest.raises(net.Refused,match="flower_stage"):
        net.public_message(raw,0,1,1,False)
    with pytest.raises(net.Refused,match="metadata"):
        net.public_message(raw,0,2,0,False)

def test_only_empty_fitres_placeholder_and_public_weight_are_accepted():
    f = net.flower
    np = lab.np
    req = request(2)
    fit = f.FitRes(f.Status(f.Code.OK,""),f.ndarrays_to_parameters([np.ones(2,dtype=np.float32)]),8,{})
    records = f.compat.fitres_to_recorddict(fit,keep_input=False)
    records.config_records[f.RECORD_KEY_CONFIGS]=f.ConfigRecord({})
    msg = f.Message(records,reply_to=req)
    with pytest.raises(net.Refused,match="individual_records"):
        net.public_message(f.pack(msg),1,0,2,True)
    records.array_records["fitres.parameters"].clear()
    assert net.public_message(f.pack(msg),1,0,2,True).metadata.src_node_id==1
    records.metric_records["fitres.num_examples"]["num_examples"]=12
    with pytest.raises(net.Refused,match="fitres_metadata"):
        net.public_message(f.pack(msg),1,0,2,True)

@pytest.mark.skipif(not (RESULTS/"manifest.json").is_file(),reason="Archived integrated sessions not installed")
def test_archived_integrated_oracle_and_conformance():
    read = lambda path:json.loads(path.read_bytes())
    manifest = read(RESULTS/"manifest.json")
    assert set(manifest["artifacts_sha256"])=={
        p.relative_to(RESULTS).as_posix() for p in RESULTS.rglob("*") if p.is_file()}-{"manifest.json"}
    for where, paths in ((RESULTS,manifest["artifacts_sha256"]),(lab.ROOT,manifest["source_sha256"])):
        assert all(lab.digest(where/n)==h for n,h in paths.items())
    sessions = [read(p) for p in sorted((RESULTS/"matrix").glob("*.json"))]
    assert len(sessions)==9 and sum(len(r["uploaded"]) for r in sessions)==39
    for row in sessions:
        assert row["oracle_verified"] and row["committed"]
        assert row["error_vs_clipped"]["max_abs"] <= row["tolerance"]
        assert len(row["final"]) == (5 if row["case"]["scenario"]=="D0" else 3)
        assert not any(row["worker_exits"].values())
        assert all(not st["plaintext_array_records"] for st in row["stages"])
        lab.recheck_flow({int(k):v for k,v in row["server_channels"].items()},
                         {int(k):v for k,v in row["client_metrics"].items()})
    refusals = [read(p) for p in sorted((RESULTS/"conformance").glob("*.json"))]
    assert len(refusals)==2 and all(r["state_unchanged"] and r["aggregate_projection"] is None
                                  and not any(r["worker_exits"].values()) for r in refusals)
    for p in RESULTS.rglob("*.json"):
        assert not any(marker in p.read_bytes() for marker in (b"PRIVATE KEY-----",b"CLIENT_RANDOM ",b'"tls_private"'))

