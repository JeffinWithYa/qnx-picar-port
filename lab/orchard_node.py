"""Run one QNX orchard agent, its camera and its loopback dashboard endpoint."""

import argparse
import json
import os
from pathlib import Path
import signal
from subprocess import SubprocessError
import sys
from threading import Event
import time

from lab.agent_mission import control
from lab.finish_test import MAX_RANGE_CM
from lab.orchard_console import Board, LiveCamera, serve_board
from lab.orchard_patrol import OBJECTIVES, chat, describe_scene, patrol, runtime
from lab import orchard_picar
from lab.orchard_station import INSPECTION_SECONDS, Inspection, InspectionStation


DEMO_SUMMON_SECONDS = 20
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


def inspection_runner(board, station, args):
    board.handoff_pending = args.inspect_on_handoff_once
    board.supports_demo_arm = args.inspect_on_handoff_once

    def dog_visit(*, handoff=False, measured_cm=None, log_tilt_only=False):
        if board.mode != "agent" or board.requested_mode != "agent":
            return Inspection("PiDog is under manual control.")
        if board.paused:
            return Inspection("PiDog is paused.")
        board.check_running()
        single_handoff = handoff and args.inspect_on_handoff_once
        if single_handoff:
            if board.demo_busy or board.pending:
                return Inspection("PiDog has an operator action in progress.")
            if not board.handoff_pending:
                return Inspection("PiDog already handled its one-shot handoff.")
            # ROS callbacks and dashboard commands share the actuator-owner thread.
            board.handoff_pending = False
            board.awaiting_demo_handoff = False
            log_tilt_only = args.log_tilt_only
        try:
            if log_tilt_only:
                board.record("imu", "This one-shot demo records pitch and roll. Tilt stops are disabled.")
            board.record("state", "Inspecting exhibit")
            return station.inspect(lambda: inspection_frame(args), args.qwen_port,
                                   time.monotonic() + INSPECTION_SECONDS, measured_cm=measured_cm,
                                   log_tilt_only=log_tilt_only)
        finally:
            if single_handoff:
                board.paused = True

    return dog_visit


def run_demo_stage(stage, board, args, station, dog_visit, arm, notify, handoff_sent):
    board.resume()
    if stage in {"full", "handoff"}:
        board.record("state", "Arming PiDog")
        arm(check_running=board.check_running)
        board.check_running()
    if stage in {"full", "patrol"}:
        from lab.orchard_circle import run_trajectory
        if stage == "full":
            handoff_sent.clear()
            summon_after = DEMO_SUMMON_SECONDS
        else:
            handoff_sent.set()
            summon_after = None
        board.record("state", "Patrolling")
        return run_trajectory(args, notify, board.check_running, handoff_sent=handoff_sent,
                              summon_after=summon_after)
    if stage == "handoff":
        handoff_sent.set()
        board.record("state", "Calling PiDog")
        return notify()
    if stage == "detect":
        from lab.orchard_circle import _find_deer
        board.record("state", "Checking for deer")
        _, frame = args.live_camera.wait(args.live_camera.sequence)
        seen = _find_deer(args.qwen_port, frame, board.check_running)
        return f"Wooden deer confirmed at {seen}." if seen else "No confirmed deer in this frame."
    if stage == "inspect":
        return dog_visit(log_tilt_only=args.log_tilt_only).message
    if stage == "howl":
        board.record("state", "Howling")
        return station.manual("howl", board.check_running)
    raise ValueError("Unknown demo stage")


def run(args):
    import rclpy
    from rclpy.node import Node
    from std_srvs.srv import Trigger
    from lab.stage_peer import StationClient, StationDeclined, qos, service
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
    if dog:
        board.demo_stages = ("inspect", "howl")
    else:
        board.demo_stages = ("full", "patrol", "detect", "handoff") if args.trajectory_patrol else ("detect",)
    board.paused = args.start_paused
    service_http = serve_board(board, args.port)
    runtime.set(board)
    rclpy.init()
    def shutdown(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, shutdown)
    node = Node(args.role + "_orchard_console")
    station = InspectionStation(pidog_body) if dog else None
    dog_visit = inspection_runner(board, station, args)

    def callback(_request, response):
        board.record("handoff", "Received an exhibit inspection request over ROS 2.")
        try:
            result = dog_visit(handoff=True)
            response.message, response.success = result.message, result.arrived
        except Exception as exc:
            response.message, response.success = str(exc), False
        board.record("result", response.message)
        board.record("state", board.idle_status())
        return response

    def notify(check_running=board.check_running):
        check_running()
        if continuous_patrol and not peer.ready():
            board.record("state", "Patrolling — waiting for PiDog's inspection service")
            while not peer.ready():
                check_running()
                rclpy.spin_once(node, timeout_sec=.1)
            board.record("state", "Patrolling")
        check_running()
        board.record("handoff", "Sent exhibit inspection to PiDog.")
        try:
            return peer.survey(check_running=check_running)
        except StationDeclined as declined:
            if continuous_patrol:
                return f"PiDog reported: {declined}"
            raise

    def handle(entry):
        kind, words = entry
        if kind == "demo":
            try:
                result = run_demo_stage(words, board, args, station, dog_visit,
                                        arm_peer.survey if not dog else None, notify, handoff_sent)
                board.record("result", result)
            finally:
                with board.lock:
                    board.demo_busy = False
                    board.paused = True
                    board.record("state", board.idle_status())
            return kind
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
                outcome = dog_visit(measured_cm=args.test_finish_from_cm, log_tilt_only=args.log_tilt_only)
                board.record("result", outcome.message)
            except (OSError, ValueError, RuntimeError) as exc:
                board.record("result", f"Inspection stopped: {exc}")
            board.paused = True
        if dog:
            node.create_service(Trigger, service(True, True), callback, qos_profile=qos())
            if args.inspect_on_handoff_once:
                def arm_callback(_request, response):
                    try:
                        board.arm_handoff()
                        response.success, response.message = True, "PiDog armed for one inspection."
                    except ValueError as exc:
                        response.success, response.message = False, str(exc)
                    return response
                node.create_service(Trigger, service(True, True) + "/arm", arm_callback, qos_profile=qos())
        else:
            peer = StationClient(node, True, inspection=True)
            arm_peer = StationClient(node, True, arm_inspection=True)
        continuous_patrol = args.circle_patrol or args.trajectory_patrol
        handoff_sent = Event()
        if args.continue_after_handoff:
            handoff_sent.set()
            board.record("handoff", "Continuing PiCar's patrol after the completed PiDog handoff.")
        auto = not dog
        next_description = time.monotonic()+5
        board.record("state", "Paused" if board.paused else ("On station" if dog else "Waiting for PiDog"))
        while rclpy.ok():
            action = None
            try:
                entry = board.take()
                if entry:
                    action = handle(entry)
                    if action in {"pause", "demo"}:
                        auto = False
                    elif action in {"mode", "resume"}:
                        auto = not dog and board.mode == "agent" and not board.paused
                    next_description = time.monotonic()+45
                elif board.mode == "agent" and auto and not board.paused and (continuous_patrol or peer.ready()):
                    auto = False
                    board.record("state", "Patrolling")
                    try:
                        if continuous_patrol:
                            from lab.orchard_circle import run_circle, run_trajectory
                            patrol_loop = run_trajectory if args.trajectory_patrol else run_circle
                            result = patrol_loop(args, notify, board.check_running, handoff_sent=handoff_sent)
                        else:
                            result = patrol(args, OBJECTIVES["picar"], notify, automatic=True, checkpoint=checkpoint)
                        board.record("result", result)
                    finally:
                        control(args, "stop")
                    board.record("state", "Standby")
                    next_description = time.monotonic()+40
                elif (board.mode == "agent" and time.monotonic() >= next_description and not board.paused
                      and not board.awaiting_demo_handoff):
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
    patrol_mode = p.add_mutually_exclusive_group()
    patrol_mode.add_argument("--trajectory-patrol", action="store_true",
                             help="drive continuously as local Qwen chooses left, right or straight")
    patrol_mode.add_argument("--circle-patrol", action="store_true",
                             help="drive a continuous right-hand circle while watching for the deer")
    patrol_mode.add_argument("--first-leg-seconds", type=int, choices=range(1, 5),
                   help="set PiCar's first guarded leg to 1–4 seconds and inspect front and side views before driving on")
    p.add_argument("--budget", type=int, choices=range(20,901), default=600)
    p.add_argument("--continue-after-handoff", action="store_true",
                   help="continue an existing continuous patrol whose PiDog handoff already happened")
    startup = p.add_mutually_exclusive_group()
    startup.add_argument("--start-paused", action="store_true", help="wait for an operator to resume the robot")
    startup.add_argument("--inspect-once", action="store_true",
                         help="inspect the stationary deer prop once on startup, then pause PiDog")
    startup.add_argument("--test-finish-from-cm", type=int, metavar="CM",
                         help="inspect once and cross-check the parked sonar against a tape measurement")
    p.add_argument("--inspect-on-handoff-once", action="store_true",
                   help="inspect on the first eligible PiCar ROS handoff, then pause PiDog; "
                        "combine with --start-paused to wait for an operator to resume")
    p.add_argument("--log-tilt-only", action="store_true",
                   help="record IMU readings without stopping on tilt during PiDog's one-shot demo")
    args = p.parse_args()
    if args.first_leg_seconds is not None and args.role != "picar":
        p.error("--first-leg-seconds requires PiCar")
    if args.circle_patrol and args.role != "picar":
        p.error("--circle-patrol requires PiCar")
    if args.trajectory_patrol and args.role != "picar":
        p.error("--trajectory-patrol requires PiCar")
    if args.continue_after_handoff and not (args.circle_patrol or args.trajectory_patrol):
        p.error("--continue-after-handoff requires a continuous PiCar patrol")
    if not 1 <= args.donut_seconds <= 12:
        p.error("--donut-seconds must be between 1 and 12")
    if args.test_finish_from_cm is not None and (args.role != "pidog" or not 20 <= args.test_finish_from_cm <= MAX_RANGE_CM):
        p.error(f"the finish test requires PiDog and a measured starting gap of 20 to {MAX_RANGE_CM} cm")
    if args.inspect_once and args.role != "pidog":
        p.error("--inspect-once requires PiDog")
    if args.inspect_on_handoff_once and (args.role != "pidog" or args.inspect_once or
                                         args.test_finish_from_cm is not None):
        p.error("--inspect-on-handoff-once requires PiDog without a startup inspection")
    if args.log_tilt_only and not (args.inspect_once or args.inspect_on_handoff_once):
        p.error("--log-tilt-only requires a PiDog one-shot inspection")
    try:
        run(args)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
