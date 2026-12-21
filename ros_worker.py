"""GRU worker. DDS mode only reads LowState. MuJoCo mode advances local physics."""
import argparse
import csv
import json
import math
from pathlib import Path
import socket
import sys
import threading
import time
from types import SimpleNamespace

import numpy as np
from a2_policy import A2Policy, JOINT_NAMES, PERIOD, verified_file

LIMITS = ((-.2, .3), (-.2, .2), (-.3, .3))
COMMAND_MAX_AGE = .25


class CommandInput:
    def __init__(self):
        self.lock = threading.Lock()
        self.last = None
        self.closed = False

    def read(self):
        for line in sys.stdin:
            try:
                command = json.loads(line)["command"]
                if len(command) != 3 or not all(math.isfinite(float(x)) for x in command):
                    raise ValueError("invalid command")
                command = tuple(max(lo, min(hi, float(x))) for x, (lo, hi) in zip(command, LIMITS))
            except (KeyError, TypeError, ValueError):
                command = (0., 0., 0.)
            with self.lock:
                self.last = time.monotonic(), command
        with self.lock:
            self.closed = True

    def sample(self, now):
        with self.lock:
            if self.last is None or self.closed or now - self.last[0] > COMMAND_MAX_AGE:
                return (0., 0., 0.), False
            return self.last[1], True


class DDSState:
    def __init__(self, iface):
        from unitree_sdk2py.core.channel import ChannelFactoryInitialize
        from a2_dds import CRC, Latest, LowState_, STATE_TOPIC
        from a2_robot import inspect_state
        if iface == "lo" or iface not in dict(socket.if_nameindex()).values():
            raise ValueError("Select the Go2 Ethernet interface")
        ChannelFactoryInitialize(0, iface)
        self.rx = Latest(STATE_TOPIC, LowState_)
        self.encoder = SimpleNamespace(crc=CRC())
        self.inspect_state = inspect_state
        self.last_tick = None

    def state(self):
        msg, stamp = self.rx.wait(lambda sample, _: sample.tick != self.last_tick,
                                  4. if self.last_tick is None else .1)
        age = time.monotonic() - stamp
        if not 0 <= age <= .04:
            raise TimeoutError("LowState stale")
        self.last_tick = msg.tick
        q, dq, quat, gyro = self.inspect_state(msg, self.encoder)
        return q, dq, quat, gyro, {"tick": int(msg.tick), "age_ms": age*1000}

    def apply(self, target):
        # Inference is passive on hardware. No DDS publisher is constructed.
        return {}


class SimState:
    def __init__(self, spec):
        import mujoco
        self.mj = mujoco
        if mujoco.__version__ != spec["mujoco_version"]:
            raise RuntimeError("MuJoCo version differs from the model manifest")
        self.model = mujoco.MjModel.from_binary_path(str(verified_file(spec, "go2-p0.mjb")))
        self.data = mujoco.MjData(self.model)
        mujoco.mj_resetDataKeyframe(self.model, self.data, self.model.key("init_state").id)
        mujoco.mj_forward(self.model, self.data)
        ids = [self.model.joint(name).id for name in JOINT_NAMES]
        self.qids = self.model.jnt_qposadr[ids]
        self.vids = self.model.jnt_dofadr[ids]
        self.aids = [self.model.actuator(name).id for name in JOINT_NAMES]
        self.decimation = spec["decimation"]

    def state(self):
        d = self.data
        return d.qpos[self.qids].copy(), d.qvel[self.vids].copy(), d.qpos[3:7].copy(), d.qvel[3:6].copy(), {}

    def apply(self, target):
        self.data.ctrl[self.aids] = target
        for _ in range(self.decimation):
            self.mj.mj_step(self.model, self.data)
        rotation = np.empty(9)
        self.mj.mju_quat2Mat(rotation, self.data.qpos[3:7])
        velocity = rotation.reshape(3, 3).T @ self.data.qvel[:3]
        return {"sim_t_s": float(self.data.time), "base_height_m": float(self.data.qpos[2]),
                "vx": float(velocity[0]), "vy": float(velocity[1]),
                "yaw": float(self.data.qvel[5]),
                "fall": bool(self.data.qpos[2] < .16 or rotation[8] < .5)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("dds", "sim"), required=True)
    parser.add_argument("--iface", default="eth10")
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--csv", required=True, type=Path)
    args = parser.parse_args()
    if not 0 < args.seconds <= 300:
        parser.error("seconds must be in (0, 300]")
    actor = A2Policy("student")
    plant = DDSState(args.iface) if args.source == "dds" else SimState(actor.spec)
    commands = CommandInput()
    threading.Thread(target=commands.read, daemon=True).start()
    started = time.monotonic()
    fields = ("t_s", "source", "command", "command_fresh", "q", "dq", "target",
              "policy_ms", "cycle_ms", "tick", "age_ms", "sim_t_s", "base_height_m",
              "vx", "vy", "yaw", "fall", "lowcmd_publishers_created")
    previous = None
    with args.csv.open("x", newline="") as file:
        writer = csv.DictWriter(file, fields)
        writer.writeheader()
        while not commands.closed and time.monotonic() - started < args.seconds:
            cycle = time.monotonic()
            q, dq, quat, gyro, state = plant.state()
            command, fresh = commands.sample(time.monotonic())
            before = time.monotonic()
            target = actor.step(quat, gyro, q, dq, command)
            policy_ms = 1000 * (time.monotonic() - before)
            sample = {"t_s": cycle-started, "source": args.source, "command": list(command),
                      "command_fresh": fresh, "q": q.tolist(), "dq": dq.tolist(),
                      "target": target.tolist(), "policy_ms": policy_ms,
                      "cycle_ms": None if previous is None else (cycle-previous)*1000,
                      "lowcmd_publishers_created": 0, **state, **plant.apply(target)}
            previous = cycle
            writer.writerow(sample)
            file.flush()
            print(json.dumps(sample, allow_nan=False), flush=True)
            if sample.get("fall"):
                return 2
            time.sleep(max(0., PERIOD - (time.monotonic()-cycle)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
