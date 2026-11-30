"""Measure elapsed time, process RSS and serialized Flower tensor payloads."""

import os

import psutil


TELEMETRY_FIELDS = (
    "scope", "round", "client_id", "seconds", "pid", "rss_process",
    "rss_before_bytes", "rss_after_bytes", "parameters_sent_payload_bytes",
    "parameters_received_payload_bytes", "network_traffic_bytes",
)


def process_rss():
    return psutil.Process().memory_info().rss


def array_payload_bytes(arrays):
    return sum(len(array.data) for array in arrays.values())


def record(scope, seconds, rss_before, rss_after, *, round_id=None, client_id=None,
           sent=None, received=None):
    return {
        "scope": scope,
        "round": round_id,
        "client_id": client_id,
        "seconds": seconds,
        "pid": os.getpid(),
        "rss_process": "shared_runner",
        "rss_before_bytes": rss_before,
        "rss_after_bytes": rss_after,
        "parameters_sent_payload_bytes": sent,
        "parameters_received_payload_bytes": received,
        "network_traffic_bytes": None,
    }
