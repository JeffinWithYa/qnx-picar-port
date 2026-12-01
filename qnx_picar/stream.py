"""Serve JPEGs from one QNX Sensor Framework viewfinder session."""

import ctypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import subprocess
from threading import Condition, Thread

from .media import camera_helper, physical_camera_unit

PAGE = b"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PiCar-X camera</title>
<style>
body { margin: 1.5rem auto; padding: 0 1rem; max-width: 75rem;
       font: 1rem system-ui, sans-serif; background: #171b22; color: #f2f4f8; }
h1 { font-size: 1.4rem; } a { color: #95d8fd; } img { display: block; max-width: 100%; height: auto; }
</style>
<h1>PiCar-X camera</h1>
<p><a href="/snapshot.jpg">Open the latest frame</a></p>
<img src="/stream.mjpg" alt="Live PiCar-X camera feed">
</html>
"""


def read_frame(pipe):
    magic = pipe.readline(16)
    if magic == b"":
        raise EOFError("QNX camera viewfinder closed its frame pipe")
    if magic != b"P6\n":
        raise ValueError("invalid PPM frame header from the QNX camera helper")
    width, height = map(int, pipe.readline(32).split())
    if not (0 < width <= 8192 and 0 < height <= 8192) or pipe.readline(8) != b"255\n":
        raise ValueError("unsupported dimensions or sample depth from the camera helper")
    size = width * height * 3
    pixels = pipe.read(size)
    if len(pixels) != size:
        raise EOFError("incomplete frame from the QNX camera helper")
    return width, height, pixels


class JpegEncoder:
    def __init__(self):
        name = os.environ.get("PICAR_JPEG_LIB", "libturbojpeg.so.0")
        self.library = ctypes.CDLL(name)
        self.library.tjInitCompress.argtypes = ()
        self.library.tjInitCompress.restype = ctypes.c_void_p
        self.library.tjCompress2.argtypes = (
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_ulong),
            ctypes.c_int, ctypes.c_int, ctypes.c_int,
        )
        self.library.tjCompress2.restype = ctypes.c_int
        self.library.tjFree.argtypes = (ctypes.c_void_p,)
        self.library.tjFree.restype = None
        self.library.tjDestroy.argtypes = (ctypes.c_void_p,)
        self.library.tjDestroy.restype = ctypes.c_int
        self.handle = self.library.tjInitCompress()
        if not self.handle:
            raise OSError("TurboJPEG could not create a compressor")

    def encode(self, width, height, pixels):
        output = ctypes.c_void_p()
        size = ctypes.c_ulong()
        rgb, yuv420, quality = 0, 2, 80
        try:
            status = self.library.tjCompress2(self.handle, pixels, width, 0, height, rgb,
                                              ctypes.byref(output), ctypes.byref(size),
                                              yuv420, quality, 0)
            if status:
                raise OSError("TurboJPEG could not encode the camera frame")
            return ctypes.string_at(output, size.value)
        finally:
            if output:
                self.library.tjFree(output)

    def close(self):
        self.library.tjDestroy(self.handle)


class FrameFeed:
    def __init__(self):
        self.condition = Condition()
        self.sequence = 0
        self.jpeg = None
        self.error = None

    def consume(self, pipe, encoder):
        try:
            while True:
                jpeg = encoder.encode(*read_frame(pipe))
                with self.condition:
                    self.sequence += 1
                    self.jpeg = jpeg
                    self.condition.notify_all()
        except (EOFError, OSError, ValueError) as exc:
            with self.condition:
                self.error = exc
                self.condition.notify_all()

    def wait(self, previous):
        with self.condition:
            ready = self.condition.wait_for(
                lambda: self.sequence != previous or self.error, timeout=7)
            if self.error:
                raise RuntimeError(str(self.error)) from self.error
            if not ready:
                raise TimeoutError("timed out waiting for a camera frame")
            return self.sequence, self.jpeg


class CameraRequest(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(7)
        super().setup()

    def send_bytes(self, content_type, data):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            if self.path == "/":
                self.send_bytes("text/html; charset=utf-8", PAGE)
            elif self.path == "/snapshot.jpg":
                _, jpeg = self.server.feed.wait(0)
                self.send_bytes("image/jpeg", jpeg)
            elif self.path == "/stream.mjpg":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                sequence = 0
                while True:
                    sequence, jpeg = self.server.feed.wait(sequence)
                    self.wfile.write(
                        f"--frame\r\nContent-Type: image/jpeg\r\n"
                        f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii"))
                    self.wfile.write(jpeg)
                    self.wfile.write(b"\r\n")
            else:
                self.send_error(404)
        except (OSError, RuntimeError):
            self.close_connection = True


def serve(unit, bind="127.0.0.1", port=8080):
    if unit is None:
        unit = physical_camera_unit()
    encoder = JpegEncoder()
    try:
        with subprocess.Popen([camera_helper(), str(unit), "-"], stdout=subprocess.PIPE) as process:
            feed = FrameFeed()
            reader = Thread(target=feed.consume, args=(process.stdout, encoder), daemon=True)
            reader.start()
            try:
                feed.wait(0)
                with ThreadingHTTPServer((bind, port), CameraRequest) as server:
                    server.feed = feed
                    server.timeout = 0.5
                    print(f"PiCar-X camera at http://{bind}:{server.server_port}/", flush=True)
                    while not feed.error:
                        server.handle_request()
                    raise RuntimeError(str(feed.error)) from feed.error
            finally:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                reader.join()
    finally:
        encoder.close()
