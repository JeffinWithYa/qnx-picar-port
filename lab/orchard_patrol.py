"""Open-floor patrol and visual decisions for the wooden orchard exhibit."""

import base64
import json
import re
import time
from concurrent.futures import Future
from contextvars import ContextVar
from threading import Thread

from lab.agent_mission import confirmed_range, control
from lab.vision_agent import camera_jpeg, camera_rgb, chat as model_chat, encode_rgb


PAN = {"left": -70, "ahead": 0, "right": 70}
OPENING_VIEWS = (("ahead", 0), ("right", 45), ("left", -45))
LEG_SECONDS = 4
OBJECTIVES = {
    "picar": "You are PiCar. Patrol the forest exhibit on clear floor. Watch for the wooden deer as you drive. "
             "If you see one, confirm the sighting and call PiDog. Periodically describe "
             "what you actually see in one short sentence. State uncertainty when needed.",
    "pidog": "You are PiDog, the orchard inspection station. Periodically describe what you actually see. "
             "When asked to inspect, sit facing the stationary wooden deer and confirm it in your camera. "
             "Use the seated sonar reading minus 10 cm for one travel_forward call. Finish seated and howl once.",
}
runtime = ContextVar("orchard_runtime", default=None)


def chat(port, messages, timeout, **options):
    board = runtime.get()
    if board is None:
        return model_chat(port, messages, timeout, **options)
    board.check_running()
    # Inference can take tens of seconds. Only the HTTP call runs off-thread.
    # An abandoned answer has no way to issue commands or publish events.
    answer = Future()
    def query():
        try:
            answer.set_result(model_chat(port, messages, timeout, **options))
        except Exception as exc:
            answer.set_exception(exc)
    worker = Thread(target=query, daemon=True)
    worker.start()
    while worker.is_alive():
        worker.join(.1)
        board.check_running()
    board.check_running()
    return answer.result()


def emit(kind, text):
    print(text, flush=True)
    current = runtime.get()
    if current:
        current.record(kind, text)


def describe_scene(port, frame, deadline):
    system = "You narrate a live indoor robot camera. Report visible objects only. If a frame is too dark, say so."
    reply = chat(port, [{"role": "system", "content": system},
                        {"role": "user", "content": image_prompt(frame, "In twelve words or fewer, describe one "
                        "visible detail in a complete sentence. Mention only what you can see.")}],
                 time_left(deadline), max_tokens=64)
    words = " ".join((reply.get("content") or "").split())
    if words:
        emit("observation", words)


def sweep(args, deadline):
    import numpy as np
    panels = {}
    try:
        for side in ("left", "right", "ahead"):
            time_left(deadline)
            control(args, "servo", "pan", PAN[side])
            time.sleep(.35)
            panels[side] = camera_rgb(args, 256)
    finally:
        control(args, "servo", "pan", 0)
    return encode_rgb(np.concatenate([panels[s] for s in ("left", "ahead", "right")], axis=1))


def image_prompt(frame, question):
    image = base64.b64encode(frame).decode("ascii")
    return [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + image}},
            {"type": "text", "text": question}]


def picture_answer(port, frame, question, timeout, choices=()):
    content = image_prompt(frame, question)
    started = time.monotonic()
    limits = {"grammar": "root ::= " + " | ".join(json.dumps(s) for s in choices)} if choices else {}
    reply = chat(port, [{"role": "user", "content": content}], timeout, max_tokens=12, **limits)
    answer = (reply.get("content") or "").strip().upper().rstrip(".")
    print(f"Vision: {answer[:80]} ({time.monotonic()-started:.1f}s)", flush=True)
    return answer


def time_left(deadline):
    current = runtime.get()
    if current:
        current.check_running()
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("inspection time expired")
    return min(45, remaining)


def inspect_view(port, take_photo, deadline):
    frame = take_photo()
    label = picture_answer(port, frame, "Is a wooden deer visible in this photo? Answer YES, NO or UNSURE. One word.",
                           time_left(deadline), ("YES", "NO", "UNSURE"))
    if label == "YES":
        # Take a second exposure at the same angle before enabling a handoff.
        frame = take_photo()
        label = picture_answer(port, frame, "Where in this photo is the wooden deer figurine? Use its body center. "
                               "Reply only LEFT, CENTER, RIGHT or ABSENT if you cannot identify it.", time_left(deadline),
                               ("LEFT","CENTER","RIGHT","ABSENT","UNSURE"))
        if label in {"LEFT", "CENTER", "RIGHT"}:
            return "deer", label.lower()
        return "unknown", None
    return ("absent" if label == "NO" else "unknown"), None


def pick_tool(port, actions, evidence, deadline):
    current = runtime.get()
    objective = OBJECTIVES[current.role if current else "picar"]
    if isinstance(evidence, list):
        # These driving tools have no arguments. Constrain vision output to one
        # complete invocation to avoid decoding a JSON tool envelope on the Pi.
        calls = {f"{name}()": name for name in actions}
        messages = [{"role": "system", "content": objective + " Choose one available tool: " +
                     ", ".join(calls) + "."}, {"role": "user", "content": evidence}]
        result = chat(port, messages, time_left(deadline), max_tokens=10,
                      grammar="root ::= " + " | ".join(map(json.dumps, calls)),
                      chat_template_kwargs={"enable_thinking":False})
        call = (result.get("content") or "").strip()
        if call not in calls:
            raise ValueError("No supported driving tool selected")
        time_left(deadline)
        emit("tool", call)
        return calls[call]
    offered = [{"type": "function", "function": {"name": name, "description": description,
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}}
               for name, description in actions.items()]
    messages = [{"role": "system", "content": objective + " Choose one available function. "
                 "Carry out the mission when the observations support it."},
                {"role": "user", "content": evidence}]
    reply = chat(port, messages, time_left(deadline), tools=offered, tool_choice="required",
                 parallel_tool_calls=False, max_tokens=64)
    calls = reply.get("tool_calls") or []
    if len(calls) != 1 or calls[0].get("type") != "function":
        raise ValueError("expected a single orchard tool call")
    fn = calls[0].get("function") or {}
    name = fn.get("name")
    if name not in actions or json.loads(fn.get("arguments", "null")) != {}:
        raise ValueError("unavailable orchard tool or unexpected arguments")
    time_left(deadline)
    emit("tool", f"{name}()")
    return name


def patrol(args, task, alert, *, automatic=False, checkpoint=None):
    deadline = time.monotonic() + args.budget
    if not task or len(task) > 320 or alert is None:
        return "Parked. This patrol needs a spoken mission and a connected station."
    if not automatic:
        goal = chat(args.qwen_port, [{"role": "system", "content":
                "Read a robot operator's instruction. Reply PATROL if it asks the car to patrol or explore "
                "and call the dog upon seeing a deer. Reply HOLD if either action is missing, negated, or "
                "conditional on something else. One word."}, {"role": "user", "content": task}],
                    time_left(deadline), max_tokens=5)
        intent = (goal.get("content") or "").strip().upper().rstrip(".")
        if intent != "PATROL":
            return "Parked. This patrol needs a patrol request and a PiDog alert conditional on seeing the wooden deer."
    if not args.hardware and not args.image:
        return "Preview needs a saved left/ahead/right camera strip."

    def advance(direction, seconds):
        if not args.hardware:
            return "time budget"
        if deadline - time.monotonic() < seconds + 1:
            return "mission time limit"
        current = runtime.get()
        moving = {"check_running": current.check_running} if current else {}
        time_left(deadline)
        result = control(args, "explore", direction, seconds, args.duty, **moving)
        reason = re.match(r"stop=(.+?) updates=", result)
        forward = re.search(r"\bforward_ms=(\d+)\b", result)
        if not reason or not forward:
            raise ValueError(f"Unrecognized exploration result: {result}")
        forward_s = int(forward[1]) / 1000
        note = f"Heading {direction}. Forward motor time {forward_s:.1f} s. Stop: {reason[1]}."
        distances = re.search(r"start_cm=([\d.]+) end_cm=([\d.]+)", result)
        if distances:
            note += f" Forward sonar {distances[1]} to {distances[2]} cm."
        emit("result", note)
        return "no forward output" if reason[1] == "time budget" and not forward_s else reason[1]

    def confirmed_side(views):
        try:
            for side, angle in views:
                time_left(deadline)
                control(args, "servo", "pan", angle)
                time.sleep(.35)
                time_left(deadline)
                label, position = inspect_view(args.qwen_port, lambda: camera_jpeg(args, 640)[0], deadline)
                detail = f" at image {position}" if position else ""
                emit("vision", f"Closer look {side}: {label}{detail}.")
                if label == "deer":
                    return side
        finally:
            control(args, "servo", "pan", 0)
        return None

    def call_station(side):
        pick_tool(args.qwen_port, {"call_pidog": "Alert PiDog to inspect the wooden exhibit."},
                  f"Mission: {task}. Live wooden deer sighting confirmed {side}.", deadline)
        return alert()

    segments = 0
    limit = min(12, args.max_segments)
    heading = None
    if not args.hardware or confirmed_range(args) >= 45:
        heading = "ahead"
    previous = []
    next_description = time.monotonic() + 55
    parked_reason = None
    first_leg_seconds = getattr(args, "first_leg_seconds", None) if args.hardware else None
    while True:
        if checkpoint and not checkpoint():
            return "Patrol paused by the operator."
        if heading:
            reason = advance(heading, first_leg_seconds or LEG_SECONDS)
            if reason in {"obstacle", "no clear opening"}:
                parked_reason = reason
            elif reason != "time budget":
                return f"PiCar parked ({reason})."
            segments += 1
            previous.append(heading)
        opening_checked = first_leg_seconds is not None
        if opening_checked:
            first_leg_seconds = None
            # Check overlapping views of the wooden reindeer before driving past it.
            side = confirmed_side(OPENING_VIEWS)
            if side is not None:
                return call_station(side)
        strip = sweep(args, deadline) if args.hardware else args.image.read_bytes()
        if automatic and time.monotonic() >= next_description:
            describe_scene(args.qwen_port, camera_jpeg(args, 640)[0] if args.hardware else strip, deadline)
            next_description = time.monotonic() + 55
        distance = confirmed_range(args) if args.hardware and not parked_reason else None
        can_drive = not parked_reason and segments < limit and (distance is None or distance > 35)
        route = {}
        if can_drive:
            for side in PAN:
                if side != "ahead" or distance is None or distance >= 45:
                    route["drive_"+side] = f"Enter the clear passage {side}."
        route["hold"] = "Park when the nearby floor is blocked or unclear."
        candidates = {} if opening_checked else {
            "check_deer_"+side: f"Inspect a possible wooden deer in the {side} view." for side in PAN}
        route_prompt = ("The three panels show left, ahead and right. Look at the floor immediately in front "
                        "of the car in each panel. Choose a drive tool for an open passage. Objects beyond "
                        "the passage can be in the background. Hold if every offered route is blocked or unclear. "
                        f"Recent directions: {', '.join(previous[-3:]) or 'none'}. Forward sonar: {distance} cm.")
        prompt = route_prompt
        if candidates:
            prompt += " If you recognize a wooden deer figure with a head, body and legs, check the panel containing it."
        choice = pick_tool(args.qwen_port, {**route, **candidates}, image_prompt(strip, prompt), deadline)
        if choice.startswith("check_deer_"):
            side = choice.removeprefix("check_deer_")
            if not args.hardware:
                return f"Preview candidate {side}. A live camera must confirm before alerting PiDog."
            if confirmed_side(((side, PAN[side]),)) is not None:
                return call_station(side)
            if can_drive:
                choice = pick_tool(args.qwen_port, route, image_prompt(strip, "The closer look did not confirm a deer. "
                                   + route_prompt),
                                   deadline)
        if parked_reason:
            return f"PiCar parked after its final sweep ({parked_reason})."
        if segments >= limit:
            return "PiCar parked at its patrol segment limit."
        if not can_drive:
            return f"PiCar parked with {distance:.1f} cm ahead."
        if choice == "hold":
            return "PiCar chose to park after its sweep."
        heading = choice.removeprefix("drive_")
