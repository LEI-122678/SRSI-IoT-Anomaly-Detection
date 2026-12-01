from io import BytesIO
import json

import numpy as np
import pytest

pytest.importorskip("opacus")
pytest.importorskip("torchcsprng")
import torch

from src.evaluation import run_synthetic_membership as runner
from src.evaluation import synthetic_membership_privacy as study
from src.federated import run_privacy_pilot


def test_synthetic_generation_is_reproducible_and_disjoint():
    plan=runner.read_plan()
    a=study.generate(plan,42,"signal")
    b=study.generate(plan,42,"signal")
    c=study.generate(plan,123,"signal")
    assert set(a.train_positions).isdisjoint(a.holdout_positions)
    assert a.train[0].shape==a.holdout[0].shape==(96,5,6)
    assert a.train[1].sum()==a.holdout[1].sum()==48
    assert all(torch.equal(x,y) for x,y in zip((*a.train,*a.holdout),(*b.train,*b.holdout),strict=True))
    assert not torch.equal(a.train[0],c.train[0])


def test_group_distance_and_random_reference():
    a,b=np.full(32,.1),np.full(32,2.1)
    cfg=runner.read_plan()
    scores=study.separation(a,b,cfg["loss_bins"],512,42)
    assert scores["loss_tv"]==1 and scores["random_balanced_accuracy"]==.5
    assert scores["random_tv_mean"]<scores["random_tv_q95"]<.4
    assert study.separation(a,a,cfg["loss_bins"],512,42)["loss_tv"]==0
    with pytest.raises(ValueError):
        study.separation(a,b[:-1],cfg["loss_bins"],512,42)


@pytest.mark.parametrize("sigma",[0,1.2,2])
def test_local_accountant_and_no_external_data_or_weight_files(sigma,monkeypatch):
    cfg=runner.read_plan()
    def blocked(*args,**kwargs):
        pytest.fail("A real data loader must never be reached")
    monkeypatch.setattr(run_privacy_pilot,"read_development",blocked)
    original=torch.load
    def in_memory_only(file,*args,**kwargs):
        assert isinstance(file,BytesIO)
        return original(file,*args,**kwargs)
    monkeypatch.setattr(torch,"load",in_memory_only)
    torch.set_num_threads(1)
    row=study.experiment(cfg,42,"signal",sigma,benchmark=True)
    assert row["steps"]==12
    assert row["accounted_steps"]==(12 if sigma else None)
    assert (row["epsilon"] is not None)==bool(sigma)
    assert row["secure_sampling"] and row["secure_noise"]==bool(sigma)
    assert all(isinstance(value,(int,float,str,bool,type(None))) for value in row.values())


def test_independent_worker_directories_and_overwrite_guard(tmp_path):
    task=[(42,"signal",1.2),(123,"random_labels",1.2)]
    base=tmp_path/"jobs"
    rows,telemetry=runner.execute_batch(base,task,2,1,"bench")
    assert len(rows)==2 and telemetry["processes"]==2
    assert {p.name for p in base.iterdir()}=={"worker-1","worker-2"}
    assert all(set(r)=={"elapsed_seconds","steps"} for r in rows)
    first=(base/"worker-1/results.json").read_bytes()
    with pytest.raises(FileExistsError):
        runner.execute_batch(base,task,2,1,"bench")
    assert (base/"worker-1/results.json").read_bytes()==first


def test_each_session_creates_a_fresh_generator(monkeypatch):
    original=study.PilotClient
    generators=[]
    states=[]
    class Check(original):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            generators.append(self.engine.secure_rng)
            states.append(self.engine.accountant)
    monkeypatch.setattr(study,"PilotClient",Check)
    cfg=runner.read_plan()
    torch.set_num_threads(1)
    study.experiment(cfg,42,"signal",1.2,benchmark=True)
    study.experiment(cfg,42,"signal",1.2,benchmark=True)
    assert generators[0] is not generators[1]
    assert states[0] is not states[1]
    assert states[0].history==states[1].history


def test_archive_refuses_output_reuse_and_manifest_binds_hashes(tmp_path,monkeypatch):
    from src.evaluation import plot_synthetic_membership as plotting
    plan=runner.read_plan()
    torch.set_num_threads(1)
    snapshot=study.experiment(plan,42,"signal",1.2,benchmark=True)
    monkeypatch.setattr(runner,"benchmark",lambda *a:{"selected":{"processes":1,"threads_per_process":1}})
    monkeypatch.setattr(runner,"execute_batch",lambda target,tasks,*args:(
        [{**snapshot,"public_seed":seed,"regime":regime,"sigma":sigma} for seed,regime,sigma in tasks],{}))
    monkeypatch.setattr(plotting,"figures",lambda *a:None)
    output=tmp_path/"run"
    scratch=tmp_path/"scratch"
    runner.run(output,scratch)
    manifest=json.loads((output/"manifest.json").read_bytes())
    assert manifest["runs"]==30
    assert set(manifest["artifacts_sha256"])=={p.name for p in output.iterdir() if p.name!="manifest.json"}
    for n,h in manifest["artifacts_sha256"].items():
        assert runner.digest(output/n)==h
    for n,h in manifest["source_sha256"].items():
        assert runner.digest(runner.ROOT/n)==h
    with pytest.raises(FileExistsError):
        runner.run(output,scratch)
