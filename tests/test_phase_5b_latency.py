import io
import json
import os
import socket
import zipfile

import pytest

from src.evaluation import phase_5b_latency as lab
from src.evaluation import phase_5b_analysis as analysis
from src.evaluation.historical_integrity import PHASE_5A_POLICY, phase_5a_artifact

C = json.loads(lab.CONFIG.read_bytes())
OUT = lab.ROOT / "results/security/phase-5b-latency-v1"
PHASE5A = "results/security/phase-5a-evidence-v1"

def verify_artifacts(read, path):
    manifest = json.loads(read(f"{path}/manifest.json"))
    for name, value in manifest["artifacts_sha256"].items():
        assert lab.sha256(read(f"{path}/{name}")).hexdigest() == value, name

def test_full_byte_hashes_of_phase5a_local_artifacts_and_raw_zip(tmp_path):
    aliases = json.loads((lab.ROOT / PHASE_5A_POLICY).read_bytes())["canonical_artifacts"]
    read = lambda name: phase_5a_artifact(lab.ROOT, name.removeprefix(PHASE5A + "/"), aliases)
    verify_artifacts(read, PHASE5A)
    review = os.environ.get("SRSI_PHASE5A_REVIEW_ZIP")
    if review:
        with zipfile.ZipFile(review) as archive:
            verify_artifacts(archive.read, PHASE5A)
    stored = lab.ROOT / PHASE5A
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        manifest = json.loads((stored / "manifest.json").read_bytes())
        for name in sorted(set(manifest["artifacts_sha256"]) | {"manifest.json"}):
            archive.writestr(f"{PHASE5A}/{name}", read(f"{PHASE5A}/{name}"))
    with zipfile.ZipFile(buffer) as archive:
        verify_artifacts(archive.read, PHASE5A)
        name = f"{PHASE5A}/README.md"
        altered = archive.read(name).replace(b"\n", b"\r\n")
        assert altered != archive.read(name)
        with pytest.raises(AssertionError, match="README.md"):
            verify_artifacts(lambda n: altered if n == name else archive.read(n), PHASE5A)

def test_plan_has_fixed_order_and_balanced_blocks():
    plan = lab.make_plan(C)
    assert plan == lab.make_plan(C)
    for stage, count in (("1", 12), ("2", 8)):
        rows = plan[stage]
        assert [r["order"] for r in rows] == list(range(1, count*5+1))
        blocks = [[tuple(r[h] for h in analysis.DIMENSIONS) for r in rows if r["block"]==n]
                  for n in range(1, 6)]
        assert all(len(set(b)) == count and set(b) == set(blocks[0]) for b in blocks)
        assert blocks[0] != blocks[1]
    assert all(r["transport"]=="mtls" and r["clients"]==5 for r in plan["2"])

@pytest.mark.parametrize("size", C["payload_bytes"])
def test_payload_and_oracle(size):
    frame = lab.pack(size, 1, 3, 0)
    assert len(frame) == size + lab.HEADER.size
    assert frame == lab.pack(size, 1, 3, 0)
    lab.oracle(frame, size, 1, 3, 0)
    with pytest.raises(ValueError):
        lab.oracle(frame, size, 1, 4, 0)

def test_per_socket_options_leave_system_defaults_alone():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
        for option in (False, True):
            effective = lab.configure_socket(raw, C, option)
            assert effective["nodelay"] == int(option)
            assert effective["send_buffer_bytes"] == raw.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF)
            assert effective["receive_buffer_bytes"] == raw.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)

def test_records_accept_arbitrary_read_boundaries():
    records = lab.Records()
    wire = b"\x16\x03\x03\x00\x03abc\x17\x03\x03\x00\x04defg"
    for octet in wire:
        records.feed(bytes([octet]))
    assert records.summary() == {"count":2,"bytes":len(wire),"outer_types":{"22":1,"23":1}}
    records.feed(wire[:2])
    with pytest.raises(ValueError, match="Incomplete"):
        records.summary()

def test_flow_is_correlated_bidirectionally():
    case = lab.make_plan(C)["1"][0]
    case = {**case,"transport":"tcp"}
    size = case["payload_bytes"] + lab.HEADER.size
    client = dict(tx=size,rx=1,nodelay=0,app_writes=1)
    server = dict(tx=1,rx=size,nodelay=0)
    lab.validate_exchange(C, case, [dict(client=client, server=server)])
    with pytest.raises(ValueError, match="Direction"):
        lab.validate_exchange(C, case, [dict(client=client,server={**server,"rx":size-1})])

def primary(values):
    return [dict(block=n, smaller=15492, larger=36100, transport="mtls", clients=5,
                 latency_difference_ms=value)
            for n,value in enumerate(values,1)]

def test_gate_is_strict_blockwise():
    assert lab.reproduction(primary([11,12,13,14,.5]),C)["reproduced"]
    assert not lab.reproduction(primary([11,12,13,10,.5]),C)["reproduced"]
    assert not lab.reproduction(primary([11,12,13,14,-.5]),C)["reproduced"]
    with pytest.raises(ValueError):
        lab.reproduction(primary([11,12,13,14]),C)

def test_association_requires_reception_to_move():
    rows = []
    for block in range(1,6):
        for writes in (1,2):
            for flag in (False, True):
                rows.append(dict(block=block,writes=writes,nodelay=flag,
                                 latency_difference_ms=2 if flag else 20,
                                 receive_difference_ms=(1 if flag and writes == 1 else 19)))
    verdict = {r["factor"]:r["supported"] for r in lab.associations(rows,C)}
    assert verdict["nodelay_one_write"]
    assert not verdict["nodelay_two_writes"]

@pytest.mark.parametrize("qualifies", [False, True])
def test_stage_two_remains_conditional(tmp_path, monkeypatch, qualifies):
    monkeypatch.setattr(lab,"runtime",lambda:{"device":"CPU"})
    monkeypatch.setattr(lab,"session",lambda *a, **k:None)
    calls = []
    monkeypatch.setattr(lab,"run_stage",lambda c,root,cases:calls.append(cases[0]["stage"]) or [])
    monkeypatch.setattr(lab,"reproduction",lambda pairs,c:{"reproduced":qualifies})
    monkeypatch.setattr(lab,"associations",lambda pairs,c:[])
    lab.execute(C,tmp_path/"run")
    assert calls == ([1,2] if qualifies else [1])
    analysis.verify_pre_run(tmp_path/"run")

def test_failure_suspends_without_overwriting_completed_sessions(tmp_path, monkeypatch):
    attempted = []
    def fail(c, case, path):
        attempted.append(case["order"])
        if case["order"] == 2:
            lab.write_json(path.with_suffix(".failure.json"),{"exception":"TimeoutError"})
            raise TimeoutError("validation fixture")
        lab.write_json(path, {"prior":True})
    monkeypatch.setattr(lab,"session",fail)
    monkeypatch.setattr(lab,"summarize",lambda row:row)
    cases = lab.make_plan(C)["1"][:3]
    with pytest.raises(TimeoutError):
        lab.run_stage(C,tmp_path,cases)
    assert attempted == [1,2]
    former = (tmp_path/"stage-1/001.json").read_bytes()
    with pytest.raises(FileExistsError):
        lab.run_stage(C,tmp_path,cases)
    assert former == (tmp_path/"stage-1/001.json").read_bytes()
    assert (tmp_path/"stage-1/002.failure.json").is_file()

@pytest.mark.skipif(not (OUT/"manifest.json").is_file(), reason="Archived measurements not installed")
def test_archived_measurements_and_manifests():
    verify_artifacts(lambda name:(lab.ROOT/name).read_bytes(), OUT.relative_to(lab.ROOT).as_posix())
    plan = json.loads((OUT/"plan.json").read_bytes())
    status = json.loads((OUT/"run-status.json").read_bytes())
    assert plan == lab.make_plan(C)
    analysis.verify_pre_run(OUT)
    stage1 = analysis.measure(OUT/"stage-1",plan["1"],C)
    assert len(stage1) == 60 and sum(r["contributions"] for r in stage1) == 3600
    assert next(iter(stage1))["measured_rounds"] == 20
    first = json.loads((OUT/"stage-1/001.json").read_bytes())
    throughput = len(first["contributions"]) / sum(r["active_s"] for r in first["rounds"])
    assert stage1[0]["throughput_contrib_s"] == pytest.approx(throughput)
    assert lab.reproduction(lab.gap_rows(stage1),C)["reproduced"] == bool(status["stage_2"])
    if status["stage_2"]:
        stage2 = analysis.measure(OUT/"stage-2",plan["2"],C)
        assert len(stage2) == 40 and sum(r["contributions"] for r in stage2) == 4000
    for p in OUT.rglob("*.json"):
        data = p.read_bytes()
        assert b"PRIVATE KEY-----" not in data and b"CLIENT_RANDOM " not in data

