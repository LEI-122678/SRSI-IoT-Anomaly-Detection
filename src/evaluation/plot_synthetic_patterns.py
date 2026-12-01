"""Figures of aggregate synthetic probe metrics."""

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
import numpy as np

from src.evaluation.plot_privacy_matrix import save
from src.evaluation.plot_synthetic_membership import style, stats


def figures(directory,summary,references):
    target=directory/"figures"
    target.mkdir()
    groups=summary["conditions"]
    positions=np.arange(3)
    labels=("Controlo","σ = 1,2","σ = 2,0")
    with plt.rc_context({"pdf.fonttype":42,"font.size":10}):
        fig,axes=plt.subplots(1,3,figsize=(10.5,4),layout="constrained")
        for ax,field,title,unit in (
            (axes[0],"mae","Erro absoluto médio","MAE"),
            (axes[1],"mse","Erro quadrático médio","MSE"),
            (axes[2],"cosine","Alinhamento com o eixo-alvo","Similaridade cosseno")):
            stats(ax,groups,field,positions,"Média ± desvio-padrão","#0072b2")
            truth=references["model_independent"]["target"][field]
            orthogonal=references["model_independent"]["orthogonal"][field]
            ax.axhline(truth,color="#009e73",linestyle="--",label="Referência-alvo")
            ax.axhline(orthogonal,color="#d55e00",linestyle=":",label="Referência ortogonal")
            ax.set(xticks=positions,xticklabels=labels)
            style(ax,title,unit)
        fig.legend(*axes[0].get_legend_handles_labels(),loc="outside lower center",ncols=3,frameon=False)
        save(fig,target,"public-pattern-alignment")

        fig,axes=plt.subplots(1,2,figsize=(8.4,4),layout="constrained")
        for field,label,offset,color in (
            ("class_contrast","Classe",-.2,"#0072b2"),
            ("correlated_axis_contrast","Correlacionado",0,"#d55e00"),
            ("unused_axis_contrast","Controlo negativo",.2,"#009e73")):
            stats(axes[0],groups,field,positions+offset,label,color)
        axes[0].axhline(0,color="#777",linewidth=1)
        style(axes[0],"Contrastes de resposta","Diferença de logits ÷ 2")
        stats(axes[1],groups,"validation_accuracy",positions,"Avaliação","#0072b2",100)
        axes[1].axhline(50,color="#777",linestyle=":",label="Acaso equilibrado")
        style(axes[1],"Utilidade em avaliação equilibrada","Accuracy (%)")
        for ax in axes:
            ax.set(xticks=positions,xticklabels=labels)
        handles,legends=axes[0].get_legend_handles_labels()
        extra,extra_names=axes[1].get_legend_handles_labels()
        fig.legend(handles+extra,legends+extra_names,ncols=3,loc="outside lower center",frameon=False)
        save(fig,target,"public-responses-and-utility")
