"""Drive a continuous guarded patrol while Qwen watches for the wooden exhibit."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from functools import partial
import math
import re
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace

from lab.agent_mission import control, control_command
from lab.orchard_patrol import chat, emit, pick_tool, picture_answer, runtime


CLEAR_CM = 50
FAR_CLEAR_CM = 75
PING_INTERVAL = .5
MOVING_VIEW_MAX_AGE = 45  # At most one vision request's timeout.
TRAJECTORY_CLEAR_CM = 25
# QNX's 20 ms echo window spans about 343 cm at the driver's sound speed.
MAX_REACQUIRED_CM = 350
HEADING_SECONDS = 1.5
HEADINGS = ("left", "straight", "right")
PLAN_LENGTH = 12


def _choose_headings(port, previous):
    # Request several short legs at once. The board shares a single model slot
    # with vision; these are actual queued Qwen decisions for those intervals.
    grammar = ('root ::= pair' + ' " " heading' * (PLAN_LENGTH - 2) +
               '\npair ::= "left " ("straight" | "right") | "straight " ("left" | "right")'
               ' | "right " ("left" | "straight")\nheading ::= "left" | "straight" | "right"')
    prompt = (f"Choose {PLAN_LENGTH} short forward headings for a varied, random PiCar patrol. "
              "Each heading lasts about 1.5 seconds. Mix left, straight, and right in an irregular order. "
              "Respond only with the headings separated by spaces.")
    if previous:
        prompt += " The last plan was " + " ".join(previous) + ". Choose a new route."
    reply = chat(port, [{"role": "user", "content": prompt}], 55, max_tokens=48,
                 temperature=1., grammar=grammar, chat_template_kwargs={"enable_thinking": False})
    plan = tuple((reply.get("content") or "").split())
    if len(plan) != PLAN_LENGTH or any(heading not in HEADINGS for heading in plan) or plan[0] == plan[1]:
        raise ValueError("Qwen did not return a valid steering plan")
    emit("action", "Qwen chose the next headings: " + ", ".join(plan) + ".")
    return plan


class _ModelRoute:
    def __init__(self, first_plan):
        self.headings = deque(first_plan)
        self.previous_plan = first_plan
        self.lock = threading.Lock()
        self.need_plan = threading.Event()
        self.need_plan.set()
        self.current = None
        self.next_change = 0.

    def heading(self):
        # Only a running native drive consumes headings. An obstacle wait does
        # not skip ahead in the route or accumulate unused model requests.
        with self.lock:
            now = time.monotonic()
            if self.headings and now >= self.next_change:
                self.current = self.headings.popleft()
                self.next_change = now + HEADING_SECONDS
                if len(self.headings) <= PLAN_LENGTH:
                    self.need_plan.set()
            return self.current

    def refill(self, port, finish, check_running):
        def check():
            check_running()
            if finish.is_set():
                raise InterruptedError("Patrol ended")

        board = runtime.get()
        token = runtime.set(SimpleNamespace(role="picar", check_running=check,
                                            record=board.record if board else lambda *_: None))
        try:
            while not finish.is_set():
                if not self.need_plan.wait(.1):
                    continue
                check()
                plan = _choose_headings(port, self.previous_plan)
                check()
                with self.lock:
                    self.headings.extend(plan)
                    self.previous_plan = plan
                    self.need_plan.clear()
        finally:
            runtime.reset(token)


def _drive(args, finish, check_running, *, route=None):
    """One native motor owner; its lease also expires if the Python node dies."""
    check_running()
    command = control_command(args, "trajectory" if route else "circle", args.duty)
    with tempfile.TemporaryFile(mode="w+t") as report:
        with subprocess.Popen(command, stdin=subprocess.PIPE,
                              stdout=report, text=True) as process:
            try:
                next_beat = 0.
                last_heading = None
                while process.poll() is None and not finish.is_set():
                    check_running()
                    if time.monotonic() >= next_beat:
                        message = route.heading() if route else "beat"
                        try:
                            process.stdin.write(message + "\n")
                            process.stdin.flush()
                        except BrokenPipeError:
                            break
                        if route and message != last_heading:
                            emit("action", f"Qwen steering sent: {message}.")
                            last_heading = message
                        next_beat = time.monotonic() + .5
                    finish.wait(.08)
            finally:
                try:
                    process.stdin.close()  # EOF revokes the native drive lease.
                except BrokenPipeError:
                    pass
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            if finish.is_set():
                return ""
            report.seek(0)
            status = report.read().strip()
            if process.returncode:
                raise OSError(f"Circle controller exited with code {process.returncode}: {status}")
            if not re.search(r"^stop=.+? updates=\d+\b", status):
                raise ValueError(f"Unexpected circle controller result: {status}")
            return status


def _recoverable_sonar_stop(status, route):
    reasons = "obstacle|no echo" if route else "obstacle"
    return re.match(rf"^stop=(?P<reason>{reasons}) updates=(?P<ticks>\d+)\b", status)


def _drive_leg(args, finish, check_running, pending, route=None):
    drive = partial(_drive, route=route) if route else _drive
    if pending is None:
        return drive(args, finish, check_running)
    camera = args.live_camera
    samples = deque(maxlen=16)
    next_sample = time.monotonic() + 1

    def poll():
        nonlocal next_sample
        check_running()
        now = time.monotonic()
        if now >= next_sample:
            next_sample = now + 1
            # Reuse the live reader's immutable JPEG. Never wait for a camera
            # exposure in the thread responsible for the native heartbeat.
            with camera.condition:
                if camera.jpeg and not camera.error and now - camera.stamp < 1.5:
                    samples.append((camera.stamp, camera.jpeg))

    status = drive(args, finish, poll)
    stop = _recoverable_sonar_stop(status, route)
    outputs = re.search(r"\bleft_pct=([\d.]+) right_pct=([\d.]+)", status)
    if stop and outputs and max(map(float, outputs.groups())) > 0:
        # Each successful native tick commands the wheels for 100 ms. Ignore
        # the edges of that interval, including the echo that parked the car.
        end = time.monotonic()
        start = end - int(stop["ticks"]) * .1
        moving = [s for s in samples if start + .3 <= s[0] <= end - .3]
        if moving:
            pending.append(min(moving, key=lambda s: abs(s[0] - (start + end) / 2)))
    return status


def _supervise_drive(args, finish, check_running, pending=None, *, route=None):
    """Only this worker opens native commands. Sonar is sampled between drive processes."""
    required = 4
    restarted = False
    clear_cm = TRAJECTORY_CLEAR_CM if route else CLEAR_CM
    patrol = "model-steered patrol" if route else "circular patrol"

    def check_parked():
        check_running()
        if finish.is_set():
            raise InterruptedError("Circle patrol ended")

    while not finish.is_set():
        status = _drive_leg(args, finish, check_running, pending, route)
        stop = _recoverable_sonar_stop(status, route)
        if finish.is_set() or not stop:
            return status
        lost_echo = stop["reason"] == "no echo"
        minimum = 8 if lost_echo else 4
        # Repeated very short runs require a longer uninterrupted interval at rest.
        required = (max(minimum, min(required * 2, 16))
                    if restarted and int(stop["ticks"]) < 15 else minimum)
        reason = "after losing the moving sonar echo" if lost_echo else "at an obstacle"
        emit("result", f"PiCar parked {reason}. Waiting for {required} consecutive clear "
             f"sonar readings of at least {clear_cm} cm. {status}")
        readings = deque(maxlen=required)
        next_report = 0.
        next_missing_warning = 0.
        while not finish.wait(PING_INTERVAL):
            check_parked()
            report = control(args, "sonar", check_running=check_parked, timeout=3)
            if report == "range_cm=unavailable":
                readings.clear()
                if time.monotonic() >= next_missing_warning:
                    emit("result", "Parked sonar missed an echo. Waiting for a new streak of clear readings.")
                    next_missing_warning = time.monotonic() + 10
                continue
            match = re.fullmatch(r"range_cm=(\d+(?:\.\d+)?)", report)
            cm = float(match[1]) if match else 0.
            if not match or not math.isfinite(cm):
                return f"PiCar stayed parked: invalid stationary sonar ({report})."
            if time.monotonic() >= next_report:
                emit("result", f"Parked sonar {cm:.1f} cm; checking for a stable opening.")
                next_report = time.monotonic() + 10
            if cm < clear_cm or (lost_echo and cm > MAX_REACQUIRED_CM):
                readings.clear()
                continue
            readings.append(cm)
            # Distant background reflectors can give different, equally clear
            # ranges. Require agreement when any echo is closer than 75 cm.
            if len(readings) == required and (route or min(readings) >= FAR_CLEAR_CM or
                                               max(readings) - min(readings) <= 5):
                check_parked()
                emit("action", f"Clear stationary sonar {min(readings):.1f}–{max(readings):.1f} cm. "
                     f"Resuming guarded {patrol}.")
                restarted = True
                break
    return ""


def _camera_frame(args):
    camera = args.live_camera
    _, frame = camera.wait(camera.sequence)
    return frame


def _find_deer(port, frame, check_running):
    answer = picture_answer(port, frame, "Is there a deer or reindeer anywhere in this image, "
                            "including behind or beside a tree? Answer YES, NO or UNSURE.",
                            45, ("YES", "NO", "UNSURE"))
    check_running()
    emit("vision", f"Deer in PiCar camera: {answer}")
    if answer != "YES":
        return None
    # During a circle the live camera rotates as Qwen processes the first query.
    # Localize the figurine in the exact exposure where it was first recognized.
    position = picture_answer(port, frame, "Where is the body of the wooden deer figurine in this picture? "
                              "Reply LEFT, CENTER or RIGHT. Reply ABSENT or UNSURE if you cannot identify it.",
                              45, ("LEFT", "CENTER", "RIGHT", "ABSENT", "UNSURE"))
    check_running()
    emit("vision", f"Wooden deer confirmation: {position}")
    return position.lower() if position in {"LEFT", "CENTER", "RIGHT"} else None


def run_circle(args, alert, check_running, *, handoff_sent=None):
    return _run_continuous(args, alert, check_running, handoff_sent, trajectory=False)


def run_trajectory(args, alert, check_running, *, handoff_sent=None, summon_after=None):
    return _run_continuous(args, alert, check_running, handoff_sent, trajectory=True,
                           summon_after=summon_after)


def _run_continuous(args, alert, check_running, handoff_sent, *, trajectory, summon_after=None):
    """Run on the ROS owner thread. Reuse handoff_sent across resumes of the same take.

    summon_after arms one PiDog handoff that many seconds after this patrol starts.
    It runs once, whether or not the deer is confirmed, and only when no handoff
    has been sent yet. Resuming the same take does not arm another timer.
    """
    if not args.hardware or not getattr(args, "live_camera", None):
        raise ValueError("Continuous patrol requires a live PiCar camera and controller")
    check_running()
    finish = threading.Event()
    parked = threading.Event()
    pending = deque(maxlen=1)
    if handoff_sent is None:
        handoff_sent = threading.Event()
    summon_at = None
    if summon_after is not None and not handoff_sent.is_set():
        summon_at = time.monotonic() + summon_after
    board = runtime.get()
    route = None
    planner = None
    name = "model-steered patrol" if trajectory else "circular patrol"

    def check_workers():
        check_running()
        if planner is not None and planner.done():
            planner.result()

    def supervise():
        status = _supervise_drive(args, finish, check_workers, pending, route=route)
        if status and not finish.is_set():
            parked.set()
            emit("result", f"PiCar wheels parked. {status}")
        return status

    try:
        if trajectory:
            # Arm only after receiving actual choices from the local model.
            emit("action", "Requesting the first patrol headings from onboard Qwen.")
            route = _ModelRoute(_choose_headings(args.qwen_port, ()))
            check_running()
        # Get the staged starting view before the first turn carries it past the camera.
        frame = _camera_frame(args)
        check_running()
        with ThreadPoolExecutor(max_workers=2 if route else 1) as motor:
            drive = motor.submit(copy_context().run, supervise)

            def check_sighting():
                check_workers()
                if drive.done():
                    # A reaped native guard leaves the car parked. A controller
                    # exception still aborts the active model call or ROS wait.
                    drive.result()
                    return
                # Polled during blocking vision calls, so the handoff is not
                # stuck behind a model request that outlasts the timer.
                if summon_at is None or handoff_sent.is_set() or time.monotonic() < summon_at:
                    return
                emit("action", f"Summoning PiDog after {summon_after:g} seconds "
                     "without waiting for a deer confirmation.")
                emit("tool", "call_pidog()")
                check_workers()
                if drive.done():
                    drive.result()
                    return
                handoff_sent.set()
                reply = alert(check_running=check_sighting)
                emit("result", reply)

            # The existing Qwen client polls this context during blocking model calls.
            # ROS stays on its owner thread. Model steering never blocks the native heartbeat.
            token = runtime.set(SimpleNamespace(role="picar", check_running=check_sighting,
                                                record=board.record if board else lambda *_: None))
            try:
                if route:
                    planner = motor.submit(copy_context().run, route.refill, args.qwen_port, finish, check_running)
                emit("action", f"Starting guarded {name} at {args.duty}% requested duty.")
                while True:
                    check_sighting()
                    seen = _find_deer(args.qwen_port, frame, check_sighting)
                    # A demo timer is the only handoff for that take. An earlier
                    # sighting stays in the activity log and does not call PiDog early.
                    if summon_at is None and seen and not handoff_sent.is_set():
                        pick_tool(args.qwen_port, {"call_pidog": "Summon PiDog to inspect the exhibit."},
                                  f"The moving PiCar camera confirmed a wooden deer at {seen}.", time.monotonic() + 45)
                        check_sighting()
                        handoff_sent.set()
                        reply = alert(check_running=check_sighting)
                        emit("result", reply)
                    check_running()
                    if parked.is_set() or drive.done():
                        return f"PiCar's {name} stopped. {drive.result()}"
                    frame = _camera_frame(args)
                    # Keep the live-stream freshness check even if a whole
                    # moving leg ended while the model was examining one view.
                    if pending:
                        stamp, moving_frame = pending.pop()
                        age = time.monotonic() - stamp
                        if age <= MOVING_VIEW_MAX_AGE:
                            frame = moving_frame
                            emit("vision", f"Reviewing a moving patrol view captured {age:.1f} s ago.")
            finally:
                finish.set()
                runtime.reset(token)
    finally:
        # The worker has exited and reaped the controller before this recovery write.
        control(args, "stop")
