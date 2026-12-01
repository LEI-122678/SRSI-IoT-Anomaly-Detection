"""Reconcile and summarize per-session measurements without pooling repetitions."""

from statistics import mean, median, stdev
import math


MIB = 2**20
TIMES = ("tensor_preparation","serialization","signature","digest_generation","tcp","tls_handshake",
         "sending","awaiting_response","latency","receiving","verification","deserialization",
         "structural_validation","acceptance","response","server_handshake")
BYTES = ("logical_bytes","frame_bytes","client_tx","client_rx")


def quantile(values, q):
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    a, b = math.floor(position), math.ceil(position)
    return ordered[a] + (ordered[b]-ordered[a])*(position-a)


def summarize_session(session):
    rounds = session["rounds"]
    items = [row for round_ in rounds for row in round_["contributions"]]
    if len(rounds) != session["measured_rounds"] or len(items) != len(rounds)*5:
        raise ValueError("Invalid replication or round accounting")
    for row in items:
        if (row["client_tx"],row["client_rx"]) != (row["server_rx"],row["server_tx"]) or not row["ack"]:
            raise ValueError("Different client and server flow counters")
        if session["mode"]=="C0" and (row["client_tx"]!=row["frame_bytes"] or row["client_rx"]!=1):
            raise ValueError("Plain TCP flow and application bytes differ")
        if row["client_tx"] < row["frame_bytes"] or row["client_rx"] < 1:
            raise ValueError("TCP flow is smaller than the application")
        if min(row[n] for n in TIMES) < 0:
            raise ValueError("Negative duration")
    active = sum(row["active_seconds"] for row in rounds)
    measured = sum(row["round_seconds"] for row in rounds)
    total = session["total_seconds"]
    quantities = {"contributions":len(items),"rounds":len(rounds),
                  "logical_bytes":sum(row["logical_bytes"] for row in items),
                  "flow_bytes":sum(row["client_tx"]+row["client_rx"] for row in items)}
    rates = {label:{key:value/duration for key,value in quantities.items()}
             for label,duration in (("active_transport",active),("measured_rounds",measured),("session_total",total))}
    return {
        "architecture":session["architecture"],"mode":session["mode"],"repetition":session["repetition"],
        "workers":session["workers"],"seed":session["seed"],"execution_index":session["execution_index"],
        "contributions":len(items),"rounds":len(rounds),"warmup_rounds":session["warmup_rounds"],
        "latency_median_ms":1e3*median(r["latency"] for r in items),
        "latency_p95_ms":1e3*quantile([r["latency"] for r in items],.95),
        "stage_median_us":{field:1e6*median(r[field] for r in items) for field in TIMES},
        "mean_bytes":{field:mean(r[field] for r in items) for field in BYTES},
        "transmitted_bytes":{field:sum(r[field] for r in items) for field in BYTES},
        "crypto_added_us":1e6*median(r["signature"]+r["digest_generation"]+r["verification"] for r in items),
        "duration_seconds":{"startup":session["startup_seconds"],"total":total,"active":active,"measured_rounds":measured},
        "rates":rates,
        "max_aggregate_error":max(r["max_aggregate_error"] for r in rounds),
        "peak_rss_mib":{role:rss/MIB for role,rss in session["rss"]["peak"].items()},
        "peak_simultaneous_rss_mib":sum(session["rss"]["peak_simultaneous"].values())/MIB,
    }


def stats(values):
    return {"mean":mean(values),"sd":stdev(values) if len(values)>1 else None,"n":len(values)}


def table(rows, *, complete=True):
    measures = {
        "median_ms":lambda row:row["latency_median_ms"],
        "p95_ms":lambda row:row["latency_p95_ms"],
        "contributions_s":lambda row:row["rates"]["measured_rounds"]["contributions"],
        "rounds_s":lambda row:row["rates"]["measured_rounds"]["rounds"],
        "logical_B_s":lambda row:row["rates"]["measured_rounds"]["logical_bytes"],
        "flow_B_s":lambda row:row["rates"]["measured_rounds"]["flow_bytes"],
        "tx_bytes":lambda row:row["mean_bytes"]["client_tx"],
        "rx_bytes":lambda row:row["mean_bytes"]["client_rx"],
        "frame_bytes":lambda row:row["mean_bytes"]["frame_bytes"],
        "logical_bytes":lambda row:row["mean_bytes"]["logical_bytes"],
        "crypto_us":lambda row:row["crypto_added_us"],
        "handshake_us":lambda row:row["stage_median_us"]["tls_handshake"],
        "structural_us":lambda row:row["stage_median_us"]["structural_validation"],
        "total_seconds":lambda row:row["duration_seconds"]["total"],
        "startup_seconds":lambda row:row["duration_seconds"]["startup"],
        "simultaneous_rss_mib":lambda row:row["peak_simultaneous_rss_mib"],
    }
    models, modes = ("gru","lstm","transformer"),("C0","C1","C2")
    groups, paired = [], []
    for model in models:
        group = {mode:sorted([r for r in rows if r["architecture"]==model and r["mode"]==mode],
                             key=lambda r:r["repetition"]) for mode in modes}
        for mode, current in group.items():
            repetitions = [r["repetition"] for r in current]
            if not current or repetitions != sorted(set(repetitions)) or (complete and repetitions != [1,2,3]):
                raise ValueError("Replications differ from the main matrix")
            groups.append({"architecture":model,"mode":mode,
                           "repetitions":repetitions,
                           **{key:stats([fn(r) for r in current]) for key,fn in measures.items()},
                           "rss_by_process_mib":{p:stats([r["peak_rss_mib"][p] for r in current])
                                                 for p in current[0]["peak_rss_mib"]}})
        for upper,lower in (("C1","C0"),("C2","C1"),("C2","C0")):
            u,l = ({r["repetition"]:r for r in group[mode]} for mode in (upper,lower))
            common = sorted(u.keys() & l.keys())
            pairs = [(u[i],l[i]) for i in common]
            if not pairs:
                continue
            if any(a["seed"] != b["seed"] for a,b in pairs):
                raise ValueError("Replications lack pairing by seed")
            volumes = [(a["mean_bytes"]["client_tx"]+a["mean_bytes"]["client_rx"],
                        b["mean_bytes"]["client_tx"]+b["mean_bytes"]["client_rx"]) for a,b in pairs]
            paired.append({"architecture":model,"comparison":f"{upper}-{lower}",
                           "matched_repetitions":common,
                           "absolute":{key:stats([fn(a)-fn(b) for a,b in pairs]) for key,fn in measures.items()},
                           "flow_overhead_bytes":stats([a-b for a,b in volumes]),
                           "flow_overhead_percent":stats([(a-b)*100/b for a,b in volumes])})
    return {"complete":complete,"groups":groups,"paired":paired}
