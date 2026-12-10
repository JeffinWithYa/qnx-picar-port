"""Run one distance-based walking plan toward the stationary wooden exhibit."""

import math
import time

from lab.orchard_patrol import emit, time_left
from lab.orchard_station import Inspection


STANDOFF_CM = 10
FINISH_TOLERANCE_CM = 2
MAX_RANGE_CM = 150
GAIT_CM = 10  # Approximate displacement of a full forward gait on the demo floor.
WALK_SPEED = 97


def _finite_number(value):
    return type(value) is int or (isinstance(value, float) and math.isfinite(value))


class _DemoTiltLog:
    def __init__(self, limit):
        self.limit = limit
        self.started = time.monotonic()
        self.samples = self.over_limit = self.missing = 0
        self.peaks = {}

    def record(self, pitch, roll):
        readings = {"pitch": pitch, "roll": roll}
        finite = {axis: value for axis, value in readings.items() if _finite_number(value)}
        for axis, value in finite.items():
            if axis not in self.peaks or abs(value) > abs(self.peaks[axis]):
                self.peaks[axis] = value
        self.samples += 1
        angles = ", ".join(f"{axis} {value:.1f}°" if axis in finite else f"{axis} unavailable"
                           for axis, value in readings.items())
        # Keep every sample in node.log. The dashboard has a small event history.
        print(f"IMU_SAMPLE,{time.monotonic() - self.started:.3f},"
              f"{finite.get('pitch', '')},{finite.get('roll', '')}", flush=True)
        if len(finite) < 2:
            self.missing += 1
            if self.missing == 1:
                emit("imu", f"IMU reading incomplete: {angles}.")
        if any(abs(value) > self.limit for value in finite.values()):
            self.over_limit += 1
            if self.over_limit == 1:
                emit("imu", f"IMU exceeded {self.limit:g}°: {angles}. Demo travel continues.")

    def finish(self):
        peaks = ", ".join(f"peak {axis} {self.peaks[axis]:.1f}°" if axis in self.peaks
                          else f"peak {axis} unavailable" for axis in ("pitch", "roll"))
        emit("imu", f"Travel IMU: {peaks}. {self.samples} samples, {self.over_limit} over "
             f"{self.limit:g}°, {self.missing} incomplete.")


def _gait_frames(dog, full_cycles, remainder_cm):
    from pidog.walk import Walk

    def cycle(distance_cm):
        class LowWalk(Walk):
            LEG_STEP_HEIGHT = 8  # millimetres of foot lift on the level demo floor
            LEG_STEP_WIDTH = Walk.LEG_STEP_WIDTH * distance_cm / GAIT_CM

        gait = LowWalk(Walk.FORWARD, Walk.STRAIGHT)
        return [dog.legs_angle_calculation(coords) for coords in gait.get_coords()]

    frames = cycle(GAIT_CM) * full_cycles if full_cycles else []
    if remainder_cm:
        frames.extend(cycle(remainder_cm))
    return frames


def travel_forward(body, distance_cm, start_cm, deadline, *, log_tilt_only=False):
    """Execute one estimated gait plan from the initial standing sonar range."""
    if (not _finite_number(start_cm) or not STANDOFF_CM <= start_cm <= MAX_RANGE_CM
            or not _finite_number(distance_cm) or distance_cm != round(start_cm - STANDOFF_CM, 1)):
        return Inspection(f"Held before moving. Requested {distance_cm} cm from a standing echo of {start_cm} cm. "
                          f"Travel requires a {STANDOFF_CM} cm target gap and a starting echo up to {MAX_RANGE_CM} cm.")

    dog = body.dog
    tilt_log = _DemoTiltLog(body.tilt_limit) if log_tilt_only else None

    def check_motion():
        time_left(deadline)
        touch = body._touch()
        if touch:
            raise InterruptedError(f"Touch detected on the {touch}")
        pitch, roll = getattr(dog, "pitch", None), getattr(dog, "roll", None)
        if tilt_log is not None:
            tilt_log.record(pitch, roll)
        elif any(not _finite_number(angle) or abs(angle) > body.tilt_limit for angle in (pitch, roll)):
            raise InterruptedError(f"Body tilt (pitch {pitch}, roll {roll}, limit {body.tilt_limit} degrees)")

    try:
        check_motion()
        if distance_cm > FINISH_TOLERANCE_CM:
            cycles, remainder_cm = divmod(distance_cm, GAIT_CM)
            cycles = int(cycles)
            extra = f" and one {remainder_cm:.1f} cm partial gait" if remainder_cm else ""
            emit("action", f"Standing sonar {start_cm:.1f} cm. Requested {distance_cm:.1f} cm. "
                 f"Planning {cycles} full gaits{extra} at speed {WALK_SPEED}.")
            frames = _gait_frames(dog, cycles, remainder_cm)
            check_motion()
            try:
                dog.legs_move(frames, immediately=False, speed=WALK_SPEED)
                while not dog.is_legs_done():
                    check_motion()
                    time.sleep(.05)
            except BaseException:
                dog.legs_stop()
                raise
            finished = f"Completed the gait plan for {distance_cm:.1f} cm of estimated travel."
        else:
            finished = f"Starting gap {start_cm:.1f} cm is within the finish tolerance. No walking gait issued."

        check_motion()
        # One standing echo for the operator. It never extends or restarts the walk.
        try:
            final = body._distance()
        except OSError:
            final = None
        echo = (f"Final standing sonar {final:.1f} cm." if _finite_number(final) and final > 0
                else "Final standing sonar unavailable.")
        emit("result", f"{finished} {echo}")
        check_motion()
        body.set_posture("sit")
        check_motion()
        howl = body.trick("howl")
        return Inspection(f"{finished} {echo} {howl}", arrived=True)
    except (InterruptedError, TimeoutError) as error:
        return Inspection(f"Held. {error}. Requested {distance_cm:.1f} cm from {start_cm:.1f} cm. "
                          "Actual travel was not measured.")
    finally:
        if tilt_log is not None:
            tilt_log.finish()
