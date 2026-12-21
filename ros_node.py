"""ROS 2 sidecar, compatible with system Python, with a separate GRU process."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import threading

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import String


class Go2Shadow(Node):
    def __init__(self, args):
        super().__init__("go2_rl_shadow")
        worker = Path(__file__).with_name("ros_worker.py")
        # Foxy's rclpy and the GRU use different Python ABIs. Keep the
        # worker on its own site-packages and native DDS library path.
        worker_env = os.environ.copy()
        worker_env.pop("PYTHONPATH", None)
        worker_env["LD_LIBRARY_PATH"] = worker_env.get("GO2_WORKER_NATIVE_LIBS", "")
        self.process = subprocess.Popen(
            [args.worker_python, "-B", str(worker), "--source", args.source,
             "--iface", args.iface, "--seconds", str(args.seconds), "--csv", str(args.csv)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, env=worker_env)
        self.lock = threading.Lock()
        self.latest = None
        self.published = None
        self.reader = threading.Thread(target=self.read_worker, daemon=True)
        self.reader.start()
        self.publisher = self.create_publisher(String, "/go2_rl/shadow/telemetry", 10)
        self.subscription = self.create_subscription(Twist, "/go2_rl/cmd_vel", self.receive, 1)
        self.timer = self.create_timer(.05, self.publish_sample)

    def receive(self, msg):
        if self.process.poll() is None:
            try:
                self.process.stdin.write(json.dumps({"command": [msg.linear.x, msg.linear.y, msg.angular.z]}) + "\n")
                self.process.stdin.flush()
            except BrokenPipeError:
                pass

    def read_worker(self):
        for line in self.process.stdout:
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict) and "target" in value:
                with self.lock:
                    self.latest = line.rstrip()

    def publish_sample(self):
        with self.lock:
            latest = self.latest
        if latest is not None and latest != self.published:
            self.publisher.publish(String(data=latest))
            self.published = latest
        if self.process.poll() is not None:
            rclpy.shutdown()

    def close(self):
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=5)
        self.reader.join(timeout=2)
        self.process.stdout.close()
        return self.process.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker-python", required=True)
    parser.add_argument("--source", choices=("sim", "dds"), required=True)
    parser.add_argument("--iface", default="eth10")
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--csv", required=True, type=Path)
    args = parser.parse_args()
    rclpy.init(args=[])
    node = Go2Shadow(args)
    node.get_logger().info("Input /go2_rl/cmd_vel | Output /go2_rl/shadow/telemetry | " + args.source)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        rc = node.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
