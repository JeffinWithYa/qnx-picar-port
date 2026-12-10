"""ROS station for a bounded, non-contact inspection of the wooden exhibit."""

import argparse
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import sys
import time

from lab.orchard_camera import sweep_axis
from lab.orchard_patrol import chat, emit, picture_answer, time_left


INSPECTION_SECONDS = 210


def look_at_floor(body, side, pitch=-6):
    # Standing raises the camera above the low exhibit. Tilt the head only
    # for photography; the forward sonar must be level for walking.
    yaw = body.HEAD[side][0]
    body._head([yaw, 0, pitch])
    time.sleep(body.settle)


@dataclass(frozen=True)
class Inspection:
    message: str
    arrived: bool = False


class InspectionStation:
    PAN_STEPS = {"pan_left": (15, 0), "pan_right": (-15, 0),
                 "pan_up": (0, 15), "pan_down": (0, -15)}
    SWEEPS = {"sweep_horizontal": ("right", "left", 0), "sweep_vertical": ("down", "up", 2)}

    def __init__(self, open_body):
        self.open_body = open_body
        self.devices = ExitStack()
        self.body = None
        self.yaw = self.pitch = 0

    def inspect(self, photo, port, deadline, *, measured_cm=None, log_tilt_only=False):
        def inspect_exhibit(body):
            time_left(deadline)
            if measured_cm is not None:
                body._head(body.HEAD["ahead"])
                parked = stable_range(body)
                if parked is None or abs(parked - measured_cm) > 7:
                    return Inspection(f"Held. Parked sonar {parked} cm does not match "
                                      f"the measured lane ({measured_cm} cm).")
            return visit(body, photo, port, deadline, log_tilt_only=log_tilt_only)
        return self.perform(inspect_exhibit)

    @contextmanager
    def connected(self):
        if self.body is None:
            self.body = self.devices.enter_context(self.open_body(True, 50))
        try:
            yield self.body
        except BaseException:
            self.close()
            raise

    def perform(self, operation):
        with self.connected() as body:
            outcome = operation(body)
        self.yaw = self.pitch = 0
        # A completed howl ends seated. A held or interrupted inspection
        # releases the body using the QNX port's normal rest sequence.
        if not outcome.arrived:
            self.close()
        return outcome

    def manual(self, action, check_running):
        if (action not in self.PAN_STEPS and action not in self.SWEEPS
                and action not in {"center_camera", "forward", "left", "right", "howl", "push_ups"}):
            raise ValueError("Unknown PiDog manual action")
        check_running()
        with self.connected() as body:
            check_running()
            if action == "center_camera":
                ahead = body.HEAD["ahead"]
                body._head(ahead)
                self.yaw, self.pitch = ahead[0], ahead[2]
                check_running()
                return "Camera centered."
            if action in self.PAN_STEPS:
                dyaw, dpitch = self.PAN_STEPS[action]
                yaw = max(body.HEAD["right"][0], min(body.HEAD["left"][0], self.yaw + dyaw))
                pitch = max(body.HEAD["down"][2], min(body.HEAD["up"][2], self.pitch + dpitch))
                body._head([yaw, 0, pitch])
                self.yaw, self.pitch = yaw, pitch
                return f"Camera yaw {yaw}°, pitch {pitch}°."
            if action in self.SWEEPS:
                first, last, axis = self.SWEEPS[action]
                pose = [self.yaw, 0, self.pitch]

                def move_to(angle):
                    pose[axis] = angle
                    # _head waits for this calibrated pose to complete; no
                    # later waypoints are queued when an operator interrupts.
                    body._head(pose.copy(), speed=97)
                    self.yaw, self.pitch = pose[0], pose[2]

                sweep_axis(pose[axis], body.HEAD[first][axis], body.HEAD[last][axis],
                           move_to, check_running)
                return f"Camera sweep complete. Camera yaw {self.yaw}°, pitch {self.pitch}°."

            def held():
                check_running()
                return body._touch() or any(not math.isfinite(angle) or abs(angle) > body.tilt_limit
                                            for angle in (body.dog.pitch, body.dog.roll))

            if held():
                return "PiDog held on touch or tilt."
            if action == "howl":
                result = body.trick("howl")
                self.yaw = self.pitch = 0
                return result
            body.set_posture("stand")
            check_running()
            # The front sonar is on the camera head. Level it even if PiDog
            # was already standing when the operator last panned the camera.
            body._head(body.HEAD["ahead"])
            self.yaw = self.pitch = 0
            if held():
                return "PiDog held on touch or tilt."
            if action == "push_ups":
                body.trick("push_up")
                if held():
                    return "Completed one push-up. PiDog held on touch or tilt."
                body.trick("push_up")
                return "Completed two push-ups."
            if action in {"left", "right"}:
                return body.turn(action, 1)
            distance = stable_range(body)
            if distance is None or distance <= body.clearance:
                return "PiDog held. Forward sonar could not confirm a clear path."
            if held():
                return "PiDog held on touch or tilt."
            return body.walk("forward", 1)

    def close(self):
        self.body = None
        self.yaw = self.pitch = 0
        self.devices.close()


def stable_range(body, *, minimum_cm=0):
    readings = [body._distance() for _ in range(3)]
    if any(cm is None or not math.isfinite(cm) or cm <= 0 or cm < minimum_cm for cm in readings):
        return None
    return sorted(readings)[1] if max(readings) - min(readings) <= 5 else None


def request_travel(port, distance_cm, start_cm, deadline):
    parameters = {
        "type": "object",
        "properties": {"distance_cm": {"type": "number", "enum": [distance_cm]}},
        "required": ["distance_cm"],
        "additionalProperties": False,
    }
    tool = {"type": "function", "function": {
        "name": "travel_forward",
        "description": "Walk the requested distance toward the stationary wooden deer.",
        "parameters": parameters,
    }}
    prompt = (f"The wooden deer is centered. Forward sonar reads {start_cm:.1f} cm. "
              f"Leave 10 cm and call travel_forward with distance_cm={distance_cm:g}.")
    reply = chat(port, [{"role": "user", "content": prompt}], time_left(deadline),
                 tools=[tool], tool_choice="required", parallel_tool_calls=False, max_tokens=64,
                 chat_template_kwargs={"enable_thinking": False})
    time_left(deadline)
    calls = reply.get("tool_calls") if isinstance(reply, dict) else None
    if not isinstance(calls, list) or len(calls) != 1:
        raise ValueError("Expected one travel_forward tool call.")
    call = calls[0]
    fn = call.get("function") if isinstance(call, dict) and call.get("type") == "function" else None
    if not isinstance(fn, dict) or fn.get("name") != "travel_forward":
        raise ValueError("Expected a travel_forward function call.")
    if not isinstance(fn.get("arguments"), str):
        raise ValueError("Expected JSON travel_forward arguments.")
    arguments = json.loads(fn["arguments"])
    if not isinstance(arguments, dict) or set(arguments) != {"distance_cm"}:
        raise ValueError("travel_forward requires exactly one distance_cm argument.")
    distance = arguments["distance_cm"]
    # Some llama.cpp templates serialize number-valued arguments as strings.
    if isinstance(distance, str):
        distance = json.loads(distance)
    # llama.cpp can return 120.60000000000002 for a 120.6 cm plan.
    if type(distance) not in (int, float) or not distance_cm - 1e-6 <= distance <= distance_cm + 1e-6:
        raise ValueError(f"travel_forward must request the measured travel of {distance_cm:g} cm.")
    emit("tool", f"travel_forward(distance_cm={distance_cm:g})")
    return distance_cm


def visit(body, photo, port, deadline, *, log_tilt_only=False):
    from lab.finish_test import MAX_RANGE_CM, STANDOFF_CM

    time_left(deadline)
    body.set_posture("stand")
    for sides in (("ahead", "left", "right"), ("ahead",)):
        heading = None
        try:
            for side in sides:
                time_left(deadline)
                look_at_floor(body, side)
                answer = picture_answer(port, photo(),
                    "Which wooden ornament is in the foreground? Choose REINDEER, TREE, or OTHER.",
                    time_left(deadline), ("REINDEER", "TREE", "OTHER"))
                emit("vision", f"Foreground of {side} view: {answer}")
                if answer == "REINDEER":
                    heading = side
                    break
        finally:
            # The sonar moves with the camera. Always measure with the head level.
            body._head(body.HEAD["ahead"])
        time_left(deadline)
        if heading is None:
            return Inspection("Parked. PiDog could not confirm the wooden deer.")
        if body._touch():
            return Inspection("Parked on touch.")
        pitch, roll = getattr(body.dog, "pitch", None), getattr(body.dog, "roll", None)
        if any(type(a) not in (int, float) or not math.isfinite(a) for a in (pitch, roll)):
            tilt_event = f"IMU reading unavailable (pitch {pitch}, roll {roll})."
        elif max(abs(pitch), abs(roll)) > body.tilt_limit:
            tilt_event = (f"IMU tilt limit exceeded (pitch {pitch:.1f}, roll {roll:.1f}, "
                          f"limit {body.tilt_limit:g} degrees).")
        else:
            tilt_event = None
        if tilt_event:
            emit("imu", tilt_event)
            if not log_tilt_only:
                return Inspection("Parked. " + tilt_event)
        start_cm = stable_range(body)
        time_left(deadline)
        if start_cm is None:
            return Inspection("Held. Forward sonar could not confirm a stable range.")
        if heading == "ahead":
            break
        if start_cm <= body.clearance:
            return Inspection("Parked. PiDog could not safely align with the wooden deer.")
        emit("action", f"Turning {heading} to center the wooden deer.")
        body.turn(heading, 1)

    if start_cm > MAX_RANGE_CM or start_cm < STANDOFF_CM:
        return Inspection(f"Held. Forward sonar {start_cm:.1f} cm is outside the "
                          f"{STANDOFF_CM}–{MAX_RANGE_CM} cm exhibit range.")
    distance_cm = round(start_cm - STANDOFF_CM, 1)
    emit("result", f"Initial standing sonar {start_cm:.1f} cm. "
         f"Planned travel {distance_cm:.1f} cm for a {STANDOFF_CM} cm gap.")
    if distance_cm > 0:
        distance_cm = request_travel(port, distance_cm, start_cm, deadline)
    time_left(deadline)
    from lab.finish_test import travel_forward
    return travel_forward(body, distance_cm, start_cm, deadline, log_tilt_only=log_tilt_only)


def main():
    import rclpy
    from rclpy.node import Node
    from std_srvs.srv import Trigger
    from lab.stage_peer import service, qos
    from lab.vision_agent import inspection_photo
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hardware", action="store_true")
    parser.add_argument("--pidog-root", type=Path, required=True)
    parser.add_argument("--camera", type=Path, required=True)
    parser.add_argument("--unit", type=int, default=4)
    parser.add_argument("--qwen-port", type=int, default=8087)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    if args.hardware and os.uname().sysname != "QNX":
        parser.error("hardware inspection needs the QNX dog")
    dog_path = args.pidog_root.resolve(strict=True)
    sys.path.insert(0, str(dog_path / "lab/missions"))
    sys.path.insert(0, str(dog_path))
    from dog_agent import pidog_body
    if args.config:
        os.environ["PIDOG_CONFIG"] = str(args.config.resolve(strict=True))
    args.camera = args.camera.resolve(strict=True)
    rclpy.init()
    node = Node("pidog_orchard_inspection")
    station = InspectionStation(pidog_body)
    def callback(_request, response):
        try:
            if args.hardware:
                outcome = station.inspect(lambda: inspection_photo(args), args.qwen_port,
                                          time.monotonic() + INSPECTION_SECONDS)
                response.message, response.success = outcome.message, outcome.arrived
            else:
                response.message = "Inspection alert received in preview."
                response.success = True
        except Exception as exc:
            response.message = "Inspection stopped: " + str(exc)
            response.success = False
        print(response.message, flush=True)
        return response
    try:
        node.create_service(Trigger, service(args.hardware, True), callback, qos_profile=qos())
        print("Ready:", service(args.hardware, True), flush=True)
        rclpy.spin(node)
    finally:
        station.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
