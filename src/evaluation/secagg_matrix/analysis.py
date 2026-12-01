"""Calculate descriptive statistics with a session as the observation unit."""

from statistics import mean, median, stdev

from .protocol import METHODS, MODELS, SCENARIOS


MIB = 2**20
METRICS = {
    "contributors":lambda r:r["uploaded"],
    "workflow_ms":lambda r:r["workflow_seconds"]*1000,
    "startup_ms":lambda r:r["startup_seconds"]*1000,
    "shutdown_wait_ms":lambda r:r["shutdown_wait_seconds"]*1000,
    "total_ms":lambda r:r["total_seconds"]*1000,
    "server_aggregation_ms":lambda r:r["server_aggregation_seconds"]*1000,
    "generation_ms":lambda r:mean(x for x in r["local_generation_seconds"].values() if x is not None)*1000,
    "oracle_ms":lambda r:r["oracle_seconds"]*1000,
    "logical_bytes":lambda r:r["logical_contribution_bytes"],
    "protobuf_bytes":lambda r:r["protobuf_total"],
    "protobuf_to_workers":lambda r:r["protobuf_to_workers"],
    "protobuf_from_workers":lambda r:r["protobuf_from_workers"],
    "rss_server_mib":lambda r:r["memory"]["rss_peak_worker_bytes"]["server"]/MIB,
    "rss_workers_mib":lambda r:r["memory"]["rss_peak_simultaneous_workers_bytes"]/MIB,
    "rss_auditor_ready_mib":lambda r:r["memory"]["rss_ready_bytes"]["auditor"]/MIB,
    "mae":lambda r:r["error_vs_weighted_fedavg"]["mae"],
    "rmse":lambda r:r["error_vs_weighted_fedavg"]["rmse"],
    "max_abs":lambda r:r["error_vs_weighted_fedavg"]["max_abs"],
    "mae_after_clipping":lambda r:r["error_vs_clipped_reference"]["mae"],
    "rmse_after_clipping":lambda r:r["error_vs_clipped_reference"]["rmse"],
    "max_abs_after_clipping":lambda r:r["error_vs_clipped_reference"]["max_abs"],
    "clipping_max_abs_bias":lambda r:r["oracle"]["clipping_max_abs_bias"],
    "clipped_coordinates":lambda r:r["oracle"]["clipped_coordinates"],
}
RATIOS = ("workflow_ms","total_ms","protobuf_bytes","rss_workers_mib")


def stats(values):
    return {"n":len(values),"mean":mean(values),"sd":stdev(values) if len(values)>1 else None,
            "median":median(values),"min":min(values),"max":max(values)}


def group_results(rows):
    if len(rows)!=54 or not all(r["accepted"] and r["workers_joined"] for r in rows):
        raise ValueError("A complete matrix is required")
    grouped, pairs, differences = [],[],[]
    for model in MODELS:
        for scenario in SCENARIOS:
            cohorts = {}
            for method in METHODS:
                selected = sorted((r for r in rows if (r["case"]["model"],r["case"]["scenario"],r["case"]["method"])
                                   ==(model,scenario,method)),key=lambda r:r["case"]["repetition"])
                if [r["case"]["repetition"] for r in selected]!=[1,2,3]:
                    raise ValueError("Wrong set of independent replications")
                cohorts[method] = selected
                stages = [s["stage"] for s in selected[0]["stages"]]
                if any([s["stage"] for s in r["stages"]]!=stages for r in selected):
                    raise ValueError("Unequal successful stage sets")
                stage_stats = {}
                stage_fields = ("protobuf_to_workers","protobuf_from_workers","stage_seconds","exchange_seconds")
                for i,name in enumerate(stages):
                    stage_stats[name] = {field:stats([r["stages"][i][field] for r in selected])
                                         for field in stage_fields}
                    stage_stats[name]["responses"] = stats([len(r["stages"][i]["responded_ids"]) for r in selected])
                grouped.append({"architecture":model,"scenario":scenario,"method":method,
                    "metrics":{name:stats([measure(r) for r in selected]) for name,measure in METRICS.items()},
                    "stages":stage_stats,
                    "rss_by_worker_mib":{role:stats([r["memory"]["rss_peak_worker_bytes"][role]/MIB for r in selected])
                                         for role in selected[0]["memory"]["rss_peak_worker_bytes"]}})
            comparison = []
            for conventional,protected in zip(cohorts["fedavg"],cohorts["secaggplus"],strict=True):
                if (conventional["case"]["seed"]!=protected["case"]["seed"]
                        or conventional["oracle"]!=protected["oracle"]
                        or conventional["logical_contribution_bytes"]!=protected["logical_contribution_bytes"]):
                    raise ValueError("The pair did not use the same synthetic population")
                delta = {n:fn(protected)-fn(conventional) for n,fn in METRICS.items()}
                ratio = {n:METRICS[n](protected)/METRICS[n](conventional) for n in RATIOS}
                comparison.append({"architecture":model,"scenario":scenario,
                                   "repetition":conventional["case"]["repetition"],
                                   "seed":conventional["case"]["seed"],"secagg_minus_fedavg":delta,
                                   "secagg_over_fedavg":ratio})
            pairs.extend(comparison)
            differences.append({"architecture":model,"scenario":scenario,
                "secagg_minus_fedavg":{n:stats([r["secagg_minus_fedavg"][n] for r in comparison]) for n in METRICS},
                "secagg_over_fedavg":{n:stats([r["secagg_over_fedavg"][n] for r in comparison]) for n in RATIOS}})
    return {"groups":grouped,"matched_sessions":pairs,"paired_summary":differences}
