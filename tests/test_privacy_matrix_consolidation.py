from collections import Counter

import pytest

pytest.importorskip("opacus")
pytest.importorskip("torchcsprng")

from src.evaluation.consolidate_privacy_matrix import pairing, statistics_rows
from src.federated.run_privacy_matrix import key


def example(sigma):
    def make(round_id):
        f1=.2+.01*round_id+.01*sigma
        return {"round":round_id,"loss":1-f1,"f1":f1,"accuracy":f1,"precision":f1,
                "recall":f1,"fpr":1-f1,"tn":20,"fp":3,"fn":4,"tp":13}
    return [make(n) for n in range(21)]


def test_pairing_order_units_and_independent_selection():
    rows,history,selected,historical=[],{},{},{}
    for model in ("gru","lstm","transformer"):
        for seed in (42,123,2026):
            baseline=example(-1)
            historical[model,seed]=(f"history-{model}-{seed}",baseline,baseline[3])
            for sigma in (0,.8,1.2,2.0):
                name=key(model,seed,sigma)
                identity={"id":name,"model":model,"public_seed":seed,"sigma":sigma}
                rows.append(identity)
                history[name]=example(sigma)
                selected[name]=history[name][2 if sigma else 5]
    paired=pairing(rows,history,selected,historical)
    assert Counter(row["comparison"] for row in paired)=={
        "dp_vs_control":27*22,"control_vs_historical":9*22,"dp_level_vs_level":27*22,
    }
    values=[row for row in paired if row["comparison"]=="dp_vs_control" and row["sigma"]==2.]
    end=next(row for row in values if row["scope"]=="final")
    best=next(row for row in values if row["scope"]=="selected")
    assert end["f1"]==pytest.approx(2) and end["loss"]==pytest.approx(-.02) and end["fp"]==0
    assert best["candidate_round"]==2 and best["reference_round"]==5
    assert best["f1"]==pytest.approx(-1)
    results=statistics_rows([row for row in values if row["scope"]=="final"],("model","sigma"),("f1",))
    assert len(results)==3 and all(row["n"]==3 for row in results)


def test_statistics_sample_denominator_and_missing():
    values=[{"a":"gru","epsilon":e} for e in (3.,4.,5.,None)]
    row,=statistics_rows(values,("a",),("epsilon",))
    assert row["mean"]==4 and row["sample_std"]==1 and row["n"]==3
    assert row["minimum"]==3 and row["maximum"]==5
