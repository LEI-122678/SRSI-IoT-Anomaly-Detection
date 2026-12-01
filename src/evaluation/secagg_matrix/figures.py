"""Vector scientific plots for the fixed 54-session evaluation."""

import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
import numpy as np

from .protocol import METHODS, MODELS, SCENARIOS

COLORS = ("#526e87","#178674")
LABELS = ("FedAvg","SecAgg+")
STAGE_COLOR = {"fit":"#526e87","setup":"#dd9941","share_keys":"#8c68ad",
               "collect_masked_vectors":"#178674","unmask":"#a54c38"}
STAGE_LABEL = {"fit":"Fit","setup":"Setup","share_keys":"Partilha",
               "collect_masked_vectors":"Recolha","unmask":"Desmascaramento"}


def save(figure,target,name):
    figure.savefig(target/(name+".pdf"),metadata={"Title":name,"CreationDate":None})
    figure.savefig(target/(name+".png"),dpi=300)
    plt.close(figure)


def style(axis,title,label):
    axis.set(title=title,ylabel=label)
    axis.grid(axis="y",alpha=.22)
    axis.set_axisbelow(True)
    axis.spines[["top","right"]].set_visible(False)


def legend(figure,axis,n=2):
    figure.legend(*axis.get_legend_handles_labels(),loc="outside lower center",ncols=n,frameon=False)


def panels(y_shared=True):
    return plt.subplots(1,3,figsize=(10.5,4.0),sharey=y_shared,layout="constrained")


def method_bars(directory,groups,name,key,label,scale=1,log=False):
    figure,axes = panels()
    x = np.arange(3)
    for model,axis in zip(MODELS,axes,strict=True):
        for i,method in enumerate(METHODS):
            data = [groups[model,s,method]["metrics"][key] for s in SCENARIOS]
            axis.bar(x+(i-.5)*.33,[d["mean"]/scale for d in data],yerr=[d["sd"]/scale for d in data],
                     width=.29,color=COLORS[i],capsize=3,label=LABELS[i])
        if log:
            axis.set_yscale("log")
        axis.set_xticks(x,SCENARIOS)
        style(axis,model.upper(),label if model==MODELS[0] else "")
    legend(figure,axes[0])
    save(figure,directory,name)


def figures(directory,summary):
    directory.mkdir(exist_ok=False)
    groups = {(r["architecture"],r["scenario"],r["method"]):r for r in summary["groups"]}
    paired = {(r["architecture"],r["scenario"]):r["secagg_over_fedavg"] for r in summary["paired_summary"]}
    with plt.rc_context({"font.size":10,"pdf.fonttype":42,"axes.titleweight":"bold","figure.facecolor":"white"}):
        method_bars(directory,groups,"tempo-workflow","workflow_ms","Tempo do workflow (ms)")
        method_bars(directory,groups,"precisao-numerica","rmse","RMSE face ao FedAvg ideal",log=True)
        fig,axes = plt.subplots(1,2,figsize=(10.5,4.0),layout="constrained")
        x = np.arange(3)
        scen_colors = ("#526e87","#178674","#a54c38")
        for axis,key,title in zip(axes,("workflow_ms","protobuf_bytes"),("Tempo do workflow","Volume protobuf"),strict=True):
            for i,scenario in enumerate(SCENARIOS):
                vals=[paired[m,scenario][key] for m in MODELS]
                axis.bar(x+(i-1)*.25,[v["mean"] for v in vals],yerr=[v["sd"] for v in vals],
                         width=.22,color=scen_colors[i],capsize=3,label=scenario)
            axis.axhline(1,color="#465465",linewidth=.9)
            axis.set_xticks(x,[m.upper() for m in MODELS])
            style(axis,title,"Fator SecAgg+ / FedAvg")
        legend(fig,axes[0],3)
        save(fig,directory,"sobrecarga-relativa")

        for mode,filename in (("direction","volume-por-direcao"),("stage","composicao-por-etapa")):
            fig,axes=panels()
            for model,axis in zip(MODELS,axes,strict=True):
                for i,scenario in enumerate(SCENARIOS):
                    for j,method in enumerate(METHODS):
                        data=groups[model,scenario,method]
                        if mode=="direction":
                            parts=[(data["metrics"]["protobuf_to_workers"]["mean"],"Servidor → clientes","#526e87"),
                                   (data["metrics"]["protobuf_from_workers"]["mean"],"Clientes → servidor","#dd9941")]
                            keys=[p[1] for p in parts] if i==0 and j==0 else []
                        else:
                            parts=[(sum(data["stages"][name][f]["mean"] for f in ("protobuf_to_workers","protobuf_from_workers")),
                                    STAGE_LABEL[name],STAGE_COLOR[name]) for name in data["stages"]]
                            keys=[p[1] for p in parts] if i==0 else []
                        bottom=0
                        for number,label,color in parts:
                            axis.bar(i+(j-.5)*.33,number/1024,bottom=bottom,width=.29,
                                     color=color,label=label if label in keys else None)
                            bottom+=number/1024
                axis.set_xticks(x,SCENARIOS)
                axis.set_xlabel("FedAvg à esquerda · SecAgg+ à direita")
                style(axis,model.upper(),"Payload protobuf (KiB)" if model==MODELS[0] else "")
            legend(fig,axes[0],2 if mode=="direction" else 3)
            save(fig,directory,filename)

        fig,axis = plt.subplots(figsize=(7.8,3.8),layout="constrained")
        representatives = [groups[MODELS[0],s,"fedavg"]["metrics"]["contributors"]["mean"] for s in SCENARIOS]
        final = [groups[MODELS[0],s,"secaggplus"]["stages"]["unmask"]["responses"]["mean"] for s in SCENARIOS]
        for i,(values,label,color) in enumerate(((representatives,"Vetores no agregado · ambos os métodos",COLORS[0]),
                                                 (final,"Respostas na etapa final · SecAgg+",COLORS[1]))):
            axis.bar(x+(i-.5)*.33,values,width=.29,color=color,label=label)
        axis.set_xticks(x,["D0 · todos","D1 · antes do envio","D2 · na etapa final"])
        axis.set_ylim(0,5.7)
        axis.set_yticks(range(6))
        style(axis,"Disponibilidade nos workflows aceites","Clientes por sessão")
        legend(fig,axis)
        save(fig,directory,"disponibilidade")

        fig,axes = plt.subplots(1,3,figsize=(11,4.2),sharey=True,layout="constrained")
        roles = ["server",*(f"client-{i}" for i in range(1,6))]
        roles_x = np.arange(7)
        for model,axis in zip(MODELS,axes,strict=True):
            for i,method in enumerate(METHODS):
                data = groups[model,"D0",method]
                values = [data["rss_by_worker_mib"][role] for role in roles]+[data["metrics"]["rss_workers_mib"]]
                axis.bar(roles_x+(i-.5)*.33,[v["mean"] for v in values],yerr=[v["sd"] for v in values],
                         width=.29,color=COLORS[i],capsize=2,label=LABELS[i])
            axis.set_xticks(roles_x,["Serv.","Cl. 1","Cl. 2","Cl. 3","Cl. 4","Cl. 5","Soma"],rotation=35)
            style(axis,model.upper(),"RSS de pico D0 (MiB)" if model==MODELS[0] else "")
        legend(fig,axes[0])
        save(fig,directory,"memoria-processos")
