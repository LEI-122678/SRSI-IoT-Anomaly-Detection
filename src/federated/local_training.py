"""Shared benign client training for the experimental runner."""

from contextlib import contextmanager
import random
from time import perf_counter

from flwr.app import ArrayRecord, MetricRecord, RecordDict
import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from src.models.factory import build_model
from src.federated.telemetry import process_rss


EXAMPLES_KEY = "num-examples"


@contextmanager
def seeded_local_randomness(seed):
    python_state, numpy_state = random.getstate(), np.random.get_state()
    try:
        with torch.random.fork_rng(devices=[]):
            random.seed(seed)
            np.random.seed(seed % 2**32)
            torch.random.default_generator.manual_seed(seed)
            yield
    finally:
        random.setstate(python_state)
        np.random.set_state(numpy_state)



def train_client(config, global_arrays, x, y, round_id, client_id):
    model = build_model(config.model)
    model.load_state_dict(global_arrays.to_torch_state_dict(), strict=True)
    model.train()
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    criterion = nn.BCEWithLogitsLoss()
    seed = config.seed + round_id * 100 + client_id
    loader = DataLoader(
        TensorDataset(torch.from_numpy(x), torch.as_tensor(y, dtype=torch.float32)),
        batch_size=config.batch_size,
        shuffle=True,
        generator=torch.Generator().manual_seed(seed),
    )

    rss_before = process_rss()
    start = perf_counter()
    total_loss = 0.0
    with seeded_local_randomness(seed):
        for _ in range(config.local_epochs):
            for batch_x, batch_y in loader:
                optimizer.zero_grad(set_to_none=True)
                loss = criterion(model(batch_x), batch_y)
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0, error_if_nonfinite=True)
                optimizer.step()
                total_loss += loss.item() * len(batch_y)
    duration = perf_counter() - start
    rss_after = process_rss()

    return RecordDict({
        "arrays": ArrayRecord(model.state_dict()),
        "metrics": MetricRecord({
            EXAMPLES_KEY: len(y),
            "train_loss": total_loss / (len(y) * config.local_epochs),
            "training_seconds": duration,
            "rss_before": rss_before,
            "rss_after": rss_after,
        }),
    })
