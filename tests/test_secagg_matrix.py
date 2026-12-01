from collections import Counter
import json

import pytest

from src.evaluation.secagg_conformance import reference
from src.evaluation.secagg_matrix import analysis, protocol, runner


def test_frozen_plan_has_54_sequential_pairs():
    p = protocol.plan()
    design = protocol.cases(p,"matrix")
    assert len(design)==54 and Counter(c["method"] for c in design)=={"fedavg":27,"secaggplus":27}
    keys = [(r["model"],r["scenario"],r["seed"],r["method"]) for r in design]
    assert len(set(keys))==54
    assert {n for n in Counter((a,s,d) for a,s,d,_ in keys).values()}=={2}
    assert design==protocol.cases(p,"matrix")


@pytest.mark.parametrize("scenario,uploaded,final",[("D0",5,5),("D1",3,3),("D2",5,3)])
def test_oracle_and_contributor_pairs(scenario,uploaded,final):
    p = protocol.plan()
    tensors = reference.contracts()["gru"]["tensors"]
    runs = [r for r in protocol.cases(p,"matrix") if r["model"]=="gru" and r["scenario"]==scenario and r["seed"]==42]
    out = [reference.oracle(tensors,{**p["numeric"],"seed":r["seed"]},r)[0] for r in runs]
    assert out[0]==out[1]
    assert len(out[0]["uploaded_ids"])==uploaded and len(out[0]["unmask_survivor_ids"])==final
    assert out[0]["clipped_coordinates"]==0 and out[0]["clipping_max_abs_bias"]==0


@pytest.mark.parametrize("method",["fedavg","secaggplus"])
def test_worker_boundaries_meters_and_joins(method):
    p = protocol.plan()
    c = next(r for r in protocol.cases(p,"pilot") if r["method"]==method and r["scenario"]=="D2")
    row = runner.session(reference.contracts(),p,c)
    assert row["accepted"] and row["process_count"]==6 and row["workers_joined"]
    assert row["memory"]["all_workers_samples"]>=1 and "auditor" in row["memory"]["rss_ready_bytes"]
    assert row["uploaded"]==5 and row["unmask_survivors"]==(3 if method=="secaggplus" else None)
    if method=="secaggplus":
        assert row["error_vs_clipped_reference"]["max_abs"]<=row["oracle"]["rounding_tolerance"]
        assert sum(s["plaintext_array_records"] for s in row["stages"])==0
    else:
        assert row["error_vs_weighted_fedavg"]["max_abs"]<2e-6
        assert len(row["stages"])==1 and row["stages"][0]["plaintext_array_records"]==5
    assert row["protobuf_total"]==row["protobuf_to_workers"]+row["protobuf_from_workers"]
    for s in row["stages"]:
        assert s["protobuf_from_workers"]==sum(v["protobuf_from_worker"] for v in s["participants"].values())
    serialized = json.dumps(row)
    for prohibited in ('"aggregate":','"masked_params":','"shares":','PRIVATE KEY'):
        assert prohibited not in serialized


@pytest.mark.parametrize("index,stage",[(0,"collect_masked_vectors"),(1,"unmask")])
def test_controlled_threshold_refusal(index,stage):
    p = protocol.plan()
    row = runner.session(reference.contracts(),p,protocol.cases(p,"complement")[index])
    assert not row["accepted"] and row["abort_stage"]==stage
    assert row["server_state_unchanged"] and row["workers_joined"]
    assert row["error_vs_weighted_fedavg"] is None


def test_statistics_use_sample_dispersion():
    assert analysis.stats([2,4,6])=={"n":3,"mean":4,"sd":2,"median":4,"min":2,"max":6}


def test_pilot_rejects_an_existing_output_before_any_work(tmp_path,monkeypatch):
    def fail(*args):
        pytest.fail("No processes should be spawned")
    monkeypatch.setattr(runner,"session",fail)
    with pytest.raises(FileExistsError):
        runner.run(tmp_path,"pilot")
