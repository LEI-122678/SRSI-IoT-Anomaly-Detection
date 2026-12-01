"""Scientific figures for the completed synthetic communication matrix."""

import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.ticker import FixedLocator, NullFormatter, StrMethodFormatter
import numpy as np

MODELS = ("gru","lstm","transformer")
MODES = ("C0","C1","C2")
COLORS = ("#527590","#178775","#a34929")
LABELS = ("C0 · TCP","C1 · mTLS","C2 · mTLS + assinatura")


def save(fig,target,name):
    fig.savefig(target/(name+".pdf"),metadata={"Title":name,"CreationDate":None})
    fig.savefig(target/(name+".png"),dpi=300)
    plt.close(fig)


def layout(ax,title,ylabel):
    ax.set(title=title,ylabel=ylabel)
    ax.grid(axis="y",alpha=.22)
    ax.set_axisbelow(True)
    ax.spines[["top","right"]].set_visible(False)


def means(groups,model,mode,key):
    return groups[model,mode][key]["mean"]


def chart(groups,axes,key,title,ylabel):
    x = np.arange(3)
    for i,mode in enumerate(MODES):
        stats = [groups[m,mode][key] for m in MODELS]
        axes.bar(x+(i-1)*.23,[s["mean"] for s in stats],width=.21,
                 yerr=[np.nan if s["sd"] is None else s["sd"] for s in stats],
                 capsize=3,color=COLORS[i],label=LABELS[i])
    axes.set_xticks(x,[m.upper() for m in MODELS])
    layout(axes,title,ylabel)


def figures(directory,report,matrix):
    target = directory/"figures"
    target.mkdir(exist_ok=False)
    groups = {(r["architecture"],r["mode"]):r for r in report["groups"]}
    def caption(figure):
        if not report["complete"]:
            count = report["execution"]["completed_sessions"]
            figure.suptitle(f"Matriz parcial · {count} sessões concluídas",fontsize=11)
    style = {"font.size":10,"pdf.fonttype":42,"axes.titleweight":"semibold","figure.facecolor":"white"}
    with plt.rc_context(style):
        fig,axes = plt.subplots(1,2,figsize=(10,4.0),layout="constrained")
        caption(fig)
        chart(groups,axes[0],"median_ms","Mediana por sessão","Latência (ms)")
        chart(groups,axes[1],"p95_ms","Percentil 95 por sessão","Latência (ms)")
        fig.legend(*axes[0].get_legend_handles_labels(),loc="outside lower center",ncols=3,frameon=False)
        save(fig,target,"latencia")

        fig,axes = plt.subplots(1,3,figsize=(10,3.8),sharey=True,layout="constrained")
        caption(fig)
        for model,ax in zip(MODELS,axes,strict=True):
            for i,mode in enumerate(MODES):
                samples = sorted(row["latency"]*1e3 for s in matrix
                                 if (s["architecture"],s["mode"])==(model,mode)
                                 for item in s["rounds"] for row in item["contributions"])
                ax.step(samples,np.arange(1,len(samples)+1)/len(samples),where="post",color=COLORS[i],label=LABELS[i])
            layout(ax,model.upper(),"Fração acumulada" if model==MODELS[0] else "")
            ax.set(xlabel="Latência (ms)",xscale="log",ylim=(0,1.02))
            ax.xaxis.set_major_locator(FixedLocator([.2,1,5,20,50]))
            ax.xaxis.set_major_formatter(StrMethodFormatter("{x:g}"))
            ax.xaxis.set_minor_formatter(NullFormatter())
        fig.legend(*axes[0].get_legend_handles_labels(),loc="outside lower center",ncols=3,frameon=False)
        save(fig,target,"distribuicao-latencias")

        fig,axes = plt.subplots(1,2,figsize=(10,4.0),layout="constrained")
        caption(fig)
        chart(groups,axes[0],"contributions_s","Contribuições aceites","Contribuições/s")
        chart(groups,axes[1],"rounds_s","Rondas verificadas","Rondas/s")
        fig.legend(*axes[0].get_legend_handles_labels(),loc="outside lower center",ncols=3,frameon=False)
        save(fig,target,"throughput")

        fig,axes = plt.subplots(1,3,figsize=(10.5,4.1),sharey=True,layout="constrained")
        caption(fig)
        components = ("Tensores","Metadados e prefixo","TLS no envio","Resposta e TLS no retorno")
        for model,ax in zip(MODELS,axes,strict=True):
            for i,mode in enumerate(MODES):
                logical,frame,tx,rx = [means(groups,model,mode,key)
                                       for key in ("logical_bytes","frame_bytes","tx_bytes","rx_bytes")]
                amounts = (logical/1024,(frame-logical)/1024,(tx-frame)/1024,rx/1024)
                start = 0
                for j,(amount,color) in enumerate(zip(amounts,("#526e87","#e2a04b","#367e6c","#805194"),strict=True)):
                    ax.bar(i,amount,bottom=start,color=color,label=components[j] if i==0 else None)
                    start += amount
            ax.set_xticks(range(3),MODES)
            layout(ax,model.upper(),"KiB por contribuição" if model==MODELS[0] else "")
        fig.legend(*axes[0].get_legend_handles_labels(),loc="outside lower center",ncols=2,frameon=False)
        save(fig,target,"composicao-bytes")

        fig,axes = plt.subplots(1,2,figsize=(10,4.0),layout="constrained")
        caption(fig)
        chart(groups,axes[0],"handshake_us","Handshake TLS no cliente","Microssegundos")
        chart(groups,axes[1],"crypto_us","Digest, assinatura e verificação","Microssegundos")
        fig.legend(*axes[0].get_legend_handles_labels(),loc="outside lower center",ncols=3,frameon=False)
        save(fig,target,"custos-criptograficos")

        fig,axes = plt.subplots(1,3,figsize=(12,3.9),sharey=True,layout="constrained")
        caption(fig)
        roles = ["server",*(f"client-{i}" for i in range(5))]
        x = np.arange(len(roles)+1)
        for model,ax in zip(MODELS,axes,strict=True):
            for i,mode in enumerate(MODES):
                data = groups[model,mode]
                stats = [data["rss_by_process_mib"][p] for p in roles]+[data["simultaneous_rss_mib"]]
                ax.bar(x+(i-1)*.24,[r["mean"] for r in stats],width=.22,
                       yerr=[np.nan if r["sd"] is None else r["sd"] for r in stats],
                       capsize=2,color=COLORS[i],label=LABELS[i])
            ax.set_xticks(x,["Serv.","Cl. 0","Cl. 1","Cl. 2","Cl. 3","Cl. 4","Soma"],rotation=35)
            layout(ax,model.upper(),"Pico RSS (MiB)" if model==MODELS[0] else "")
        fig.legend(*axes[0].get_legend_handles_labels(),loc="outside lower center",ncols=3,frameon=False)
        save(fig,target,"memoria-processos")
