"""Basic checks for the installed scientific stack."""

import numpy as np
import pandas as pd
import torch
from sklearn.preprocessing import StandardScaler


def test_environment():
    frame = pd.DataFrame({"value": [1.0, 3.0, 5.0]})
    scaled = StandardScaler().fit_transform(frame)
    tensor = torch.from_numpy(scaled)
    assert tensor.shape == (3, 1)
    assert tensor.device.type == "cpu"
    assert torch.isfinite(tensor).all()
    np.testing.assert_allclose(scaled.mean(axis=0), [0.0], atol=1e-12)
