"""Audio and capture adapters for the multimedia services on QNX images."""

import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from threading import Lock
import wave

from .bus import QnxBus, ROOT

SOUNDS = Path(os.environ.get("PICAR_SOUNDS", ROOT / "sounds"))


def sound_file(name):
    path = Path(name).expanduser()
    if path.is_file():
        return path
    for extension in (".wav", ".aac", ".mp3"):
        path = SOUNDS / f"{name}{extension}"
        if path.is_file():
            return path
    raise FileNotFoundError(f"sound {name!r} was not found in {SOUNDS}")


def tone(path, hz=523):
    """Write a short, original PCM tone with a fade at either end."""
    rate, samples = 16_000, 3_200
    values = (int(6000 * min(1, n / 160, (samples - n) / 160)
                  * math.sin(math.tau * hz * n / rate)) for n in range(samples))
    with wave.open(os.fspath(path), "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(struct.pack(f"<{samples}h", *values))


class Music:
    def __init__(self, bus=None):
        self.bus = QnxBus() if bus is None else bus
        self._lock = Lock()
        self._player = None
        self._temporary = None
        self._speaker = None

    def _close_playback(self):
        if self._player is not None and self._player.poll() is None:
            self._player.terminate()
            try:
                self._player.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._player.kill()
                self._player.wait()
        self._player = None
        if self._temporary:
            self._temporary.cleanup()
            self._temporary = None

    def sound_play_threading(self, path, volume=100):
        volume = float(volume)
        if not 0 <= volume <= 100:
            raise ValueError("volume must be between 0 and 100")
        if self.bus.simulated:
            return None
        with self._lock:
            self._close_playback()
            try:
                path = Path(path).resolve()
                if path.suffix.lower() == ".mp3" or volume != 100:
                    converter = shutil.which("ffmpeg")
                    if not converter:
                        raise OSError("ffmpeg is required for MP3 or software volume. "
                                      "Prepare WAV files on the host or use volume=100.")
                    self._temporary = tempfile.TemporaryDirectory(prefix="picar-audio-")
                    wav = Path(self._temporary.name) / "play.wav"
                    subprocess.run([converter, "-nostdin", "-loglevel", "error",
                                    "-i", str(path), "-af", f"volume={volume / 100}",
                                    str(wav)], check=True, timeout=30)
                    path = wav
                speaker = os.environ.get("PICAR_SPEAKER_GPIO")
                if speaker is not None and self._speaker is None:
                    pin = int(speaker)
                    self.bus.setup(pin, output=True, initial=True)
                    self._speaker = pin
                command = [os.environ.get("PICAR_PLAYER", "mmrplay")]
                device = os.environ.get("PICAR_AUDIO_OUT")
                if device:
                    command.extend(["-a", device])
                self._player = subprocess.Popen([*command, str(path)])
                return self._player
            except BaseException:
                self._close_playback()
                raise

    def sound_play(self, path, volume=100):
        player = self.sound_play_threading(path, volume)
        if player is not None:
            try:
                status = player.wait()
                if status:
                    raise subprocess.CalledProcessError(status, player.args)
            finally:
                with self._lock:
                    if self._player is player:
                        self._close_playback()

    def close(self):
        with self._lock:
            self._close_playback()
            if self._speaker is not None:
                self.bus.write_pin(self._speaker, False)
                self.bus.release(self._speaker)
                self._speaker = None


def record_wav(output, seconds=3):
    """Capture a WAV using the QNX arecord utility."""
    if not 0 < seconds <= 300:
        raise ValueError("recording duration must be between 0 and 300 seconds")
    output = Path(output).resolve()
    command = [os.environ.get("PICAR_RECORDER", "arecord"),
               "-d", str(seconds)]
    device = os.environ.get("PICAR_AUDIO_IN")
    if device:
        command.extend(["-D", device])
    subprocess.run([*command, str(output)], check=True, timeout=seconds + 10)
    with wave.open(os.fspath(output), "rb") as wav:
        if not wav.getnframes():
            raise OSError("the recorder produced an empty WAV file")
    return output


def record_usb_mic(output, seconds=3, *, privileged=False):
    """Capture from the tested USB microphone through QNX's USB driver API."""
    if not 1 <= seconds <= 300 or int(seconds) != seconds:
        raise ValueError("recording duration must be an integer from 1 to 300 seconds")
    output = Path(output).resolve()
    helper = helper_path("PICAR_USB_MIC", "picar-usb-mic")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".picar-mic-") as directory:
        temporary = Path(directory) / "mic.wav"
        command = [helper, str(int(seconds)), str(temporary)]
        if privileged:
            command = ["sudo", "-n", *command]
        subprocess.run(command, check=True, timeout=seconds + 10)
        try:
            with wave.open(os.fspath(temporary), "rb") as wav:
                if wav.getparams()[:4] != (1, 2, 48_000, seconds * 48_000):
                    raise OSError("USB microphone helper produced an unexpected WAV format or duration")
                wav.setpos(wav.getnframes() - 1)
                if len(wav.readframes(1)) != 2:
                    raise OSError("USB microphone WAV is truncated")
        except (wave.Error, EOFError) as exc:
            raise OSError("USB microphone helper produced an invalid WAV") from exc
        os.replace(temporary, output)
    return output


def helper_path(variable, name):
    default = ROOT / name
    if not default.is_file() and (ROOT / "build" / name).is_file():
        default = ROOT / "build" / name
    return os.environ.get(variable, os.fspath(default))


def camera_helper():
    return helper_path("PICAR_CAMERA", "picar-snapshot")


def physical_camera_unit():
    """Select the first registered Pi 5 CSI connector, in QSTI unit order."""
    for unit in (3, 4):
        if Path(f"/dev/sensor/camera{unit}").exists():
            return unit
    raise FileNotFoundError("No CSI camera registered at /dev/sensor/camera3 or camera4")


def snapshot(output, unit=None):
    """Capture one PPM frame from the optional QNX Camera API helper."""
    if unit is None:
        unit = physical_camera_unit()
    output = Path(output).resolve()
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".picar-camera-") as directory:
        temporary = Path(directory) / "snapshot.ppm"
        subprocess.run([camera_helper(), str(unit), str(temporary)], check=True, timeout=15)
        with temporary.open("rb") as frame:
            if frame.read(3) != b"P6\n":
                raise OSError("camera helper did not write a P6 PPM frame")
        os.replace(temporary, output)
    return output
