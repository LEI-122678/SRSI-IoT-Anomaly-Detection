from copy import deepcopy
import json
from pathlib import Path

import pytest

pytest.importorskip("opacus")
pytest.importorskip("torchcsprng")

from src.federated import run_privacy_matrix as matrix


def config():
    return json.loads((matrix.ROOT / matrix.MATRIX_CONFIG).read_bytes())


def test_complete_plan_order_and_exact_reuse():
    rows=matrix.planned_entries(config())
    assert len(rows)==len({r["id"] for r in rows})==36
    assert [r["id"] for r in rows if r["pilot"]]==["gru-s42-control","gru-s42-dp-1p2"]
    assert [r["id"] for r in rows if not r["pilot"]][:4]==[
        "gru-s42-dp-0p8","gru-s42-dp-2p0","gru-s123-control","gru-s123-dp-0p8"]
    assert rows[-1]["id"]=="transformer-s2026-dp-2p0"
    assert sum(r["sigma"]==0 for r in rows)==9


@pytest.mark.parametrize("name,bad",[
    ("architectures",["gru","transformer","lstm"]),("public_seeds",[42,123,123]),
    ("noise_multipliers",[0,0.8,1.2,2.1]),("pilots",{}),
])
def test_rejects_protocol_changes(name,bad):
    altered=deepcopy(config())
    altered[name]=bad
    with pytest.raises(ValueError):
        matrix.planned_entries(altered)


def test_composition_and_ceiling():
    rows=matrix.planned_entries(config())
    result=matrix.composition(rows,2200,1/110,1e-6,19)
    assert result["mechanisms"]==27 and result["epsilon"]==pytest.approx(18.671043936034874)
    assert result["optimal_alpha"]==pytest.approx(2.6)
    with pytest.raises(ValueError,match="ceiling"):
        matrix.composition(rows,2200,1/110,1e-6,18)
    assert matrix.composition(rows[:1],2200,1/110,1e-6,19)["epsilon"]==0


def test_inherited_protocol_and_all_variants():
    cfg,plan=matrix.read_plan()
    matrix.runtime_guard()
    matrix.inherited_projections(config(),plan)
    from src.models.privacy_variants import prepare_privacy_model
    from opacus.validators import ModuleValidator
    for row in matrix.planned_entries(config()):
        _,local=matrix.for_entry(cfg,plan,row)
        assert local.model==row["model"] and local.public_seed==row["public_seed"]
        assert local.capacity==3520 and local.expected_batch==32 and local.steps_per_round==110
        assert local.rounds==20 and local.learning_rate==.05 and local.clipping_norm==1
        assert local.client_weights==(3413,3311,3076,3076,3075)
    for model in config()["architectures"]:
        ModuleValidator.validate(prepare_privacy_model(model),strict=True)


def test_reservations_are_separate_and_review_is_sanitized(tmp_path):
    c=config()
    rows=matrix.planned_entries(c)
    records=[matrix.mark(rows[2],"complete",steps=[2200]*5,outputs=100),
             matrix.mark(rows[1],"interrupted",steps=[20,0,0,0,0],outputs=0)]
    result=matrix.inventory(tmp_path,c,rows,records)
    assert result["executed"]["mechanisms"]==1
    assert result["executed"]["epsilon"]<result["known_including_interrupted"]
    assert result["known_including_interrupted"]<result["executed_and_unresolved_reservations"]["epsilon"]
    records[0]["metrics"]={"private":1}
    records[0]["initial_state_sha256"]="prohibited"
    report=matrix.administrative_review("blocked",records)
    assert report["completed_runs"]==1 and report["unresolved_reservations"]==1
    assert "private" not in json.dumps(report).replace("non_private","")
    assert "prohibited" not in json.dumps(report)
    assert matrix.STATUS in {f.name for f in tmp_path.iterdir()}


def test_exclusive_directory_never_resumes(tmp_path,monkeypatch):
    destination=tmp_path/"owner_only"
    monkeypatch.setattr(matrix,"protected_root",lambda args:None)
    matrix.exclusive_directory(destination)
    marker=destination/"original"
    marker.write_text("unchanged")
    with pytest.raises(FileExistsError):
        matrix.exclusive_directory(destination)
    assert marker.read_text()=="unchanged"
