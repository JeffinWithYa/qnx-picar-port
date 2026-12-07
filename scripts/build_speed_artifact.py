"""Build a Mender single-file update for the PiCar motor duty limit."""

import argparse
from pathlib import Path
import subprocess
import tempfile


def build(percent, device_type, output, tool):
    if not 0 <= percent <= 100:
        raise ValueError("speed percentage must be between 0 and 100")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        stage = Path(directory)
        artifact = stage / "update.mender"
        command = [tool, "write", "module-image", "--type", "single-file",
                   "--compatible-types", device_type, "--artifact-name", f"picar-speed-{percent}",
                   "--software-name", "picar-speed-limit", "--software-version", str(percent),
                   "--output-path", str(artifact)]
        for name, value in (("dest_dir", "/data/picar-x"), ("filename", "speed-percent"),
                            ("permissions", "644"), ("speed-percent", str(percent))):
            payload = stage / name
            payload.write_bytes((value + "\n").encode("ascii"))
            command.extend(["--file", str(payload)])
        subprocess.run(command, check=True)
        subprocess.run([tool, "validate", str(artifact)], check=True)
        artifact.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--percent", type=int, required=True)
    parser.add_argument("--device-type", required=True, help="value in /var/lib/mender/device_type")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mender-artifact", default="mender-artifact")
    args = parser.parse_args()
    build(args.percent, args.device_type, args.output, args.mender_artifact)
