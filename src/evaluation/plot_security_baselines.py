"""Publication figures for the benign security baseline matrix."""

import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator, PercentFormatter
import numpy as np


LABELS = {"gru": "GRU", "lstm": "LSTM", "transformer": "Transformer"}
COLORS = {"gru": "#256189", "lstm": "#A05022", "transformer": "#326C57"}
SEEDS = (42, 123, 2026)
MARKERS = ("o", "s", "^")


def save(figure, directory, name):
    figure.savefig(directory / f"{name}.pdf")
    figure.savefig(directory / f"{name}.png", dpi=300)
    plt.close(figure)


def style(axis, ylabel, xlabel=None):
    axis.set_ylabel(ylabel)
    if xlabel:
        axis.set_xlabel(xlabel)
    axis.grid(axis="y", color="#C9D1D8", linewidth=0.6, alpha=0.75)
    axis.set_axisbelow(True)


def curve(axis, history, key, label, percent):
    rounds = np.arange(21)
    for model, display in LABELS.items():
        values = np.asarray([
            [row[key] for row in history if row["model"] == model and row["seed"] == seed]
            for seed in SEEDS
        ])
        mean = values.mean(axis=0)
        std = values.std(axis=0, ddof=1)
        low, high = mean - std, mean + std
        color = COLORS[model]
        axis.plot(rounds, mean, color=color, label=display, linewidth=1.6)
        axis.fill_between(rounds, low.clip(0), high.clip(0, 1) if percent else high,
                          color=color, alpha=0.14, linewidth=0)
    axis.set_xlim(0, 20)
    axis.set_xticks(range(0, 21, 4))
    if percent:
        axis.set_ylim(0, 1)
        axis.yaxis.set_major_formatter(PercentFormatter(1))
    else:
        axis.set_ylim(bottom=0)
    style(axis, label, "Ronda")


def scatter_means(axis, rows, key, label, percent=False):
    for index, (model, display) in enumerate(LABELS.items()):
        members = [row for row in rows if row["model"] == model]
        values = np.asarray([row[key] for row in members])
        color = COLORS[model]
        axis.errorbar(index, values.mean(), values.std(ddof=1), fmt="D", color=color,
                      markersize=5, elinewidth=1.2, capsize=4)
        for offset, marker, value, seed in zip((-0.15, 0.13, 0.24), MARKERS, values, SEEDS, strict=True):
            axis.scatter(index + offset, value, marker=marker, s=24, facecolors="white",
                         edgecolors=color, zorder=3, label=str(seed) if index == 0 else None)
    axis.set_xticks(range(len(LABELS)), LABELS.values())
    axis.set_xlim(-0.4, len(LABELS) - 0.55)
    if percent:
        axis.yaxis.set_major_formatter(PercentFormatter(1))
        axis.set_ylim(0, 1)
    else:
        axis.set_ylim(bottom=0)
    style(axis, label)
    axis.legend(title="Seed", loc="lower right" if percent else "upper left", frameon=False, ncols=3)


def plot_baselines(destination, rows, history):
    directory = destination / "figures"
    directory.mkdir(exist_ok=False)
    with plt.rc_context({
        "font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
        "axes.spines.right": False, "pdf.fonttype": 42, "figure.constrained_layout.use": True,
    }):
        for metric, label, name, percent in (
            ("loss", "BCE de validação", "01_validation_loss", False),
            ("f1", "F1-score", "02_validation_f1", True),
        ):
            figure, axis = plt.subplots(figsize=(7.1, 3.8))
            curve(axis, history, metric, label, percent)
            axis.legend(title="Média ± 1 DP amostral", frameon=False)
            save(figure, directory, name)

        figure, axes = plt.subplots(1, 2, figsize=(8.4, 3.5))
        curve(axes[0], history, "recall", "Recall", True)
        curve(axes[1], history, "fpr", "Taxa de falsos positivos", True)
        axes[1].legend(title="Média ± 1 DP amostral", frameon=False)
        save(figure, directory, "03_validation_recall_fpr")

        figure, axis = plt.subplots(figsize=(6, 3.8))
        scatter_means(axis, rows, "best_f1", "F1-score · checkpoint selecionado", True)
        axis.set_title("Losango e barras representam média ± 1 DP amostral", fontsize=9, loc="left")
        save(figure, directory, "04_f1_selected_by_architecture")

        figure, axes = plt.subplots(1, 3, figsize=(8.5, 3.7), sharey=True)
        for axis, (model, display) in zip(axes, LABELS.items(), strict=True):
            members = [row for row in rows if row["model"] == model]
            for index, (row, marker) in enumerate(zip(members, MARKERS, strict=True)):
                x = np.array([0, 1]) + (index - 1) * 0.07
                axis.plot(x, [row["best_f1"], row["last_f1"]], color=COLORS[model],
                          marker=marker, linewidth=1, label=str(row["seed"]), alpha=0.8)
            axis.set_xticks([0, 1], ["Selecionado", "Ronda 20"])
            axis.set_xlim(-0.25, 1.25)
            axis.set_ylim(0, 1)
            axis.set_title(display)
            axis.yaxis.set_major_formatter(PercentFormatter(1))
            style(axis, "F1-score" if axis is axes[0] else None)
        axes[-1].legend(title="Seed", loc="lower right", frameon=False)
        save(figure, directory, "05_f1_selected_vs_final")

        figure, axis = plt.subplots(figsize=(6, 3.8))
        scatter_means(axis, rows, "elapsed_seconds", "Tempo total (s)")
        axis.set_title("Losango e barras representam média ± 1 DP amostral", fontsize=9, loc="left")
        save(figure, directory, "06_execution_time")

        x = np.arange(len(LABELS))
        figure, axis = plt.subplots(figsize=(6.3, 3.8))
        for offset, name, label, color in (
            (-0.17, "server_sent_payload_bytes", "Enviados pelo servidor", "#256189"),
            (0.17, "server_received_payload_bytes", "Recebidos pelo servidor", "#A05022"),
        ):
            series = [np.asarray([row[name] for row in rows if row["model"] == model]) / 1e6
                      for model in LABELS]
            axis.bar(x + offset, [values.mean() for values in series], width=0.31,
                     yerr=[values.std(ddof=1) for values in series], capsize=3,
                     label=label, color=color)
        axis.set_xticks(x, LABELS.values())
        style(axis, "Payload serializado por execução (MB)")
        axis.legend(frameon=False, loc="upper left")
        save(figure, directory, "07_serialized_tensor_bytes")

        figure, axis = plt.subplots(figsize=(6, 3.6))
        counts = [next(row["trainable_parameters"] for row in rows if row["model"] == model)
                  for model in LABELS]
        bars = axis.bar(x, counts, width=0.55, color=list(COLORS.values()))
        axis.bar_label(bars, labels=[f"{count:,}".replace(",", " ") for count in counts], padding=3)
        axis.set_ylim(0, max(counts) * 1.15)
        axis.set_xticks(x, LABELS.values())
        axis.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
        style(axis, "Parâmetros treináveis")
        save(figure, directory, "08_trainable_parameters")

