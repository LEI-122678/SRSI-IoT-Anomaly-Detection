"""Consolidação de artefactos existentes. Sem dependências de treino ou acesso a dados."""
import argparse
import csv
import hashlib
import json
import statistics
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from src.evaluation.communication_lab.analysis import summarize_session, table
from src.evaluation.historical_integrity import (
    PHASE_5A_POLICY, phase_5a_artifact, phase_5a_artifact_status, phase_5a_source_statuses,
)

ROOT = Path(__file__).resolve().parents[2]
SEC = "results/security/"
OUT = SEC + "phase-5a-evidence-v1/"
METRICS = ("loss", "f1", "precision", "recall", "fpr", "accuracy")
BASE = "baseline-matrix-v1/"
UTILITY = "utility-phase-2b-v1/"
TCP = "communication-phase-4a2r2-wsl-v1/"
IPC = "secagg-phase-4b2-v1/"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def rounded(value, places):
    return Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)

def describe(values):
    return dict(n=len(values), mean=statistics.mean(values), median=statistics.median(values),
                sample_std=statistics.stdev(values) if len(values) > 1 else None,
                minimum=min(values), maximum=max(values))

def grouped(rows, fields):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[field] for field in fields)].append(row)
    for labels, members in sorted(groups.items()):
        yield dict(zip(fields, labels)), members

def csv_bytes(rows):
    import io
    fields = list(dict.fromkeys(key for row in rows for key in row))
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()

def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()

def build(root=ROOT):
    sources = {}
    outputs = {}
    inventory = []
    costs = []

    def read(name):
        data = (root / name).read_bytes()
        sources[name] = digest(data)
        return data

    def js(name):
        return json.loads(read(SEC + name))

    def cs(name):
        return list(csv.DictReader(read(name).decode("utf-8-sig").splitlines()))

    def csv_out(name, rows):
        outputs[name + ".csv"] = csv_bytes(rows)

    def json_out(name, value):
        outputs[name + ".json"] = json_bytes(value)

    def run(phase, identifier, kind, objective, architecture, seed, dataset, partition,
            unit, clients, rounds, aggregation, security, platform, source, manifesto,
            boundary, status="concluído", release="autorizado", repetitions=1):
        inventory.append(dict(phase=phase, identifier=identifier, category=kind, objective=objective,
                              architecture=architecture, seed=seed, dataset=dataset,
                              nature="sintético" if dataset == "artificial" else "real",
                              partition=partition, unit=unit, clients=clients, rounds=rounds,
                              aggregation=aggregation, security=security, platform=platform,
                              available_results=source, measurement_boundary=boundary, source=source,
                              manifest=manifesto, release=release, status=status, repetitions=repetitions))

    def cost(phase, mechanism, architecture, platform, runtime, processes, threads, workload,
             metric, unit, boundary, denominator, layer, source, values, n_independent=None):
        costs.append(dict(phase=phase, mechanism=mechanism, architecture=architecture,
                          platform=platform, runtime=runtime, processes=processes, threads=threads,
                          workload=workload, metric=metric, unit=unit, boundary=boundary,
                          denominator=denominator, layer=layer, source=source, release="autorizado",
                          independent_repetitions=len(values) if n_independent is None else n_independent,
                          **describe(values)))

    internal = "15 951 treino / 5 060 validação interna"
    seed_files = {
        "V2-C interna": "results/tables/v2c_centralized_vs_federated_models.csv",
        "V2-C final histórica": "results/tables/v2c_final_evaluation_models.csv",
    }
    for phase, path in seed_files.items():
        rows = cs(path)
        key = "architecture" if "architecture" in rows[0] else "model"
        final = "final" in phase
        for row in rows:
            model, approach, seed = row[key], row["approach"], row["seed"]
            clients = 1 if approach == "centralized" else 5
            duration = ({"gru": 15, "lstm": 4, "transformer": 3}[model] if clients == 5 else
                        "1 época") if final else "ver relatório por execução e best_step"
            run(phase, f"{model}-{approach}-{seed}", "principal", "deteção de anomalias",
                model, seed, "ToN_IoT", "21 011 treino / 4 256 avaliação reservada" if final else internal,
                "modelo e seed", clients, duration, "FedAvg" if clients == 5 else "centralizado",
                "referência histórica", "Windows histórico", path, "results/v2c_final_protocol.json",
                "avaliação histórica por janela" if final else "validação interna por janela")
        csv_out("v2c-final" if final else "v2c-internal", rows)
        summary = [dict(**labels, metric=metric, unit="BCE" if metric == "loss" else "fração",
                        **describe([float(m[metric]) for m in members]))
                   for labels, members in grouped(rows, (key, "approach"))
                   for metric in METRICS if metric in rows[0]]
        csv_out("v2c-final-summary" if final else "v2c-internal-summary", summary)
    mixed = "results/tables/v2c_final_mixed_ips_summary.csv"
    csv_out("v2c-final-mixed-ips", cs(mixed))
    for model in ("gru", "lstm", "transformer"):
        for approach in ("centralizado", "FedAvg"):
            reports = [(f"results/models/v2c_final/{model}_seed{seed}_final_report.json" if
                        approach == "centralizado" else
                        f"results/federated/flower_v2c_final_{model}_seed{seed}/report.json")
                       for seed in (42, 123, 2026)]
            seconds = [json.loads(read(name))["training_seconds"] for name in reports]
            cost("V2-C final histórica", approach, model, "Windows histórico", "ver protocolo",
                 "ver relatório", "não registado por execução", "treino final histórico",
                 "training_seconds", "s", "treino segundo a fronteira do relatório histórico",
                 "execução", "runner histórico", " | ".join(reports), seconds)

    demo_histories = []
    for path in sorted((root / "results/demonstration").glob("flower_*/report.json")):
        relative = path.relative_to(root).as_posix()
        row = json.loads(read(relative))
        identifier = path.parent.name
        comparison = ("verificação histórica" if identifier.endswith("_verified") else
                      "demonstração" if "20rounds" in identifier else "piloto histórico")
        series = path.with_name("validation_history.csv").relative_to(root).as_posix()
        demo_histories.extend(dict(run_id=identifier, **sample) for sample in cs(series))
        run("V2-C demonstração", identifier, comparison, "integridade federada histórica",
            row["model"], row["seed"], "ToN_IoT", internal, "run", row["num_clients"],
            row["rounds_executed"], "FedAvg", "condição histórica do relatório",
            "Windows / Flower e Ray", relative, "docs/federated-security-demo.md",
            "validação interna por ronda; ver histórico " + series)
    if demo_histories:
        csv_out("v2c-demonstration-trajectories", demo_histories)

    all_endpoints = []
    lookup = {}
    for phase, directory, prefix in (("1A", BASE, "baseline"), ("2B", UTILITY, "utility")):
        path = SEC + directory + prefix + "_runs.csv"
        rows = cs(path)
        if phase == "2B":
            rows = [r for r in rows if r["strategy"] != "fedavg"]
        assert len(rows) == (9 if phase == "1A" else 18)
        for row in rows:
            model, seed, identifier = (row[k] for k in ("model", "seed", "run_id"))
            strategy = row.get("strategy", "fedavg")
            run(phase, identifier, "principal", "utilidade benigna interna", model, seed, "ToN_IoT",
                internal, "run", 5, 20, strategy, "Adam CPU; validador 1B no candidato 2B",
                "Windows", path, SEC + directory + prefix + "_manifest.json",
                "validação interna e tempo do runner in-process")
            for endpoint, stem, rnd in (("initial", "round0", 0), ("selected", "best", int(row["selected_round"])),
                                        ("final", "last", 20)):
                values = {m: float(row[stem + "_" + m]) for m in METRICS}
                all_endpoints.append(dict(phase=phase, strategy=strategy, model=model, seed=int(seed),
                                          run_id=identifier, endpoint=endpoint, round=rnd,
                                          parameters=int(row["trainable_parameters"]), **values))
            lookup[identifier] = (model, seed, strategy)
        for labels, members in grouped(rows, ("model",) if phase == "1A" else ("model", "strategy")):
            for field, unit in (("elapsed_seconds", "s"), ("rss_max_observed_bytes", "B"),
                                ("server_sent_payload_bytes", "B"), ("server_received_payload_bytes", "B"),
                                ("client_training_seconds_mean", "s"), ("round_seconds_mean", "s")):
                layer = "in-process"
                denominator = ("treino local" if field.startswith("client_training") else
                               "ronda" if field.startswith("round_seconds") else "execução")
                cost(phase, labels.get("strategy", "fedavg"), labels["model"], "Windows",
                     "CPU / Flower", 1, "1 thread PyTorch", "20 rondas, cinco clientes lógicos",
                     field, unit, "janela de observação do runner " + phase, denominator,
                     layer, path, [float(m[field]) for m in members])
        csv_out(prefix + "-trajectories", cs(SEC + directory + prefix + "_round_history.csv"))
    csv_out("classification-endpoints", all_endpoints)
    endpoint_summary = [
        dict(**labels, metric=metric, unit="BCE" if metric == "loss" else "fração",
             **describe([m[metric] for m in members]))
        for labels, members in grouped(all_endpoints, ("phase", "strategy", "model", "endpoint"))
        for metric in METRICS
    ]
    csv_out("classification-summary", endpoint_summary)
    pairs_path = SEC + UTILITY + "paired_metrics.csv"
    pairs = cs(pairs_path)
    for row in pairs:
        assert lookup[row["run_id"]][:2] == lookup[row["baseline_run_id"]][:2]
        multiplier = 100 if row["unit"] == "pp" else 1
        row["delta"] = (float(row["candidate_value"]) - float(row["reference_value"])) * multiplier
        row["absolute_delta"] = abs(row["delta"])
        if row["scope"] == "same_round":
            assert row["reference_round"] == row["candidate_round"]
    csv_out("aggregation-pairs", pairs)
    csv_out("aggregation-pair-summary", [
        dict(**labels, **describe([m["delta"] for m in members]))
        for labels, members in grouped(pairs, ("model", "strategy", "scope", "metric", "unit"))
        if labels["scope"] != "same_round"
    ])
    stages_path = SEC + UTILITY + "utility_costs.csv"
    heavy = cs(stages_path)
    fields = [k for k in heavy[0] if k.endswith(("_seconds", "_bytes"))]
    for labels, members in grouped(heavy, ("model", "strategy")):
        for field in fields:
            vals = [float(m[field]) for m in members if m[field]]
            if vals:
                cost("2B", labels["strategy"], labels["model"], "Windows", "CPU / Flower", 1, 1,
                     "treino federado in-process", field, "B" if field.endswith("_bytes") else "s",
                     "medida por etapa no runner 2B, acumulada na execução", "execução",
                     "in-process", stages_path, vals)

    p = "paired-phase-1b-1-gru42/paired_costs.csv"
    csv_out("phase-1b-costs", cs(SEC + p))

    synthetic = {
        "1B.2": "integrity-5066eaa042504e819f9f909dda8a17c9/",
        "2A": "aggregation-35a19939b8c1409e96df8ac48a385401/",
        "2C": "robustness-phase-2c-v1/",
        "3B": "membership-phase-3b-v1/",
        "3C": "pattern-phase-3c-v1/",
        "4A.1": "communication-phase-4a1-v1/",
        "4B.1": "secagg-phase-4b1-v1/",
    }
    for phase, directory in synthetic.items():
        if phase == "2C":
            cases = cs(SEC + directory + "cases.csv")
            csv_out("synthetic-2c-cases", cases)
            csv_out("synthetic-2c-summary", cs(SEC + directory + "summary.csv"))
            for case in cases:
                for field, unit in (("validation_median_ns", "ns"), ("aggregation_median_ns", "ns"),
                                    ("max_sampled_rss_bytes", "B")):
                    if case[field]:
                        cost(phase, case["strategy"], "contrato sintético", "Windows", "CPU / Flower",
                             1, "ver manifestação", case["case_id"], field, unit,
                             "ordens aninhadas resumidas dentro do caso", "caso canónico",
                             "in-process", SEC + directory + "cases.csv", [float(case[field])])
        else:
            json_out("synthetic-" + phase.lower() + "-summary", js(directory + "summary.json"))
        if phase in ("3B", "3C"):
            path = directory + "synthetic_results.json"
            platform = "WSL2"
            rows = js(path)
            json_out("synthetic-" + phase.lower() + "-runs", rows)
            for i, row in enumerate(rows, 1):
                condition = row.get("regime", "padrões conhecidos")
                run(phase, f"{condition}-{row['sigma']}-{row['public_seed']}", "principal",
                    "exposição agregada e utilidade sintética", "gru", row["public_seed"], "artificial",
                    "treino e validação artificiais disjuntos", "run", 1, 3, "sem agregação",
                    f"SGD, σ {row['sigma']}", platform, SEC + path, SEC + directory + "manifest.json",
                    "utilidade de classificação artificial e indicadores agregados")
            telemetry = js(directory + "telemetry.json")
            for k, unit in (("makespan_seconds", "s"), ("peak_summed_rss_bytes", "B"),
                            ("peak_summed_worker_rss_bytes", "B")):
                if k in telemetry:
                    cost(phase, "DP-SGD e controlos", "gru", platform, "Python 3.12 / Opacus 1.6", 4, 1,
                         f"lote concorrente de {len(rows)} execuções", k, unit, "lote com arranque",
                         "lote", "processos locais", SEC + directory + "telemetry.json", [telemetry[k]])
        else:
            path = directory + ("cases.csv" if phase in ("1B.2", "2A", "2C") else "cases.json")
            rows = (cs(SEC + path) if path.endswith(".csv") else
                    js(path)) if (root / SEC / path).exists() else []
            if not rows:
                path = directory + "summary.json"
                rows = [{"case": "bateria"}]
            for i, row in enumerate(rows, 1):
                case = str(row.get("case_id", row.get("case", row.get("id", i))))
                strategy = row.get("strategy", "FedAvg/SecAgg+ conforme protocolo")
                status = row.get("status", "ver resultado da bateria")
                if phase == "4B.1":
                    status = "aceite" if row["accepted"] else "recusa esperada"
                if phase == "4A.1":
                    status = "conforme" if row["expected"] == "accept" else str(row["expected"])
                category = ("recusa esperada" if status == "recusa esperada" else
                            "sensibilidade matemática" if phase == "2C" else "conformidade")
                run(phase, f"{case}-{i}", category,
                    "correção e decisões de aceitação", "contrato sintético", "ver configuração",
                    "artificial", "sem partição de dados reais", "caso", "ver caso", 1, strategy,
                    "contrato da fase", "WSL2" if phase == "4B.1" else "Windows", SEC + path,
                    SEC + directory + "manifest.json", "caso canónico, ordens aninhadas" if phase == "2C"
                    else "bateria funcional local", str(status))
            if phase == "4A.1":
                accepted = [m for m in rows if m["client_acknowledged"]]
                for metric in ("connection_seconds", "signature_seconds", "verification_seconds",
                               "structural_seconds", "logical_bytes_prepared", "encoded_bytes_prepared"):
                    cost(phase, "mTLS e Ed25519", "contrato sintético", "Windows", "Python / OpenSSL",
                         1, "servidor e cliente em threads", "casos conformes sequenciais", metric,
                         "s" if metric.endswith("_seconds") else "B",
                         "operação ou volume da contribuição conforme", "caso conforme", "in-process",
                         SEC + path, [m[metric] for m in accepted])
            if phase == "4B.1":
                for labels, members in grouped([m for m in rows if m["accepted"]], ("architecture",)):
                    for metric in ("workflow_seconds", "elapsed_with_process_start_and_shutdown_seconds",
                                   "protobuf_bytes_to_workers", "protobuf_bytes_from_workers"):
                        cost(phase, "SecAgg+", labels["architecture"], "WSL2", "Flower 1.44",
                             "ver caso", 1, "casos de conformidade aceites", metric,
                             "s" if metric.endswith("_seconds") else "B", "workflow ou sessão IPC",
                             "caso distinto", "IPC", SEC + path, [m[metric] for m in members])
            if phase in ("1B.2", "2A"):
                p = directory + "telemetry.csv"
                telemetry = cs(SEC + p)
                groups = grouped(telemetry, ("strategy",)) if phase == "2A" else [({}, telemetry)]
                for labels, members in groups:
                    for metric in ("validation_seconds", "aggregation_seconds",
                                   "serialized_accepted_tensor_bytes", "process_rss_after_bytes"):
                        values = [float(m[metric]) for m in members if m.get(metric)]
                        if values:
                            cost(phase, labels.get("strategy", "validação estrutural"), "contrato sintético",
                                 "Windows", "CPU / Flower", 1, "ver protocolo", "casos fixos", metric,
                                 "s" if metric.endswith("_seconds") else "B",
                                 "bateria de conformidade em memória", "caso testado",
                                 "in-process", SEC + p, values)

    p = "membership-phase-3b-v1/benchmark.json"
    benchmark = js(p)
    json_out("synthetic-3b-benchmark", benchmark)
    for labels, members in grouped(benchmark["observations"], ("processes", "threads_per_process")):
        for metric, unit in (("makespan_seconds", "s"), ("peak_summed_rss_bytes", "B")):
            cost("3B", "DP-SGD artificial", "gru", "WSL2", "Python 3.12 / Opacus 1.6",
                 labels["processes"], labels["threads_per_process"], "quatro instâncias por lote",
                 metric, unit, "lote com arranque", "lote", "processos locais", SEC + p,
                 [m[metric] for m in members])

    tcp_summaries = {}
    for platform, directory in (("WSL2", TCP), ("Windows", "communication-phase-4a2-partial-v1/")):
        path = directory + "replications.json"
        rows = js(path)
        tcp_summaries[platform] = js(directory + "summary.json")
        cost_source = SEC + path
        if platform == "Windows":
            recovery = "communication-phase-4a2r-v1/recovery/15-lstm-C0-r2.json"
            rows = [*rows, summarize_session(js(recovery))]
            tcp_summaries["Windows-com-recuperação"] = table(rows, complete=False)
            cost_source += " | " + SEC + recovery
        json_out("tcp-" + platform.lower() + "-sessions", rows)
        for row in rows:
            run("4A.2R2" if platform == "WSL2" else "4A.2", f"{platform}-{row['execution_index']}",
                "principal" if platform == "WSL2" else "matriz parcial",
                "desempenho de comunicação local", row["architecture"], row["seed"], "artificial",
                "contratos f32", "sessão", 5, row["rounds"], "FedAvg",
                row["mode"], platform, SEC + (recovery if platform == "Windows" and
                row["execution_index"] == 15 else path), SEC + (recovery.split("/")[0] +
                "/manifest.json" if platform == "Windows" and row["execution_index"] == 15
                else directory + "manifest.json"),
                "TCP loopback, 2 rondas de aquecimento excluídas")
        for labels, members in grouped(rows, ("architecture", "mode")):
            for metric, unit, den, vals in (
                ("latency_median", "ms", "contribuição", [m["latency_median_ms"] for m in members]),
                ("latency_p95", "ms", "contribuição", [m["latency_p95_ms"] for m in members]),
                ("contributions", "contribuições/s", "tempo das rondas medidas",
                 [m["rates"]["measured_rounds"]["contributions"] for m in members]),
                ("flow", "B", "contribuição", [m["mean_bytes"]["client_tx"] + m["mean_bytes"]["client_rx"] for m in members]),
                ("frame", "B", "contribuição", [m["mean_bytes"]["frame_bytes"] for m in members]),
                ("logical", "B", "contribuição", [m["mean_bytes"]["logical_bytes"] for m in members]),
                ("crypto", "µs", "contribuição", [m["crypto_added_us"] for m in members]),
                ("handshake", "µs", "contribuição", [m["stage_median_us"]["tls_handshake"] for m in members]),
                ("server_receive", "µs", "contribuição", [m["stage_median_us"]["receiving"] for m in members]),
                ("rss", "MiB", "sessão", [m["peak_simultaneous_rss_mib"] for m in members]),
            ):
                cost("4A.2", labels["mode"], labels["architecture"], platform, "Python / OpenSSL",
                     "6 trabalhadores e coordenador", "ver runtime", "20 rondas medidas e 2 de aquecimento",
                     metric, unit, "loopback de aplicação; fluxo sem cabeçalhos TCP/IP nem retransmissões",
                     den, "TCP", cost_source, vals)
    json_out("tcp-groups-and-pairs", tcp_summaries)

    ipc = js(IPC + "summary.json")
    ipc_runs = []
    for path in sorted((root / SEC / IPC / "matrix").glob("*.json")):
        if path.name == "complete.json":
            continue
        relative = path.relative_to(root).as_posix()
        row = json.loads(read(relative))
        case = row["case"]
        assert row["protobuf_total"] == row["protobuf_to_workers"] + row["protobuf_from_workers"]
        for direction in ("protobuf_to_workers", "protobuf_from_workers"):
            assert row[direction] == sum(s[direction] for s in row["stages"])
        ipc_runs.append(dict(case=case, source=relative, participants=5, uploaded=row["uploaded"],
                             unmask_survivors=row["unmask_survivors"],
                             stage_responses={s["stage"]: len(s["responded_ids"]) for s in row["stages"]}))
        run("4B.2", path.stem, "principal", "correção e custo do workflow",
            case["model"], case["seed"], "artificial", case["scenario"], "sessão", 5, 1,
            "FedAvg ponderado", case["method"], "WSL2", relative, SEC + IPC + "manifest.json",
            "workflow ou sessão IPC, protobuf por direção e etapa")
    json_out("secagg-participation", ipc_runs)
    json_out("secagg-groups-and-pairs", ipc)
    json_out("secagg-pilot-and-conformance", js(IPC + "pilot-and-conformance.json"))
    complement = []
    for path in sorted((root / SEC / IPC / "complement").glob("[0-9]*.json")):
        relative = path.relative_to(root).as_posix()
        row = json.loads(read(relative))
        complement.append(dict(source=relative, case=row["case"], accepted=row["accepted"],
                               abort_stage=row["abort_stage"], server_state_unchanged=row["server_state_unchanged"],
                               clipped_coordinates=row["oracle"]["clipped_coordinates"],
                               clipping_bias=row["oracle"]["clipping_max_abs_bias"],
                               error_after_clipping=row["error_vs_clipped_reference"]))
    json_out("secagg-complement", complement)
    for group in ipc["groups"]:
        stage_metrics = {f"{stage}.{metric}": stats for stage, measures in group["stages"].items()
                         for metric, stats in measures.items() if not metric.endswith("responses")}
        for metric, summary in (group["metrics"] | stage_metrics).items():
            unit = "ms" if metric.endswith("_ms") else ("MiB" if metric.endswith("_mib") else "B")
            if metric.endswith("_seconds"):
                unit = "s"
            if unit == "B" and not any(k in metric for k in ("bytes", "protobuf")):
                continue
            label = f"{group['method']} {group['scenario']}"
            costs.append(dict(phase="4B.2", mechanism=label, architecture=group["architecture"],
                              platform="WSL2", runtime="Python 3.12 / Flower 1.44",
                              processes="6 trabalhadores e auditor", threads=1,
                              workload="uma agregação sintética", metric=metric, unit=unit,
                              boundary="workflow, sessão, protobuf ou RSS conforme métrica",
                              denominator="sessão", layer="IPC", source=SEC + IPC + "summary.json",
                              release="autorizado", independent_repetitions=summary["n"],
                              n=summary["n"], mean=summary["mean"], median=summary["median"],
                              sample_std=summary["sd"], minimum=summary["min"], maximum=summary["max"]))

    for row in json.loads(read(OUT + "inventory-context.json")):
        run(**row)
    comparison_path = "paired-phase-1b-1-gru42/comparison_manifest.json"
    for pair in js(comparison_path)["pairs"]:
        run("1B.1", pair["candidate_run_id"], "piloto", "continuidade após indisponibilidade",
            "gru", 42, "ToN_IoT", internal, "run", 5, 20, "FedAvg", pair["condition_id"],
            "Windows", SEC + comparison_path, SEC + comparison_path, "in-process e validação por ronda")
    csv_out("phase-1b-pairs", cs(SEC + "paired-phase-1b-1-gru42/paired_metrics.csv"))
    for record in inventory:
        for field in ("source", "manifest"):
            name = record[field]
            if name not in sources:
                read(name)
    assert len({(r["phase"], r["identifier"]) for r in inventory}) == len(inventory)
    csv_out("experimental-inventory", inventory)
    csv_out("cost-inventory", costs)
    return outputs, sources

def verify_frozen(root=ROOT):
    rules = json.loads((root / PHASE_5A_POLICY).read_bytes())
    manifest = json.loads((root / OUT / "manifest.json").read_bytes())
    if rules["manifest"] != OUT + "manifest.json":
        raise ValueError("Unexpected Phase 5A manifest path")
    statuses = phase_5a_source_statuses(root, manifest, rules)
    for name, status in statuses.items():
        if status not in {"exact", "line-endings", "sanitized"}:
            raise ValueError(f"Phase 5A source {name}: {status}")
    aliases = rules["canonical_artifacts"]
    for name, expected in manifest["artifacts_sha256"].items():
        status = phase_5a_artifact_status(root, name, expected, aliases)
        if status not in {"exact", "canonical-alias"}:
            raise ValueError(f"Phase 5A artifact {name}: {status}")
    outputs, sources = build(root)
    if sources.keys() != manifest["source_sha256"].keys():
        raise ValueError("Phase 5A source inventory differs from the frozen manifest")
    for name, data in outputs.items():
        if name not in manifest["artifacts_sha256"] or data != phase_5a_artifact(root, name, aliases):
            raise ValueError(f"Phase 5A regenerated output differs: {name}")
    return statuses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verificar sem escrever")
    args = parser.parse_args()
    if args.check:
        verify_frozen()
        return
    outputs, sources = build()
    target = ROOT / OUT
    authored = sorted(p for p in target.iterdir() if p.name not in outputs and p.name != "manifest.json")
    hashes = {p.name: digest(p.read_bytes()) for p in authored}
    hashes.update({n: digest(data) for n, data in outputs.items()})
    outputs["manifest.json"] = json_bytes(dict(
        scope="Consolidação autorizada de resultados existentes; sem métricas restritas da Fase 3A",
        reference_commit="d1b36ca0d8bc0ce964fc49617681f3dff36e6d62",
        rounding="half-up para apresentação; cálculos sobre valores sem arredondamento intermédio",
        source_sha256=sources, artifacts_sha256=hashes,
    ))
    for name, data in outputs.items():
        path = target / name
        path.write_bytes(data)

if __name__ == "__main__":
    main()

