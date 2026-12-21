"""Capture the present physical posture and raw foot sensor channels without motor commands."""
import argparse
import csv
import json
from pathlib import Path
import socket
import time
from types import SimpleNamespace

import numpy as np
from unitree_sdk2py.core.channel import ChannelFactoryInitialize
from a2_dds import CRC, Latest, LowState_, STATE_TOPIC
from a2_robot import MAX_STATE_AGE, inspect_state
from a2_policy import JOINT_NAMES, PERIOD, gravity_body

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iface", required=True)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--seconds", type=float, default=5.)
    args = parser.parse_args()
    if args.iface == "lo" or args.iface not in dict(socket.if_nameindex()).values():
        parser.error("Select the Go2 Ethernet interface")
    if not 0 < args.seconds <= 30:
        parser.error("seconds must be in (0, 30]")
    refs = json.loads((ROOT/"model/posturas-referencia.json").read_text())["captures"]
    ChannelFactoryInitialize(0,args.iface)
    rx = Latest(STATE_TOPIC, LowState_)
    encoder = SimpleNamespace(crc=CRC())
    records = []
    last = None
    started = time.monotonic()
    fields = ["pc_time_s","dds_tick","age_ms","imu_wxyz","gyro_rad_s","q_sdk_in_actor_order_rad",
              "dq_sdk_in_actor_order_rad_s","foot_force_raw","foot_force_est_raw"]
    with args.csv.open("x",newline="") as file:
        writer = csv.DictWriter(file,fieldnames=fields)
        writer.writeheader()
        while time.monotonic()-started < args.seconds:
            cycle = time.monotonic()
            msg, stamp = rx.wait(lambda sample,_:sample.tick!=last,4. if last is None else .1)
            age = time.monotonic()-stamp
            if not 0<=age<=MAX_STATE_AGE:
                raise TimeoutError("LowState stale")
            q,dq,quat,gyro = inspect_state(msg,encoder)
            last = msg.tick
            row = dict(zip(fields,(cycle-started,last,age*1000,quat.tolist(),gyro.tolist(),
                q.tolist(),dq.tolist(),list(msg.foot_force),list(msg.foot_force_est))))
            records.append(row)
            writer.writerow(row)
            file.flush()
            time.sleep(max(0.,PERIOD-(time.monotonic()-cycle)))
    if len(records)<2:
        raise RuntimeError("Insufficient LowState samples")
    q = np.array([r["q_sdk_in_actor_order_rad"] for r in records])
    dq = np.array([r["dq_sdk_in_actor_order_rad_s"] for r in records])
    median = np.median(q, axis=0)
    comparisons=[]
    for ref in refs:
        for pose in ("lying_q_measured_rad","standing_reference_rad"):
            err=np.degrees(median-np.array(ref[pose]))
            comparisons.append({"capture_sha256":ref["capture_sha256"],"pose":pose,
                "rmse_deg":float(np.sqrt(np.mean(err**2))),"joint_difference_deg":err.tolist()})
    comparisons.sort(key=lambda entry:entry["rmse_deg"])
    result={"scope":"physical telemetry only, archived raw SDK coordinates; no calibration inferred",
        "samples":len(records),"age_max_ms":max(r["age_ms"] for r in records),
        "stationary_diagnostic":bool(np.max(np.abs(dq))<=.3),
        "joint_names":JOINT_NAMES,"q_median_rad":median.tolist(),
        "max_abs_dq_rad_s":float(np.max(np.abs(dq))),
        "max_tilt_deg":max(float(np.degrees(np.arccos(np.clip(-gravity_body(r["imu_wxyz"])[2],-1,1)))) for r in records),
        "foot_force_raw_median":np.median([r["foot_force_raw"] for r in records],axis=0).tolist(),
        "foot_force_est_raw_median":np.median([r["foot_force_est_raw"] for r in records],axis=0).tolist(),
        "foot_channel_order_and_thresholds_verified":False,"pose_comparisons":comparisons,
        "lowcmd_publishers_created":0}
    with args.csv.with_suffix(".summary.json").open("x") as file:
        json.dump(result,file,indent=2)
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()
