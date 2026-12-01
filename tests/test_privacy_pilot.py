from dataclasses import replace
from hashlib import sha256
import json

import pytest

pytest.importorskip("opacus")
pytest.importorskip("torchcsprng")

import torch
from torch.nn import functional as F

from src.federated import run_privacy_pilot as pilot
from src.federated.privacy_pilot_client import PilotClient
from src.models.factory import initialize_model, MODEL_NAMES, state_hash
from src.models.privacy_variants import prepare_privacy_model


@pytest.fixture(autouse=True)
def thread_budget():
    previous = torch.get_num_threads()
    torch.set_num_threads(1)
    try:
        yield
    finally:
        torch.set_num_threads(previous)


def fixture(model="gru"):
    plan=pilot.PilotPlan(model,42,12,2,2,6,1.2,.001,1.,.05,(11,10,9,8,7))
    x=torch.linspace(-1,1,360).reshape(12,5,6)
    y=torch.arange(12).remainder(2).float()
    slots=tuple((x.clone(),y.clone(),torch.arange(12)<6+i) for i in range(5))
    return plan,slots,(x,y)


@pytest.mark.parametrize("model,private", [(name,True) for name in MODEL_NAMES]+[("gru",False)])
def test_federated_workflow(tmp_path, model, private):
    plan, slots, validation=fixture(model)
    target=tmp_path/"run"
    manifest=pilot.run(plan,slots,validation,target,private=private,scope="synthetic")
    assert manifest["secure_sampling"] and manifest["secure_noise"] is private
    assert manifest["rounds"]==2 and manifest["local_sessions"]==10
    assert manifest["external_disclosures"]==0
    history=json.loads((target/"history.json").read_bytes())
    budgets=json.loads((target/"budgets.json").read_bytes())
    assert len(history)==3 and manifest["selected_round"]==min(history[1:],key=lambda r:r["loss"])["round"]
    for row in budgets:
        assert len(row["clients"])==5
        for client in row["clients"]:
            assert client["optimization_steps"]==6*row["round"]
            if private:
                assert client["accounted_steps"]==client["optimization_steps"] and client["epsilon"]>0
            else:
                assert client["accounted_steps"] is None and client["epsilon"] is None
    if private:
        assert budgets[0]["clients"][0]["epsilon"]<budgets[1]["clients"][0]["epsilon"]
    assert {p.name for p in target.iterdir()}==set(manifest["artifact_sha256"])|{"manifest.json"}
    for n,h in manifest["artifact_sha256"].items():
        assert sha256((target/n).read_bytes()).hexdigest()==h
    candidate=prepare_privacy_model(model)
    for n in ("selected.pt","final.pt"):
        checkpoint=torch.load(target/n,map_location="cpu",weights_only=True)
        assert set(checkpoint)=={"state","role","round","sha256"}
        assert checkpoint["sha256"]==state_hash(checkpoint["state"])
        candidate.load_state_dict(checkpoint["state"],strict=True)
        assert all(torch.isfinite(p).all() for p in candidate.parameters())
    with pytest.raises(FileExistsError):
        pilot.run(plan,slots,validation,target,private=private,scope="synthetic")


def test_adjacent_slots_and_secure_rng():
    plan,slots,_=fixture()
    baseline=initialize_model("gru",42)
    x,y,mask=slots[0]
    adjacent=mask.clone()
    adjacent[0]=False
    a=PilotClient(plan,0,slots[0],baseline,True)
    b=PilotClient(plan,0,(x,y,adjacent),baseline,True)
    a.assert_runtime()
    b.assert_runtime()
    assert a.engine.secure_rng is not b.engine.secure_rng
    assert a.loader.sample_rate==b.loader.sample_rate and len(a.loader)==len(b.loader)==6
    assert a.optimizer.expected_batch_size==b.optimizer.expected_batch_size==2
    assert len(a.loader.dataset)==len(b.loader.dataset)==12 and a.plan.client_weights==b.plan.client_weights
    assert x.equal(slots[0][0]) and mask[0] and not adjacent[0]
    batch=b.loader.dataset[0]
    loss=F.binary_cross_entropy_with_logits(b.model(batch[0][None]),batch[1][None],reduction="none")
    (loss*batch[2]).mean().backward()
    assert all(p.grad_sample.count_nonzero()==0 for p in b.optimizer.params)
    b.optimizer.zero_grad(set_to_none=True)
    before=state_hash(b.base.state_dict())
    a_before=state_hash(a.base.state_dict())
    b.step((x[:0],y[:0],mask[:0]))
    assert b.account_steps()==1 and b.completed==1 and state_hash(b.base.state_dict())!=before
    assert a.account_steps()==0 and state_hash(a.base.state_dict())==a_before


def test_rejects_invalid_plan_and_unprotected_output(tmp_path):
    plan, slots, validation=fixture()
    with pytest.raises(ValueError):
        replace(plan,steps_per_round=plan.steps_per_round+1)
    insecure = tmp_path / "insecure"
    insecure.mkdir()
    insecure.chmod(0o755)
    target = insecure / "not-allowed"
    with pytest.raises(ValueError,match="owner-only"):
        pilot.run(plan,slots,validation,target,private=True,scope="v2c_internal")
    assert not target.exists()


def test_interrupt_keeps_ledger_without_model_publication(tmp_path,monkeypatch):
    plan,slots,validation=fixture()
    target=tmp_path/"run"
    train=PilotClient.train
    def failure(self,round_id,state):
        if self.index==1 and round_id==2:
            raise RuntimeError("private diagnostic")
        return train(self,round_id,state)
    monkeypatch.setattr(PilotClient,"train",failure)
    with pytest.raises(RuntimeError,match="Internal status") as error:
        pilot.run(plan,slots,validation,target,private=True,scope="synthetic")
    assert "private diagnostic" not in str(error.value)
    status=json.loads((target/"status.json").read_bytes())
    assert status["status"]=="interrupted" and status["completed_rounds"]==1
    assert status["reserved_steps_per_client"]==12 and status["server_updates_received"]==6
    assert status["external_disclosures"]==0 and not list(target.glob("*.pt"))
    assert [r["accounted_steps"] for r in status["internal_client_accounting"]]==[12,6,6,6,6]
    with pytest.raises(FileExistsError):
        pilot.run(plan,slots,validation,target,private=True,scope="synthetic")
