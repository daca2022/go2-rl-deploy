"""Exercise the namespaced ROS/GRU connection in a local-only ROS domain."""
import json
import time
from pathlib import Path
import argparse

import rclpy
from geometry_msgs.msg import Twist
from std_msgs.msg import String


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rclpy.init(args=[])
    node = rclpy.create_node("go2_rl_local_probe")
    pub = node.create_publisher(Twist, "/go2_rl/cmd_vel", 1)
    rows = []

    def received(msg):
        sample = json.loads(msg.data)
        if sample["source"] != "sim":
            raise RuntimeError("Expected MuJoCo telemetry")
        rows.append(sample)

    sub = node.create_subscription(String, "/go2_rl/shadow/telemetry", received, 10)
    start = time.monotonic()
    try:
        while not rows and time.monotonic() - start < 12:
            rclpy.spin_once(node, timeout_sec=.1)
        if not rows:
            raise RuntimeError("No MuJoCo telemetry")
        start = time.monotonic()
        while time.monotonic() - start < 5.0:
            elapsed = time.monotonic() - start
            msg = Twist()
            if elapsed < 1.5:
                msg.linear.x = .2
            elif elapsed < 3.0:
                msg.linear.y = .1
            if elapsed < 3.0:
                pub.publish(msg)
            rclpy.spin_once(node, timeout_sec=.05)
            time.sleep(.025)
        forward = [r for r in rows if r["command_fresh"] and r["command"] == [.2, 0., 0.]]
        lateral = [r for r in rows if r["command_fresh"] and r["command"] == [0., .1, 0.]]
        stale = [r for r in rows if lateral and r["t_s"] > lateral[-1]["t_s"] and not r["command_fresh"] and r["command"] == [0.,0.,0.]]
        assert forward and lateral and stale, "ROS command or timeout was not observed"
        assert all(len(r["target"]) == 12 and r["lowcmd_publishers_created"] == 0 for r in rows)
        result = {"samples": len(rows), "forward_samples": len(forward),
                  "lateral_samples": len(lateral), "zero_after_timeout": len(stale),
                  "falls": sum(bool(r.get("fall")) for r in rows),
                  "lowcmd_publishers_created": 0, "scope": "local ROS2 and MuJoCo integration"}
        with args.out.open("x") as stream:
            json.dump(result, stream, indent=2)
        print(json.dumps(result))
    finally:
        node.destroy_subscription(sub)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
