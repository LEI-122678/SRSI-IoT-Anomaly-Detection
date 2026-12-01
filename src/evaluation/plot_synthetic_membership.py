"""Figures of synthetic group statistics and isolated benchmark timings."""

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
import numpy as np

from src.evaluation.plot_privacy_matrix import save


def style(ax,title,y):
    ax.set_title(title,loc="left",fontweight="bold")
    ax.set_ylabel(y)
    ax.grid(axis="y",alpha=.22)
    ax.set_axisbelow(True)
    ax.spines[["top","right"]].set_visible(False)


def stats(ax,groups,key,positions,label,color,factor=1):
    values=[row["metrics"][key] for row in groups]
    ax.errorbar(positions,[v["mean"]*factor for v in values],
                yerr=[v["sample_std"]*factor for v in values],
                fmt="o",capsize=4,label=label,color=color)


def figures(output,summary,benchmark):
    dst=output/"figures"
    dst.mkdir()
    with plt.rc_context({"pdf.fonttype":42,"font.size":10}):
        fig,axes=plt.subplots(1,2,figsize=(8.4,4.2),layout="constrained",sharey=True)
        labels=(("signal","Sinal artificial"),("random_labels","Rótulos aleatórios"))
        ticks=["Controlo","σ = 1,2","σ = 2,0"]
        for ax,(regime,title) in zip(axes,labels,strict=True):
            groups=sorted((r for r in summary if r["regime"]==regime),key=lambda r:r["sigma"])
            stats(ax,groups,"loss_tv",np.arange(3)-.11,"TV observada","#0072b2")
            stats(ax,groups,"random_tv_mean",np.arange(3)+.11,"TV de referência aleatória","#d55e00")
            ax.set(xticks=range(3),xticklabels=ticks)
            style(ax,title,"Distância de variação total")
        fig.legend(*axes[0].get_legend_handles_labels(),frameon=False,ncols=2,loc="outside lower center")
        fig.suptitle("Separação agregada em dados sintéticos · média ± desvio-padrão")
        save(fig,dst,"synthetic-distribution-separation")

        fig,axes=plt.subplots(1,2,figsize=(8.4,4.2),layout="constrained",sharey=True)
        for ax,(regime,title) in zip(axes,labels,strict=True):
            groups=sorted((r for r in summary if r["regime"]==regime),key=lambda r:r["sigma"])
            stats(ax,groups,"train_accuracy",np.arange(3)-.11,"Treino","#0072b2",100)
            stats(ax,groups,"validation_accuracy",np.arange(3)+.11,"Avaliação","#009e73",100)
            ax.axhline(50,color="#777",linewidth=1,linestyle="--",label="Referência de acaso")
            ax.set(xticks=range(3),xticklabels=ticks)
            style(ax,title,"Accuracy (%)")
        fig.legend(*axes[0].get_legend_handles_labels(),frameon=False,ncols=3,loc="outside lower center")
        fig.suptitle("Utilidade e generalização sintéticas · média ± desvio-padrão")
        save(fig,dst,"synthetic-utility")

        fig,axes=plt.subplots(1,2,figsize=(8.4,4.0),layout="constrained")
        groups=benchmark["summary"]
        names=[f"{r['processes']}p × {r['threads_per_process']}t" for r in groups]
        colors=["#009e73" if r==benchmark["selected"] else "#0072b2" for r in groups]
        for ax,field,factor,title,unit in (
            (axes[0],"median_makespan_seconds",1,"Mediana por lote de experiências","Segundos"),
            (axes[1],"peak_summed_rss_bytes",1/2**20,"Máximo RSS somado observado","MiB")):
            ax.bar(range(len(groups)),[r[field]*factor for r in groups],color=colors)
            ax.set(xticks=range(len(groups)),xticklabels=names,xlabel="Processos × threads por processo")
            style(ax,title,unit)
        save(fig,dst,"cpu-benchmark")
