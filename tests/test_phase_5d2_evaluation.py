"""Audit the fixed design and recorded outputs without executing models."""
import os
from pathlib import Path
import tempfile

import numpy as np
import pytest

from src.evaluation import phase_5d2_analysis as a
from src.evaluation import phase_5d2_design as d
from src.evaluation.phase_5d2_inference import summarize

C = d.protocol()
ROOT = d.ROOT
SYNTH = ROOT/a.SYNTHETIC

def test_frozen_plan_reuses_pilots_and_covers_independent_clients():
    plan = d.learning_plan(C)
    assert len({d.identifier(r) for r in plan}) == 54
    assert [r["arm"] for r in plan[:2]] == ["local","central"]
    assert sum(r["arm"]=="local" for r in plan) == 45
    assert sum(r["arm"]=="central" for r in plan) == 9
    for model in C["models"]:
        for seed in C["seeds"]:
            rows = [r for r in plan if (r["model"],r["seed"])==(model,seed)]
            assert {r["client"] for r in rows if r["arm"]=="local"}==set(range(5))
            assert sum(r["arm"]=="central" for r in rows)==1

def test_inference_has_18_independent_ordered_cells():
    rows = d.inference_plan(C)
    assert rows == d.inference_plan(C)
    assert len({(r["model"],r["batch"],r["repetition"]) for r in rows})==18
    assert {r["repetition"] for r in rows}=={1,2,3}

def test_primary_period_and_first_minimum_exclude_initialization():
    rows = [{"round":i,"loss":v} for i,v in enumerate((.1,.4,.4,.5))]
    assert d.selected(rows)["round"]==1

def test_missing_precision_and_other_denominators():
    row = d.metrics(tn=2,fp=0,fn=3,tp=0,loss=.5)
    assert row["precision"] is None and row["denominators"]["precision"]==0
    assert row["recall"]==0 and row["denominators"]["recall"]==3
    assert row["f1"]==0
    empty = d.metrics(tn=0,fp=0,fn=0,tp=0,loss=0.)
    assert all(empty[k] is None for k in ("accuracy","f1","recall","fpr","precision"))

def test_macro_and_pairing_by_seed_with_clients_nested():
    rows = []
    for seed in C["seeds"]:
        for arm,count in (("local",5),("central",1),("fedavg",1)):
            for i in range(count):
                value = ((.2+i*.1) if i else None) if arm=="local" else (.75 if arm=="central" else .85)
                for endpoint in ("initial","final","selected"):
                    rows.append(dict(model="gru",seed=seed,arm=arm,client=i if arm=="local" else None,
                            endpoint=endpoint,round=1,**dict.fromkeys(d.METRICS,value)))
    macros,by_seed,summary = a.compare(rows)
    row = next(r for r in macros if r["arm"]=="local")
    assert row["n"]==4 and row["total"]==5 and row["mean"]==pytest.approx(.45)
    expected = next(r for r in summary if r["contrast"]=="fedavg-local")
    assert expected["n"]==3 and expected["mean"]==pytest.approx(.40)
    assert len(by_seed)==3*3*3*len(d.METRICS)

def test_epoch_exposures_and_residuals():
    assert d.budget(33,32,20)==dict(steps=40,examples=660,residual=1,exposures_per_window=20)
    assert sum(d.budget(n,32,20)["examples"] for n in (3413,3311,3076,3076,3075))==15951*20
    assert d.budget(15951,32,20)["steps"]==9980

def test_cpu_and_throughput_share_measured_boundary():
    got = summarize([1000]*100,32,60000,150000)
    assert got["cpu_one_core_percent"]==40.
    assert got["windows"]==3200
    assert got["median_batch_ms"]==got["p95_batch_ms"]==.001
    assert got["amortized_window_ms"]==pytest.approx(.15/3200)
    assert got["windows_per_second"]==pytest.approx(3200/.00015)

@pytest.mark.skipif(not (ROOT/"src/federated/experiment_data.py").is_file(),
                    reason="Historical data loader belongs to the repository, not the incremental ZIP")
def test_training_selection_and_reserved_rejection_without_data_load():
    from src.evaluation.phase_5d2_learning import indices_for
    from src.federated.experiment_data import ExperimentData,WindowSplit,validate_data,EVALUATION_IPS

    x = np.zeros((2,5,6),dtype=np.float32)
    y = np.array([0,1])
    other = WindowSplit(x,y,("192.0.2.2","192.0.2.2"))
    partitions = (np.array([0]),np.array([1]))
    train = WindowSplit(x,y,("192.0.2.1","192.0.2.3"))
    data = ExperimentData(train,other,partitions,{})
    validate_data(data,6,2)
    assert np.array_equal(indices_for(data,{"arm":"local","client":1}),np.array([1]))
    assert np.array_equal(indices_for(data,{"arm":"central","client":None}),np.array([0,1]))
    reserved_ip = next(iter(EVALUATION_IPS))
    reserved = WindowSplit(x,y,(reserved_ip,reserved_ip))
    with pytest.raises(ValueError,match="reserved"):
        validate_data(ExperimentData(reserved,other,partitions,{}),6,2)

@pytest.mark.skipif(not (SYNTH/"manifest.json").is_file(),reason="Benchmark not yet archived")
def test_archived_synthetic_results_and_manifest():
    result = a.read_synthetic(SYNTH)
    manifest = d.read(SYNTH/"manifest.json")
    assert len(result)==18
    assert set(manifest["artifacts_sha256"]) == {
        p.relative_to(SYNTH).as_posix() for p in SYNTH.rglob("*") if p.is_file()}-{"manifest.json"}
    for where, paths in ((ROOT,manifest["source_sha256"]),(SYNTH,manifest["artifacts_sha256"])):
        assert all(d.digest(where/n)==h for n,h in paths.items())
    assert all(r["rss_peak_above_before_bytes"]>=0 for r in result)

@pytest.mark.skipif(not os.environ.get("SRSI_5D2_PRIVATE_VERIFY"),
                    reason="Restricted verification requires an operator's local archive")
def test_private_reconciliation_and_preservation_without_model_access():
    path = Path(os.environ["SRSI_5D2_PRIVATE_VERIFY"])
    endpoints,costs,partitions = a.collect_private(path)
    assert sum(r["arm"]=="fedavg" for r in costs)==9
    assert len(endpoints)==63*3 and len(costs)==63 and len(partitions)==5
    manifest = d.read(path/"integrity.private.json")
    assert sum(n.endswith(".pt") for n in manifest)==108
    assert all(d.digest(path/n)==h for n,h in manifest.items())

def test_normal_sha_for_empty_artifact():
    with tempfile.TemporaryDirectory() as where:
        path = Path(where)/"empty"
        path.touch()
        assert d.digest(path)=="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

def test_packaged_manifest_excludes_private_material():
    path = ROOT/"REVIEW_SHA256.json"
    if not path.is_file():
        pytest.skip("Verified on the extracted review")
    for n,h in d.read(path).items():
        assert Path(n).suffix not in {".pt",".npz",".npy"}
        assert not {"data",".git",".venv","academic","pilot-internal"}&set(Path(n).parts)
        assert d.digest(ROOT/n)==h

