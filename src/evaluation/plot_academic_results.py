"""Plot the minimized public tables without reading the experimental archives."""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

MODELS = ("gru", "lstm", "transformer")
COLORS = ("#007d7d", "#8d4b28", "#3f58a8")
ARMS = {"local": "Local", "central": "Centralizado", "fedavg": "FedAvg"}
CONTRASTS = {
    "central-local": "Centralizado − Local",
    "fedavg-local": "FedAvg − Local",
    "fedavg-central": "FedAvg − Centralizado",
}


def table(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def save(fig, root, name):
    fig.savefig(root / f"{name}.pdf", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(root / f"{name}.png", dpi=300)
    plt.close(fig)


def privacy(root):
    budget = {float(r["sigma"]): float(r["epsilon_candidate"]) for r in table(root / "A01-orcamento.csv")}
    rows = table(root / "A02-final.csv")
    fig, axis = plt.subplots(figsize=(7.1, 4), layout="constrained")
    for model, color in zip(MODELS, COLORS, strict=True):
        group = sorted((r for r in rows if r["condition"] == "dp" and r["model"] == model
                        and r["metric"] == "f1"), key=lambda r: float(r["sigma"]), reverse=True)
        axis.errorbar([budget[float(r["sigma"])] for r in group], [float(r["mean"]) for r in group],
                      yerr=[float(r["sample_std"]) for r in group], fmt="o-", capsize=3,
                      label=model.upper(), color=color)
    axis.set(xlabel="ε por candidato (δ = 10⁻⁶)", ylabel="F1 final (média ± DP amostral)")
    axis.legend()
    save(fig, root, "A05-privacidade-utilidade")


def learning(root):
    rows = table(root / "B01-final.csv")
    for metrics, name in ((("f1",), "B05-f1-estrategias"),
                          (("precision", "recall", "fpr"), "B06-metricas-complementares")):
        fig, axes = plt.subplots(1, len(metrics), squeeze=False, figsize=(3.8 * len(metrics) + 2, 4),
                                 layout="constrained", sharey=True)
        for axis, metric in zip(axes[0], metrics, strict=True):
            for i, ((arm, label), color) in enumerate(zip(ARMS.items(), COLORS, strict=True)):
                points = [(j, r) for j, model in enumerate(MODELS) for r in rows
                          if r["model"] == model and r["arm"] == arm and r["metric"] == metric and r["mean"]]
                if points:
                    axis.errorbar([j + (i - 1) * 0.19 for j, _ in points],
                                  [float(r["mean"]) for _, r in points],
                                  yerr=[float(r["sample_std"]) for _, r in points],
                                  fmt="o", capsize=3, label=label, color=color)
            axis.set(xticks=range(3), xticklabels=[m.upper() for m in MODELS],
                     title=metric.upper(), ylim=(-0.05, 1.05))
        axes[0, 0].set_ylabel("Média ± DP amostral entre seeds")
        axes[0, 0].legend(loc="best")
        save(fig, root, name)

    differences = table(root / "B03-diferencas.csv")
    fig, axis = plt.subplots(figsize=(8, 4.2), layout="constrained")
    for index, (model, color) in enumerate(zip(MODELS, COLORS, strict=True)):
        values = {row["contrast"]: float(row["mean"]) for row in differences
                  if row["model"] == model and row["endpoint"] == "final" and row["metric"] == "f1"
                  and row["mean"]}
        axis.scatter([i + (index - 1) * 0.14 for i, key in enumerate(CONTRASTS) if key in values],
                     [values[key] for key in CONTRASTS if key in values], color=color, label=model.upper())
    axis.set(xticks=range(3), xticklabels=list(CONTRASTS.values()), ylabel="Diferença média de F1")
    axis.axhline(0, color="0.5", linewidth=1)
    axis.legend()
    save(fig, root, "B08-diferencas-f1")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("a", "b"))
    parser.add_argument("tables", type=Path)
    args = parser.parse_args()
    {"a": privacy, "b": learning}[args.group](args.tables)
