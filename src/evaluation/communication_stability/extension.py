"""Versioned backlog extension for the loopback benchmark."""

from collections import Counter
from contextlib import contextmanager
import json
from multiprocessing import get_context
import os
from pathlib import Path
import re
import socket
from threading import Event, Thread
from time import perf_counter_ns
import traceback

import psutil

from src.evaluation.communication_lab import runner, workers


BACKLOGS = (5, 16, 32, 64)


def emit(out, role, operation, status, **data):
    row = {"tick_ns":perf_counter_ns(),"role":role,"pid":os.getpid(),
           "operation":operation,"status":status,**data}
    out.write(json.dumps(row)+"\n")
    out.flush()


def details(exc):
    frames = "".join(traceback.TracebackException.from_exception(exc).format())
    clean = re.sub(r'File "[^"\n]+[/\\]([^"/\\\n]+)"',r'File "<module>/\1"',frames)
    return {"exception":type(exc).__name__,"errno":getattr(exc,"errno",None),
            "winerror":getattr(exc,"winerror",None),"traceback":clean}


def worker_entry(target, args, backlog, folder, role, trace):
    """Reuse the original worker. Only the server listen argument is overridden."""
    base = socket.socket
    round_id = accepted = 0

    with (folder/(role+".jsonl")).open("x",encoding="utf-8",newline="\n") as out:
        def log(name,status,**data):
            emit(out,role,name,status,round=round_id,**data)

        @contextmanager
        def step(name,**info):
            if trace:
                log(name,"begin",**info)
            try:
                yield
            except Exception as exc:
                log(name,"error",**details(exc))
                raise

        class BacklogSocket(base):
            def listen(self, _original):
                rv = super().listen(backlog)
                if trace:
                    log("listen","end",requested_backlog=backlog,local=self.getsockname())
                return rv

        class TracedSocket(BacklogSocket):
            def bind(self, addr):
                with step("bind",address=addr):
                    rv = super().bind(addr)
                log("bind","end",local=self.getsockname())
                return rv

            def accept(self):
                nonlocal accepted
                with step("accept",local=self.getsockname(),accepted=accepted,timeout=self.gettimeout()):
                    raw, addr = super().accept()
                accepted += 1
                log("accept","end",local=raw.getsockname(),peer=addr,accepted=accepted)
                return raw,addr

            def connect(self, addr):
                with step("connect",peer=addr,timeout=self.gettimeout()):
                    rv = super().connect(addr)
                log("connect","end",local=self.getsockname(),peer=self.getpeername())
                return rv

        class Barrier:
            def __init__(self, value):
                self.value = value

            def wait(self, *, timeout):
                nonlocal round_id,accepted
                round_id += 1
                accepted = 0
                with step("barrier",timeout=timeout):
                    result = self.value.wait(timeout=timeout)
                log("barrier","end",waiter_index=result)
                return result

        if trace:
            socket.socket = TracedSocket if role=="server" else TracedClientSocket(base,step,log)
            args = (args[0],Barrier(args[1]),*args[2:])
        elif role=="server":
            socket.socket = BacklogSocket
        log("worker","begin")
        try:
            target(*args)
        except Exception as exc:
            log("worker","error",**details(exc))
            raise
        else:
            log("worker","end")
        finally:
            socket.socket = base


def TracedClientSocket(base,step,log):
    # Client workers never listen. Keep the connect trace local to that role.
    class Traced(base):
        def connect(self, addr):
            with step("connect",peer=addr,timeout=self.gettimeout()):
                rv = super().connect(addr)
            log("connect","end",local=self.getsockname(),peer=self.getpeername())
            return rv
    return Traced


class Process:
    def __init__(self, process, role, out, pids, trace):
        self.process,self.role,self.out,self.pids,self.trace = process,role,out,pids,trace
        self.forced = False

    def __getattr__(self,name):
        return getattr(self.process,name)

    def start(self):
        self.process.start()
        self.pids[self.role] = self.process.pid
        emit(self.out,"coordinator","spawn","end",target=self.role,worker_pid=self.process.pid)

    def terminate(self):
        if self.trace:
            self.process.join(.35)
        if self.process.is_alive():
            self.forced = True
            emit(self.out,"coordinator","terminate","begin",target=self.role)
            self.process.terminate()

    def kill(self):
        self.forced = True
        emit(self.out,"coordinator","kill","begin",target=self.role)
        self.process.kill()

    def close(self):
        emit(self.out,"coordinator","join","end",target=self.role,worker_pid=self.process.pid,
             exitcode=self.process.exitcode,forced=self.forced,alive=self.process.is_alive())
        self.process.close()


class DiagnosticContext:
    def __init__(self, out, folder, backlog, trace, pids):
        self.real = get_context("spawn")
        self.out,self.folder,self.backlog,self.trace,self.pids = out,folder,backlog,trace,pids

    def __getattr__(self,name):
        return getattr(self.real,name)

    def Process(self, *, target, args):
        role = "server" if target is workers.server_worker else args[-1]
        task = self.real.Process(target=worker_entry,args=(target,args,self.backlog,self.folder,role,self.trace))
        return Process(task,role,self.out,self.pids,self.trace)


def sample(folder, pids, stop, interval):
    with (folder/"system.jsonl").open("x",encoding="utf-8",newline="\n") as out:
        port = None
        while not stop.is_set():
            if port is None and (folder/"server.jsonl").is_file():
                for line in (folder/"server.jsonl").read_text(encoding="utf-8").splitlines():
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if row["operation"]=="listen" and row["status"]=="end":
                        port = row["local"][1]
                        break
            running = {}
            for role,pid in tuple(pids.items()):
                try:
                    record = psutil.Process(pid)
                    running[role] = {"status":record.status(),"rss":record.memory_info().rss}
                except (psutil.NoSuchProcess,psutil.AccessDenied):
                    continue
            states = {}
            if port is not None:
                try:
                    states = dict(Counter(c.status for c in psutil.net_connections(kind="tcp4")
                        if c.laddr and c.laddr.ip=="127.0.0.1" and
                        (c.laddr.port==port or (c.raddr and c.raddr.ip=="127.0.0.1" and c.raddr.port==port))))
                except (OSError,psutil.Error) as exc:
                    states = {"sample_error":type(exc).__name__}
            emit(out,"sampler","host_sample","end",cpu_percent=psutil.cpu_percent(),
                 available_bytes=psutil.virtual_memory().available,workers=running,tcp_states=states)
            stop.wait(interval)


def trial(folder, architecture, metadata, mode, seed, rounds, backlog, *, trace):
    if backlog not in BACKLOGS or workers.HOST!="127.0.0.1" or workers.TIMEOUT!=5:
        raise ValueError("Unexpected transport profile")
    folder.mkdir()
    original = runner.get_context
    pids = {}
    stop = Event()
    watcher = Thread(target=sample,args=(folder,pids,stop,.25)) if trace else None
    scientific = None
    with (folder/"coordinator.jsonl").open("x",encoding="utf-8",newline="\n") as out:
        runner.get_context = lambda _: DiagnosticContext(out,folder,backlog,trace,pids)
        if watcher is not None:
            watcher.start()
        try:
            emit(out,"coordinator","session","begin",requested_backlog=backlog)
            scientific = runner.run_session(architecture,metadata,mode,seed,rounds,2,5)
        except Exception as exc:
            emit(out,"coordinator","session","error",**details(exc))
        finally:
            runner.get_context = original
            stop.set()
            if watcher is not None:
                watcher.join()
    events = [json.loads(line) for f in folder.glob("*.jsonl")
              for line in f.read_text(encoding="utf-8").splitlines()]
    joins = {e["target"]:{"exitcode":e["exitcode"],"forced":e["forced"],"alive":e["alive"]}
             for e in events if e["operation"]=="join"}
    worker_errors = [e for e in events if e["status"]=="error" and e["role"]!="coordinator"]
    first = min(worker_errors,key=lambda e:e["tick_ns"]) if worker_errors else None
    if scientific is not None and (len(joins)!=6 or any(x["exitcode"]!=0 or x["alive"] for x in joins.values())):
        raise RuntimeError("Completed session has an invalid worker exit")
    summary = {"session":folder.name,"architecture":architecture,"mode":mode,"seed":seed,
               "requested_backlog":backlog,"actual_backlog_measured":False,
               "requested_rounds":rounds,"completed":scientific is not None,"worker_joins":joins,
               "clock":"perf_counter_ns","first_worker_error":first}
    if first is not None:
        summary["last_by_worker_at_first_error"] = {
            role:max((e for e in events if e["role"]==role and e["tick_ns"]<=first["tick_ns"]),
                     key=lambda e:e["tick_ns"],default=None) for role in pids}
    runner.write_json(folder/"summary.json",summary)
    return scientific,summary
