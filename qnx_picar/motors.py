"""Drive the V4 GPIO/PWM and V5 dual-PWM Robot HAT motor interfaces."""

from dataclasses import dataclass
from pathlib import Path
import re
from time import sleep

from .hat import PWM_PERIOD, bounded


SPEED_FILE = Path("/data/picar-x/speed-percent")


def read_speed_percent():
    try:
        with SPEED_FILE.open("rb") as stream:
            value = stream.read(8)
    except FileNotFoundError:
        return 100
    if not re.fullmatch(rb"[0-9]{1,3}(?:\r?\n)?", value) or int(value) > 100:
        raise ValueError(f"invalid motor speed limit in {SPEED_FILE} (expected 0..100)")
    return int(value)


@dataclass(frozen=True)
class MotorProfile:
    channels: tuple
    directions: tuple
    frequency: int


PROFILES = {
    "v4": MotorProfile(((13,), (12,)), (23, 24), 1758),
    "v5": MotorProfile(((12, 13), (14, 15)), (), 100),
}


class Motors:
    def __init__(self, hat, revision):
        self.hat = hat
        self.profile = PROFILES.get(revision)
        self.commanded = (0.0, 0.0)
        self._armed = False
        self._faulted = False
        self._speed_percent = None
        self._pins = []

    def _require_profile(self):
        if self.profile is None:
            raise ValueError("select your Robot HAT motor wiring with PICAR_HAT=v4 or PICAR_HAT=v5")

    def _zero(self):
        # Attempt every inactive output even if an earlier I²C write failed.
        first = None
        for pair in self.profile.channels:
            for channel in pair:
                try:
                    self.hat.pwm(channel, 0)
                except OSError as exc:
                    first = first or exc
        self.commanded = (0.0, 0.0)
        if first is not None:
            raise first

    def _arm(self):
        self._armed = True
        self._zero()
        self.hat.timer(self.profile.channels[0][0], self.profile.frequency)
        for pin in self.profile.directions:
            self.hat.bus.setup(pin, output=True)
            self._pins.append(pin)

    def _write(self, motor, speed):
        ticks = int(abs(speed) * PWM_PERIOD / 100)
        channels = self.profile.channels[motor]
        if self.profile.directions:
            if speed:
                self.hat.bus.write_pin(self.profile.directions[motor], speed < 0)
            self.hat.pwm(channels[0], ticks)
        else:
            active, inactive = channels if speed >= 0 else channels[::-1]
            self.hat.pwm(inactive, 0)
            self.hat.pwm(active, ticks)

    def command(self, left, right):
        target = (bounded(left, -100, 100), bounded(right, -100, 100))
        with self.hat.bus.lock:
            self._require_profile()
            if self._faulted:
                raise OSError("motor controller faulted. Stop and check the bus before retrying.")
            if any(target):
                if self._speed_percent is None:
                    self._speed_percent = read_speed_percent()
                target = tuple(speed * self._speed_percent / 100 for speed in target)
            try:
                if not self._armed:
                    self._arm()
                if any(previous * following < 0 for previous, following
                       in zip(self.commanded, target)):
                    self._zero()
                    sleep(0.02)
                for motor, speed in enumerate(target):
                    self._write(motor, speed)
                self.commanded = target
            except BaseException as exc:
                self._faulted = True
                try:
                    self._zero()
                except OSError as stop_error:
                    exc.add_note(f"Motor stop also failed: {stop_error}")
                raise

    def stop(self, *, force=False):
        with self.hat.bus.lock:
            self._speed_percent = None
            if self._armed or force:
                self._require_profile()
                self._zero()

    def close(self):
        try:
            self.stop()
        finally:
            for pin in self._pins:
                self.hat.bus.release(pin)
            self._pins.clear()
            self._armed = False
