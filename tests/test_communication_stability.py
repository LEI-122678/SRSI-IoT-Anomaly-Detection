from pathlib import Path
import socket

import pytest

from src.evaluation.communication_stability.extension import details, trial, worker_entry


def test_requested_backlog_passed_to_socket(monkeypatch, tmp_path):
    original = socket.socket
    observed = []

    class RecordingSocket(original):
        def listen(self, backlog):
            observed.append(backlog)
            return super().listen(backlog)

    def target():
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1",0))
            listener.listen(5)

    monkeypatch.setattr(socket,"socket",RecordingSocket)
    worker_entry(target,(),16,tmp_path,"server",False)
    assert observed == [16]
    assert socket.socket is RecordingSocket


def test_invalid_backlog_never_creates_a_trial(tmp_path):
    folder = tmp_path/"forbidden"
    with pytest.raises(ValueError,match="Unexpected transport profile"):
        trial(folder,"transformer",{},"C0",123,20,1,trace=False)
    assert not folder.exists()


def test_traceback_scrubs_local_source_path():
    file = str(Path("/scratch")/"person"/"example.py")
    with pytest.raises(RuntimeError) as raised:
        exec(compile("raise RuntimeError('fixed diagnostic')",file,"exec"))
    report = details(raised.value)
    assert report["exception"] == "RuntimeError"
    assert file not in report["traceback"]
    assert '<module>/example.py' in report["traceback"]
