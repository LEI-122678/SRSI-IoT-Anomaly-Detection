"""Consolidate fixed 5D.2 results in their respective disclosure boundaries."""
import argparse
from collections import defaultdict
import csv
from itertools import product
from pathlib import Path
from statistics import mean, stdev

from src.evaluation import phase_5d2_design as d
from src.evaluation.phase_5d2_inference import summarize

LABELS = {"local":"Local","central":"Centralizado","fedavg":"FedAvg"}
COLORS = ("#1D6779","#AF5B30","#634D92")
INFERENCE_FIELDS = (
    "median_batch_ms","p95_batch_ms","amortized_window_ms","windows_per_second",
    "cpu_seconds","wall_seconds","cpu_one_core_percent","rss_before_model_bytes",
    "rss_after_model_bytes","rss_process_peak_bytes","rss_init_delta_bytes",
    "rss_peak_above_before_bytes","parameter_bytes","parameters","buffers","buffer_elements",
)
SYNTHETIC = "results/security/phase-5d2-inference-v1"

def csv_file(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

def collect_private(root):
    c = d.protocol()
    done = d.read(root/"complete.json")
    if done != dict(local=45,central=9,reused_fedavg=9,pilots_included=2,reserved_ip_count_used=0):
        raise ValueError("Incomplete real experiment")
    plan = d.learning_plan(c)
    endpoints, private_costs, private_partition = [],[],{}
    for case in plan:
        folder = root/d.identifier(case)
        row = d.read(folder/"report.json")
        expected_rounds = list(range(21))
        if (row["case"]!=case or [r["round"] for r in row["history"]]!=expected_rounds or
                row["budget"]!=d.budget(row["windows"],c["batch_size"],c["epochs"])):
            raise ValueError("Archived training design differs")
        if (sum(h["examples"] for h in row["history"])!=row["budget"]["examples"] or
                sum(h["steps"] for h in row["history"])!=row["budget"]["steps"]):
            raise ValueError("Archived exposure count differs")
        validate_history(row["history"],c)
        if case["arm"]=="local":
            info = dict(client=case["client"],windows=row["windows"],positive=row["positives"],
                        negative=row["windows"]-row["positives"])
            if private_partition.setdefault(case["client"],info)!=info:
                raise ValueError("Partition distribution changed across runs")
        private_costs.append(dict(**case,**row["budget"],windows=row["windows"],
            setup_seconds=row["setup_seconds"],persistence_seconds=row["persistence_seconds"],
            runner_seconds=row["elapsed_seconds"],train_seconds=sum(h["train_seconds"] for h in row["history"]),
            eval_seconds=sum(h["eval_seconds"] for h in row["history"]),
            background_before=row["background_cpu_before_percent"],
            background_after=row["background_cpu_after_percent"]))
        endpoints.extend(as_endpoints(case,row["history"]))
    for ref in d.read(root/"references.json"):
        case = dict(model=ref["model"],seed=ref["seed"],arm="fedavg",client=None)
        validate_history(ref["history"],c)
        endpoints.extend(as_endpoints(case,ref["history"]))
        private_costs.append(dict(**case,runner_seconds=ref["runner_seconds"],
            steps=sum(d.budget(p["windows"],c["batch_size"],c["epochs"])["steps"] for p in private_partition.values()),
            examples=c["train_windows"]*c["epochs"],exposures_per_window=c["epochs"]))
    private_costs.sort(key=lambda r:(r["model"],r["seed"],r["arm"],r["client"] if r["client"] is not None else -1))
    return endpoints, private_costs, list(private_partition.values())

def as_endpoints(case,history):
    return [dict(**case,endpoint=key,**row)
            for key,row in (("initial",history[0]),("final",history[-1]),("selected",d.selected(history)))]

def validate_history(history,c):
    for row in history:
        recalculated = d.metrics(**{k:row[k] for k in ("tn","fp","fn","tp","loss")})
        if (recalculated["denominators"]["loss"]!=c["validation_windows"] or
                any(recalculated[k]!=row[k] for k in recalculated)):
            raise ValueError("Classification denominators or metrics differ")

def compare(endpoints):
    groups = defaultdict(list)
    for row in endpoints:
        groups[(row["model"],row["seed"],row["endpoint"],row["arm"])].append(row)
    macros, differences = [],[]
    models = sorted({row["model"] for row in endpoints})
    seeds = sorted({row["seed"] for row in endpoints})
    for model,seed,scope in product(models,seeds,("initial","final","selected")):
        values = {}
        for arm in LABELS:
            rows = groups[(model,seed,scope,arm)]
            if (arm=="local" and {r["client"] for r in rows}!=set(range(5))) or len(rows)!=(5 if arm=="local" else 1):
                raise ValueError("Missing or repeated arm members")
            metric_stats = {metric:d.describe([r[metric] for r in rows]) for metric in d.METRICS}
            values[arm] = {m:stats["mean"] for m,stats in metric_stats.items()}
            for metric,stats in metric_stats.items():
                macros.append(dict(model=model,seed=seed,endpoint=scope,arm=arm,metric=metric,
                                   member_rounds="|".join(str(r["round"]) for r in rows),**stats))
        for left,right in d.PAIRS:
            for metric in d.METRICS:
                a,b = values[left][metric],values[right][metric]
                differences.append(dict(model=model,seed=seed,endpoint=scope,contrast=f"{left}-{right}",metric=metric,
                                        left=a,right=b,delta=d.difference(a,b)))
    grouped = defaultdict(list)
    for row in differences:
        keys = ("model","endpoint","contrast","metric")
        grouped[tuple(row[k] for k in keys)].append(row["delta"])
    pairs = [dict(zip(keys,key,strict=True),**d.describe(values)) for key,values in grouped.items()]
    return macros,differences,pairs

def plot_init(root):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,
                          "axes.axisbelow":True,"pdf.fonttype":42})
    figdir = root/"figures"
    figdir.mkdir()

    def save(fig,name):
        fig.tight_layout()
        fig.savefig(figdir/(name+".pdf"),metadata={"Creator":"SRSI Phase 5D.2"})
        fig.savefig(figdir/(name+".png"),dpi=300)
        plt.close(fig)
    return plt,save

def private_figures(root,individual,macros,pairs):
    plt,save = plot_init(root)
    models = list(d.COUNTS)
    arms = list(LABELS)
    titles = {"final":"Época/ronda 20","selected":"Estado selecionado por BCE"}

    def compare_metrics(metrics):
        fig,axes = plt.subplots(len(metrics),2,figsize=(8,2.7*len(metrics)),squeeze=False)
        for i,metric in enumerate(metrics):
            for j,(endpoint,title) in enumerate(titles.items()):
                ax = axes[i,j]
                for k,arm in enumerate(arms):
                    stats = [d.describe([r["mean"] for r in macros
                             if (r["model"],r["endpoint"],r["arm"],r["metric"])==(m,endpoint,arm,metric)])
                             for m in models]
                    positions = [t+(k-1)*.23 for t in range(3)]
                    # Empty/undefined points are omitted, with counts available in the private table.
                    valid = [(pos,s) for pos,s in zip(positions,stats,strict=True) if s["mean"] is not None]
                    if valid:
                        ax.errorbar([v[0] for v in valid],[v[1]["mean"] for v in valid],
                                    yerr=[v[1]["sample_std"] or 0 for v in valid],
                                    fmt="o",capsize=3,color=COLORS[k],label=LABELS[arm])
                ax.set_xticks(range(len(models)),[m.upper() for m in models])
                ax.set_ylabel(metric.upper() if metric in {"f1","fpr"} else metric.capitalize())
                if i==0:
                    ax.set_title(title)
                ax.set_ylim(-.03,1.08)
                ax.grid(axis="y",alpha=.20)
        axes[0,-1].legend(frameon=False,loc="best")
        return fig

    save(compare_metrics(["f1"]),"f1-tres-estrategias")
    save(compare_metrics(["precision","recall","fpr"]),"precision-recall-fpr")
    fig,ax = plt.subplots(figsize=(8,3.8))
    for k,model in enumerate(models):
        for seed_index,seed in enumerate((42,123,2026)):
            values = [r["f1"] for r in individual if r["arm"]=="local" and r["endpoint"]=="final"
                      and (r["model"],r["seed"])==(model,seed)]
            xs = [k+(seed_index-1)*.21+(j-2)*.028 for j in range(len(values))]
            ax.scatter(xs,values,color=COLORS[seed_index],s=22,label=str(seed) if k==0 else None)
    ax.set_xticks(range(len(models)),[m.upper() for m in models])
    ax.set_ylabel("F1 na época 20 por cliente")
    ax.legend(title="Seed",frameon=False)
    save(fig,"variabilidade-clientes")
    fig,axes = plt.subplots(1,2,figsize=(8,3.6),sharey=True)
    for ax,(phase,title) in zip(axes,titles.items(),strict=True):
        for i,((a,b),color) in enumerate(zip(d.PAIRS,COLORS,strict=True)):
            rows = [next(x for x in pairs if (x["model"],x["endpoint"],x["contrast"],x["metric"])
                         ==(m,phase,f"{a}-{b}","f1")) for m in models]
            ax.errorbar([x["mean"] for x in rows],[k+(i-1)*.21 for k in range(3)],
                        xerr=[x["sample_std"] for x in rows],fmt="o",capsize=3,color=color,
                        label=f"{LABELS[a]} − {LABELS[b]}")
        ax.axvline(0,color="#777777",linestyle=":")
        ax.set_yticks(range(3),[m.upper() for m in models])
        ax.set_title(title)
        ax.set_xlabel("Diferença emparelhada de F1")
    axes[-1].legend(frameon=False,fontsize=8)
    save(fig,"diferencas-emparelhadas")

def private(root,attestation):
    individual,costs,partitions = collect_private(root)
    macros,differences,pairs = compare(individual)
    output = root/"academic"
    output.mkdir()
    d.write(output/"classification-endpoints.json",individual)
    csv_file(output/"classification-endpoints.csv",
             [{k:v for k,v in row.items() if k not in ("denominators",)} for row in individual])
    csv_file(output/"local-and-arm-summary.csv",macros)
    csv_file(output/"paired-by-seed.csv",differences)
    csv_file(output/"paired-summary.csv",pairs)
    csv_file(output/"training-costs.csv",costs)
    csv_file(output/"class-distribution-by-client.csv",partitions)
    private_figures(output,individual,macros,pairs)
    manifest = {f.relative_to(root).as_posix():d.digest(f) for f in sorted(root.rglob("*")) if f.is_file()}
    d.write(root/"integrity.private.json",manifest)
    if any(d.digest(root/n)!=h for n,h in manifest.items()):
        raise ValueError("Restricted archive verification failed")
    d.write(attestation,dict(scope="administrative only",real_non_private=True,real_local=45,real_central=9,
        archived_fedavg_reused=9,pilots_included=2,checkpoints_local_only=108,validation_is_internal=True,
        reserved_ip_count_used=0,restricted_archive_verified=True,private_metrics_exported=False))

def public_figures(root,rows):
    plt,save = plot_init(root)
    models = list(d.COUNTS)
    for fields,labels,name in (
        (("p95_batch_ms","windows_per_second"),("Latência p95 por lote (ms)","Throughput (janelas/s)"),"latencia-throughput"),
        (("cpu_one_core_percent","rss_process_peak_bytes"),("CPU equivalente a um núcleo (%)","Pico de RSS do processo (MiB)"),"cpu-memoria"),
    ):
        fig,axes = plt.subplots(1,2,figsize=(8,3.5))
        for ax,field,ylabel in zip(axes,fields,labels,strict=True):
            for i,batch in enumerate((1,32)):
                groups = [next(row for row in rows if (row["model"],row["batch"],row["metric"])==(model,batch,field))
                          for model in models]
                scale = 2**20 if field.endswith("_bytes") else 1
                ax.errorbar([x+(-.13 if i==0 else .13) for x in range(3)],
                            [r["mean"]/scale for r in groups],yerr=[r["sample_std"]/scale for r in groups],
                            fmt="o",capsize=4,color=COLORS[i],label=f"Lote {batch}")
            ax.set_xticks(range(3),[m.upper() for m in models])
            ax.set_ylabel(ylabel)
            ax.grid(axis="y",alpha=.23)
        axes[-1].legend(frameon=False)
        fig.suptitle("Inferência artificial · média ± desvio-padrão de três processos",fontsize=11)
        save(fig,name)

def read_synthetic(root):
    import math

    cases = d.inference_plan(d.protocol())
    if d.read(root/"plan.json")!=cases:
        raise ValueError("Inference plan differs")
    before = d.read(root/"pre-run.json")
    for folder,label in ((d.ROOT,"source_sha256"),(root,"artifacts_sha256")):
        if any(d.digest(folder/n)!=h for n,h in before[label].items()):
            raise ValueError("Frozen experiment inputs differ")
    processes = d.read(root/"processes.json")
    if [p["order"] for p in processes]!=list(range(1,19)) or any(p["exit_code"] for p in processes):
        raise ValueError("Worker completion differs")
    rows = []
    for i,case in enumerate(cases,1):
        x = d.read(root/f"{i:02}.json")
        if (x["case"]!=case or x["warmup_calls"]!=10 or x["torch_threads"]!=1 or x["interop_threads"]!=1
                or x["parameters"]!=d.COUNTS[case["model"]] or x["parameter_bytes"]!=4*x["parameters"]):
            raise ValueError("Inference record differs from frozen cell")
        values = summarize(x["samples_ns"],case["batch"],round(x["cpu_seconds"]*1e9),round(x["wall_seconds"]*1e9))
        if not all(math.isclose(x[k],v,rel_tol=1e-12,abs_tol=1e-12) for k,v in values.items()):
            raise ValueError("Inference metric mismatch")
        if (x["rss_init_delta_bytes"]!=x["rss_after_model_bytes"]-x["rss_before_model_bytes"] or
                x["rss_peak_above_before_bytes"]!=x["rss_process_peak_bytes"]-x["rss_before_model_bytes"] or
                x["rss_process_peak_bytes"]<max(x[k] for k in ("rss_after_model_bytes","rss_before_model_bytes","rss_after_forward_bytes"))):
            raise ValueError("Inference memory mismatch")
        rows.append(dict(**case,**{n:x[n] for n in INFERENCE_FIELDS}))
    return rows

def public(root):
    values = read_synthetic(root)
    report = []
    for m,b,field in product(d.COUNTS,(1,32),INFERENCE_FIELDS):
        vals = [row[field] for row in values if row["model"]==m and row["batch"]==b]
        if len(vals)!=3:
            raise ValueError("Inference replication mismatch")
        report.append(dict(model=m,batch=b,metric=field,n=3,mean=mean(vals),sample_std=stdev(vals)))
    csv_file(root/"workers.csv",values)
    csv_file(root/"summary.csv",report)
    units = {
        "median_batch_ms":("ms","lote","forward individual"),
        "p95_batch_ms":("ms","lote","forward individual"),
        "amortized_window_ms":("ms","janela","bloco dos 100 forwards"),
        "windows_per_second":("janelas/s","bloco de 100 forwards","tempo de parede medido"),
        "cpu_seconds":("s","bloco de 100 forwards","CPU do processo"),
        "wall_seconds":("s","bloco de 100 forwards","relógio de parede"),
        "cpu_one_core_percent":("% de um núcleo","bloco de 100 forwards","CPU e parede no mesmo bloco"),
        "rss_before_model_bytes":("B","processo","após importação, antes do modelo"),
        "rss_after_model_bytes":("B","processo","após inicializar o modelo"),
        "rss_process_peak_bytes":("B","processo","pico do working set registado pelo SO"),
        "rss_init_delta_bytes":("B","processo","RSS depois menos antes da inicialização"),
        "rss_peak_above_before_bytes":("B","processo","pico menos RSS antes do modelo"),
        "parameter_bytes":("B","modelo","representação float32"),
        "parameters":("parâmetros","modelo","contagem treinável"),
        "buffers":("tensores","modelo","contagem de buffers"),
        "buffer_elements":("elementos","modelo","soma dos elementos dos buffers"),
    }
    cost_inventory = []
    for row in report:
        unit,denominator,boundary = units[row["metric"]]
        cost_inventory.append(dict(phase="5D.2",purpose="inferência artificial",platform="Windows",
            numerical_threads=1,interop_threads=1,release="sintético autorizado",unit=unit,
            denominator=denominator,boundary=boundary,**row))
    csv_file(root/"cost-inventory-supplement.csv",cost_inventory)
    public_figures(root,report)
    d.write(root/"manifest.json",dict(source_sha256={
        **d.read(root/"pre-run.json")["source_sha256"],
        Path(__file__).relative_to(d.ROOT).as_posix():d.digest(Path(__file__)),
    },artifacts_sha256={f.relative_to(root).as_posix():d.digest(f)
                       for f in sorted(root.rglob("*")) if f.is_file()}))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root",type=Path)
    parser.add_argument("--attestation",type=Path)
    parser.add_argument("--synthetic-root",type=Path)
    opt = parser.parse_args()
    if opt.private_root:
        if not opt.attestation:
            raise ValueError("Specify the administrative attestation destination")
        private(opt.private_root,opt.attestation)
    if opt.synthetic_root:
        public(opt.synthetic_root)

if __name__=="__main__":
    main()

