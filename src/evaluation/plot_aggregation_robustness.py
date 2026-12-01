"""Draw the Phase 2C figures directly from the case and family summaries."""

import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
import numpy as np


LABELS = {"fedavg": "FedAvg", "coordinate_median": "Mediana", "trimmed_mean": "Média aparada"}
COLORS = ("#0072B2", "#D55E00", "#009E73")


def grouped_bars(ax, rows, ids, key, *, scale=1, names=None):
    data = {(r["case_id"], r["strategy"]): r[key] / scale for r in rows if r[key] is not None}
    positions = np.arange(len(ids))
    for offset, ((strategy, label), color) in enumerate(zip(LABELS.items(), COLORS), -1):
        bars = [data[case, strategy] for case in ids]
        ax.bar(positions + offset * 0.25, bars, width=0.24, label=label, color=color)
    ax.set_xticks(positions, names or ids)
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=0.28)
    ax.spines[["top", "right"]].set_visible(False)


def save(figure, directory, name):
    figure.savefig(directory / f"{name}.pdf", metadata={"CreationDate": None})
    figure.savefig(directory / f"{name}.png", dpi=300)
    plt.close(figure)


def plot_results(cases, summaries, target):
    target.mkdir()
    with plt.rc_context({"font.size": 10, "pdf.fonttype": 42, "axes.labelsize": 10,
                         "legend.frameon": False, "axes.titleweight": "bold"}):
        figure, axes = plt.subplots(1, 2, figsize=(9.4, 4.2), layout="constrained")
        grouped_bars(axes[0], cases, ["D01", "D02", "T01", "T02"], "mean_absolute",
                     names=["Dispersão\nbaixa", "Dispersão\nalta", "Controlo", "Valor\natípico"])
        axes[0].set_title("Dispersão simétrica e valor atípico")
        axes[0].set_ylabel("Distância média absoluta")
        grouped_bars(axes[1], cases, ["L01", "L02", "W01", "W02"], "mean_absolute",
                     names=["Grupos\nPesos iguais", "Grupos\nMassa igual", "Suporte\nPesos iguais",
                            "Suporte\nPesos diferentes"])
        axes[1].set_title("Heterogeneidade legítima e ponderação")
        handles, labels = axes[1].get_legend_handles_labels()
        figure.legend(handles, labels, loc="outside lower center", ncols=3)
        save(figure, target, "synthetic_distance")

        figure, axes = plt.subplots(1, 2, figsize=(8.5, 3.7), layout="constrained")
        grouped_bars(axes[0], cases, ["N01", "N02", "N03"], "max_order_difference")
        axes[0].set_title("Sensibilidade à ordem")
        axes[0].set_ylabel("Maior diferença face à ordem canónica")
        grouped_bars(axes[1], cases, ["N01", "N02", "N03"], "max_numerical_error")
        axes[1].set_title("Erro face ao estimador exato")
        axes[1].set_ylabel("Maior erro absoluto por coordenada")
        for ax in axes:
            ax.set_yscale("symlog", linthresh=1e-8)
            ax.set_ylim(bottom=0)
        axes[1].legend(loc="upper right")
        save(figure, target, "numerical_sensitivity")

        figure, axes = plt.subplots(1, 2, figsize=(8.8, 3.7), layout="constrained")
        overall = [dict(r, case_id="all") for r in summaries if r["family"] == "all"]
        for ax, title, metric, samples in zip(
            axes, ("Validação", "Agregação"), ("median_case_validation_ns", "median_case_aggregation_ns"),
            (overall[0]["cases"], overall[0]["aggregation_cases_timed"]),
        ):
            grouped_bars(ax, overall, ["all"], metric, scale=1000, names=[f"{samples} casos por estratégia"])
            ax.set_title(title)
            ax.set_ylabel("Mediana por caso, depois global (µs)")
        axes[1].legend(loc="upper right")
        save(figure, target, "observed_costs")
