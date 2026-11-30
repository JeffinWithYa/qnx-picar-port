"""Robot HAT PWM, ADC and PiCar-X ultrasonic protocols."""

import errno
from math import isfinite
import os
from time import monotonic, sleep

HAT_ADDRESSES = (0x14, 0x15, 0x16)
PWM_PERIOD = 4095
PWM_CLOCK = 72_000_000
GPIO_PINS = {"D0": 17, "D1": 4, "D2": 27, "D3": 22, "D4": 23, "D5": 24}


def bounded(value, low, high):
    value = float(value)
    if not isfinite(value):
        raise ValueError("expected a finite number")
    return max(low, min(high, value))


def servo_ticks(angle):
    angle = bounded(angle, -90, 90)
    pulse_us = 500 + (angle + 90) * 2000 / 180
    return int(pulse_us * PWM_PERIOD / 20_000)


class RobotHat:
    def __init__(self, bus, address=None):
        self.bus = bus
        self._address = None
        requested = os.environ.get("PICAR_HAT_ADDRESS")
        self._candidate = address if address is not None else (int(requested, 0) if requested else None)
        self._timers = {}

    @property
    def address(self):
        with self.bus.lock:
            if self._address is not None:
                return self._address
            candidates = HAT_ADDRESSES if self._candidate is None else (self._candidate,)
            for address in candidates:
                try:
                    self.bus.send(address, b"\x00")
                except OSError as exc:
                    if exc.errno not in (errno.EIO, errno.ENXIO, errno.ENODEV,
                                         getattr(errno, "EREMOTEIO", errno.EIO)):
                        raise
                else:
                    self._address = address
                    return address
        raise OSError(errno.ENXIO, "Robot HAT did not respond at the selected I²C address")

    def write_word(self, register, value):
        frame = bytes([register]) + value.to_bytes(2, "big")
        self.bus.send(self.address, frame)

    def timer(self, channel, hz):
        if not 0 <= channel <= 15:
            raise ValueError("PiCar-X uses PWM channels P0 to P15")
        timer = channel // 4
        with self.bus.lock:
            frequency = self._timers.get(timer)
            if frequency is not None:
                if frequency != hz:
                    raise ValueError(f"PWM timer {timer} already runs at {frequency} Hz")
                return
            prescaler = round(PWM_CLOCK / ((PWM_PERIOD + 1) * hz)) - 1
            self.write_word(0x44 + timer, PWM_PERIOD)
            self.write_word(0x40 + timer, prescaler)
            self._timers[timer] = hz

    def pwm(self, channel, ticks):
        if not 0 <= channel <= 15 or not 0 <= ticks <= PWM_PERIOD:
            raise ValueError("invalid PiCar-X PWM channel or duty")
        self.write_word(0x20 + channel, ticks)

    def adc(self, channel):
        if channel not in range(5):
            raise ValueError("Robot HAT ADC channel must be A0 to A4")
        with self.bus.lock:
            address = self.address
            self.bus.send(address, bytes((0x17 - channel, 0, 0)))
            high = self.bus.receive(address, 1)[0]
            low = self.bus.receive(address, 1)[0]
        counts = (high << 8) | low
        if counts > 4095:
            raise OSError(errno.EIO, f"invalid 12-bit value from Robot HAT ADC A{channel}: {counts}")
        return counts

    def battery_voltage(self):
        return self.adc(4) * 9.9 / 4095


class Servo:
    def __init__(self, hat, channel):
        self.hat = hat
        self.channel = channel

    def angle(self, degrees):
        ticks = servo_ticks(degrees)
        with self.hat.bus.lock:
            self.hat.timer(self.channel, 50)
            self.hat.pwm(self.channel, ticks)


def measure_echo(bus, trigger, echo, timeout, *, clock=monotonic, pause=sleep):
    """Measure one ultrasonic pulse, returning -1 cm on timeout."""
    deadline = clock() + timeout
    while bus.read_pin(echo):
        if clock() >= deadline:
            return -1.0
    bus.write_pin(trigger, True)
    try:
        started = clock()
        while clock() - started < 0.000010:
            pass
    finally:
        bus.write_pin(trigger, False)
    deadline = clock() + timeout
    while not bus.read_pin(echo):
        if clock() >= deadline:
            return -1.0
        pause(0)
    started = clock()
    while bus.read_pin(echo):
        if clock() - started >= timeout:
            return -1.0
    return (clock() - started) * 17_150


class Ultrasonic:
    def __init__(self, bus, trigger=27, echo=22):
        self.bus, self.trigger, self.echo = bus, trigger, echo
        self._setup = False
        self._ready_at = 0

    def read(self):
        if self.bus.simulated:
            return self.bus.distance_cm
        if not self._setup:
            self.bus.setup(self.trigger, output=True)
            try:
                self.bus.setup(self.echo, pull_down=True)
            except BaseException:
                self.bus.release(self.trigger)
                raise
            self._setup = True
        sleep(max(0, self._ready_at - monotonic()))
        try:
            return measure_echo(self.bus, self.trigger, self.echo, 0.020)
        finally:
            self._ready_at = monotonic() + 0.060

    def close(self):
        if self._setup:
            try:
                self.bus.release(self.trigger)
            finally:
                self.bus.release(self.echo)
            self._setup = False
