"""Run one QNX orchard agent, its camera and its loopback dashboard endpoint."""

import argparse
import json
import os
from pathlib import Path
import signal
from subprocess import SubprocessError
import sys
import time

from lab.agent_mission import control
from lab.orchard_console import Board, LiveCamera, serve_board
from lab.orchard_patrol import OBJECTIVES, chat, describe_scene, patrol, runtime
from lab import orchard_picar
from lab.orchard_station import INSPECTION_SECONDS, Inspection, InspectionStation
from lab.vision_agent import camera_jpeg, inspection_photo


def inspection_frame(args):
    # Servo completion and delivery of the corresponding image are independent.
    # Discard exposures queued during head travel before sampling the prop.
    camera = args.live_camera
    sequence = camera.sequence
    settle_until = time.monotonic() + 1.5
    for _ in range(4):
        sequence, _ = camera.wait(sequence)
    while time.monotonic() < settle_until:
        sequence, _ = camera.wait(sequence)
    return inspection_photo(args)


def dispatch(board, args, words):
    actions = {"DESCRIBE": "describe the present camera view", "STATUS": "report the current state of the mission",
               "PAUSE": "stop or suspend the mission", "RESUME": "continue the standing mission"}
    if not board.paused:
        if board.role == "pidog":
            actions["INSPECT"] = "go look at the wooden exhibit in person"
        else:
            actions["SCAN"] = "pan the camera to survey the surroundings"
    actions["UNKNOWN"] = "anything else, including a negated inspection"
    instruction = "Classify the operator request. Use the label for the requested activity: " + ", ".join(
        key+"="+value for key, value in actions.items()) + "."
    reply = chat(args.qwen_port, [{"role":"system","content":instruction}, {"role":"user","content":words}],
                 45, max_tokens=6, grammar="root ::= " + " | ".join(map(json.dumps, actions)),
                 chat_template_kwargs={"enable_thinking":False})
    choice = (reply.get("content") or "").strip()
    return choice.lower() if choice in actions else "unknown"


def handle_control(board, args, station, kind, value):
    if kind == "manual":
        try:
            board.check_running()
            board.record("state", "Manual: " + value.replace("_", " "))
            result = (station.manual(value, board.check_running) if station is not None else
                      orchard_picar.manual_action(args, value, board.check_running))
            board.record("result", result)
        finally:
            board.finish_manual()
    elif kind == "resume":
        board.resume()
        board.record("state", board.idle_status())
    elif kind in {"mode", "pause"}:
        try:
            if station is not None:
                station.close()
            else:
                control(args, "stop")
                if kind == "mode" and value == "agent":
                    orchard_picar.center_camera(args)
        except (OSError, RuntimeError, ValueError, SubprocessError):
            board.hold_after_failure()
            raise
        if kind == "mode":
            board.finish_mode_change(value)
        else:
            board.paused = True
            board.record("state", "Paused")


def run(args):
    import rclpy
    from rclpy.node import Node
    from std_srvs.srv import Trigger
    from lab.stage_peer import StationClient, qos, service
    from lab.orchard_patrol import sweep
    if os.uname().sysname != "QNX":
        raise RuntimeError("The hardware node runs on QNX.")
    dog = args.role == "pidog"
    if dog:
        root = args.pidog_root.resolve(strict=True)
        sys.path.insert(0, str(root / "lab/missions"))
        sys.path.insert(0, str(root))
        from dog_agent import pidog_body
        if args.config:
            os.environ["PIDOG_CONFIG"] = str(args.config.resolve(strict=True))
    elif not args.config or not args.config.is_file():
        raise ValueError("PiCar requires measured cliff thresholds in --config")
    args.hardware = True
    args.camera = args.camera.resolve(strict=True)
    args.controller = args.controller.resolve()
    args.live_camera = LiveCamera(args.camera, args.unit)
    board = Board(args.role, args.live_camera)
    board.paused = args.start_paused
    service_http = serve_board(board, args.port)
    runtime.set(board)
    rclpy.init()
    def shutdown(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, shutdown)
    node = Node(args.role + "_orchard_console")
    station = InspectionStation(pidog_body) if dog else None
    def dog_visit(*, measured_cm=None, log_tilt_only=False):
        if board.mode != "agent" or board.requested_mode != "agent":
            return Inspection("PiDog is under manual control.")
        if board.paused:
            return Inspection("PiDog is paused.")
        board.check_running()
        board.record("state", "Inspecting exhibit")
        return station.inspect(lambda: inspection_frame(args), args.qwen_port,
                               time.monotonic() + INSPECTION_SECONDS, measured_cm=measured_cm,
                               log_tilt_only=log_tilt_only)

    def callback(_request, response):
        board.record("handoff", "Received an exhibit inspection request over ROS 2.")
        try:
            result = dog_visit()
            response.message, response.success = result.message, result.arrived
        except Exception as exc:
            response.message, response.success = str(exc), False
        board.record("result", response.message)
        board.record("state", board.idle_status())
        return response

    def handle(entry):
        kind, words = entry
        if kind != "command":
            handle_control(board, args, station, kind, words)
            return kind
        board.check_running()
        action = dispatch(board, args, words)
        board.check_running()
        if action == "unknown":
            board.record("result", "No matching action for this command.")
            return action
        board.record("tool", f"{action}()")
        if action in {"pause", "resume"}:
            handle_control(board, args, station, action, words)
        elif action == "inspect":
            board.record("result", dog_visit().message)
            board.record("state", "Paused" if board.paused else "On station")
        elif action == "status":
            recent = [e["text"] for e in board.snapshot()["events"] if e["kind"] in {"result","observation"}][-2:]
            reply = chat(args.qwen_port, [{"role":"system","content":OBJECTIVES[args.role]},
                         {"role":"user","content":f"State: {board.status}. Recent records: {recent}. "
                          f"Answer briefly: {words}"}], 40, max_tokens=64)
            board.record("observation", reply.get("content") or "No response.")
        elif action in {"scan", "describe"}:
            frame = sweep(args, time.monotonic()+25) if action == "scan" else camera_jpeg(args,640)[0]
            describe_scene(args.qwen_port, frame, time.monotonic()+45)
        return action

    def checkpoint():
        entry = board.take(agent_checkpoint=True)
        if entry:
            handle(entry)
        return not board.paused

    try:
        args.live_camera.wait(0)
        if args.inspect_once or args.test_finish_from_cm is not None:
            try:
                if args.log_tilt_only:
                    board.record("imu", "This one-shot demo records pitch and roll. Tilt stops are disabled.")
                outcome = dog_visit(measured_cm=args.test_finish_from_cm, log_tilt_only=args.log_tilt_only)
                board.record("result", outcome.message)
            except (OSError, ValueError, RuntimeError) as exc:
                board.record("result", f"Inspection stopped: {exc}")
            board.paused = True
        if dog:
            node.create_service(Trigger, service(True, True), callback, qos_profile=qos())
        else:
            peer = StationClient(node, True, inspection=True)
        auto = not dog
        next_description = time.monotonic()+5
        board.record("state", "Paused" if board.paused else ("On station" if dog else "Waiting for PiDog"))
        while rclpy.ok():
            action = None
            try:
                entry = board.take()
                if entry:
                    action = handle(entry)
                    if action == "pause":
                        auto = False
                    elif action in {"mode", "resume"}:
                        auto = not dog and board.mode == "agent" and not board.paused
                    next_description = time.monotonic()+45
                elif board.mode == "agent" and auto and not board.paused and peer.ready():
                    auto = False
                    board.record("state", "Patrolling")
                    def notify():
                        board.check_running()
                        board.record("handoff", "Sent exhibit inspection to PiDog.")
                        return peer.survey(check_running=board.check_running)
                    try:
                        result = patrol(args, OBJECTIVES["picar"], notify, automatic=True, checkpoint=checkpoint)
                        board.record("result", result)
                    finally:
                        control(args, "stop")
                    board.record("state", "Standby")
                    next_description = time.monotonic()+40
                elif board.mode == "agent" and time.monotonic() >= next_description and not board.paused:
                    next_description = time.monotonic()+55
                    describe_scene(args.qwen_port, camera_jpeg(args,640)[0], time.monotonic()+45)
                rclpy.spin_once(node, timeout_sec=.12)
            except (OSError, RuntimeError, ValueError, KeyError, SubprocessError) as exc:
                board.record("result", str(exc))
                if not dog:
                    try:
                        control(args, "stop")
                    except (OSError, RuntimeError, ValueError, SubprocessError) as stop_error:
                        board.hold_after_failure()
                        board.record("result", f"Motor stop failed: {stop_error}")
                auto = False
                board.record("state", board.idle_status())
                next_description = time.monotonic()+50
    finally:
        try:
            if station is not None:
                station.close()
            else:
                control(args, "stop")
        finally:
            service_http.shutdown()
            service_http.server_close()
            args.live_camera.close()
            node.destroy_node()
            rclpy.try_shutdown()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("role", choices=("picar","pidog"))
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--qwen-port", type=int, required=True)
    p.add_argument("--camera", type=Path, required=True)
    p.add_argument("--unit", type=int, default=4)
    p.add_argument("--pidog-root", type=Path, default=Path("."))
    p.add_argument("--controller", type=Path, default=Path("./picar-native"))
    p.add_argument("--config", type=Path)
    p.add_argument("--hat", choices=("v4","v5"), default="v4")
    p.add_argument("--duty", type=int, choices=range(1,61), default=55)
    p.add_argument("--donut-seconds", type=float, default=orchard_picar.DEFAULT_DONUT_SECONDS,
                   help="PiCar manual drive time for one circle, 1 to 12 seconds (default: %(default)g)")
    p.add_argument("--max-segments", type=int, choices=range(1,13), default=8)
    p.add_argument("--budget", type=int, choices=range(20,901), default=600)
    startup = p.add_mutually_exclusive_group()
    startup.add_argument("--start-paused", action="store_true", help="wait for an operator to resume the robot")
    startup.add_argument("--inspect-once", action="store_true",
                         help="inspect the stationary deer prop once on startup, then pause PiDog")
    startup.add_argument("--test-finish-from-cm", type=int, metavar="CM",
                         help="inspect once and cross-check the parked sonar against a tape measurement")
    p.add_argument("--log-tilt-only", action="store_true",
                   help="record IMU readings without stopping on tilt during PiDog's --inspect-once demo")
    args = p.parse_args()
    if not 1 <= args.donut_seconds <= 12:
        p.error("--donut-seconds must be between 1 and 12")
    if args.test_finish_from_cm is not None and (args.role != "pidog" or not 20 <= args.test_finish_from_cm <= 150):
        p.error("the finish test requires PiDog and a measured starting gap of 20 to 150 cm")
    if args.inspect_once and args.role != "pidog":
        p.error("--inspect-once requires PiDog")
    if args.log_tilt_only and not args.inspect_once:
        p.error("--log-tilt-only requires PiDog's --inspect-once demo")
    try:
        run(args)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
