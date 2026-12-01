"""Definitions and deterministic schedules for the local startup conditions."""

from dataclasses import asdict, dataclass
import json
import random
import re


STARTUP_PROFILE_IDS = ("benign", "startup-latency", "transient-startup-failure")
STARTUP_RUNNER = "src/federated/run_robustness_pilot.py"
STARTUP_DEFINITIONS = "src/federated/startup_conditions.py"


EVENT_FIELDS = ("round", "client_id", "event", "attempts", "scheduled_wait_seconds",
                "observed_wait_seconds")


@dataclass(frozen=True)
class Condition:
    name: str
    event: str
    event_count: int
    schedule_seed: int
    wait_ms: int

    def schedule(self, rounds, clients):
        if self.event_count > rounds * clients:
            raise ValueError("Too many client events for the run")
        slots = random.Random(self.schedule_seed).sample(range(rounds * clients), self.event_count)
        return frozenset((slot // clients + 1, slot % clients) for slot in slots)

    def effective(self):
        return {"schema_version": 1, **asdict(self)}


def load_condition(path, name="benign"):
    return parse_condition_source(path.read_bytes(), name)


def parse_condition_source(contents, name):
    document = json.loads(contents)
    if not isinstance(document, dict):
        raise ValueError("Invalid condition source document")
    if type(document.get("schema_version")) is not int or document["schema_version"] != 1:
        raise ValueError("Unsupported condition schema")
    definitions = document.get("conditions")
    if not isinstance(definitions, dict) or name not in definitions:
        raise ValueError("Unknown local startup condition")
    return parse_condition(name, definitions[name])


def parse_effective_condition(document):
    if not isinstance(document, dict):
        raise ValueError("Invalid effective condition document")
    version = document.get("schema_version")
    if type(version) is not int or version != 1:
        raise ValueError("Unsupported effective condition schema")
    name = document.get("name")
    definition = {key: value for key, value in document.items() if key not in {"name", "schema_version"}}
    return parse_condition(name, definition)


def parse_condition(name, definition):
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,49}", name):
        raise ValueError("Invalid local startup condition name")
    if not isinstance(definition, dict) or set(definition) != {
        "event", "event_count", "schedule_seed", "wait_ms",
    }:
        raise ValueError("Unexpected condition settings")
    event = definition["event"]
    count, seed, wait = (definition[key] for key in ("event_count", "schedule_seed", "wait_ms"))
    if (event not in ("none", "startup_latency", "temporary_unavailability")
            or any(type(value) is not int for value in (count, seed, wait))
            or not 0 <= seed < 2**32):
        raise ValueError("Invalid local startup condition")
    if ((event == "none" and (count != 0 or wait != 0))
            or (event != "none" and not (1 <= count <= 100 and 1 <= wait <= 200))
            or ((name == "benign") != (event == "none"))):
        raise ValueError("Inconsistent local startup condition")
    return Condition(name=name, **definition)
