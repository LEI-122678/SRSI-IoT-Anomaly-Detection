"""Scientific figures for the benign Phase 2B aggregation comparison."""

import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter
import numpy as np


MODELS = {"gru": "GRU", "lstm": "LSTM", "transformer": "Transformer"}
STRATEGIES = {"fedavg": "FedAvg", "coordinate_median": "Mediana", "trimmed_mean": "Média aparada"}
COLORS = {"fedavg": "#256189", "coordinate_median": "#A05022", "trimmed_mean": "#326C57"}
MARKERS = ("o", "s", "^")


def save(figure, directory, name):
    figure.savefig(directory/f"{name}.pdf")
    figure.savefig(directory/f"{name}.png", dpi=300)
    plt.close(figure)


def label_axes(axis, ylabel=None, xlabel=None):
    if ylabel:
        axis.set_ylabel(ylabel)
    if xlabel:
        axis.set_xlabel(xlabel)
    axis.grid(axis="y", color="#C9D1D8", linewidth=0.6)
    axis.set_axisbelow(True)


def legend(figure, strategies=STRATEGIES, title=None):
    handles = [Line2D([], [], color=COLORS[strategy], label=STRATEGIES[strategy]) for strategy in strategies]
    figure.legend(handles=handles, loc="outside lower center", frameon=False, ncols=len(handles), title=title)


def group(rows, model, strategy, metric):
    return [row[metric] for row in rows
            if row["model"] == model and row["strategy"] == strategy and row[metric] is not None]


def curves(axis, history, model, metric, percentage):
    rounds = np.arange(21)
    for strategy in STRATEGIES:
        series = np.asarray([
            [row[metric] for row in history
             if row["model"] == model and row["strategy"] == strategy and row["seed"] == seed]
            for seed in (42, 123, 2026)
        ])
        center = series.mean(axis=0)
        sd = series.std(axis=0, ddof=1)
        low, high = (center - sd).clip(0), center + sd
        if percentage:
            high = high.clip(0, 1)
        axis.plot(rounds, center, color=COLORS[strategy], linewidth=1.5)
        axis.fill_between(rounds, low, high, color=COLORS[strategy], alpha=0.14, linewidth=0)
    axis.set_xlim(0, 20)
    axis.set_xticks(range(0, 21, 5))
    if percentage:
        axis.set_ylim(0, 1)
        axis.yaxis.set_major_formatter(PercentFormatter(1))



def series_points(axis, rows, metric, factor=1, strategies=STRATEGIES):
    offsets = np.linspace(-0.2, 0.2, len(strategies))
    for offset, strategy in zip(offsets, strategies, strict=True):
        color = COLORS[strategy]
        for x, model in enumerate(MODELS):
            values = np.asarray(group(rows, model, strategy, metric)) * factor
            if not len(values):
                continue
            axis.errorbar(x + offset, values.mean(), values.std(ddof=1), fmt="D", color=color,
                          capsize=3, markersize=4, linewidth=1.0, zorder=3)
            for i, (value, marker) in enumerate(zip(values, MARKERS, strict=True)):
                axis.scatter(x + offset + (i-1)*0.022, value, s=12, facecolors="white",
                             edgecolors=color, linewidths=0.75, marker=marker, zorder=4)
    axis.set_xticks(range(len(MODELS)), MODELS.values())
    axis.set_xlim(-0.5, len(MODELS)-0.5)


def bars(axis, rows, metric, divisor, strategies=STRATEGIES):
    width = 0.25
    offsets = (np.arange(len(strategies))-(len(strategies)-1)/2)*width
    for offset, strategy in zip(offsets, strategies, strict=True):
        sets = [np.asarray(group(rows, model, strategy, metric))/divisor for model in MODELS]
        axis.bar(np.arange(3)+offset, [values.mean() for values in sets],
                 yerr=[values.std(ddof=1) for values in sets], width=0.22, capsize=3,
                 color=COLORS[strategy], label=STRATEGIES[strategy])
    axis.set_xticks(range(len(MODELS)), MODELS.values())
    axis.set_ylim(bottom=0)


def plot_utility(destination, runs, history, pairs, costs):
    directory = destination/"figures"
    directory.mkdir(exist_ok=False)
    options = {"font.family": "DejaVu Sans", "font.size": 9, "pdf.fonttype": 42,
               "axes.spines.top": False, "axes.spines.right": False,
               "figure.constrained_layout.use": True}
    with plt.rc_context(options):
        for metric, ylabel, name, pct in (
            ("loss", "BCE de validação", "01_validation_bce", False),
            ("f1", "F1-score", "02_validation_f1", True),
        ):
            figure, axes = plt.subplots(1, 3, figsize=(9.2, 3.5), sharey=True)
            for index, (axis, (model, label)) in enumerate(zip(axes, MODELS.items(), strict=True)):
                curves(axis, history, model, metric, pct)
                axis.set_title(label)
                label_axes(axis, ylabel if index == 0 else None, "Ronda")
            if not pct:
                axes[0].set_ylim(bottom=0)
            legend(figure, title="Média ± 1 DP amostral")
            save(figure, directory, name)

        figure, axes = plt.subplots(2, 3, figsize=(9.2, 5.4), sharex=True, sharey=True)
        for i, (model, label) in enumerate(MODELS.items()):
            axes[0, i].set_title(label)
            for j, (metric, ylabel) in enumerate((("recall", "Recall"), ("fpr", "Taxa de falsos positivos"))):
                curves(axes[j, i], history, model, metric, True)
                label_axes(axes[j, i], ylabel if i == 0 else None, "Ronda" if j else None)
        legend(figure, title="Média ± 1 DP amostral")
        save(figure, directory, "03_validation_recall_fpr")

        for key, name, title in (
            ("best_f1", "04_f1_selected", "Checkpoint selecionado pela menor BCE"),
            ("last_f1", "05_f1_final", "Ronda 20"),
        ):
            figure, axis = plt.subplots(figsize=(7.1, 3.9))
            series_points(axis, runs, key)
            axis.set_ylim(0, 1)
            axis.yaxis.set_major_formatter(PercentFormatter(1))
            axis.set_title(title, loc="left")
            label_axes(axis, "F1-score")
            legend(figure, title="Média ± 1 DP · ○ 42 · □ 123 · △ 2026")
            save(figure, directory, name)

        alternatives = tuple(strategy for strategy in STRATEGIES if strategy != "fedavg")
        figure, axes = plt.subplots(1, 3, figsize=(9.2, 3.7))
        for axis, (metric, ylabel) in zip(axes, (
            ("f1", "Δ F1 (pp)"), ("recall", "Δ recall (pp)"), ("fpr", "Δ FPR (pp)"),
        ), strict=True):
            rows = [row for row in pairs if row["metric"] == metric and row["scope"] == "final"]
            series_points(axis, rows, "delta", strategies=alternatives)
            axis.axhline(0, linewidth=0.8, color="#3E4851")
            label_axes(axis, ylabel)
        legend(figure, alternatives, "Ronda 20 · candidato menos FedAvg · média ± 1 DP")
        save(figure, directory, "06_paired_differences")

        figure, axes = plt.subplots(1, 3, figsize=(9.2, 4))
        for axis, (metric, ylabel, divisor, strategies) in zip(axes, (
            ("elapsed_seconds", "Tempo total (s)", 1, STRATEGIES),
            ("aggregation_seconds", "Agregação acumulada (ms)", 0.001, alternatives),
            ("rss_max_observed_bytes", "RSS máximo amostrado (MiB)", 2**20, STRATEGIES),
        ), strict=True):
            bars(axis, costs, metric, divisor, strategies)
            label_axes(axis, ylabel)
        legend(figure, title="Média ± 1 DP · tempos detalhados disponíveis para os candidatos")
        save(figure, directory, "07_execution_costs")

        figure, axes = plt.subplots(1, 2, figsize=(8.7, 4))
        bars(axes[0], costs, "logical_bytes_per_direction", 1e6)
        label_axes(axes[0], "Volume lógico por direção (MB)")
        bars(axes[1], costs, "encoded_tensor_bytes_observed", 1e6, alternatives)
        label_axes(axes[1], "Codificação observada em memória (MB)")
        legend(figure, title="Codificação instrumentada nos candidatos · sem tráfego de rede")
        save(figure, directory, "08_tensor_volumes")
