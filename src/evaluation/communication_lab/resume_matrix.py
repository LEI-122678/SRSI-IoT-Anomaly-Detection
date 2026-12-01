"""Resume a recorded matrix interruption explicitly, preserving its prefix."""

import argparse
from pathlib import Path

from .runner import ordering, plan, read, run_session, write_json


def resume(root):
    matrix = root/"matrix"
    interruption = read(matrix/"failure.json")
    if (matrix/"complete.json").exists() or (matrix/"recovery.json").exists():
        raise ValueError("This matrix cannot be resumed twice")
    p = plan()
    if read(root/"configuration.json") != p or not (root/"pilot"/"complete.json").is_file():
        raise ValueError("Pilot or configuration does not match the recorded run")
    contracts = read(root/"contracts.json")
    schedule = ordering(p)
    names = [f"{i:02d}-{a}-{m}-r{k}" for i,(a,m,k,_) in enumerate(schedule,1)]
    index = names.index(interruption["session"])
    if {f.stem for f in matrix.glob("[0-9][0-9]-*.json")} != set(names[:index]):
        raise ValueError("The completed prefix differs from the schedule")
    for idx, identifier in enumerate(names[:index],1):
        a,m,k,seed = schedule[idx-1]
        previous = read(matrix/(identifier+".json"))
        if (previous["architecture"],previous["mode"],previous["repetition"],previous["seed"],
            previous["measured_rounds"],previous["execution_index"]) != (a,m,k,seed,p["rounds"],idx):
            raise ValueError("A prior successful session differs from the original schedule")
    write_json(matrix/"recovery.json",{"interrupted_session":names[index],"retained_successes":index,
              "retry_limit":1,"transport_configuration_unchanged":True})
    for pos,(arch,mode,rep,seed) in enumerate(schedule[index:],index+1):
        name = names[pos-1]
        try:
            row = run_session(arch,contracts[arch],mode,seed,p["rounds"],p["warmup"],p["workers"])
            write_json(matrix/(name+".json"),dict(row,repetition=rep,execution_index=pos))
        except BaseException as exc:
            write_json(matrix/"recovery_failure.json",{"session":name,"error_class":type(exc).__name__})
            raise
        print(f"matrix {name}: {p['rounds']} rounds accepted",flush=True)
    write_json(matrix/"complete.json",{"sessions":len(schedule)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    resume(parser.parse_args().output)


if __name__=="__main__":
    main()
