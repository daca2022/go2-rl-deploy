"""Check the exact student export, inference, recurrent reset and SDK imports."""
import json
import platform
import time
import numpy as np
import torch
from a2_policy import A2Policy, policy_spec
from unitree_sdk2py.utils.crc import CRC

CRC()
policy = A2Policy("student")
command = (.15, 0., 0.)
quat = [1., 0., 0., 0.]
zero = np.zeros(3)
dq = np.zeros(12)
first = policy.step(quat, zero, policy.q0, dq, command)
started = time.monotonic()
for _ in range(100):
    result = policy.step(quat, zero, policy.q0, dq, command)
    if result.shape != (12,) or not np.isfinite(result).all():
        raise RuntimeError("Invalid GRU output")
mean_ms = 1000 * (time.monotonic() - started) / 100
policy.reset()
repeat = policy.step(quat, zero, policy.q0, dq, command)
np.testing.assert_array_equal(first, repeat)
print(json.dumps({"sdk_crc": "ok", "architecture": platform.machine(),
    "torch": torch.__version__, "policy": "student",
    "model_sha256": policy_spec("student")["files"]["a2-p0-student.ts"],
    "observations": 47, "targets": 12, "recurrent_reset": "ok",
    "mean_inference_ms_diagnostic": mean_ms,
    "lowcmd_publishers_created": 0}))
