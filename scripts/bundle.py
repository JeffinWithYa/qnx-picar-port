"""Assemble the PiCar-X runtime and its selected hardware helpers for deployment."""

import argparse
import os
from pathlib import Path
from shutil import copy2, copytree, ignore_patterns
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def deployment_mode(entry):
    if entry.name in ("picar-qnx/picar-native", "picar-qnx/picar-snapshot", "picar-qnx/picar-usb-mic"):
        entry.mode = 0o755
    return entry


def bundle(output, native=None, camera=None, archive=None, usb_mic=None, controller=None,
           camera_plugin=None):
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".picar-bundle-", dir=output.parent) as directory:
        staged = Path(directory) / "picar-qnx"
        staged.mkdir()
        for package in ("picarx", "qnx_picar"):
            copytree(ROOT / package, staged / package, ignore=ignore_patterns("__pycache__"))
        lab = staged / "lab"
        lab.mkdir()
        for script in ("agent_mission.py", "voice_mission.py", "mission_vision.py", "pidog_survey.py",
                       "stage_demo.py", "stage_peer.py", "stage_voice.py", "stage_vision.py", "vision_agent.py",
                       "orchard_patrol.py", "orchard_circle.py", "orchard_station.py", "orchard_console.py", "orchard_node.py",
                       "orchard_dashboard.py", "orchard_connect.py", "orchard_picar.py", "orchard_camera.py", "finish_test.py",
                       "fault_demo.py"):
            copy2(ROOT / "lab" / script, lab)
        copytree(ROOT / "ros2", staged / "ros2")
        copytree(ROOT / "lab/orchard_web", lab / "orchard_web")
        copy2(ROOT / "LICENSE", staged / "LICENSE")
        if native:
            copy2(native, staged / "libpicar-qnx.so")
        if camera_plugin:
            copy2(camera_plugin, staged / "libov5647_external_camera.so")
            copy2(ROOT / "scripts/configure_ov5647.py", staged / "configure_ov5647.py")
            copy2(ROOT / "config/rpi5_algorithm_ov5647.json", staged / "rpi5_algorithm_ov5647.json")
            copytree(ROOT / "LICENSES", staged / "LICENSES")
        for source, name in ((controller, "picar-native"), (camera, "picar-snapshot"),
                             (usb_mic, "picar-usb-mic")):
            if source:
                helper = staged / name
                copy2(source, helper)
                helper.chmod(0o755)
        staged.rename(output)
    if archive:
        archive = archive.resolve()
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".picar-bundle-", dir=archive.parent,
                                         delete=False) as temporary:
            staged_archive = Path(temporary.name)
        try:
            with tarfile.open(staged_archive, "w") as file:
                file.add(output, arcname="picar-qnx", filter=deployment_mode)
            os.replace(staged_archive, archive)
        finally:
            staged_archive.unlink(missing_ok=True)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path)
    parser.add_argument("--camera", type=Path)
    parser.add_argument("--camera-plugin", type=Path,
                        help="include the OV5647 Sensor Framework plugin and its license")
    parser.add_argument("--usb-mic", type=Path)
    parser.add_argument("--controller", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/picar-qnx")
    args = parser.parse_args()
    print(bundle(**vars(args)))
