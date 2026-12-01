"""Build the publication-safe synthetic artifact directory once."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil

from .analysis import summarize_session, table
from .conformance import observe
from .figures import figures
from .runner import CONFIG, ROOT, ordering, plan, read, write_json

SOURCES = (
    "src/federated/communication_identity.py","src/federated/contribution_validation.py",
    "src/models/factory.py","src/models/gru.py","src/models/lstm.py","src/models/transformer.py",
    "tests/test_multiprocess_communication.py",
)


def rows(root,stage,number):
    directory = root/stage
    if not (directory/"complete.json").is_file() or read(directory/"complete.json")["sessions"]!=number:
        raise ValueError(f"{stage} is incomplete")
    if (directory/"recovery_failure.json").exists():
        raise ValueError("The continuation failed")
    files = sorted(directory.glob("[0-9][0-9]-*.json"))
    if len(files)!=number:
        raise ValueError(f"{stage} is missing raw sessions")
    return [read(n) for n in files]


def consolidate(root,output,*,partial=False):
    if output.exists():
        raise FileExistsError("Use a new results directory")
    pilot = rows(root,"pilot",3)
    if partial:
        folder = root/"matrix"
        if (folder/"complete.json").exists() or not (folder/"recovery_failure.json").is_file():
            raise ValueError("Partial publication requires a recorded matrix interruption")
        matrix = [read(f) for f in sorted(folder.glob("[0-9][0-9]-*.json"))]
    else:
        matrix = rows(root,"matrix",27)
    comparison = rows(root,"comparison",2)
    if [(r["architecture"],r["mode"],r["repetition"],r["seed"]) for r in matrix] != ordering(plan())[:len(matrix)]:
        raise ValueError("The executed matrix differs from the schedule")
    if any(len(r["rounds"])!=20 or r["warmup_rounds"]!=2 or len(set(r["pids"].values()))!=6
           or not r["processes_joined"] for r in matrix):
        raise ValueError("Inconsistent matrix round counts or processes")
    summarized = [summarize_session(r) for r in matrix]
    report = table(summarized,complete=not partial)
    report["execution"] = {"planned_sessions":27,"completed_sessions":len(matrix),
                           "completed_rounds":sum(r["rounds"] for r in summarized),
                           "accepted_contributions":sum(r["contributions"] for r in summarized)}
    if partial:
        report["execution"]["interruption"] = read(root/"matrix"/"halt.json")
    conformance = observe()
    output.mkdir()
    for filename in ("configuration.json","runtime.json","contracts.json"):
        shutil.copyfile(root/filename,output/filename)
    for directory in ("pilot","matrix","comparison"):
        shutil.copytree(root/directory,output/directory)
    for name,value in (("replications",summarized),("summary",report),("pilot-summary",[summarize_session(r) for r in pilot]),
                       ("comparison-summary",[summarize_session(r) for r in comparison]),("conformance",conformance)):
        write_json(output/(name+".json"),value)
    figures(output,report,matrix)
    (output/"README.md").write_text(
        "# Fase 4A.2 · Evidência sintética\n\n"
        + ("A matriz está incompleta. As duas interrupções e a única retoma constam de `matrix/`.\n\n" if partial else "")
        + "A matriz inclui um registo por sessão, a consolidação por repetição e os resumos por arquitetura e condição. "
        "Piloto, comparação de concorrência e conformidade estão separados. A matriz regista a interrupção e a retoma "
        "quando aplicável. Nenhum frame, conteúdo de tensor ou credencial é arquivado. Os bytes medidos referem-se ao "
        "fluxo TCP da aplicação, abaixo de TLS quando aplicável.\n",
        encoding="utf-8",newline="\n",
    )
    module_files = [f.relative_to(ROOT).as_posix() for f in Path(__file__).parent.glob("*.py")]
    files = [CONFIG.relative_to(ROOT).as_posix(),*SOURCES,*module_files]
    write_json(output/"manifest.json",{
        "scope":"synthetic_loopback_multiprocess",
        "source_sha256":{n:sha256((ROOT/n).read_bytes()).hexdigest() for n in sorted(files)},
        "artifacts_sha256":{p.relative_to(output).as_posix():sha256(p.read_bytes()).hexdigest()
                            for p in sorted(output.rglob("*")) if p.is_file()},
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--partial",action="store_true")
    options = parser.parse_args()
    consolidate(options.input,options.output,partial=options.partial)


if __name__=="__main__":
    main()
