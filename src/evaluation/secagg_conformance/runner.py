"""Run one predeclared synthetic SecAgg+ battery and publish aggregate-only evidence."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import ssl
from statistics import median

from cryptography.hazmat.backends.openssl import backend
import numpy as np

from .reference import CONFIG, CONTRACTS, ROOT, contracts, error_metrics, oracle, plan
from .transport import execute


def case_result(tensors,p,case):
    server = execute(tensors,p,case)
    projection, exact, clipped = oracle(tensors,p,case)
    result = server.pop("aggregate")
    accepted = result is not None
    if accepted!=case["accepted"] or server["server_state_unchanged"]==accepted:
        raise ValueError(f"Unexpected workflow outcome for {case['id']}")
    observed = server["stages"]
    if sum(s["plaintext_array_records"] for s in observed)!=0:
        raise RuntimeError("Plain array data was reported at the server boundary")
    uploaded = observed[2]["responded_ids"]
    survived = observed[3]["responded_ids"] if len(observed)==4 else []
    if uploaded!=projection["uploaded_ids"] or (len(observed)==4 and survived!=projection["unmask_survivor_ids"]):
        raise ValueError("The workflow populations differ from the planned populations")
    quantized_error = reference_error = None
    if accepted:
        if server["contributors"]!=uploaded:
            raise ValueError("Wrong set of contributors")
        arrays = [np.asarray(a,dtype=np.float64) for a in result]
        if len(arrays)!=len(tensors) or any(list(a.shape)!=t["shape"] or not np.isfinite(a).all()
                                           for a,t in zip(arrays,tensors,strict=True)):
            raise ValueError("Invalid aggregate tensor")
        quantized_error = error_metrics(arrays,clipped)
        reference_error = error_metrics(arrays,exact)
        if quantized_error["max_abs"]>projection["rounding_tolerance"]:
            raise ValueError("Aggregate exceeds the fixed numerical tolerance")
    row = {
        "case":case["id"],"architecture":case["model"],"available_at_start":5,
        "uploaded":len(uploaded),"unmask_survivors":len(survived) if len(observed)==4 else None,"accepted":accepted,
        "abort_stage":None if accepted else observed[-1]["stage"],"rounding_error_after_clipping":quantized_error,
        "error_vs_weighted_fedavg":reference_error,
        "protobuf_bytes_to_workers":sum(s["protobuf_to_workers"] for s in observed),
        "protobuf_bytes_from_workers":sum(s["protobuf_from_workers"] for s in observed),**server,
    }
    return row,projection


def write_json(path,value):
    with path.open("x",encoding="utf-8",newline="\n") as out:
        json.dump(value,out,indent=2,allow_nan=False)
        out.write("\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def runtime():
    import torch

    return {"python":platform.python_version(),"system":platform.system(),"kernel":platform.release(),
            "flwr":version("flwr"),"numpy":version("numpy"),"torch":torch.__version__,
            "cryptography":version("cryptography"),"protobuf":version("protobuf"),
            "ssl":ssl.OPENSSL_VERSION,"crypto_openssl":backend.openssl_version_text(),
            "numeric_threads":1}


def run(output):
    if output.exists():
        raise FileExistsError("Use a new evidence directory")
    for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"
    p = plan()
    metadata = contracts()
    rows, projections = [],{}
    for case in p["cases"]:
        row,oracle_ = case_result(metadata[case["model"]]["tensors"],p,case)
        projections[case["id"]] = oracle_
        rows.append(row)
        print(f"{case['id']}: {'accepted' if row['accepted'] else 'correctly refused'}",flush=True)
    successes = [r for r in rows if r["accepted"]]
    summary = {"planned":len(p["cases"]),"executed":len(rows),"completed":len(successes),
               "correctly_refused":len(rows)-len(successes),"worker_process_starts":6*len(rows),
               "median_workflow_seconds":median(r["workflow_seconds"] for r in rows),
               "median_elapsed_seconds":median(r["elapsed_with_process_start_and_shutdown_seconds"] for r in rows),
               "max_rounding_error":max(r["rounding_error_after_clipping"]["max_abs"] for r in successes),
               "max_error_unclipped_cases":max(r["error_vs_weighted_fedavg"]["max_abs"] for r in successes
                                               if r["case"]!="small_clipping"),
               "transport":"local inherited pipes; counts are Flower protobuf payload bytes only"}
    output.mkdir()
    (output/"configuration.json").write_bytes(CONFIG.read_bytes())
    for name,value in (("summary",summary),("cases",rows),("public_references",projections),
                       ("contracts",metadata),("runtime",runtime())):
        write_json(output/(name+".json"),value)
    (output/"README.md").write_text(
        "# Fase 4B.1 · SecAgg+ sintético\n\n"
        "Os casos usam processos locais separados e o workflow oficial do Flower. O arquivo inclui apenas "
        "configuração, referências públicas calculadas pelo auditor, métricas agregadas e contagens de mensagens. "
        "Os bytes correspondem à serialização protobuf de aplicação, sem os cabeçalhos do pipe.\n",
        encoding="utf-8",newline="\n")
    items = [CONFIG,CONTRACTS,*Path(__file__).parent.glob("*.py"),
             ROOT/"tests/test_secagg_conformance.py", ROOT/"src/evaluation/communication_lab/contracts.py",
             *(ROOT/"src/models"/name for name in ("factory.py","gru.py","lstm.py","transformer.py"))]
    write_json(output/"manifest.json",{"scope":"synthetic_secaggplus_only",
        "source_sha256":{n.relative_to(ROOT).as_posix():digest(n) for n in sorted(items)},
        "artifacts_sha256":{n.name:digest(n) for n in sorted(output.iterdir()) if n.is_file()}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    run(args.output)


if __name__=="__main__":
    main()
