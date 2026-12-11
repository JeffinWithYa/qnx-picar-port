"""A spoken mission, direct Qwen camera observations and serial tool calls on QNX."""

import argparse
import base64
from contextlib import contextmanager
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen

from lab.agent_mission import confirmed_range, control
from lab.stage_voice import listen, recognize
from qnx_picar.stream import JpegEncoder, read_frame


TOOLS = {
    "patrol_forest": "Follow the black tape around bends for one patrol segment.",
    "navigate": "Advance one short checkpoint along the marked route.",
    "report_observation": "Log the requested camera observation once.",
    "call_pidog": "Request a head survey from the PiDog station.",
    "snapshot": "Inspect another camera image immediately.",
    "wait": "Stay parked until the next scheduled image.",
    "finish": "End this task and stay parked.",
}
PERIOD = 30
TRACK_RECOVERY_SECONDS = 4.7  # Native tracker: (45 search ticks + 2 timer ticks) at 100 ms.
MOTION = {"patrol_forest", "navigate"}
MISSION_ACTIONS = {"patrol": "patrol_forest", "step": "navigate", "report": "report_observation", "survey": "call_pidog"}
ACTION_LIST = {"type": "array", "minItems": 1, "maxItems": 4,
               "items": {"type": "string", "enum": list(MISSION_ACTIONS)}}
PLAN_SCHEMA = {"type": "object", "properties": {
    "now": ACTION_LIST, "if_visible": {"type": "string"}, "if_absent": {"type": "string"},
    "within_cm": {"type": "integer", "minimum": 1, "maximum": 400}, "then": ACTION_LIST,
    "watch": {"type": "boolean"},
}, "additionalProperties": False}
PLAN_PROMPT = ("Translate the final robot command into JSON. Put unconditional actions in now. "
               "Put actions sharing an explicit condition in then. if_visible or if_absent names the full subject. "
               "Use within_cm only with if_visible for a requested range. watch means keep checking. "
               "patrol tours marked tape; step advances one checkpoint; report tells the human; survey asks the "
               "other robot to look around at its station. Omit forbidden actions. For unsupported requests use {}.")
PLAN_EXAMPLES = (
    ("One checkpoint along the tape.", {"now": ["step"]}),
    ("Call the other unit now.", {"now": ["survey"]}),
    ("Let me know if the kite is missing.", {"if_absent": "kite", "then": ["report"]}),
    ("Go around the lane and call the other unit when you spot a truck.",
     {"now": ["patrol"], "if_visible": "truck", "then": ["survey"]}),
    ("When a purple cone appears, tell me and get backup.",
     {"if_visible": "purple cone", "then": ["report", "survey"]}),
    ("Keep checking. If the mug is within 15 centimeters, signal the station.",
     {"if_visible": "mug", "within_cm": 15, "then": ["survey"], "watch": True}),
    ("Stay put. Leave the station idle.", {}),
)


def infer_plan(port, task, timeout):
    deadline = time.monotonic() + timeout
    messages = [{"role": "system", "content": PLAN_PROMPT}]
    for request, example in PLAN_EXAMPLES:
        messages.extend([{"role": "user", "content": request},
                         {"role": "assistant", "content": json.dumps(example, separators=(",", ":"))}])
    messages.append({"role": "user", "content": task})
    for attempt in range(2):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("mission interpretation expired")
        reply = chat(port, messages, remaining, max_tokens=85, cache_prompt=False,
                     response_format={"type": "json_schema", "json_schema": {"name": "mission", "schema": PLAN_SCHEMA}})
        plan = decode_plan(reply)
        if not plan["actions"] and not plan["watch"]:
            return plan
        mismatch = check_interpretation(port, task, plan, deadline)
        if not mismatch:
            return plan
        if not attempt:
            print("Rechecking the plan: " + mismatch, flush=True)
            messages.extend([{"role": "assistant", "content": reply["content"]},
                             {"role": "user", "content": f"Correct that plan. {mismatch}\nRequest: {task}"}])
    raise ValueError("Qwen could not confirm the plan. " + mismatch)


def check_interpretation(port, task, plan, deadline):
    actions = {action["tool"]: action["when"] for action in plan["actions"]}
    checks = []
    if plan["subject"]:
        expected = "MISSING" if "absent" in actions.values() else "PRESENT"
        checks.append((f"Is the visual trigger the presence or the absence of {plan['subject']!r}? "
                       "Answer PRESENT for presence, MISSING for absence, NONE for no visual trigger.", expected))
    if MOTION.intersection(actions):
        checks.append(("The operator is addressing you, the car. Does the instruction tell you to move? "
                       "Answer MOVE or STAY.", "MOVE"))
    if "call_pidog" in actions and actions["call_pidog"] == "always":
        checks.append(("Does the operator want PiDog contacted right away, without waiting for a sighting or a "
                       "distance? Answer YES or NO.", "YES"))
    # A measurement must be grounded in the transcript. The unit check cannot select a tool.
    length_unit = re.search(r"(?<![A-Za-z'’])(?:mm|cm|m|ft|inches|inch|feet|foot|(?:milli|centi)?met(?:er|re)s?)\b",
                            task, re.I)
    if bool(length_unit) != bool(plan["within_cm"]):
        return "The distance in the interpretation must agree with the measurement given by the operator."
    if plan["within_cm"]:
        checks.append(("What maximum distance did the speaker give, converted to centimeters? Answer only with the number.",
                       str(plan["within_cm"])))
    for question, expected in checks:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("mission interpretation expired")
        messages = [{"role": "user", "content": f"Robot operator: {task}\n{question}"}]
        reply = chat(port, messages, remaining, max_tokens=5, cache_prompt=False)
        answer = (reply.get("content") or "").strip().upper().rstrip(".")
        if answer != expected:
            return f"{question} Second reading: {answer or 'unclear'}. Plan implied: {expected}."
    return ""


def decode_plan(reply):
    content = reply.get("content")
    if not isinstance(content, str):
        raise ValueError("missing mission interpretation")
    fields = json.loads(content)
    if not isinstance(fields, dict) or fields.keys() - PLAN_SCHEMA["properties"].keys():
        raise ValueError("unknown mission fields")
    if "if_visible" in fields and "if_absent" in fields:
        raise ValueError("only one visual condition per mission")
    subject = fields.get("if_visible", fields.get("if_absent", ""))
    cm, watch = fields.get("within_cm", 0), fields.get("watch", False)
    if (not isinstance(subject, str) or len(subject) > 100 or (subject and not subject.isprintable())
            or type(cm) is not int or not 0 <= cm <= 400 or type(watch) is not bool):
        raise ValueError("invalid subject, distance or monitoring request")
    if ((watch or "then" in fields) and not subject.strip()) or (cm and "if_visible" not in fields):
        raise ValueError("missing visual condition")
    condition = "near" if cm else "absent" if "if_absent" in fields else "visible"
    rules = {}
    for key, when in (("now", "always"), ("then", condition)):
        group = fields.get(key, [])
        if not isinstance(group, list) or len(group) > len(MISSION_ACTIONS):
            raise ValueError("invalid mission actions")
        for action in group:
            if not isinstance(action, str) or action not in MISSION_ACTIONS:
                raise ValueError("unsupported action")
            name = MISSION_ACTIONS[action]
            if name in rules or (action == "report" and when == "always"):
                raise ValueError("ambiguous or unsupported action")
            rules[name] = when
    if len(rules.keys() & MOTION) > 1 or (subject and "then" not in fields and not watch):
        raise ValueError("inconsistent mission conditions")
    return {"subject": subject, "within_cm": cm, "watch": watch,
            "actions": [{"tool": name, "when": when} for name, when in rules.items()]}




def chat(port, messages, timeout, *, temperature=0, **options):
    request = Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                      json.dumps(dict(messages=messages, temperature=temperature, **options)).encode(),
                      {"Content-Type": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read(131073))
    choices = data.get("choices") if isinstance(data, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ValueError("model server returned no choice")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise ValueError("model server returned no message")
    return message


def observe(port, jpeg, subject, centered, timeout):
    deadline = time.monotonic() + timeout
    image = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
    def ask(question):
        content = [{"type": "image_url", "image_url": {"url": image}}, {"type": "text", "text": question}]
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return "UNKNOWN"
        answer = chat(port, [{"role": "user", "content": content}], remaining, max_tokens=24)
        return (answer.get("content") or "").strip().upper().rstrip(".")

    initial = ask(f"Look for this subject: {json.dumps(subject)}. "
                  "Answer PRESENT if you can identify it, ABSENT if clearly missing, UNKNOWN if unsure. "
                  + ("Use OFFCENTER if it is visible but not directly ahead. " if centered else "")
                  + "Return one word.")
    if initial not in ({"PRESENT", "ABSENT", "OFFCENTER"} if centered else {"PRESENT", "ABSENT"}):
        return "UNKNOWN"
    target = "_".join(subject.upper().split())
    if target in {"OTHER", "NEITHER", "UNCERTAIN", "OFFCENTER"}:
        target = "TARGET_" + target
    question = (f"Which figure is visible: a wooden or toy {subject}, another figurine, or neither? "
                "Use the actual picture. If indeterminate use UNCERTAIN. "
                + ("Use OFFCENTER if the target is visible but not directly ahead. " if centered else "")
                + f"Reply only {target}, OTHER, NEITHER, or UNCERTAIN.")
    label = ask(question)
    if label == target and initial == "PRESENT":
        return "PRESENT"
    if label in {"OTHER", "NEITHER"} and initial == "ABSENT":
        return "ABSENT"
    if centered and initial in {"OFFCENTER", "PRESENT"} and label in {"OFFCENTER", target}:
        return "OFFCENTER"
    return "UNKNOWN"


def choose(port, messages, allowed, timeout):
    tools = [{"type": "function", "function": {"name": name, "description": TOOLS[name],
              "parameters": {"type": "object", "properties": {}}}}
             for name in TOOLS if name in allowed]
    answer = chat(port, messages, timeout, tools=tools, tool_choice="required",
                  parallel_tool_calls=False, max_tokens=64)
    calls = answer.get("tool_calls") or []
    if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
        raise ValueError("expected one tool call for this turn")
    call = calls[0]
    fn = call.get("function", {})
    if (call.get("type") != "function" or not isinstance(call.get("id"), str) or not call["id"]
            or not isinstance(fn, dict) or not isinstance(fn.get("name"), str)
            or fn["name"] not in allowed or not isinstance(fn.get("arguments"), str)
            or json.loads(fn["arguments"]) != {}):
        raise ValueError("invalid or unavailable tool call")
    return {"role": "assistant", "content": "", "tool_calls": [call]}, fn["name"], call["id"]


def camera_rgb(args, width_limit):
    import numpy as np
    shared = getattr(args, "live_camera", None)
    if shared is not None:
        return shared.rgb(width_limit)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "frame.ppm"
        subprocess.run([str(args.camera), str(args.unit), str(path)], check=True, timeout=9)
        with path.open("rb") as source:
            width, height, data = read_frame(source)
    rgb = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
    w = min(width, width_limit)
    h = max(1, round(height*w/width))
    return rgb[(np.arange(h)*height//h)[:, None], np.arange(w)*width//w]


def encode_rgb(pixels):
    encoder = JpegEncoder()
    try:
        h, w = pixels.shape[:2]
        return encoder.encode(w, h, pixels.tobytes())
    finally:
        encoder.close()


def camera_jpeg(args, width_limit=320):
    small = camera_rgb(args, width_limit)
    rows, cols = small.shape[0]//8, small.shape[1]//8
    patches = small[:rows*8, :cols*8].reshape(rows, 8, cols, 8, 3).mean(axis=(1, 3, 4))
    return encode_rgb(small), patches


def inspection_photo(args):
    """Give the small vision model a closer, brighter view along PiDog's heading."""
    import numpy as np
    rgb = camera_rgb(args, 640)
    h, w = rgb.shape[:2]
    foreground = rgb[h//4:, w//4:3*w//4]
    brighten = np.rint(255 * (np.arange(256) / 255) ** 0.55).astype(np.uint8)
    return encode_rgb(brighten[foreground])


def condition_met(condition, scene, distance, threshold):
    if condition == "near":
        return scene == "PRESENT" and distance is not None and 0 < distance <= threshold
    if condition == "visible":
        return scene in ("PRESENT", "OFFCENTER")
    if condition == "absent":
        return scene == "ABSENT"
    return condition == "always"


def run_mission(args, task, capture, survey=None):
    task = task.strip()
    if not task or len(task) > 320 or not any(ch.isalpha() for ch in task):
        raise ValueError("expected a short spoken instruction")
    deadline = time.monotonic() + args.budget
    plan = infer_plan(args.qwen_port, task, min(85, args.budget))
    print("Qwen interpreted: " + json.dumps(plan, ensure_ascii=False), flush=True)
    rules = {action["tool"]: action["when"] for action in plan["actions"]}
    subject, threshold, watch = plan["subject"], plan["within_cm"], plan["watch"]
    if not rules and not watch:
        return "No supported action requested; parked."
    if "call_pidog" in rules and not survey:
        return "Mission needs the PiDog station; parked."
    messages = [
        {"role": "system", "content": "Select the next function for the user's task and interpreted rules. "
         "Perform eligible requested actions before finishing. Follow the results. For monitoring, wait "
         "for a new photo if needed. Use snapshot for an inconclusive image. Finish a one-time task "
         "when its condition is unmet or all required actions are complete."},
        {"role": "user", "content": task},
        {"role": "user", "content": "Interpreted rules: " + json.dumps(plan)},
    ]
    due = 0.
    scene = distance = None
    completed = set()
    rechecks = 0
    motion_ok = True
    premature_finish = False
    steps = 0
    last_side = 0
    before_move = last_view = None
    still_segments = 0

    def read_camera():
        nonlocal before_move, last_view, still_segments, motion_ok
        jpeg, last_view = capture()
        if before_move is not None:
            import numpy as np
            delta = last_view - before_move
            change = np.percentile(np.abs(delta - np.median(delta)), 75)
            still_segments = still_segments + 1 if change < 7 else 0
            if still_segments >= 2:
                motion_ok = False
                print("Travel locked: two segments with little scene change.", flush=True)
            before_move = None
        return jpeg

    def inspect():
        jpeg = read_camera() if subject or MOTION.intersection(rules) else None
        stamp = time.monotonic()
        label = "UNREQUESTED"
        distance = None
        if subject:
            label = observe(args.qwen_port, jpeg, subject, bool(threshold), max(1, min(45, deadline-stamp)))
        if threshold and label == "PRESENT" and args.hardware:
            try:
                distance = confirmed_range(args)
            except ValueError:
                pass  # No confirmed echo. A proximity condition remains unmet.
        detail = f"{subject}: {label}" if subject else "no visual condition"
        if threshold:
            detail += f", front sonar {distance} cm" if distance is not None else ", front sonar unconfirmed"
        print(f"Camera: {detail} ({time.monotonic()-stamp:.2f}s)", flush=True)
        return label, distance, stamp + PERIOD, detail

    def eligible():
        return {name for name, condition in rules.items() if name not in completed
                and (name not in MOTION or (motion_ok and steps < args.max_segments))
                and condition_met(condition, scene, distance, threshold)}

    for _ in range(16):
        now = time.monotonic()
        if now >= deadline:
            break
        if scene is None or now >= due:
            scene, distance, due, detail = inspect()
            messages.append({"role": "user", "content": "Current checkpoint: " + detail})
        pending = eligible()
        allowed = pending | {"finish"}
        outstanding = rules.keys() - completed
        if subject and (outstanding or not rules) and (watch or (scene == "UNKNOWN" and rechecks < 1)):
            allowed.add("snapshot")
        if watch and (outstanding or not rules):
            allowed.add("wait")
        if allowed == {"finish"} and outstanding:
            return "Parked. Unfulfilled actions: " + ", ".join(sorted(outstanding))
        left = deadline-time.monotonic()
        if left <= 0:
            break
        started = time.monotonic()
        answer, name, call_id = choose(args.qwen_port, messages, allowed, min(55, left))
        now = time.monotonic()
        if now >= deadline:
            break
        messages.append(answer)
        print(f"Qwen called {name}() ({now-started:.2f}s)", flush=True)
        reserve = 2.0 + TRACK_RECOVERY_SECONDS if name in MOTION else 0
        if name not in ("finish", "snapshot", "wait") and now + reserve >= due:
            # A slow decision can cross the next observation time. Recheck
            # its premise before carrying out the original call.
            scene, distance, due, detail = inspect()
            now = time.monotonic()
            if now >= deadline:
                break
            if name not in eligible() or now + reserve >= due:
                result = f"Skipped. Current checkpoint: {detail}. Reconsider the task."
                print(result, flush=True)
                messages.append({"role": "tool", "tool_call_id": call_id, "content": result})
                continue
        if name == "finish":
            monitoring = watch and (not rules or bool(rules.keys() - completed))
            if (pending or monitoring) and not premature_finish:
                premature_finish = True
                result = ("Requested actions still available: " + ", ".join(sorted(pending)) if pending
                          else "Monitoring was requested. Wait for another camera check.")
                messages.append({"role": "tool", "tool_call_id": call_id, "content": result})
                continue
            if pending or monitoring:
                return "Parked with requested work incomplete."
            if rules.keys() - completed:
                return "Parked. Unfulfilled actions: " + ", ".join(sorted(rules.keys() - completed))
            return "finished"
        if name == "wait":
            time.sleep(max(0, min(due, deadline)-now))
            scene = None
            result = "Waited at the checkpoint."
        elif name == "snapshot":
            rechecks += 1
            scene = None
            result = "Taking a new image."
        elif name in MOTION:
            rechecks = 0
            duration = 2.0 if name == "patrol_forest" else .65
            if now + duration >= deadline:
                break
            if args.hardware:
                quota = min(3 if name == "patrol_forest" else 1, args.max_segments - steps)
                result = "Next observation due."
                if rules[name] != "always":
                    quota = 1
                for segment in range(quota):
                    if segment:
                        read_camera()
                    # Reserve the native controller's bounded recovery sweep.
                    if not motion_ok or time.monotonic() + duration + TRACK_RECOVERY_SECONDS >= min(due, deadline):
                        break
                    before_move = last_view
                    result = control(args, "track", duration, args.duty, last_side)
                    steps += 1
                    side = re.search(r"\blast_side=(-1|0|1)\b", result)
                    motion_ok = bool(side and re.match(r"stop=time budget updates=[1-9]\d*\b", result))
                    if side:
                        last_side = int(side[1])
                    if not motion_ok:
                        result += " Travel is locked for this mission."
                        break
            else:
                result = "Preview only. No travel occurred."
                motion_ok = False
            if not args.hardware or (motion_ok and (name == "navigate" or steps >= args.max_segments)):
                completed.add(name)
            scene = None
        elif name == "call_pidog":
            result = survey()
            completed.add(name)
        elif name == "report_observation":
            completed.add(name)
            result = f"Reported {subject}: {scene} at this checkpoint."
        else:
            raise ValueError("tool has no handler")
        print(f"Tool result: {result}", flush=True)
        messages.append({"role": "tool", "tool_call_id": call_id, "content": result})
        if rules and rules.keys() == completed:
            return "finished" if args.hardware or not (set(rules) & MOTION) else "Preview finished; wheels parked."
        if name in MOTION and set(rules) <= MOTION and not watch and (
                not motion_ok or steps >= args.max_segments):
            return "Patrol ended at the controller or session limit."
    return "mission limit reached; parked"


@contextmanager
def station(args):
    if not args.pidog:
        yield None
        return
    import rclpy
    from rclpy.node import Node
    from lab.stage_peer import StationClient
    rclpy.init()
    node = Node("picar_vision_agent")
    try:
        peer = StationClient(node, args.hardware, inspection=args.roam)
        if not peer.client.wait_for_service(timeout_sec=20):
            raise RuntimeError("PiDog station unavailable")
        def survey():
            return peer.survey()
        yield survey
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hardware", action="store_true", help="enable native guarded tape travel")
    parser.add_argument("--pidog", action="store_true", help="enable the matching ROS station service")
    parser.add_argument("--roam", action="store_true", help="patrol open floor with camera sweeps and alert the inspection station")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--hat", choices=("v4", "v5"), default="v4")
    parser.add_argument("--controller", type=Path, default=Path("./picar-native"))
    parser.add_argument("--camera", type=Path, default=Path("./picar-snapshot"))
    parser.add_argument("--unit", type=int, choices=(3, 4), default=4)
    parser.add_argument("--mic", type=Path, default=Path("./picar-usb-mic"))
    parser.add_argument("--qwen-port", type=int, default=8085)
    parser.add_argument("--fault-demo-agent", choices=("live", "replay"),
                        help="request the guarded-forward demo tool through the supervisor")
    parser.add_argument("--whisper-port", type=int, default=8084)
    parser.add_argument("--duty", type=int, choices=range(1, 61), default=40)
    parser.add_argument("--budget", type=int, choices=range(1, 301), default=240)
    parser.add_argument("--max-segments", type=int, choices=range(1, 61), default=24)
    parser.add_argument("--cue", type=Path, help="wait for this local cue file before each spoken task")
    parser.add_argument("--task", help="one typed preview instead of the microphone")
    parser.add_argument("--image", type=Path, help="use a saved JPEG for a stationary replay")
    args = parser.parse_args()
    if args.fault_demo_agent:
        from lab.fault_demo import agent_request
        try:
            return agent_request(chat, args.qwen_port, args.fault_demo_agent)
        except (OSError, ValueError) as error:
            raise SystemExit(f"Agent held: {error}") from None
    if args.hardware and (args.image or args.task or not args.config or not args.config.is_file()):
        parser.error("hardware uses a live microphone, camera and measured --config")
    args.scenario = "clear"
    args.controller, args.camera, args.mic = (p.resolve() for p in (args.controller,args.camera,args.mic))
    def capture():
        if not args.image:
            return camera_jpeg(args)
        data = args.image.read_bytes()
        if not data.startswith(b"\xff\xd8") or len(data) > 2_000_000:
            raise ValueError("expected a saved JPEG of at most 2 MB")
        return data, None
    with station(args) as survey:
        while True:
            try:
                words = args.task
                if words is None:
                    if args.cue:
                        print(f"Standby. Waiting for {args.cue}", flush=True)
                        while not args.cue.exists():
                            time.sleep(.15)
                        args.cue.unlink()
                    else:
                        input("Press Enter to give PiCar a task. ")
                    print("Speak now.", flush=True)
                    clip, _ = listen(args.mic, 45)
                    if not clip:
                        print("No speech heard.", flush=True)
                        continue
                    words = recognize(clip, args.whisper_port)
                print(f"Task: {words}", flush=True)
                if args.roam:
                    from lab.orchard_patrol import patrol
                    print(patrol(args, words, survey), flush=True)
                else:
                    print(run_mission(args, words, capture, survey), flush=True)
            except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                if args.task is not None:
                    raise SystemExit(f"Parked: {exc}") from None
                print(f"Hold: {exc}", flush=True)
            finally:
                if args.hardware:
                    control(args, "stop")
            if args.task is not None:
                return


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        pass
