"""PiCar-X hardware and compatible high-level controls for QNX."""

import os
from pathlib import Path
import platform

from .bus import QnxBus
from .config import Settings
from .hat import GPIO_PINS, RobotHat, Servo, Ultrasonic, bounded
from .motors import Motors, PROFILES


def channels(values, prefix, count, maximum):
    numbers = tuple(int(item.removeprefix(prefix)) if isinstance(item, str) else int(item)
                    for item in values)
    if len(numbers) != count or len(set(numbers)) != count or any(
        not 0 <= number <= maximum for number in numbers
    ):
        raise ValueError(f"expected {count} distinct {prefix} channels up to {maximum}")
    return numbers


def references(values):
    if len(values) != 3:
        raise ValueError("expected three grayscale thresholds")
    return [int(bounded(value, 0, 4095)) for value in values]


class Picarx:
    CONFIG = Path.home() / ".config/picar-x/picar-x.conf"
    DIR_MIN, DIR_MAX = -30, 30
    CAM_PAN_MIN, CAM_PAN_MAX = -90, 90
    CAM_TILT_MIN, CAM_TILT_MAX = -35, 65

    def __init__(self, servo_pins=("P0", "P1", "P2"), motor_pins=None,
                 grayscale_pins=("A0", "A1", "A2"), ultrasonic_pins=("D2", "D3"),
                 config=None, *, bus=None, revision=None):
        if bus is None and platform.system() != "QNX":
            raise OSError("PiCar-X hardware transport requires QNX. Use the SimBus for host tests.")
        self.bus = QnxBus() if bus is None else bus
        self.hat = RobotHat(self.bus)
        self.revision = revision or os.environ.get("PICAR_HAT") or (
            "v5" if self.bus.simulated else None)
        if self.revision is not None and self.revision not in PROFILES:
            raise ValueError("Robot HAT revision must be v4 or v5")
        if motor_pins is not None and (tuple(motor_pins) != ("D4", "D5", "P13", "P12")
                                       or self.revision != "v4"):
            raise ValueError("use the standard motor wiring for the selected Robot HAT")
        self.settings = Settings(config or os.environ.get("PICAR_CONFIG") or self.CONFIG)
        self.dir_cali_val = bounded(self.settings.get("picarx_dir_servo", 0), -90, 90)
        self.cam_pan_cali_val = bounded(self.settings.get("picarx_cam_pan_servo", 0), -90, 90)
        self.cam_tilt_cali_val = bounded(self.settings.get("picarx_cam_tilt_servo", 0), -90, 90)
        self.cali_dir_value = list(self.settings.get("picarx_dir_motor", [1, 1]))
        if len(self.cali_dir_value) != 2 or any(value not in (-1, 1) for value in self.cali_dir_value):
            raise ValueError("picarx_dir_motor must contain two directions, each 1 or -1")
        self.cali_speed_value = [0, 0]
        self.line_reference = references(self.settings.get("line_reference", [1000] * 3))
        self.cliff_reference = references(self.settings.get("cliff_reference", [500] * 3))
        self.cam_pan, self.cam_tilt, self.dir_servo_pin = (
            Servo(self.hat, channel) for channel in channels(servo_pins, "P", 3, 11))
        self.adc_channels = channels(grayscale_pins, "A", 3, 3)
        trigger, echo = (GPIO_PINS[pin] if isinstance(pin, str) else int(pin)
                         for pin in ultrasonic_pins)
        if trigger == echo or {trigger, echo} & {23, 24, 5}:
            raise ValueError("ultrasonic pins must be distinct from each other and HAT motor/reset GPIO")
        self.ultrasonic = Ultrasonic(self.bus, trigger, echo)
        self.motors = Motors(self.hat, self.revision)
        self.dir_current_angle = 0.0
        self._requests = [0.0, 0.0]
        self._closed = False

    def __enter__(self):
        return self

    def __exit__(self, kind, error, traceback):
        try:
            self.close()
        except OSError as stop_error:
            if error is None:
                raise
            error.add_note(f"PiCar cleanup also failed: {stop_error}")

    def _require_open(self):
        if self._closed:
            raise RuntimeError("PiCar-X is closed")

    def _apply(self, left, right):
        with self.bus.lock:
            self._require_open()
            requests = [bounded(left, -100, 100), bounded(right, -100, 100)]
            adjusted = []
            for index, value in enumerate(requests):
                duty = max(0, abs(value) - self.cali_speed_value[index])
                direction = self.cali_dir_value[index] * (1 if value >= 0 else -1)
                adjusted.append(duty * direction)
            self.motors.command(*adjusted)
            self._requests = requests

    def set_motor_speed(self, motor, speed):
        if motor not in (1, 2):
            raise ValueError("motor must be 1 (left) or 2 (right)")
        with self.bus.lock:
            steps = self._requests.copy()
            steps[motor - 1] = speed
            self._apply(*steps)

    def set_power(self, speed):
        self._apply(speed, speed)

    def drive(self, speed):
        """Positive drives forward. Reduce the inside wheel for steering."""
        with self.bus.lock:
            speed = bounded(speed, -100, 100)
            scale = 1 - abs(self.dir_current_angle) / 100
            left, right = speed, -speed
            if self.dir_current_angle > 0:
                right *= scale
            elif self.dir_current_angle < 0:
                left *= scale
            self._apply(left, right)

    def forward(self, speed):
        self.drive(speed)

    def backward(self, speed):
        self.drive(-float(speed))

    def stop(self, *, force=False):
        with self.bus.lock:
            self._requests = [0.0, 0.0]
            self.motors.stop(force=force)

    def set_dir_servo_angle(self, value):
        angle = bounded(value, self.DIR_MIN, self.DIR_MAX)
        with self.bus.lock:
            self._require_open()
            self.dir_servo_pin.angle(angle + self.dir_cali_val)
            self.dir_current_angle = angle

    def set_cam_pan_angle(self, value):
        with self.bus.lock:
            self._require_open()
            self.cam_pan.angle(self.cam_pan_cali_val - bounded(value, self.CAM_PAN_MIN, self.CAM_PAN_MAX))

    def set_cam_tilt_angle(self, value):
        with self.bus.lock:
            self._require_open()
            self.cam_tilt.angle(self.cam_tilt_cali_val - bounded(value, self.CAM_TILT_MIN, self.CAM_TILT_MAX))

    def _calibrate_servo(self, key, attr, servo, value):
        value = bounded(value, -90, 90)
        with self.bus.lock:
            self._require_open()
            servo.angle(value)
            self.settings.set(key, value)
            setattr(self, attr, value)

    def dir_servo_calibrate(self, value):
        self._calibrate_servo("picarx_dir_servo", "dir_cali_val", self.dir_servo_pin, value)
        self.dir_current_angle = 0

    def cam_pan_servo_calibrate(self, value):
        self._calibrate_servo("picarx_cam_pan_servo", "cam_pan_cali_val", self.cam_pan, value)

    def cam_tilt_servo_calibrate(self, value):
        self._calibrate_servo("picarx_cam_tilt_servo", "cam_tilt_cali_val", self.cam_tilt, value)

    def motor_direction_calibrate(self, motor, value):
        if motor not in (1, 2) or value not in (-1, 1):
            raise ValueError("use motor 1 or 2 and direction 1 or -1")
        with self.bus.lock:
            self.stop()
            values = self.cali_dir_value.copy()
            values[motor - 1] = value
            self.settings.set("picarx_dir_motor", values)
            self.cali_dir_value = values

    def motor_speed_calibration(self, value):
        value = bounded(value, -100, 100)
        with self.bus.lock:
            self.cali_speed_value = [max(0, value), max(0, -value)]

    def get_grayscale_data(self):
        with self.bus.lock:
            self._require_open()
            return [self.hat.adc(channel) for channel in self.adc_channels]

    def get_line_status(self, values):
        return [int(value >= limit) for value, limit in zip(references(values), self.line_reference)]

    def get_cliff_status(self, values):
        return any(value <= limit for value, limit in zip(references(values), self.cliff_reference))

    def set_line_reference(self, value):
        limit = references(value)
        self.settings.set("line_reference", limit)
        self.line_reference = limit

    set_grayscale_reference = set_line_reference

    def set_cliff_reference(self, value):
        limit = references(value)
        self.settings.set("cliff_reference", limit)
        self.cliff_reference = limit

    def get_distance(self):
        return self.ultrasonic.read()

    def get_battery_voltage(self):
        return self.hat.battery_voltage()

    def reset(self):
        self.stop()
        self.set_dir_servo_angle(0)
        self.set_cam_pan_angle(0)
        self.set_cam_tilt_angle(0)

    def close(self):
        with self.bus.lock:
            if self._closed:
                return
            self._closed = True
            try:
                self.motors.close()
            finally:
                try:
                    self.ultrasonic.close()
                finally:
                    self.bus.close()
