"""Check the license and attribution accompanying binary sensor plugins."""

import tarfile
import tempfile
import unittest
from pathlib import Path

from scripts.bundle import ROOT, bundle


class CameraBundleTest(unittest.TestCase):
    def test_optional_plugin_and_licenses_ship_together(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            plugin = work / "camera.so"
            plugin.write_bytes(b"test plugin")
            archive = work / "robot.tar"
            bundle(work / "with-camera", camera_plugin=plugin, archive=archive)
            with tarfile.open(archive) as files:
                self.assertEqual(files.extractfile("picar-qnx/libov5647_external_camera.so").read(),
                                 plugin.read_bytes())
                self.assertEqual(files.extractfile("picar-qnx/configure_ov5647.py").read(),
                                 (ROOT / "scripts/configure_ov5647.py").read_bytes())
                self.assertEqual(files.extractfile("picar-qnx/rpi5_algorithm_ov5647.json").read(),
                                 (ROOT / "config/rpi5_algorithm_ov5647.json").read_bytes())
                for name in ("LICENSE", "LICENSES/Apache-2.0.txt", "LICENSES/BSD-2-Clause.txt",
                             "LICENSES/OV5647-NOTICE.txt"):
                    self.assertEqual(files.extractfile(f"picar-qnx/{name}").read(),
                                     (ROOT / name).read_bytes())
            basic = bundle(work / "without-camera")
            self.assertFalse((basic / "libov5647_external_camera.so").exists())
