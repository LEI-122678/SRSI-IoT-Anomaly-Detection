"""Consolidate only a complete stability-qualified communication matrix."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil

from src.evaluation.communication_lab import analysis, figures, runner

from .experiment import CONFIG


def consolidate(matrix, target):
    folder = matrix/"matrix"
    if runner.read(folder/"complete.json")!={"sessions":27} or (folder/"interrupted.json").exists():
        raise ValueError("Only a complete matrix can be consolidated")
    paths = sorted(folder.glob("[0-9][0-9]-*.json"))
    rows = [runner.read(p) for p in paths]
    schedule = runner.ordering(runner.plan())
    if [(r["architecture"],r["mode"],r["repetition"],r["seed"]) for r in rows]!=schedule:
        raise ValueError("Wrong run order")
    if any(r["measured_rounds"]!=20 or r["warmup_rounds"]!=2 or len(set(r["pids"].values()))!=6
           or not r["processes_joined"] for r in rows):
        raise ValueError("Matrix design differs from the plan")
    replications = [analysis.summarize_session(r) for r in rows]
    if sum(r["rounds"] for r in replications)!=540 or sum(r["contributions"] for r in replications)!=2700:
        raise ValueError("Wrong experiment totals")
    report = analysis.table(replications)
    report["execution"] = {"sessions":27,"rounds":540,"contributions":2700,"warmup_rounds_per_session":2,
                           "max_aggregate_error":max(r["max_aggregate_error"] for r in replications),
                           "transport":runner.read(matrix/"transport-profile.json")}
    target.mkdir(exist_ok=False)
    for name in ("configuration.json","runtime.json","contracts.json","transport-profile.json"):
        shutil.copyfile(matrix/name,target/name)
    shutil.copytree(folder,target/"matrix")
    shutil.copytree(matrix/"attempts",target/"attempts")
    (target/"protocol.json").write_bytes(CONFIG.read_bytes())
    runner.write_json(target/"replications.json",replications)
    runner.write_json(target/"summary.json",report)
    figures.figures(target,report,rows)
    (target/"README.md").write_text(
        "# Fase 4A.2R2 · Matriz científica completa\n\n"
        "Consultar transport-profile.json para a plataforma e fila pedida. Os eventos de diagnóstico e as "
        "interrupções históricas ficam num arquivo distinto. Bytes de fluxo correspondem às escritas/leitura TCP, "
        "incluindo registos TLS, sem cabeçalhos IP/TCP. Estimativas e dispersões usam sessões como unidade.\n",
        encoding="utf-8",newline="\n")
    names = [CONFIG,*Path(__file__).parent.glob("*.py"),
             *(runner.ROOT/"src/evaluation/communication_lab").glob("*.py"),
             runner.ROOT/"src/federated/communication_identity.py",
             runner.ROOT/"src/federated/contribution_validation.py"]
    runner.write_json(target/"manifest.json",{
        "status":"complete","scope":"local_synthetic_communication_matrix",
        "source_sha256":{n.relative_to(runner.ROOT).as_posix():sha256(n.read_bytes()).hexdigest() for n in sorted(names)},
        "artifacts_sha256":{n.relative_to(target).as_posix():sha256(n.read_bytes()).hexdigest()
                            for n in sorted(target.rglob("*")) if n.is_file()},
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix",type=Path,required=True)
    parser.add_argument("--target",type=Path,required=True)
    o=parser.parse_args()
    consolidate(o.matrix,o.target)


if __name__=="__main__":
    main()
