"""Assemble the independent MIT-licensed PiCar-X runtime for deployment."""

import argparse
import os
from pathlib import Path
from shutil import copy2, copytree, ignore_patterns
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def deployment_mode(entry):
    if entry.name in ("picar-qnx/picar-snapshot", "picar-qnx/picar-usb-mic"):
        entry.mode = 0o755
    return entry


def bundle(output, native=None, camera=None, archive=None, usb_mic=None):
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".picar-bundle-", dir=output.parent) as directory:
        staged = Path(directory) / "picar-qnx"
        staged.mkdir()
        for package in ("picarx", "qnx_picar"):
            copytree(ROOT / package, staged / package, ignore=ignore_patterns("__pycache__"))
        copy2(ROOT / "LICENSE", staged / "LICENSE")
        if native:
            copy2(native, staged / "libpicar-qnx.so")
        for source, name in ((camera, "picar-snapshot"), (usb_mic, "picar-usb-mic")):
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
    parser.add_argument("--usb-mic", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/picar-qnx")
    args = parser.parse_args()
    print(bundle(args.output, args.native, args.camera, args.archive, args.usb_mic))
