"""QNX I²C resource-manager client and Raspberry Pi GPIO adapter."""

import ctypes
import errno
from importlib import import_module
import os
from pathlib import Path
from threading import RLock

ROOT = Path(__file__).resolve().parent.parent
BYTE_PTR = ctypes.POINTER(ctypes.c_uint8)
SIGNATURES = {
    "i2c_speed": (ctypes.c_int, ctypes.c_uint),
    "i2c_send": (ctypes.c_int, ctypes.c_uint, BYTE_PTR, ctypes.c_uint),
    "i2c_recv": (ctypes.c_int, ctypes.c_uint, BYTE_PTR, ctypes.c_uint),
    "i2c_read_register": (
        ctypes.c_int, ctypes.c_uint, ctypes.c_uint8, BYTE_PTR, ctypes.c_uint
    ),
}


class QnxBus:
    simulated = False

    def __init__(self, i2c=None, library=None):
        defaults = (ROOT / "libpicar-qnx.so", ROOT / "build/libpicar-qnx.so")
        self.library = Path(library or os.environ.get("PICAR_NATIVE_LIB")
                            or next((item for item in defaults if item.is_file()), defaults[0]))
        self.i2c_path = i2c or os.environ.get("PICAR_I2C", "/dev/i2c1")
        self.lock = RLock()
        self._fd = None
        self._lib = None
        self._gpio = None

    @property
    def gpio(self):
        if self._gpio is None:
            try:
                gpio = import_module("rpi_gpio")
            except ImportError as exc:
                raise OSError(errno.ENOSYS, "the QNX image needs the rpi_gpio Python module") from exc
            gpio.setmode(gpio.BCM)
            self._gpio = gpio
        return self._gpio

    def _call(self, name, *args):
        if self._lib is None:
            library = ctypes.CDLL(str(self.library))
            for operation, argtypes in SIGNATURES.items():
                function = getattr(library, f"picar_{operation}")
                function.argtypes = argtypes
                function.restype = ctypes.c_int
            self._lib = library
        status = getattr(self._lib, f"picar_{name}")(*args)
        if status:
            raise OSError(status, f"{name}: {os.strerror(status)}")

    def _open_i2c(self):
        if self._fd is None:
            fd = os.open(self.i2c_path, os.O_RDWR)
            try:
                self._call("i2c_speed", fd, 100_000)
            except BaseException:
                os.close(fd)
                raise
            self._fd = fd
        return self._fd

    @staticmethod
    def _validate(address, size):
        if not 0 <= address <= 0x7f or not 1 <= size <= 256:
            raise ValueError("expected a 7-bit I²C address and 1 to 256 bytes")

    def send(self, address, data):
        self._validate(address, len(data))
        payload = (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
        with self.lock:
            self._call("i2c_send", self._open_i2c(), address, payload, len(data))

    def receive(self, address, size, register=None):
        self._validate(address, size)
        data = (ctypes.c_uint8 * size)()
        with self.lock:
            fd = self._open_i2c()
            if register is None:
                self._call("i2c_recv", fd, address, data, size)
            else:
                if not 0 <= register <= 255:
                    raise ValueError("register must be a byte")
                self._call("i2c_read_register", fd, address, register, data, size)
        return bytes(data)

    def setup(self, pin, *, output=False, pull_down=False, initial=False):
        with self.lock:
            gpio = self.gpio
            if output:
                gpio.setup(pin, gpio.OUT)
                gpio.output(pin, gpio.HIGH if initial else gpio.LOW)
            else:
                gpio.setup(pin, gpio.IN, gpio.PUD_DOWN if pull_down else gpio.PUD_OFF)

    def read_pin(self, pin):
        return bool(self.gpio.input(pin))

    def write_pin(self, pin, value):
        self.gpio.output(pin, self.gpio.HIGH if value else self.gpio.LOW)

    def release(self, pin):
        # Per-pin cleanup on the QSTI closes the shared GPIO resource-manager FD.
        self.setup(pin)

    def close(self):
        with self.lock:
            if self._fd is not None:
                os.close(self._fd)
                self._fd = None
