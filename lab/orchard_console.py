"""Board-local camera, event history and mailbox shared by the agent and dashboard."""

from collections import deque
from http.server import ThreadingHTTPServer
import json
import re
import subprocess
from threading import Condition, Event, Thread
import time

from lab.orchard_patrol import OBJECTIVES
from qnx_picar.stream import CameraRequest, JpegEncoder, read_frame


CAMERA_AND_MOVEMENT = {"pan_left", "pan_right", "pan_up", "pan_down", "sweep_horizontal", "sweep_vertical", "center_camera",
                       "forward", "left", "right"}
MANUAL_ACTIONS = {"picar": CAMERA_AND_MOVEMENT | {"donut"},
                  "pidog": CAMERA_AND_MOVEMENT | {"howl", "push_ups"}}


class ControlConflict(ValueError):
    """The request conflicts with the board's current control state."""


class LiveCamera:
    def __init__(self, helper, unit):
        self.condition = Condition()
        self.sequence = 0
        self.frame = self.jpeg = self.error = None
        self.stamp = 0.
        self.process = subprocess.Popen([str(helper), str(unit), "-"], stdout=subprocess.PIPE)
        self.reader = Thread(target=self.consume, daemon=True)
        self.reader.start()

    def consume(self):
        import numpy as np
        encoder = None
        try:
            encoder = JpegEncoder()
            while True:
                width, height, data = read_frame(self.process.stdout)
                w = min(640, width)
                h = max(1, round(height*w/width))
                rgb = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
                frame = rgb[(np.arange(h)*height//h)[:, None], np.arange(w)*width//w]
                jpeg = encoder.encode(w, h, frame.tobytes())
                with self.condition:
                    self.sequence += 1
                    self.stamp = time.monotonic()
                    self.frame, self.jpeg = frame, jpeg
                    self.condition.notify_all()
                time.sleep(.12)
        except (EOFError, OSError, ValueError, RuntimeError) as exc:
            with self.condition:
                self.error = str(exc)
                self.condition.notify_all()
        finally:
            if encoder:
                encoder.close()

    def wait(self, previous):
        with self.condition:
            ready = self.condition.wait_for(lambda: self.error or (self.sequence > previous and
                                            time.monotonic()-self.stamp < 1.5), 5)
            if self.error or not ready:
                raise RuntimeError(self.error or "Camera frame expired")
            return self.sequence, self.jpeg

    def rgb(self, width):
        import numpy as np
        self.wait(self.sequence)
        with self.condition:
            frame = self.frame
        h, w = frame.shape[:2]
        if width >= w:
            return frame
        height = max(1, round(h*width/w))
        return frame[(np.arange(height)*h//height)[:, None], np.arange(width)*w//width]

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.reader.join(6)


class Board:
    def __init__(self, role, camera):
        self.role, self.camera = role, camera
        self.events = deque(maxlen=80)
        self.lock = Condition()
        self.cancel = Event()
        self.pending = deque()
        self.paused = False
        self.mode = self.requested_mode = "agent"
        self.manual_active = False
        self.status = "Starting"
        self.demo_stages = ()
        self.demo_busy = False
        self.handoff_pending = False
        self.supports_demo_arm = False
        self.awaiting_demo_handoff = False

    def record(self, kind, words):
        with self.lock:
            self.events.append({"kind": kind, "text": str(words)[:850], "time": time.time()})
            if kind == "state":
                self.status = words
        print(f"[{kind}] {words}", flush=True)

    def submit(self, words, pause=False):
        with self.lock:
            kind = "command"
            if pause:
                self.cancel.set()
                self.paused = True
                self.awaiting_demo_handoff = False
                self.pending.clear()
                kind = "pause"
            elif self.mode != self.requested_mode:
                raise ControlConflict("Control mode is changing")
            elif self.mode == "manual":
                if words.casefold() != "resume" or not self.paused:
                    raise ControlConflict("Agent commands require Agent mode")
                # Resume stays behind a pending stop, so it cannot clear a
                # cancellation before the executor has finished stopping.
                kind = "resume"
            if len(self.pending) >= 6:
                raise ControlConflict("Robot has six commands queued")
            self.pending.append((kind, words))
            self.record("operator", words)
            if pause:
                self.record("state", "Pausing")

    def request_mode(self, mode):
        if mode not in ("agent", "manual"):
            raise ValueError("Unknown control mode")
        with self.lock:
            if mode == self.requested_mode:
                return
            if self.mode != self.requested_mode:
                raise ControlConflict("Control mode is changing")
            self.requested_mode = mode
            self.awaiting_demo_handoff = False
            self.cancel.set()
            self.pending.clear()
            self.record("state", f"Switching to {mode} controls")

    def finish_mode_change(self, mode):
        # Called only by the actuator owner after the old work has unwound.
        with self.lock:
            self.mode = mode
            if not self.pending:
                self.cancel.clear()
            self.record("state", self.idle_status())

    def hold_after_failure(self):
        # The actuator owner could not complete a stop or handoff. Discard
        # queued work and require an explicit resume before another movement.
        with self.lock:
            self.paused = True
            self.requested_mode = self.mode
            self.pending.clear()
            self.cancel.clear()
            self.record("state", "Paused")

    def idle_status(self):
        if self.paused:
            return "Paused"
        if self.mode == "manual":
            return "Manual control"
        return "On station" if self.role == "pidog" else "Standby"

    def resume(self):
        with self.lock:
            self.check_running()
            self.paused = False

    def demo_ready(self, *, arm=False):
        with self.lock:
            return (self.mode == self.requested_mode == "agent" and not self.cancel.is_set()
                    and not self.pending and not self.demo_busy and (arm or not self.awaiting_demo_handoff) and self.status in
                    {"Paused", "Standby", "On station", "Waiting for PiDog"})

    def submit_demo(self, stage):
        with self.lock:
            if stage not in self.demo_stages:
                raise ValueError("This stage is unavailable on this robot")
            if not self.demo_ready():
                raise ControlConflict("Pause the current activity and wait for the robot to park in Agent mode")
            self.pending.append(("demo", stage))
            self.record("operator", "Demo stage requested: " + stage)

    def arm_handoff(self):
        with self.lock:
            if not self.demo_ready(arm=True):
                raise ControlConflict("PiDog is busy. Park PiDog in Agent mode before starting a take.")
            self.handoff_pending = True
            self.awaiting_demo_handoff = True
            self.paused = False
            self.record("state", "On station")
            self.record("action", "PiDog armed for one ROS inspection.")

    def submit_manual(self, action):
        if not isinstance(action, str) or action not in MANUAL_ACTIONS[self.role]:
            raise ValueError(f"Unknown manual action for {self.role}")
        with self.lock:
            if self.mode != "manual" or self.requested_mode != "manual":
                raise ControlConflict("Select Manual mode first")
            if self.paused:
                raise ControlConflict("Resume the robot before moving")
            if self.manual_active or self.pending:
                raise ControlConflict("A manual action is already in progress")
            self.pending.append(("manual", action))
            self.record("operator", "Manual: " + action.replace("_", " "))

    def take(self, *, agent_checkpoint=False):
        with self.lock:
            if self.requested_mode != self.mode:
                if agent_checkpoint:
                    self.check_running()
                return "mode", self.requested_mode
            entry = self.pending.popleft() if self.pending else None
            if entry and entry[0] == "pause":
                self.cancel.clear()
            if entry and entry[0] == "manual":
                self.manual_active = True
            if entry and entry[0] == "demo":
                self.demo_busy = True
            return entry

    def finish_manual(self):
        with self.lock:
            self.manual_active = False
            if not self.cancel.is_set():
                self.record("state", self.idle_status())

    def check_running(self):
        if self.cancel.is_set():
            raise InterruptedError("Operator interrupted the current task")

    def snapshot(self):
        with self.lock:
            return {"role": self.role, "objective": OBJECTIVES[self.role], "status": self.status,
                    "mode": self.mode, "requested_mode": self.requested_mode, "paused": self.paused,
                    "demo_stages": self.demo_stages, "demo_ready": self.demo_ready(),
                    "demo_arm_ready": self.supports_demo_arm and self.demo_ready(arm=True),
                    "manual_busy": self.manual_active or any(kind == "manual" for kind, _ in self.pending),
                    "frames": self.camera.sequence, "camera_ok": self.camera.sequence > 0 and
                    not self.camera.error and time.monotonic()-self.camera.stamp < 2, "events": list(self.events)}


class BoardHandler(CameraRequest):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path == "/state":
            self.send_bytes("application/json", json.dumps(self.server.board.snapshot()).encode())
        else:
            super().do_GET()

    def do_POST(self):
        if self.headers.get("X-Orchard-Command") != "1" or self.headers.get("Origin"):
            self.send_error(403)
            return
        if self.path not in {"/mode", "/manual", "/command", "/demo"}:
            self.send_error(404)
            return
        board = self.server.board
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 1 <= size <= 2048:
                raise ValueError("invalid size")
            data = json.loads(self.rfile.read(size))
            if self.path == "/demo":
                board.submit_demo(data["stage"])
            elif self.path == "/mode":
                board.request_mode(data["mode"])
            elif self.path == "/manual":
                board.submit_manual(data["action"])
            else:
                words = data["text"].strip()
                if not words or len(words) > 320 or not words.isprintable():
                    raise ValueError("Invalid command")
                direct = re.sub(r"[^a-z ]+", "", words.lower()).strip()
                board.submit(words, pause=direct in {"pause","stop","stop now","please stop",
                             "please pause","hold position","stop the patrol"})
        except (ValueError, KeyError, AttributeError, TypeError) as exc:
            body = json.dumps({"accepted": False, "error": str(exc)}).encode()
            self.send_response(409 if isinstance(exc, ControlConflict) else 400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_bytes("application/json", b'{"accepted":true}')


def serve_board(board, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), BoardHandler)
    server.board, server.feed = board, board.camera
    Thread(target=server.serve_forever, daemon=True).start()
    return server
