"""Simulate the shared bus and capture the exact writes sent to the HAT."""

from collections import deque
import errno
from threading import RLock


class SimBus:
    simulated = True

    def __init__(self, address=0x14):
        self.address = address
        self.lock = RLock()
        self.adc_counts = [2550, 780, 2570, 1700, 3200]
        self.distance_cm = 42.0
        self.trace = deque(maxlen=4096)
        self.pins = {}
        self._reply = deque()

    def send(self, address, data):
        with self.lock:
            self.trace.append(("send", address, bytes(data)))
            if address != self.address:
                raise OSError(errno.ENXIO, "simulated I²C NACK")
            if len(data) == 3 and data[0] in range(0x13, 0x18):
                self._reply = deque(self.adc_counts[0x17 - data[0]].to_bytes(2, "big"))

    def receive(self, address, size, register=None):
        with self.lock:
            self.trace.append(("recv", address, size, register))
            if address != self.address or register is not None or size > len(self._reply):
                raise OSError(errno.EIO, "unexpected simulated I²C read")
            return bytes(self._reply.popleft() for _ in range(size))

    def setup(self, pin, *, output=False, pull_down=False, initial=False):
        self.trace.append(("gpio-setup", pin, output, pull_down, initial))
        self.pins[pin] = bool(initial)

    def read_pin(self, pin):
        return self.pins[pin]

    def write_pin(self, pin, value):
        self.pins[pin] = bool(value)
        self.trace.append(("gpio-write", pin, bool(value)))

    def release(self, pin):
        self.trace.append(("gpio-release", pin))
        self.pins.pop(pin, None)

    def close(self):
        self.pins.clear()
