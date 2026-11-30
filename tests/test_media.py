from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from qnx_picar.media import record_usb_mic
from qnx_picar.stream import read_frame


class MediaTests(unittest.TestCase):
    def test_camera_pipe_reads_consecutive_frames_without_decoding_pixels(self):
        first = b"\x00\x0a\xff"
        second = b"\xff\x00\x00"
        pipe = BytesIO(b"P6\n1 1\n255\n" + first + b"P6\n1 1\n255\n" + second)
        self.assertEqual(read_frame(pipe), (1, 1, first))
        self.assertEqual(read_frame(pipe), (1, 1, second))
        with self.assertRaises(EOFError):
            read_frame(pipe)
        with self.assertRaises(EOFError):
            read_frame(BytesIO(b"P6\n1 1\n255\n\x00"))

    def test_usb_capture_validates_wav_before_replacing_output(self):
        def recorder(command, **_):
            with wave.open(command[-1], "wb") as output:
                output.setparams((1, 2, 48_000, 0, "NONE", "not compressed"))
                output.writeframes(b"\x10\x00" * 48_000)

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "recording.wav"
            with patch("qnx_picar.media.subprocess.run", side_effect=recorder):
                self.assertEqual(record_usb_mic(target, 1), target.resolve())
            original = target.read_bytes()

            def broken_recorder(command, **_):
                Path(command[-1]).write_bytes(original[:-2])

            with patch("qnx_picar.media.subprocess.run", side_effect=broken_recorder):
                with self.assertRaisesRegex(OSError, "truncated"):
                    record_usb_mic(target, 1)
            self.assertEqual(target.read_bytes(), original)
