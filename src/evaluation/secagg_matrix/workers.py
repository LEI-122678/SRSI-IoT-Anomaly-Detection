"""Common IPC measurement with isolated application workers."""

import json
from time import perf_counter

import flwr.compat.common.recorddict_compat as compat
from flwr.app import Message
from flwr.common import Code, FitIns, FitRes, Status, ndarrays_to_parameters, parameters_to_ndarrays
from flwr.server.strategy.aggregate import aggregate
from flwr.supercore.task_identity import TaskIdentity
import numpy as np

from src.evaluation.secagg_conformance import transport as official
from src.evaluation.secagg_conformance.reference import NODES, synthetic


class Meter:
    def __init__(self, pipe):
        self.pipe = pipe
        self.to_worker = 0
        self.from_worker = 0

    def send_bytes(self, data):
        self.pipe.send_bytes(data)
        self.to_worker += len(data)

    def recv_bytes(self, limit):
        data = self.pipe.recv_bytes(limit)
        self.from_worker += len(data)
        return data

    def fileno(self):
        return self.pipe.fileno()


def counters(pipes):
    return {str(node):(pipe.to_worker,pipe.from_worker) for node,pipe in pipes.items()}


def meters_between(before, after):
    return {node:{"protobuf_to_worker":after[node][0]-old[0],"protobuf_from_worker":after[node][1]-old[1]}
            for node,old in before.items()}


class TimedGrid(official.LocalGrid):
    def __init__(self, pipes, case):
        super().__init__({n:Meter(p) for n,p in pipes.items()},case)

    def send_and_receive(self, messages, *, timeout=None):
        initial = counters(self.pipes)
        started = perf_counter()
        replies = super().send_and_receive(messages,timeout=timeout)
        exchange = perf_counter()-started
        self.stages[-1].update(exchange_seconds=exchange,participants=meters_between(initial,counters(self.pipes)))
        return replies


class TimedWorkflow(official.SecAggPlusWorkflow):
    def _record(self, step, grid, context, state):
        started = perf_counter()
        result = step(grid,context,state)
        grid.stages[-1]["stage_seconds"] = perf_counter()-started
        return result

    def setup_stage(self, grid, context, state):
        return self._record(super().setup_stage,grid,context,state)

    def share_keys_stage(self, grid, context, state):
        return self._record(super().share_keys_stage,grid,context,state)

    def collect_masked_vectors_stage(self, grid, context, state):
        return self._record(super().collect_masked_vectors_stage,grid,context,state)

    def unmask_stage(self, grid, context, state):
        return self._record(super().unmask_stage,grid,context,state)


class AggregateReport:
    def __init__(self, pipe):
        self.pipe = pipe

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.pipe.close()

    def send_bytes(self, raw):
        outcome = json.loads(raw)
        outcome["server_aggregation_seconds"] = sum(
            max(0,row["stage_seconds"]-row["exchange_seconds"]) for row in outcome["stages"]
            if row["stage"] in {"collect_masked_vectors","unmask"})
        self.pipe.send_bytes(json.dumps(outcome,allow_nan=False).encode("utf-8"))


def conventional_client(pipe,node,tensors,seed,profile,weight,max_weight,generate):
    with pipe:
        while packet := pipe.recv_bytes(official.MAX_MESSAGE_BYTES):
            msg = official.unpack(packet)
            if msg.metadata.dst_node_id!=node:
                raise RuntimeError("Mismatched IPC route")
            vectors = generate(tensors,seed,node,profile,weight/max_weight)
            if any(list(a.shape)!=t["shape"] or a.dtype!=np.float32 or not np.isfinite(a).all()
                   for a,t in zip(vectors,tensors,strict=True)):
                raise ValueError("Artificial input failed the client contract")
            response = FitRes(Status(Code.OK,""),ndarrays_to_parameters(vectors),weight,{})
            pipe.send_bytes(official.pack(Message(compat.fitres_to_recorddict(response,False),reply_to=msg)))


def conventional_server(pipes, report, tensors, settings, case):
    from multiprocessing.connection import wait

    TaskIdentity.run_id = 1
    TaskIdentity.task_id = 1
    TaskIdentity.node_id = 0
    wrapped = {n:Meter(p) for n,p in pipes.items()}
    initial = counters(wrapped)
    included = tuple(n for n in NODES if case["stage"]!="collect_masked_vectors" or n not in case["drop"])
    started = perf_counter()
    pending, results = {},{}
    zeros = [np.zeros(t["shape"],np.float32) for t in tensors]
    ins = FitIns(ndarrays_to_parameters(zeros),{})
    from time import monotonic
    deadline = monotonic()+settings["timeout_seconds"]
    for n in included:
        msg = Message(content=compat.fitins_to_recorddict(ins,True),dst_node_id=n,message_type="train",group_id="1")
        pipe = wrapped[n]
        pending[pipe] = n
        pipe.send_bytes(official.pack(msg))
    while pending:
        ready = wait(pending,timeout=max(0,deadline-monotonic()))
        if not ready:
            raise TimeoutError("FedAvg IPC deadline")
        for pipe in ready:
            n = pending.pop(pipe)
            msg = official.unpack(pipe.recv_bytes(official.MAX_MESSAGE_BYTES))
            if msg.has_error() or msg.metadata.src_node_id!=n:
                raise RuntimeError("Unexpected FedAvg client response")
            fit = compat.recorddict_to_fitres(msg.content,True)
            vectors = parameters_to_ndarrays(fit.parameters)
            if (fit.num_examples!=settings["weights"][n-1] or fit.metrics or len(vectors)!=len(tensors)
                    or any(list(a.shape)!=t["shape"] or a.dtype!=np.float32 or not np.isfinite(a).all()
                           for a,t in zip(vectors,tensors,strict=True))):
                raise ValueError("FedAvg reply outside the fixed contract")
            results[n] = (vectors,fit.num_examples)
    exchange = perf_counter()-started
    received = meters_between(initial,counters(wrapped))
    begin_aggregate = perf_counter()
    value = aggregate([results[n] for n in included]) if len(included)>=settings["threshold"] else None
    aggregate_seconds = perf_counter()-begin_aggregate
    elapsed = perf_counter()-started
    for pipe in pipes.values():
        pipe.send_bytes(b"")
        pipe.close()
    with report:
        report.send_bytes(json.dumps({
            "aggregate":None if value is None else [x.tolist() for x in value],
            "contributors":list(included) if value is not None else [],"workflow_seconds":elapsed,
            "server_state_unchanged":value is None,"server_aggregation_seconds":aggregate_seconds,
            "stages":[{"stage":"fit","requested":len(included),"responded_ids":list(included),
                       "injected_unavailable_ids":sorted(set(NODES)-set(included)),"participants":received,
                       "protobuf_to_workers":sum(d["protobuf_to_worker"] for d in received.values()),
                       "protobuf_from_workers":sum(d["protobuf_from_worker"] for d in received.values()),
                       "plaintext_array_records":len(results),"exchange_seconds":exchange,"stage_seconds":exchange}],
        },allow_nan=False).encode("utf-8"))


def client_entry(ready, go, shared, method, pipe, node, tensors, seed, profile, weight, max_weight):
    def generate(*args):
        started = perf_counter()
        result = synthetic(*args)
        shared[node-1] = perf_counter()-started
        return result

    ready.set()
    if not go.wait(60):
        raise TimeoutError("Client did not receive start signal")
    if method=="secaggplus":
        official.synthetic = generate
        official.client_process(pipe,node,tensors,seed,profile,weight,max_weight)
    else:
        conventional_client(pipe,node,tensors,seed,profile,weight,max_weight,generate)


def server_entry(ready, go, method, pipes, report, tensors, settings, case):
    ready.set()
    if not go.wait(60):
        raise TimeoutError("Server did not receive start signal")
    if method=="secaggplus":
        official.LocalGrid = TimedGrid
        official.SecAggPlusWorkflow = TimedWorkflow
        official.server_process(pipes,AggregateReport(report),tensors,settings,case)
    else:
        conventional_server(pipes,report,tensors,settings,case)
