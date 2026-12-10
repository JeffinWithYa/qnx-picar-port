"""Run both voice-triggered missions without restarting the car, dog or models."""

import argparse
import math
from pathlib import Path
import re
import subprocess
import time

from lab.agent_mission import confirmed_range, control, control_command
from lab.stage_voice import listen, recognize, select_skill


def log(message):
    print(message, flush=True)


def evidence_for(vision, camera, target):
    orchard = target == "deer"
    previous = None
    # After a drive pulse, let exposure and chassis vibration settle with the
    # wheels stationary. Require two consecutive consistent camera bearings.
    for _ in range(5):
        _, frame = camera.frame(time.monotonic())
        item = vision.observe(frame, orchard).get(target, {})
        if not item or item["position"] == "ambiguous":
            if orchard and previous is None:
                break
            previous = None
        else:
            if previous is not None and abs(item["x"] - previous["x"]) <= .1:
                def aligned(hit):
                    return .40 <= hit["x"] <= .60 or hit.get("left", 1) <= .50 <= hit.get("right", 0)
                return {"x": item["x"], "aligned": aligned(previous) and aligned(item)}
            previous = item
        time.sleep(.08)
    return None


def rolling_patrol(args, peer, camera, vision, deadline):
    from lab.stage_vision import travel_pixels
    last_travel = time.monotonic()
    _, previous = camera.frame(last_travel)
    while time.monotonic() + .3 < deadline:
        if not peer.ready():
            raise RuntimeError("station disconnected")
        remaining = min(2., deadline-time.monotonic())
        if remaining < .25:
            break
        command = control_command(args, "follow", round(remaining, 2), args.duty)
        seen = None
        deer = stalled = False
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as worker:
            try:
                while worker.poll() is None:
                    if not peer.ready():
                        raise RuntimeError("station disconnected")
                    stamp, frame = camera.frame(time.monotonic() + .16)
                    pixels = travel_pixels(previous, frame)
                    previous = frame
                    if pixels is not None and pixels >= 1.2:
                        last_travel = stamp
                    item = vision.observe(frame, True).get("deer", {})
                    x = item.get("x") if item.get("position") != "ambiguous" else None
                    deer = x is not None and seen is not None and abs(x-seen) <= .1
                    seen = x
                    stalled = stamp-last_travel >= 3.5
                    if deer or stalled or time.monotonic() >= deadline:
                        break
            finally:
                if worker.poll() is None:
                    worker.terminate()
                try:
                    result, errors = worker.communicate(timeout=1)
                except subprocess.TimeoutExpired:
                    worker.kill()
                    worker.communicate()
                    raise RuntimeError("tape worker failed to stop")
        result = result.strip()
        log(result or errors.strip())
        if worker.returncode not in (0, 130):
            raise RuntimeError("tape worker failed")
        if stalled:
            log("Hold: 3.5 seconds of commanded travel without camera confirmation.")
            return False
        allowed = ("stop=time budget ", "stop=obstacle ", "stop=line lost or ambiguous ")
        if not result.startswith(allowed) and not (deer and result.startswith("stop=interrupted ")):
            return False
        if deer or result.startswith(("stop=obstacle ", "stop=line lost or ambiguous ")):
            if evidence_for(vision, camera, "deer") is not None:
                log("Deer confirmed again from the stopped car.")
                peer.survey()
                return True
            log("Hold: car stopped without a confirmed deer.")
            return False
        if not re.match(r"stop=time budget updates=[1-9]\d*\b", result):
            return False
    log("Hold: mission time budget reached.")
    return False


def mission(args, skill, peer, camera, vision):
    orchard = skill == 0
    target = "deer" if orchard else "charizard"
    deadline = time.monotonic() + args.budget
    last_stop = ""
    stalled_steps = 0
    last_distance = None
    try:
        control(args, "servo", "pan", 0)
        time.sleep(.2)
        while time.monotonic() < deadline:
            if not peer.ready():
                raise RuntimeError("station disconnected")
            hit = evidence_for(vision, camera, target)
            if orchard:
                if hit is not None:
                    log("Deer prop confirmed in two fresh camera frames.")
                    peer.survey()
                    return True
                if args.hardware:
                    return rolling_patrol(args, peer, camera, vision, deadline)
                step = ("follow", .65, args.duty)
            else:
                if hit is None:
                    log("Hold: Charizard is missing or ambiguous in the forward view.")
                    return False
                x = hit["x"]
                distance = confirmed_range(args)
                log(f"Charizard x={x:.2f}, forward range={distance:.1f} cm")
                if distance <= 25:
                    if distance <= 0 or not hit["aligned"]:
                        log("Hold: obstacle and camera bearing do not agree.")
                        return False
                    peer.survey()
                    return True
                if last_distance is not None and last_distance - distance >= 1.0:
                    stalled_steps = 0
                if stalled_steps >= 2:
                    log("Hold: two steps without confirmed image movement or decreasing range.")
                    return False
                last_distance = distance
                step = ("approach", .45, round(max(-20, min(20, (x-.5)*60))), args.duty)
            if last_stop:
                log("Hold: " + last_stop)
                return False
            if not args.hardware:
                log(f"Preview: next controller command {step}. Wheels idle.")
                return False
            _, before = camera.frame(time.monotonic())
            result = control(args, *step)
            if not re.match(r"stop=time budget updates=[1-9]\d*\b", result):
                # Take one final stationary observation on a normal obstacle/line-end stop.
                if result.startswith(("stop=obstacle ", "stop=line lost or ambiguous ")):
                    last_stop = result
                else:
                    log("Hold: " + result)
                    return False
            else:
                from lab.stage_vision import travel_pixels
                _, after = camera.frame(time.monotonic() + .08)
                pixels = travel_pixels(before, after)
                log("Camera travel: " + ("unconfirmed" if pixels is None else f"{pixels:.1f} px"))
                stalled_steps = stalled_steps + 1 if pixels is None or pixels < 1.2 else 0
        log("Hold: mission time budget reached.")
        return False
    finally:
        if args.hardware:
            control(args, "stop")
        if orchard:
            log(f"Green tree sightings on this pass: {vision.sightings}. "
                f"Distinct marked green trees: {len(vision.trees)} {sorted(vision.trees)}.")


def main():
    import rclpy
    from rclpy.node import Node
    from lab.stage_peer import StationClient
    from lab.stage_vision import Camera, Evidence
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hardware", action="store_true")
    parser.add_argument("--hat", choices=("v4","v5"), default="v4")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--objects", type=Path)
    parser.add_argument("--controller", type=Path, default=Path("./picar-native"))
    parser.add_argument("--camera", type=Path, default=Path("./picar-snapshot"))
    parser.add_argument("--snapshot", type=Path, help="atomically replace this monitoring JPEG once per second")
    parser.add_argument("--unit", type=int, choices=(3,4), default=4)
    parser.add_argument("--mic", type=Path, default=Path("./picar-usb-mic"))
    parser.add_argument("--whisper-port", type=int, default=8084)
    parser.add_argument("--qwen-port", type=int, default=8083)
    parser.add_argument("--duty", type=int, choices=range(1,61), default=40)
    parser.add_argument("--budget", type=int, choices=range(1,121), default=45)
    parser.add_argument("--handoff-check", action="store_true", help="call preview station twice without sensors or motors")
    parser.add_argument("--prime-phrases", action="store_true", help="prepare exact stage phrases with local Qwen before listening")
    parser.add_argument("--standby", type=Path, help="wait for this local cue file before each two-command session")
    args = parser.parse_args()
    if args.hardware and (args.handoff_check or not args.config or not args.config.is_file()):
        parser.error("hardware requires a measured floor config and a live voice session")
    if not args.handoff_check and not args.objects:
        parser.error("provide the enrolled object directory")
    args.scenario = "clear"
    args.controller = args.controller.resolve()
    rclpy.init()
    node = Node("picar_stage_coordinator")
    peer = StationClient(node, args.hardware)
    camera = None
    try:
        if not peer.client.wait_for_service(timeout_sec=12):
            raise RuntimeError("PiDog survey service unavailable")
        if args.handoff_check:
            for task in ("orchard handoff", "inspection handoff"):
                log(task)
                peer.survey()
            return
        camera = Camera(args.camera.resolve(strict=True), args.unit, args.snapshot)
        camera.frame(time.monotonic())
        vision = Evidence(args.objects)
        # Load both libraries and the models before cueing the presenter.
        import numpy
        if "charizard" not in vision.objects.templates:
            raise ValueError("enroll a Charizard reference first")
        cache = {} if args.prime_phrases else None
        if args.prime_phrases:
            for phrase in ("patrol the orchard", "inspect the figure", "inspect charizard"):
                if select_skill(phrase, args.qwen_port, cache) is None:
                    raise RuntimeError(f"Qwen could not prepare {phrase!r}")
        log("Station and camera ready.")
        while rclpy.ok():
            if args.standby:
                log("Standby. Waiting for local listening cue.")
                while rclpy.ok() and not args.standby.exists():
                    time.sleep(.1)
                if not rclpy.ok():
                    break
                args.standby.unlink()
            accepted = 0
            listen_until = time.monotonic() + 90
            while accepted < 2 and rclpy.ok():
                remaining = math.ceil(listen_until - time.monotonic())
                if remaining < 1:
                    log("Listening window ended.")
                    break
                log("Speak now: Patrol the orchard / Inspect the figure")
                try:
                    clip, end = listen(args.mic.resolve(strict=True), min(60, remaining))
                    if clip is None:
                        log("Listening window ended.")
                        break
                    words = recognize(clip, args.whisper_port)
                    log(f"Heard in {time.monotonic()-end:.2f}s after detected end: {words}")
                    skill = select_skill(words, args.qwen_port, cache)
                    if skill is None:
                        log("Hold: unrecognized request or planner disagreement.")
                        continue
                    log(f"Accepted in {time.monotonic()-end:.2f}s after detected end.")
                    accepted += 1
                    # A prop can be re-enrolled between acts under the stage lights.
                    vision = Evidence(args.objects)
                    mission(args, skill, peer, camera, vision)
                    listen_until = time.monotonic() + 90
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                    log(f"Hold: {exc}")
                    # A failed microphone must not create a tight privileged retry loop.
                    time.sleep(.3)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            if args.hardware and not args.handoff_check:
                control(args, "stop")
        finally:
            if camera:
                camera.close()
            node.destroy_node()
            rclpy.try_shutdown()


if __name__ == "__main__":
    import sys
    if not any(arg.split("=")[0] in ("--objects", "--handoff-check", "--prime-phrases")
               for arg in sys.argv[1:]):
        from lab.vision_agent import main
    main()
