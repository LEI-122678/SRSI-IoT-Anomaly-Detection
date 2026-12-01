from io import BytesIO
import json

import pytest

pytest.importorskip("opacus")
pytest.importorskip("torchcsprng")
import torch

from src.evaluation import run_synthetic_pattern_audit as runner
from src.evaluation import synthetic_pattern_evaluation as evaluation
from src.evaluation.synthetic_pattern_inputs import basis, public_probes, split
from src.federated import run_privacy_pilot


def test_artificial_bank_and_independent_partitions():
    config=runner.read_plan()
    a=split(config,42,training=True)
    b=split(config,42,training=False)
    assert a[0].shape==b[0].shape==(96,5,6)
    assert all(torch.equal(x,y) for x,y in zip(a,split(config,42,training=True),strict=True))
    assert not torch.equal(a[0],b[0])
    assert (a[2][:,0]==a[2][:,1]).float().mean()==.75
    assert (b[2][:,0]==b[2][:,1]).float().mean()==.5
    axes=basis().flatten(1)
    torch.testing.assert_close(axes@axes.T,torch.eye(3,dtype=torch.float64))
    probes=public_probes(config,42)
    assert probes.shape==(8,24,5,6)
    assert torch.equal(probes,public_probes(config,42))


def test_fixture_matches_mathematical_oracles():
    config=runner.read_plan()
    checks=evaluation.references(config)
    assert checks["linear_target_probe"]["cosine"]==pytest.approx(1)
    assert checks["linear_target_probe"]["mse"]==pytest.approx(0,abs=1e-14)
    assert checks["linear_orthogonal_probe"]["mse"]==pytest.approx(2/30)
    assert checks["linear_orthogonal_probe"]["cosine"]==pytest.approx(0,abs=1e-14)
    assert checks["constant_probe"]["cosine"] is None
    assert checks["constant_probe"]["correlated_axis_share"] is None
    assert checks["constant_probe"]["mse"]==pytest.approx(1/30)
    with pytest.raises(ValueError):
        evaluation.aggregate_signature([1,2])


@pytest.mark.parametrize("sigma",[0,1.2,2])
def test_local_accountant_and_no_real_inputs(sigma,monkeypatch):
    cfg=runner.read_plan()
    def blocked(*args,**kwargs):
        pytest.fail("The real loader must never be reached")
    monkeypatch.setattr(run_privacy_pilot,"read_development",blocked)
    old=torch.load
    def in_memory(file,*args,**kwargs):
        assert isinstance(file,BytesIO)
        return old(file,*args,**kwargs)
    monkeypatch.setattr(torch,"load",in_memory)
    torch.set_num_threads(1)
    row=evaluation.experiment(cfg,42,sigma)
    assert row["steps"]==36 and row["accounted_steps"]==(36 if sigma else None)
    assert (row["epsilon"] is not None)==bool(sigma)
    assert all(isinstance(v,(int,float,str,type(None))) for v in row.values())


def test_independent_rng_and_accountant(monkeypatch):
    clients=[]
    original=evaluation.PilotClient
    class Trace(original):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            clients.append(self)
    monkeypatch.setattr(evaluation,"PilotClient",Trace)
    config=runner.read_plan()
    torch.set_num_threads(1)
    first=evaluation.experiment(config,42,1.2)
    second=evaluation.experiment(config,42,1.2)
    assert clients[0].engine.secure_rng is not clients[1].engine.secure_rng
    assert clients[0].engine.accountant is not clients[1].engine.accountant
    assert first["epsilon"]==second["epsilon"]


def test_four_workers_and_exclusive_output(tmp_path):
    cfg=runner.read_plan()
    target=tmp_path/"workers"
    jobs=[(seed,0) for seed in cfg["seeds"][:4]]
    rows,telemetry=runner.execute(cfg,target,jobs)
    assert len(rows)==4 and telemetry["jobs_by_worker"]==[1,1,1,1]
    assert len(list(target.glob("worker-*/results.json")))==4
    first=runner.digest(target/"worker-1/results.json")
    with pytest.raises(FileExistsError):
        runner.execute(cfg,target,jobs)
    assert runner.digest(target/"worker-1/results.json")==first


def test_review_manifest_and_no_overwrite(tmp_path,monkeypatch):
    from src.evaluation import plot_synthetic_patterns as plot
    cfg=runner.read_plan()
    torch.set_num_threads(1)
    row=evaluation.experiment(cfg,42,0)
    monkeypatch.setattr(runner,"execute",lambda cfg,scratch,jobs:(
        [{**row,"public_seed":seed,"sigma":sigma} for seed,sigma in jobs],{}))
    monkeypatch.setattr(plot,"figures",lambda *a:None)
    output=tmp_path/"review"
    workspace=tmp_path/"work"
    runner.run(output,workspace)
    m=json.loads((output/"manifest.json").read_bytes())
    assert m["runs"]==15
    assert set(m["artifacts_sha256"])=={p.name for p in output.iterdir() if p.name!="manifest.json"}
    for n,h in m["source_sha256"].items():
        assert runner.digest(runner.ROOT/n)==h
    for n,h in m["artifacts_sha256"].items():
        assert runner.digest(output/n)==h
    with pytest.raises(FileExistsError):
        runner.run(output,workspace)
