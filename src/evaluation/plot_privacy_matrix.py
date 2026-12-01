"""Owner-only Matplotlib figures for the consolidated matrix."""

import re
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
import numpy as np
from PIL import Image

MODELS=("gru","lstm","transformer")
LEVELS=(0,0.8,1.2,2.0)
COLORS=("#4f5965","#0072b2","#d55e00","#009e73")
LABELS=("Controlo","σ = 0,8","σ = 1,2","σ = 2,0")


def save(figure,target,name):
    figure.canvas.draw()
    bounds=figure.get_tightbbox(figure.canvas.get_renderer())
    width,height=figure.get_size_inches()
    if bounds.xmin<-.02 or bounds.ymin<-.02 or bounds.xmax>width+.02 or bounds.ymax>height+.02:
        raise ValueError(f"Figure layout exceeds its frame: {name}")
    pdf=target/f"{name}.pdf"
    png=target/f"{name}.png"
    figure.savefig(pdf,metadata={"CreationDate":None,"ModDate":None,"Title":name})
    figure.savefig(png,dpi=300)
    plt.close(figure)
    if re.search(rb"/Subtype\s*/Image\b",pdf.read_bytes()):
        raise ValueError("A vector figure contains raster images")
    with Image.open(png) as picture:
        if any(abs(axis-300)>0.1 for axis in picture.info["dpi"]):
            raise ValueError("PNG figure is missing the 300 dpi setting")
        picture.verify()


def panels(rows=1,height=3.7):
    return plt.subplots(rows,3,figsize=(11.4,height),layout="constrained",squeeze=False)


def layout(ax,title,y=None):
    ax.set_title(title,loc="left",fontweight="semibold")
    ax.grid(axis="y",alpha=.22)
    ax.set_axisbelow(True)
    ax.spines[["top","right"]].set_visible(False)
    if y:
        ax.set_ylabel(y)


def trajectory(figure,axes,grouped,metric,label,max_percent=False):
    for col,(model,ax) in enumerate(zip(MODELS,axes,strict=True)):
        for sigma,color,legend in zip(LEVELS,COLORS,LABELS,strict=True):
            rows=sorted(grouped[model,sigma,metric],key=lambda r:r["round"])
            if len(rows)!=21 or any(r["n"]!=3 for r in rows):
                raise ValueError("Trajectory requires all three seeds at each round")
            rounds=[r["round"] for r in rows]
            factor=100 if max_percent else 1
            central=np.asarray([factor*r["mean"] for r in rows])
            error=np.asarray([factor*r["sample_std"] for r in rows])
            ax.plot(rounds,central,color=color,label=legend,linewidth=1.6)
            upper=np.minimum(100,central+error) if max_percent else central+error
            ax.fill_between(rounds,np.maximum(0,central-error),upper,color=color,alpha=.12)
        layout(ax,model.upper(),label if col==0 else None)
        ax.set(xlabel="Ronda",xticks=(0,5,10,15,20),xlim=(0,20))


def legend(figure,ax):
    handles,labels=ax.get_legend_handles_labels()
    figure.legend(handles,labels,ncols=len(labels),loc="outside lower center",frameon=False)


def f1_bars(target,endpoint,scope):
    figure,rows=panels()
    limits=f1_limits(endpoint,scope)
    for col,(model,ax) in enumerate(zip(MODELS,rows[0],strict=True)):
        for i,(sigma,color,label) in enumerate(zip(LEVELS,COLORS,LABELS,strict=True)):
            r=endpoint[model,sigma,scope,"f1"]
            ax.bar(i,100*r["mean"],yerr=100*r["sample_std"],capsize=3,color=color,label=label,width=.7)
        layout(ax,model.upper(),"F1 (%)" if col==0 else None)
        ax.set(xticks=range(4),xticklabels=["0","0,8","1,2","2,0"],xlabel="σ",ylim=limits)
    figure.suptitle("F1 selecionado pela menor BCE" if scope=="selected" else "F1 na ronda 20")
    legend(figure,rows[0][0])
    save(figure,target,f"f1-{scope}")


def f1_limits(endpoint,scope):
    rows=[endpoint[model,sigma,scope,"f1"] for model in MODELS for sigma in LEVELS]
    return (min(0,*(100*(r["mean"]-r["sample_std"]) for r in rows)),
            1.05*max(100,*(100*(r["mean"]+r["sample_std"]) for r in rows)))


def figures(directory,runs,endpoints,trajectories,paired,costs,ledgers):
    target=directory/"figures"
    target.mkdir(mode=0o700,exist_ok=False)
    grouped=defaultdict(list)
    for row in trajectories:
        grouped[row["model"],row["sigma"],row["metric"]].append(row)
    endpoint={(r["model"],r["sigma"],r["scope"],r["metric"]):r for r in endpoints}
    cost={(r["model"],r["sigma"],r["metric"]):r for r in costs}
    with plt.rc_context({"font.size":10,"pdf.fonttype":42,"axes.titleweight":"semibold"}):
        for metric,title,percentage in (("loss","BCE interna",False),("f1","F1 interno (%)",True)):
            fig,axs=panels()
            trajectory(fig,axs[0],grouped,metric,title,percentage)
            fig.suptitle("Trajetórias de validação · média ± desvio-padrão amostral")
            legend(fig,axs[0][0])
            save(fig,target,f"trajectory-{metric}")
        fig,axs=panels(2,6.1)
        for axes,metric,ylabel in ((axs[0],"recall","Recall (%)"),(axs[1],"fpr","FPR (%)")):
            trajectory(fig,axes,grouped,metric,ylabel,True)
        fig.suptitle("Recall e FPR · média ± desvio-padrão amostral")
        legend(fig,axs[0][0])
        save(fig,target,"trajectory-recall-fpr")

        fig,ax=plt.subplots(figsize=(7.1,4.0),layout="constrained")
        for sigma,color,label in zip(LEVELS[1:],COLORS[1:],LABELS[1:],strict=True):
            group=defaultdict(set)
            for row in ledgers:
                if row["sigma"]==sigma:
                    group[row["round"]].add(row["epsilon"])
            if len(group)!=20 or any(len(values)!=1 for values in group.values()):
                raise ValueError("Privacy trajectory differs across equivalent schedules")
            rounds=sorted(group)
            ax.plot([0,*rounds],[0,*(next(iter(group[i])) for i in rounds)],color=color,label=label)
        layout(ax,"Orçamento RDP acumulado por cliente","ε para δ = 10⁻⁶")
        ax.set(xlabel="Ronda",xticks=(0,5,10,15,20))
        ax.legend(frameon=False)
        save(fig,target,"trajectory-epsilon")

        for scope in ("selected","final"):
            f1_bars(target,endpoint,scope)
        fig,axs=panels()
        hints={(r["model"],r["sigma"]):r for r in paired
               if r["comparison"]=="dp_vs_control" and r["scope"]=="final" and r["metric"]=="f1"}
        for col,(model,ax) in enumerate(zip(MODELS,axs[0],strict=True)):
            for position,(sigma,color) in enumerate(zip(LEVELS[1:],COLORS[1:],strict=True)):
                row=hints[model,sigma]
                ax.errorbar(position,row["mean"],yerr=row["sample_std"],fmt="o",capsize=4,color=color)
            ax.axhline(0,color="#69737c",linewidth=1)
            layout(ax,model.upper(),"Δ F1 (pp)" if col==0 else None)
            ax.set(xticks=range(3),xticklabels=["0,8","1,2","2,0"],xlabel="σ",xlim=(-.5,2.5))
        fig.suptitle("Diferenças emparelhadas DP − controlo na ronda 20")
        save(fig,target,"paired-final-f1")

        fig,axs=panels()
        for col,(model,ax) in enumerate(zip(MODELS,axs[0],strict=True)):
            for sigma,color,label in zip(LEVELS[1:],COLORS[1:],LABELS[1:],strict=True):
                eps={r["epsilon_max"] for r in runs if r["sigma"]==sigma and r["model"]==model}
                x,=eps
                r=endpoint[model,sigma,"final","f1"]
                ax.errorbar(x,100*r["mean"],yerr=100*r["sample_std"],fmt="o",capsize=4,color=color,label=label)
            layout(ax,model.upper(),"F1 (%)" if col==0 else None)
            ax.set(xlabel="ε por cliente",ylim=f1_limits(endpoint,"final"))
        fig.suptitle("Privacidade e utilidade · ronda 20")
        legend(fig,axs[0][0])
        save(fig,target,"epsilon-f1-tradeoff")

        fig,axs=panels(2,6.4)
        for row_idx,(metric,label) in enumerate((("wall_seconds","Tempo total (s)"),("local","Treino local (s)"))):
            for col,(model,ax) in enumerate(zip(MODELS,axs[row_idx],strict=True)):
                for i,(sigma,color,level) in enumerate(zip(LEVELS,COLORS,LABELS,strict=True)):
                    r=cost[model,sigma,metric]
                    ax.bar(i,r["mean"],yerr=r["sample_std"],capsize=3,width=.7,color=color,label=level)
                layout(ax,model.upper(),label if col==0 else None)
                ax.set(xticks=range(4),xticklabels=["0","0,8","1,2","2,0"],xlabel="σ")
        fig.suptitle("Custos locais WSL2 · média ± desvio-padrão amostral")
        legend(fig,axs[0][0])
        save(fig,target,"observed-costs")

        fig,axs=panels()
        for col,(model,ax) in enumerate(zip(MODELS,axs[0],strict=True)):
            for i,(sigma,color) in enumerate(zip(LEVELS,COLORS,strict=True)):
                logical=cost[model,sigma,"logical_bytes_per_direction"]["mean"]/1e6
                encoded=cost[model,sigma,"encoded_tensor_bytes"]["mean"]/1e6
                ax.bar(i-.16,logical,width=.29,color=color,label="Lógico por direção" if i==0 else None)
                ax.bar(i+.16,encoded,width=.29,color=color,alpha=.38,hatch="//",
                       label="Total serializado" if i==0 else None)
            layout(ax,model.upper(),"MB por execução" if col==0 else None)
            ax.set(xticks=range(4),xticklabels=["0","0,8","1,2","2,0"],xlabel="σ")
        fig.suptitle("Volume lógico e serialização em memória")
        legend(fig,axs[0][0])
        save(fig,target,"tensor-volumes")
    if len(list(target.glob("*.pdf")))!=10 or len(list(target.glob("*.png")))!=10:
        raise ValueError("Expected ten PDF and PNG pairs")
