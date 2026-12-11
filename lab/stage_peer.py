"""Persistent ROS 2 station survey. Both missions call the same service."""

import argparse
import ast
import math
from pathlib import Path
import platform
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile
from std_srvs.srv import Trigger


def service(live, inspection=False):
    action = "inspect_orchard" if inspection else "survey_at_station"
    return "/qnx_robot_training/stage/" + ("live" if live else "preview") + "/" + action


def qos():
    # DDS source timestamps use board wall clocks. Use volatile services and
    # a client-side monotonic timeout on boards with independent clocks.
    return QoSProfile(depth=1)


class StationDeclined(RuntimeError):
    """PiDog received the ROS request and returned an unsuccessful inspection."""


class StationClient:
    def __init__(self, node, live, inspection=False, *, arm_inspection=False):
        self.node = node
        if inspection:
            from lab.orchard_station import INSPECTION_SECONDS
            self.timeout = INSPECTION_SECONDS + 20
        else:
            self.timeout = 6
        name = service(live, inspection)
        if arm_inspection:
            name = service(live, True) + "/arm"
        self.client = node.create_client(Trigger, name, qos_profile=qos())

    def ready(self):
        return self.client.service_is_ready()

    def survey(self, check_running=None):
        if check_running:
            check_running()
        if not self.ready():
            raise RuntimeError("PiDog station is offline")
        started = time.monotonic()
        future = self.client.call_async(Trigger.Request())
        try:
            while not future.done():
                if check_running:
                    check_running()
                remaining = started + self.timeout - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("no station completion received; request will not be retried")
                rclpy.spin_until_future_complete(self.node, future,
                                                 timeout_sec=min(.1, remaining) if check_running else remaining)
        finally:
            if not future.done():
                self.client.remove_pending_request(future)
        result = future.result()
        if not result.success:
            raise StationDeclined(result.message)
        print(f"PiDog acknowledged completion in {time.monotonic()-started:.2f}s: {result.message}", flush=True)
        return result.message


def main():
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hardware", action="store_true")
    parser.add_argument("--pidog-root", type=Path)
    parser.add_argument("--config", type=Path, help="use the dog's saved yaw trim if present")
    args = parser.parse_args()
    head = bus = None
    if args.hardware:
        if platform.system() != "QNX" or not args.pidog_root:
            parser.error("physical survey needs the QNX dog and --pidog-root")
        sys.path.insert(0, str(args.pidog_root.resolve(strict=True)))
        from qnx_pidog.hat import Servo, configure, fileDB
        from qnx_pidog.transport import QnxTransport
        bus = QnxTransport()
        configure(bus)
        center = 0.
        if args.config:
            offsets = ast.literal_eval(fileDB(args.config.resolve(strict=True)).get("head_servo_offset_list", "None"))
            if not isinstance(offsets, (list, tuple)) or len(offsets) != 3:
                parser.error("expected three saved head offsets")
            center = float(offsets[0])
            if not math.isfinite(center) or abs(center) > 75:
                parser.error("yaw trim exceeds survey travel")
        # Defer enabling servos until a request actually arrives.
    rclpy.init()
    node = Node("pidog_stage_station")

    def survey(_request, response):
        nonlocal head
        print("Survey requested", flush=True)
        try:
            if args.hardware:
                if head is None:
                    head = Servo(4)
                for yaw in (*range(0, -16, -3), *range(-12, 16, 3), *range(12, -1, -3)):
                    head.angle(center + yaw)
                    time.sleep(.045)
            response.success = True
            response.message = "head survey complete" if args.hardware else "simulated head survey complete"
        except (ValueError, OSError, RuntimeError) as error:
            response.message = str(error)
        print(response.message, flush=True)
        return response

    try:
        node.create_service(Trigger, service(args.hardware), survey, qos_profile=qos())
        print(f"Ready: {service(args.hardware)}", flush=True)
        rclpy.spin(node)
    finally:
        try:
            if head is not None:
                head.disable()
        finally:
            if bus is not None:
                bus.close()
            node.destroy_node()
            rclpy.try_shutdown()


if __name__ == "__main__":
    main()
