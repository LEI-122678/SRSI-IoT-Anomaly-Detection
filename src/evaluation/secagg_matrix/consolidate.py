"""Consolidate and hash approved synthetic evidence."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil

from src.evaluation.secagg_conformance.runner import write_json

from . import protocol
from .analysis import group_results
from .figures import figures


def read(path):
    return json.loads(path.read_bytes())


def rows(root,stage,design):
    directory = root/stage
    if read(directory/"complete.json")!={"sessions":len(design)} or (directory/"failure.json").exists():
        raise ValueError(f"{stage} is incomplete")
    actual = sorted(directory.glob("[0-9][0-9]-*.json"))
    if [p.stem for p in actual]!=[protocol.case_id(i,c) for i,c in enumerate(design,1)]:
        raise ValueError("Archived sessions differ from the schedule")
    result = [read(p) for p in actual]
    if [(r["execution_index"],r["case"]) for r in result]!=list(enumerate(design,1)):
        raise ValueError("Wrong order of sessions or conditions")
    return result


def consolidate(root,output):
    if output.exists():
        raise FileExistsError("Use a new evidence directory")
    p = protocol.plan()
    archive = {stage:rows(root,stage,protocol.cases(p,stage)) for stage in ("pilot","complement","matrix")}
    report = group_results(archive["matrix"])
    raw = archive["matrix"]
    report["execution"] = {"sessions":len(raw),"paired":len(report["matched_sessions"]),
                           "uploaded_contributions":sum(r["uploaded"] for r in raw),
                           "prepared_workflows":6+len(raw)+len(archive["complement"]),
                           "public_seed_only":True,
                           "clipped_coordinates":sum(r["oracle"]["clipped_coordinates"] for r in raw)}
    output.mkdir()
    for name in ("configuration.json","runtime.json","contracts.json"):
        shutil.copyfile(root/name,output/name)
    for name in archive:
        shutil.copytree(root/name,output/name)
    write_json(output/"summary.json",report)
    write_json(output/"pilot-and-conformance.json",{
        "pilot":{"sessions":6,"accepted":sum(r["accepted"] for r in archive["pilot"])},
        "conformance":{"sessions":4,"accepted": 2,"expected_refusals":2},
    })
    figures(output/"figures",report)
    (output/"README.md").write_text(
        "# Fase 4B.2 · FedAvg e SecAgg+ em IPC local\n\n"
        "A matriz, o piloto e a conformidade estão separados. Todas as medições de comunicação contam "
        "payload protobuf e excluem cabeçalhos IPC/TCP/TLS. O resumo usa repetições independentes "
        "e emparelha arquitetura, disponibilidade e seed. Os artefactos guardam apenas contagens, "
        "tempos, RSS e referências sintéticas públicas. Nenhuma mensagem ou estado criptográfico é arquivado.\n",
        encoding="utf-8",newline="\n")
    root_dir = protocol.ROOT
    paths = [protocol.CONFIG,*Path(__file__).parent.glob("*.py"),
             *(root_dir/"src/evaluation/secagg_conformance").glob("*.py"),
             root_dir/"configs/phase_4b1_secagg.json", root_dir/"tests/test_secagg_matrix.py",
             root_dir/"results/security/communication-phase-4a2r2-wsl-v1/contracts.json"]
    manifest = {"scope":"synthetic_matched_secagg_matrix",
                "source_sha256":{n.relative_to(root_dir).as_posix():sha256(n.read_bytes()).hexdigest() for n in sorted(paths)},
                "artifacts_sha256":{n.relative_to(output).as_posix():sha256(n.read_bytes()).hexdigest()
                                    for n in sorted(output.rglob("*")) if n.is_file()}}
    write_json(output/"manifest.json",manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    o = parser.parse_args()
    consolidate(o.root,o.output)


if __name__=="__main__":
    main()
