"""Plan a PiCar mission with a local llama-server and execute bounded C++ skills."""

import argparse
import json
import math
import os
from pathlib import Path
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

INTENTS = ("HOLD", "LOOK", "APPROACH_AND_LOOK")
MODEL_CHOICES = {"1": "APPROACH_AND_LOOK", "2": "LOOK", "3": "HOLD"}


def choose_intent(port, task, observation):
    visible = "yes" if observation.get("visible") else "no"
    allowed = MODEL_CHOICES if visible == "yes" else {"2": "LOOK", "3": "HOLD"}
    grammar = "root ::= " + " | ".join(json.dumps(digit) for digit in allowed)
    quoted_task = json.dumps(task).replace("<", "\\u003c")
    prompt = (
        "<|im_start|>system\n"
        "Choose a robot skill. Answer with one digit. "
        "1 = drive toward a visible blue marker, then look around. "
        "2 = look around in place without driving. "
        "3 = stay still if the request is unsupported or a requested marker is missing. "
        "If the user asks both to drive to a marker and look around, select the drive skill "
        "when visible and otherwise stay still.<|im_end|>\n"
        "<|im_start|>user\nVisible: yes. Task: Go to the blue marker and look around.<|im_end|>\n"
        "<|im_start|>assistant\n1<|im_end|>\n"
        "<|im_start|>user\nVisible: no. Task: Go to the blue marker and look around.<|im_end|>\n"
        "<|im_start|>assistant\n3<|im_end|>\n"
        "<|im_start|>user\nVisible: yes. Task: Look left and right in place.<|im_end|>\n"
        "<|im_start|>assistant\n2<|im_end|>\n"
        f"<|im_start|>user\nVisible: {visible}. Available skills: {', '.join(allowed)}. "
        f"Task: {quoted_task}<|im_end|>\n"
        "<|im_start|>assistant\n"
    )
    request = Request(
        f"http://127.0.0.1:{port}/completion",
        data=json.dumps({"prompt": prompt, "grammar": grammar, "temperature": 0,
                         "n_predict": 2, "cache_prompt": False}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=45) as response:
        result = json.loads(response.read(65537))
    generated = result.get("content")
    if not isinstance(generated, str) or generated.strip() not in allowed:
        raise ValueError("model returned an unrecognized mission")
    return allowed[generated.strip()]


def fixture_frame(path, visible):
    width, height = 160, 120
    rgb = bytearray(b"\x47\x47\x47" * (width * height))
    if visible:
        for y in range(36, 84):
            start = (y * width + 87) * 3
            rgb[start:start + 30 * 3] = b"\x13\x46\xdc" * 30
    path.write_bytes(f"P6\n{width} {height}\n255\n".encode() + rgb)


def observe(args, frame):
    if args.camera_unit is None:
        fixture_frame(frame, not args.hide_marker)
    else:
        subprocess.run([str(args.camera), str(args.camera_unit), str(frame)], check=True, timeout=9)
    result = subprocess.run(
        [str(args.controller), "vision", str(frame)], check=True, capture_output=True, text=True,
        timeout=6,
    )
    return json.loads(result.stdout)


def control_command(args, *command):
    prefix = [str(args.controller)]
    if args.hardware:
        continuous = getattr(args, "circle_patrol", False) or getattr(args, "trajectory_patrol", False)
        if (continuous and command and command[0] in {"circle", "trajectory", "sonar"}
                and sys.platform.startswith("qnx")):
            # Both the driving loop and its parked echo timer need precedence over Qwen.
            cpu = (os.cpu_count() or 1) - 1
            prefix = ["on", "-C", str(cpu), "-p", "12r", *prefix]
        prefix.extend(("--hardware", "--arm", "--hat", args.hat))
        if args.config is not None:
            prefix.extend(("--config", str(args.config)))
    else:
        prefix.extend(("--scenario", args.scenario))
    return [*prefix, *map(str, command)]


def control(args, *command, check_running=None, timeout=8):
    with subprocess.Popen(control_command(args, *command), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as process:
        try:
            deadline = time.monotonic() + timeout
            while True:
                if check_running:
                    check_running()
                remaining = deadline - time.monotonic()
                try:
                    output, errors = process.communicate(timeout=min(.1, remaining) if check_running else remaining)
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= deadline:
                        raise
        except BaseException:
            process.terminate()
            try:
                process.communicate(timeout=0.75)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
            raise
        if process.returncode != 0:
            raise OSError(errors.strip() or f"controller exited with code {process.returncode}")
    print(output.strip(), flush=True)
    return output.strip()


def confirmed_range(args):
    readings = []
    for _ in range(3):
        match = re.fullmatch(r"range_cm=(\d+(?:\.\d+)?)", control(args, "sonar"))
        if not match:
            raise ValueError("missing ultrasonic echo")
        readings.append(float(match[1]))
        time.sleep(.04)
    return statistics.median(readings)


def mission(args, frame):
    observed = observe(args, frame)
    print(f"observed {json.dumps(observed)}", flush=True)
    intent = args.replay_intent or choose_intent(args.model_port, args.task, observed)
    print(f"mission intent={intent} source={'replay' if args.replay_intent else 'llama-server'}",
          flush=True)
    if intent == "HOLD":
        return 2
    if args.require_standoff and intent != "APPROACH_AND_LOOK":
        print("hold: selected skill does not reach stand-off", flush=True)
        return 2
    if intent == "LOOK":
        control(args, "look")
        return 0
    for _ in range(4):
        # Every burst uses a fresh image after the model has finished.
        observed = observe(args, frame)
        bearing = observed.get("bearing")
        if not observed.get("visible") or not isinstance(bearing, (int, float)) \
                or not math.isfinite(bearing) or abs(bearing) > 1:
            print("hold: marker unavailable", flush=True)
            return 2
        heading = round(bearing * 20, 2)
        status = control(args, "approach", 0.75, heading)
        if status.startswith("stop=obstacle "):
            print("range guard stopped the car at stand-off, surveying in place", flush=True)
            control(args, "look")
            return 0
        if not status.startswith("stop=time budget "):
            print("hold: local controller stopped the approach", flush=True)
            return 2
        time.sleep(0.1)
    print("hold: approach budget used", flush=True)
    return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controller", type=Path, default=Path("./picar-native"))
    parser.add_argument("--camera", type=Path, default=Path("./picar-snapshot"))
    parser.add_argument("--camera-unit", type=int, choices=range(1, 8))
    parser.add_argument("--task", default="Drive toward the blue marker and look around there.")
    parser.add_argument("--model-port", type=int, default=8081)
    parser.add_argument("--replay-intent", choices=INTENTS, help="use a fixed decision without a model")
    parser.add_argument("--require-standoff", action="store_true",
                        help="report success only when the approach reaches its range stop")
    parser.add_argument("--hide-marker", action="store_true", help="omit the blue marker in the fixture")
    parser.add_argument("--scenario", choices=("obstacle", "clear", "cliff", "no-echo"),
                        default="obstacle")
    parser.add_argument("--hardware", action="store_true")
    parser.add_argument("--arm", action="store_true")
    parser.add_argument("--hat", choices=("v4", "v5"))
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    if not 1 <= args.model_port <= 65535 or len(args.task) > 512:
        parser.error("use a valid model port and a task up to 512 characters")
    if args.hardware and (not args.arm or not args.hat or args.config is None
                          or args.camera_unit is None or args.camera_unit <= 2 or args.replay_intent):
        parser.error("hardware mission requires --arm, --hat, --config, a physical camera unit and llama-server")
    args.controller = args.controller.resolve()
    args.camera = args.camera.resolve()

    def interrupt(_signal, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    status = 2
    try:
        with tempfile.TemporaryDirectory(prefix="picar-mission-") as directory:
            status = mission(args, Path(directory) / "observation.ppm")
    except KeyboardInterrupt:
        print("hold: mission interrupted", file=sys.stderr, flush=True)
    except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        print(f"hold: {error}", file=sys.stderr, flush=True)
    finally:
        if args.hardware:
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            try:
                control(args, "stop")
            except (OSError, subprocess.SubprocessError) as error:
                print(f"stop request failed: {error}", file=sys.stderr, flush=True)
                status = 2
    return status


if __name__ == "__main__":
    raise SystemExit(main())
