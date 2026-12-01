"""Separated worker processes using Flower messages over inherited local pipes."""

from importlib.metadata import version
import json
from multiprocessing import get_context
from multiprocessing.connection import wait
from time import monotonic, perf_counter
from types import SimpleNamespace

import flwr.compat.common.recorddict_compat as compat
from flwr.app import ConfigRecord, Context, Error, Message, RecordDict
from flwr.client.mod import secaggplus_mod
from flwr.common import Code, FitIns, FitRes, Status, ndarrays_to_parameters, parameters_to_ndarrays
from flwr.common.secure_aggregation.secaggplus_constants import Key, RECORD_KEY_CONFIGS, Stage
from flwr.common.serde import message_from_proto, message_to_proto
from flwr.proto.message_pb2 import Message as ProtoMessage
from flwr.server.client_manager import SimpleClientManager
from flwr.server.compat.legacy_context import LegacyContext
from flwr.server.strategy import FedAvg
from flwr.server.workflow import SecAggPlusWorkflow
from flwr.server.workflow.constant import MAIN_CONFIGS_RECORD, MAIN_PARAMS_RECORD, Key as WorkflowKey
from flwr.supercore.task_identity import TaskIdentity
import numpy as np

from .reference import NODES, synthetic

MAX_MESSAGE_BYTES = 2*1024*1024


def pack(msg):
    return message_to_proto(msg).SerializeToString()


def unpack(blob):
    return message_from_proto(ProtoMessage.FromString(blob))


class AggregateOnly(FedAvg):
    """Observe the single official aggregate passed through the legacy API."""

    def __init__(self, weights):
        super().__init__(min_fit_clients=5,min_available_clients=5)
        self.weights = dict(zip(NODES,weights,strict=True))
        self.result = None
        self.contributors = ()

    def configure_fit(self, server_round, parameters, client_manager):
        return [(p,FitIns(parameters,{})) for p in client_manager.all().values()]

    def aggregate_fit(self, server_round, results, failures):
        if server_round!=1 or not results or self.result is not None:
            raise RuntimeError("Unexpected aggregation callback")
        aggregate = results[0][1].parameters
        if any(f.parameters is not aggregate or f.metrics or f.num_examples!=self.weights[p.node_id]
               for p,f in results):
            raise RuntimeError("The adapter received data outside the aggregate-only contract")
        self.result = aggregate
        self.contributors = tuple(sorted(p.node_id for p,_ in results))
        return aggregate,{}


class LocalGrid:
    """Supply the workflow's send_and_receive boundary without a network service."""

    def __init__(self, pipes, case):
        self.pipes = pipes
        self.case = case
        self.stages = []

    def send_and_receive(self, messages, *, timeout=None):
        stage = messages[0].content.config_records[RECORD_KEY_CONFIGS][Key.STAGE]
        if stage!=Stage.all()[len(self.stages)]:
            raise RuntimeError("Unexpected protocol stage")
        deadline = monotonic()+timeout
        pending, replies, missing = {},[],[]
        outbound = inbound = 0
        for request in messages:
            node = request.metadata.dst_node_id
            if stage==self.case["stage"] and node in self.case["drop"]:
                replies.append(Message(Error(1,"synthetic unavailable"),reply_to=request))
                missing.append(node)
                continue
            blob = pack(request)
            pipe = self.pipes[node]
            pending[pipe] = node
            pipe.send_bytes(blob)
            outbound += len(blob)
        replied = []
        while pending:
            remaining = deadline-monotonic()
            ready = wait(pending,timeout=max(0,remaining))
            if not ready:
                raise TimeoutError("Unexpected local client deadline")
            for pipe in ready:
                node = pending.pop(pipe)
                blob = pipe.recv_bytes(MAX_MESSAGE_BYTES)
                inbound += len(blob)
                response = unpack(blob)
                if response.metadata.src_node_id!=node or response.has_error():
                    raise RuntimeError("Unexpected response from the local client")
                if any(record for record in response.content.array_records.values()):
                    raise RuntimeError("Plain array data reached the server boundary")
                replied.append(node)
                replies.append(response)
        self.stages.append({"stage":stage,"requested":len(messages),"responded_ids":sorted(replied),
                            "injected_unavailable_ids":sorted(missing),"protobuf_to_workers":outbound,
                            "protobuf_from_workers":inbound,"plaintext_array_records":0})
        return replies


def client_process(pipe,node,tensors,seed,profile,weight,max_weight):
    local = Context(run_id=1,node_id=node,node_config={},state=RecordDict(),run_config={})

    def contribute(message,_context):
        values = synthetic(tensors,seed,node,profile,weight/max_weight)
        if any(a.dtype!=np.float32 or list(a.shape)!=t["shape"] or not np.isfinite(a).all()
               for a,t in zip(values,tensors,strict=True)):
            raise ValueError("Artificial input violates the local contract")
        fit = FitRes(Status(Code.OK,""),ndarrays_to_parameters(values),weight,{})
        return Message(compat.fitres_to_recorddict(fit,keep_input=False),reply_to=message)

    with pipe:
        while packet := pipe.recv_bytes(MAX_MESSAGE_BYTES):
            request = unpack(packet)
            if request.metadata.dst_node_id!=node:
                raise ValueError("Wrong IPC destination")
            response = secaggplus_mod(request,local,contribute)
            pipe.send_bytes(pack(response))


def server_process(pipes, report, tensors, settings, case):
    # This process receives public metadata and the dropout schedule. No seed
    # or array generated by an individual client is passed to it.
    if version("flwr")!="1.44.0":
        raise RuntimeError("Unsupported Flower API")
    TaskIdentity.run_id = 1
    TaskIdentity.task_id = 1
    TaskIdentity.node_id = 0
    zeros = [np.zeros(tuple(t["shape"]),dtype=np.float32) for t in tensors]
    state = RecordDict({MAIN_CONFIGS_RECORD:ConfigRecord({WorkflowKey.CURRENT_ROUND:1}),
                        MAIN_PARAMS_RECORD:compat.parameters_to_arrayrecord(ndarrays_to_parameters(zeros),True)})
    manager = SimpleClientManager()
    for node in NODES:
        manager.register(SimpleNamespace(cid=str(node),node_id=node))
    strategy = AggregateOnly(settings["weights"])
    context = LegacyContext(Context(1,0,{},state,{}),strategy=strategy,client_manager=manager)
    grid = LocalGrid(pipes,case)
    workflow = SecAggPlusWorkflow(
        num_shares=settings["shares"],reconstruction_threshold=settings["threshold"],
        max_weight=float(settings["max_weight"]),clipping_range=float(settings["clipping_range"]),
        quantization_range=settings["quantization_range"],modulus_range=settings["modulus_range"],
        timeout=settings["timeout_seconds"],
    )
    before = perf_counter()
    workflow(grid,context)
    elapsed = perf_counter()-before
    aggregate = None if strategy.result is None else parameters_to_ndarrays(strategy.result)
    current = context.state.array_records[MAIN_PARAMS_RECORD]
    expected = zeros if aggregate is None else aggregate
    observed = parameters_to_ndarrays(compat.arrayrecord_to_parameters(current,True))
    if not all(np.array_equal(a,b) for a,b in zip(observed,expected,strict=True)):
        raise RuntimeError("Unexpected server update")
    for pipe in pipes.values():
        pipe.send_bytes(b"")
        pipe.close()
    with report:
        report.send_bytes(json.dumps({
            "aggregate":None if aggregate is None else [x.tolist() for x in aggregate],
            "contributors":strategy.contributors,"stages":grid.stages,"workflow_seconds":elapsed,
            "server_state_unchanged":aggregate is None,
        },allow_nan=False).encode("utf-8"))


def execute(tensors,p,case):
    spawn = get_context("spawn")
    server_ends = {}
    procs = []
    pipes = []
    read_result,write_result = spawn.Pipe(duplex=False)
    pipes.extend((read_result,write_result))
    start = perf_counter()
    def launch(target,args):
        job = spawn.Process(target=target,args=args)
        job.start()
        procs.append(job)
        return job

    try:
        for i in NODES:
            server_side,client_side = spawn.Pipe()
            server_ends[i] = server_side
            pipes.extend((server_side,client_side))
            launch(client_process,(client_side,i,tensors,p["seed"],case["profile"],p["weights"][i-1],p["max_weight"]))
            client_side.close()
        settings = {key:value for key,value in p.items() if key not in {"seed","cases"}}
        launch(server_process,(server_ends,write_result,tensors,settings,
                               {k:case[k] for k in ("stage","drop")}))
        write_result.close()
        for pipe in server_ends.values():
            pipe.close()
        if not read_result.poll(75):
            raise TimeoutError("No experiment result returned")
        result = json.loads(read_result.recv_bytes(MAX_MESSAGE_BYTES))
        for job in procs:
            job.join(10)
        if len(procs)!=6 or len({job.pid for job in procs})!=6 or any(job.exitcode!=0 for job in procs):
            raise RuntimeError("The six independent processes did not exit normally")
        result["independent_worker_processes"] = len(procs)
        result["closed_cleanly"] = True
        result["elapsed_with_process_start_and_shutdown_seconds"] = perf_counter()-start
        return result
    finally:
        for pipe in pipes:
            pipe.close()
        for job in procs:
            if job.is_alive():
                job.terminate()
            job.join(5)
            if job.is_alive():
                job.kill()
                job.join()
            job.close()
