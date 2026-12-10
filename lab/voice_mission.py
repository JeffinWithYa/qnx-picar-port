"""Run PiCar's on-board speech, vision and text-planning demo."""

import argparse
import json
import math
import os
from pathlib import Path
import re
import signal
import struct
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
import wave

from lab.agent_mission import control
from lab.mission_vision import DEFAULT_OBJECTS, Objects
from qnx_picar import media


ANGLES = {"LEFT": -20, "FORWARD": 0, "RIGHT": 20}
MODEL_DIR = DEFAULT_OBJECTS.parent


def transcribe(audio, model, directory):
    if audio.stat().st_size > 2_000_000:
        raise ValueError("use up to ten seconds of mono 16-bit WAV audio")
    with wave.open(str(audio), "rb") as source:
        rate, count = source.getframerate(), source.getnframes()
        if (source.getnchannels() != 1 or source.getsampwidth() != 2 or
                not 8000 <= rate <= 48000 or not 0 < count <= 10 * rate):
            raise ValueError("expected up to ten seconds of mono 16-bit PCM")
        raw = source.readframes(count)
    if len(raw) != count * 2:
        raise ValueError("truncated recording")
    peak = total = squares = 0
    for (sample,) in struct.iter_unpack("<h", raw):
        peak = max(peak, abs(sample))
        total += sample
        squares += sample * sample
    if peak < 96 or squares / count - (total / count)**2 < 24**2:
        raise ValueError("microphone recording is silent or too quiet")
    wav = directory / "speech-16k.wav"
    gain = min(16, 16384 / peak)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(audio),
                    "-af", f"volume={gain:.3f}", "-ar", "16000", "-ac", "1", str(wav)],
                   check=True, timeout=10)
    output = directory / "transcript"
    # Whisper's encoder represents 50 positions per second. Keep the complete clip
    # plus three seconds of padding instead of computing a full 30-second window.
    context = math.ceil(50 * count / rate) + 150
    command = ["whisper-cli", "-m", str(model), "-f", str(wav), "-l", "en", "-t", "3",
               "-ac", str(context), "-bo", "1", "-bs", "1", "-ng", "-nt", "-otxt", "-of", str(output)]
    env = dict(os.environ, GGML_BACKEND_PATH="/usr/lib/libggml-cpu.so.0")
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=45)
    if result.returncode or not output.with_suffix(".txt").is_file():
        raise OSError("Whisper failed: " + result.stderr[-450:])
    return output.with_suffix(".txt").read_text().strip()


def command_from(transcript):
    words = " ".join(re.findall(r"[a-z]+", transcript.lower())).removeprefix("please ")
    if words in {"look around", "scan", "scan around"}:
        return "scan", ""
    match = re.fullmatch(
        r"(?:look around (?:and then |and |then )?)?"
        r"(?:(?:go|drive|move|head|roll) (?:to|towards?)|approach) "
        r"(?:(?:the|a|an) )?([a-z]+(?: [a-z]+){0,4})", words)
    if not match:
        return "hold", ""
    target = match[1]
    unsupported = {"and", "or", "except", "if", "but", "not", "then", "without",
                   "unless", "before", "after", "it", "me", "there"}
    if target in {"a", "an", "the"} or unsupported.intersection(target.split()):
        return "hold", ""
    return "approach", target


def choose(port, question, options):
    """Present distinct actions. The completion grammar admits only their menu letters."""
    if not 2 <= len(options) <= 26:
        raise ValueError("unexpected number of planner actions")
    letters = [chr(ord("A") + n) for n in range(len(options))]
    menu = "\n".join(f"{letter}. {option}" for letter, option in zip(letters, options))
    message = menu + "\n" + question + "\nReply with one menu letter."
    body = {"messages": [{"role": "user", "content": message}], "temperature": 0,
            "max_tokens": 8, "chat_template_kwargs": {"enable_thinking": False},
            "grammar": "root ::= " + " | ".join(json.dumps(letter) for letter in letters)}
    request = Request(f"http://127.0.0.1:{port}/v1/chat/completions", json.dumps(body).encode(),
                      {"Content-Type": "application/json"})
    started = time.monotonic()
    with urlopen(request, timeout=20) as response:
        reply = json.loads(response.read(65536))["choices"][0]
    answer = reply["message"]["content"]
    if reply.get("finish_reason") != "stop" or not isinstance(answer, str) or answer.strip() not in letters:
        raise ValueError("incomplete or invalid planner action")
    index = letters.index(answer.strip())
    print(f"Qwen ({time.monotonic()-started:.2f}s): {options[index]}", flush=True)
    return index


def observe(args, camera, direction, path, *, confirm=False):
    if not args.replay_views:
        control(args, "servo", "pan", ANGLES[direction])
        time.sleep(0.35)
    started = time.monotonic()
    if args.replay_views:
        prefix = "confirm-" if confirm else ""
        path = args.replay_views / (prefix + direction.lower() + ".ppm")
    else:
        media.snapshot(path, args.camera_unit)
    captured = time.monotonic()
    objects = camera.detect(path)
    print(f"View {direction}: {json.dumps(objects)} "
          f"(capture {captured-started:.2f}s, OpenCV {time.monotonic()-captured:.2f}s)", flush=True)
    return objects, started


def bearings(views):
    labels = {label for detections in views.values() for label in detections}
    result = {}
    for label in labels:
        positions = {direction: found[label]["position"] for direction, found in views.items()
                     if label in found}
        aligned = [direction for direction, pos in positions.items() if pos == "center"]
        if len(aligned) == 1 and "ambiguous" not in positions.values():
            result[label] = aligned[0]
    return result


def run(args, directory):
    if args.arm and args.replay_views:
        raise ValueError("recorded views cannot authorize motor output")
    if not args.replay_views:
        control(args, "stop")
    audio = args.audio
    if audio is None:
        audio = directory / "command.wav"
        print(f"Speak now ({args.listen} seconds).", flush=True)
        media.record_usb_mic(audio, args.listen, privileged=os.geteuid() != 0)
    started = time.monotonic()
    words = transcribe(audio, args.whisper_model, directory)
    print(f"Heard ({time.monotonic()-started:.2f}s): {words}", flush=True)
    intent, target = command_from(words)
    if intent == "hold":
        print("Hold: unsupported command.")
        return 2
    camera = Objects(args.objects)
    if intent == "approach" and target not in camera.templates:
        # A caller can enroll the full phrase, e.g. "wooden tree", for a distinct object.
        target = re.sub(r"^(?:wooden|wood|toy) ", "", target)
        if target not in camera.templates:
            print("Hold: the spoken object has no enrolled reference.")
            return 2
    path = directory / "view.ppm"
    for step in range(args.steps):
        front, _ = observe(args, camera, "FORWARD", path)
        scene = {name: item["position"] for name, item in front.items()}
        sweep = choose(args.port, f"Forward camera: {json.dumps(scene)}. Driver says: {json.dumps(words)}. "
                       "Which camera sweep starts toward the target?",
                       ["Pan LEFT first, then RIGHT.", "Pan RIGHT first, then LEFT."])
        sides = ("LEFT", "RIGHT") if sweep == 0 else ("RIGHT", "LEFT")
        views = {"FORWARD": front}
        for side in sides:
            views[side], _ = observe(args, camera, side, path)
        if intent == "scan":
            print("Stationary scan complete.")
            return 0
        directions = bearings(views)
        if target not in directions:
            print("Hold: the spoken target has no unique centered view.")
            return 2
        candidates = sorted(directions, key=lambda label: (ANGLES[directions[label]], label))
        options = [f"Drive {directions[name]} toward the {name}." for name in candidates]
        options.append("Hold if unavailable.")
        # Whisper's punctuation, casing and scan preamble have already been interpreted.
        instruction = f"Drive to {target}."
        choice = choose(args.port, f"The driver says: {json.dumps(instruction)}. Which action "
                        "reaches the requested object?", options)
        if choice == len(candidates) or candidates[choice] != target:
            print("Hold: planner held or selected a different object.")
            return 2
        heading = directions[target]
        fresh, taken = observe(args, camera, heading, path, confirm=True)
        if (fresh.get(target, {}).get("position") != "center" or
                time.monotonic() - taken > 4):
            print("Hold: target lost, ambiguous or confirmation too old.")
            return 2
        print(f"Step {step+1}: {target} steering={ANGLES[heading]} "
              f"elapsed_after_audio={time.monotonic()-started:.2f}s", flush=True)
        if not args.arm:
            print("Preview complete. Drive wheels held.")
            return 0
        status = control(args, "approach", 0.55, ANGLES[heading], args.duty)
        if status.startswith("stop=obstacle "):
            print("Stopped at forward sonar stand-off.")
            return 0
        if not status.startswith("stop=time budget ") or not re.search(r"\bupdates=[1-9]\d*\b", status):
            print("Hold: native controller ended the approach.")
            return 2
    print("Stopped at the step limit.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8083)
    parser.add_argument("--objects", type=Path, default=DEFAULT_OBJECTS)
    parser.add_argument("--whisper-model", type=Path, default=MODEL_DIR / "ggml-tiny.en.bin")
    parser.add_argument("--listen", type=int, choices=range(1, 11), default=6)
    parser.add_argument("--audio", type=Path, help="use an existing mono 16-bit WAV")
    parser.add_argument("--hat", required=True, choices=("v4", "v5"))
    parser.add_argument("--config", type=Path)
    parser.add_argument("--camera-unit", type=int, choices=(3, 4), default=4)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--arm", action="store_true", help="enable short guarded drive steps")
    mode.add_argument("--replay-views", type=Path, help="benchmark saved PPM views without hardware I/O")
    parser.add_argument("--steps", type=int, choices=range(1, 7), default=3)
    parser.add_argument("--duty", type=int, choices=range(1, 61), default=50)
    parser.add_argument("--controller", type=Path, default=Path("./picar-native"))
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("invalid model port")
    if args.replay_views and not args.audio:
        parser.error("--replay-views requires a recorded --audio file")
    args.controller = args.controller.resolve()
    args.hardware = True

    def interrupt(_signal, _frame):
        raise KeyboardInterrupt

    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupt)
    try:
        with tempfile.TemporaryDirectory(prefix="picar-voice-") as directory:
            result = run(args, Path(directory))
    except KeyboardInterrupt:
        print("Hold: interrupted.", file=sys.stderr)
        result = 2
    except (ImportError, OSError, ValueError, KeyError, TypeError, IndexError, EOFError, wave.Error,
            subprocess.SubprocessError) as error:
        print(f"Hold: {error}", file=sys.stderr)
        result = 2
    finally:
        try:
            if not args.replay_views:
                control(args, "stop")
                control(args, "servo", "pan", 0)
        except (OSError, subprocess.SubprocessError) as error:
            print(f"Final stop or pan reset failed: {error}", file=sys.stderr)
            result = 2
    return result


if __name__ == "__main__":
    raise SystemExit(main())
