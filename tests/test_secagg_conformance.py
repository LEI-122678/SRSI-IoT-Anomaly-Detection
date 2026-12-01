from importlib.metadata import version
import json

import numpy as np
import pytest

from src.evaluation.secagg_conformance import reference, runner, transport


def test_installed_api_and_secure_numerical_parameters():
    assert version("flwr")=="1.44.0"
    fixed = reference.plan()
    assert fixed["shares"]==5 and fixed["threshold"]==3
    assert 5*fixed["quantization_range"] < fixed["modulus_range"]
    weights = np.array(fixed["weights"])/fixed["max_weight"]
    np.testing.assert_array_equal(np.rint(weights*fixed["quantization_range"]),
                                  weights*fixed["quantization_range"])


def test_weighted_public_oracle_and_near_limits():
    p = reference.plan()
    tensors = reference.contracts()["small"]["tensors"]
    case = p["cases"][0]
    projection,expected,_ = reference.oracle(tensors,p,case)
    vectors = [reference.synthetic(tensors,p["seed"],i,case["profile"],w/p["max_weight"])[0].astype(float)
               for i,w in enumerate(p["weights"],1)]
    direct = np.average(np.stack(vectors),axis=0,weights=p["weights"])
    np.testing.assert_allclose(direct,expected[0],rtol=0,atol=1e-14)
    assert projection["weight_sum"]==80 and projection["weighted_vs_uniform_max_abs"]>0
    limits,_,_ = reference.oracle(tensors,p,p["cases"][1])
    clipping,_,_ = reference.oracle(tensors,p,p["cases"][2])
    assert limits["clipped_coordinates"]==0 and limits["clipping_max_abs_bias"]<1e-7
    assert clipping["clipped_coordinates"]==10
    assert clipping["clipping_max_abs_bias"] == pytest.approx(.05,abs=1e-7)


@pytest.mark.parametrize("name,parameters,tensors",[("gru",3873,6),("lstm",5153,6),("transformer",9025,19)])
def test_historical_shape_contracts(name,parameters,tensors):
    record = reference.contracts()[name]
    assert record["parameters"]==parameters and len(record["tensors"])==tensors and not record["buffers"]
    assert sum(np.prod(t["shape"]) for t in record["tensors"])==parameters
    assert all(t["dtype"]=="f32" for t in record["tensors"])


@pytest.mark.parametrize("index,accepted",[(0,True),(4,True),(5,False),(6,True),(7,False)])
def test_official_workflow_boundary_and_abort(index,accepted):
    p = reference.plan()
    case = p["cases"][index]
    tensors = reference.contracts()["small"]["tensors"]
    assert case["accepted"] is accepted
    row,projection = runner.case_result(tensors,p,case)
    assert row["closed_cleanly"] and row["independent_worker_processes"]==6
    assert all(stage["plaintext_array_records"]==0 for stage in row["stages"])
    assert row["accepted"] is accepted and row["server_state_unchanged"] is not accepted
    assert row["protobuf_bytes_to_workers"]>0 and row["protobuf_bytes_from_workers"]>0
    if accepted:
        assert row["rounding_error_after_clipping"]["max_abs"]<=projection["rounding_tolerance"]
    else:
        assert row["error_vs_weighted_fedavg"] is None
    archived = json.dumps(row)
    for prohibited in ('"aggregate":','"masked_params":','"shares":','PRIVATE KEY','"seed":'):
        assert prohibited not in archived


def test_output_guard_before_execution(tmp_path,monkeypatch):
    def disallowed(*args):
        pytest.fail("An existing directory must stop before any protocol execution")
    monkeypatch.setattr(runner,"case_result",disallowed)
    with pytest.raises(FileExistsError):
        runner.run(tmp_path)
