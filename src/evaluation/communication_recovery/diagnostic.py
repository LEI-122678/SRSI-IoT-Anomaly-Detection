"""Instrument the original communication workers in diagnostics only."""

import argparse
from contextlib import contextmanager
import json
from multiprocessing import get_context
import os
from pathlib import Path
import socket
from time import perf_counter_ns

import psutil

from src.evaluation.communication_lab import runner, workers


def event(output, role, operation, status, **fields):
    data = {"tick_ns":perf_counter_ns(), "role":role, "pid":os.getpid(),
            "operation":operation, "status":status, **fields}
    print(json.dumps(data),file=output,flush=True)


def error_details(error):
    return {"exception":type(error).__name__, "errno":getattr(error,"errno",None),
            "winerror":getattr(error,"winerror",None)}


def instrument_worker(directory, role, fn, args, injected):
    with (directory/(role+".jsonl")).open("x", encoding="utf-8", newline="\n") as out:
        original_socket = socket.socket
        original_handshake = workers.TlsStream.handshake
        original_finish = workers.TlsStream.finish
        round_id = 0

        def write(operation,status,**kw):
            event(out,role,operation,status,round=round_id,**kw)

        @contextmanager
        def stage(operation,**kw):
            write(operation,"begin",**kw)
            try:
                yield
            except BaseException as error:
                write(operation,"error",**error_details(error))
                raise
            else:
                write(operation,"end")

        class TracedSocket(original_socket):
            def bind(self, address):
                with stage("bind",loopback=address[0]=="127.0.0.1",ephemeral=address[1]==0):
                    super().bind(address)

            def listen(self, backlog):
                with stage("listen",backlog_request=backlog):
                    super().listen(backlog)

            def accept(self):
                with stage("accept",timeout_seconds=self.gettimeout(),listener_port=self.getsockname()[1],
                           accepted_this_round=self.accepted_this_round):
                    if injected:
                        write("accept","injected_timeout")
                        raise TimeoutError("Diagnostic fixture: server accept timeout")
                    raw, address = super().accept()
                    self.accepted_this_round += 1
                    return raw,address

            def connect(self, address):
                with stage("connect",loopback=address[0]=="127.0.0.1",listener_port=address[1],
                           timeout_seconds=self.gettimeout()):
                    super().connect(address)

        traced_listener = []
        def factory(*sargs,**kwargs):
            sock = TracedSocket(*sargs,**kwargs)
            if role=="server" and not traced_listener:
                sock.accepted_this_round = 0
                traced_listener.append(sock)
            return sock

        class Barrier:
            def __init__(self, real):
                self.real = real

            def wait(self, *, timeout):
                nonlocal round_id
                round_id += 1
                if traced_listener:
                    traced_listener[0].accepted_this_round = 0
                with stage("barrier",timeout_seconds=timeout):
                    return self.real.wait(timeout=timeout)

        def handshake(stream):
            with stage("tls_handshake"):
                return original_handshake(stream)

        def close_tls(stream):
            with stage("tls_shutdown"):
                return original_finish(stream)

        socket.socket = factory
        workers.TlsStream.handshake = handshake
        workers.TlsStream.finish = close_tls
        translated = (args[0],Barrier(args[1]),*args[2:])
        with stage("worker"):
            fn(*translated)


class TrackedProcess:
    def __init__(self, process, role, coordinator_file):
        self.process, self.role, self.out = process,role,coordinator_file

    def __getattr__(self, name):
        return getattr(self.process,name)

    def terminate(self):
        event(self.out,"coordinator","terminate","begin",target=self.role)
        return self.process.terminate()

    def kill(self):
        event(self.out,"coordinator","kill","begin",target=self.role)
        return self.process.kill()

    def close(self):
        event(self.out,"coordinator","join","end",target=self.role,worker_pid=self.process.pid,
              exitcode=self.process.exitcode,alive=self.process.is_alive())
        self.process.close()


class DiagnosticContext:
    def __init__(self, directory, coordinator_file, injected):
        self.real = get_context("spawn")
        self.directory,self.out,self.injected = directory,coordinator_file,injected

    def __getattr__(self,name):
        return getattr(self.real,name)

    def Process(self, *, target, args):
        role = "server" if target is workers.server_worker else args[-1]
        job = self.real.Process(target=instrument_worker,
                                args=(self.directory,role,target,args,self.injected and role=="server"))
        return TrackedProcess(job,role,self.out)


def observe(directory, contract, architecture, mode, rounds, injected):
    directory.mkdir()
    original_context = runner.get_context
    with (directory/"coordinator.jsonl").open("x",encoding="utf-8",newline="\n") as out:
        runner.get_context = lambda _: DiagnosticContext(directory,out,injected)
        caught = result = None
        try:
            event(out,"coordinator","run_session","begin",available_bytes=psutil.virtual_memory().available)
            result = runner.run_session(architecture,contract,mode,123,rounds,2,5)
        except Exception as exc:
            caught = type(exc).__name__
            event(out,"coordinator","run_session","error",**error_details(exc))
        finally:
            runner.get_context = original_context
    logs = [json.loads(line) for path in directory.glob("*.jsonl")
            for line in path.read_text(encoding="utf-8").splitlines()]
    signals = [v for v in logs if v["status"]=="error" and v["role"]!="coordinator" and v["operation"]!="worker"]
    first = min(signals,key=lambda v:v["tick_ns"]) if signals else None
    joined = {v["target"]:v["exitcode"] for v in logs if v["operation"]=="join"}
    report = {"architecture":architecture,"mode":mode,"measured_rounds_requested":rounds,
              "controlled_fault":injected,"coordinator_exception":caught,"first_worker_operation_error":first,
              "worker_exitcodes":joined,"all_workers_joined":len(joined)==6,
              "completed_rounds":0 if result is None else len(result["rounds"]),
              "tcp_max_seconds":None if result is None else max(
                  item["tcp"] for row in result["rounds"] for item in row["contributions"]),
              "available_after_bytes":psutil.virtual_memory().available}
    if first is not None:
        report["last_operation_by_worker_at_first_error"] = {
            role:max((v for v in logs if v["role"]==role and v["tick_ns"]<=first["tick_ns"]),
                     key=lambda v:v["tick_ns"],default=None)
            for role in joined
        }
    runner.write_json(directory/"summary.json",report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    opt = parser.parse_args()
    opt.output.mkdir(exist_ok=False)
    contracts = runner.definitions()
    reports=[]
    reports.append(observe(opt.output/"controlled-timeout",contracts["gru"],"gru","C1",1,True))
    for index,(architecture,mode) in enumerate((("gru","C1"),("lstm","C0"),("lstm","C0"),("gru","C1")),1):
        reports.append(observe(opt.output/f"probe-{index}",contracts[architecture],architecture,mode,10,False))
    runner.write_json(opt.output/"summary.json",reports)


if __name__=="__main__":
    main()
