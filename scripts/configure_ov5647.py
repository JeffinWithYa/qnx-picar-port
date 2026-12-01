"""Install the PiCar CSI plugin on a Raspberry Pi 5 QNX Quick Start image."""

import argparse
from difflib import unified_diff
import os
from pathlib import Path
import platform
import re
import stat
import tempfile

PLUGIN = "libov5647_external_camera.so"
CONFIG = Path("/etc/config/sensor/sensor_rpi5.conf")
LIBRARY = Path("/usr/lib") / PLUGIN


def single(pattern, text, label):
    matches = list(re.finditer(pattern, text, re.MULTILINE))
    if len(matches) != 1:
        raise ValueError(f"Expected one active {label}, found {len(matches)}")
    return matches[0]


def block(text, name):
    return single(rf"^begin {name}[ \t]*\r?\n(?:(?!^begin |^end )[\s\S])*?^end {name}[ \t]*(?=\r?$)",
                  text, name)


def setting(text, name, expected, value):
    match = single(rf"^([ \t]*{name}[ \t]*=[ \t]*)({expected})([ \t]*)(?=\r?$)", text, name)
    return text[:match.start(2)] + value + text[match.end(2):]


def transform(current, original, unit, rollback=False):
    """Edit the selected unit only, using its initial backup for exact rollback."""
    if unit not in (3, 4):
        raise ValueError("Use CSI unit 3 or 4")
    name = f"SENSOR_UNIT_{unit}"
    isp = f"ISP_TUNING_{unit - 2}"
    bus = 6 if unit == 3 else 4
    stock = block(original, name).group()
    target = stock
    fields = (
        ("type", "external_camera", "external_camera"),
        ("i2c_path", f"/dev/i2c{bus}", f"/dev/i2c{bus}"),
        ("use_hardware_capture", "true", "true"),
        ("name", "imx708", "ov5647"),
        ("address", r"/usr/lib/libimx708_external_camera\.so,[ \t]*1", f"{LIBRARY.as_posix()},1"),
        ("default_video_resolution", r"[0-9]+,[ \t]*[0-9]+", "1536, 864"),
        ("default_video_format", "nv12", "nv12"),
        ("default_video_framerate", "30", "30"),
    )
    for field, expected, replacement in fields:
        target = setting(target, field, expected, replacement)
    algo = single(r"^[ \t]*algorithm_config[ \t]*=[ \t]*/etc/config/sensor/rpi5/"
                  r"rpi5_algorithm_imx708\.json,[ \t]*imx708[ \t]*\r?\n", target, "IMX708 algorithm")
    target = target[:algo.start()] + target[algo.end():]

    old_isp = block(original, isp).group()
    single(rf"^[ \t]*sensor_units[ \t]*=[ \t]*{name}[ \t]*(?=\r?$)", old_isp, f"{isp} association")
    marker = f"# PiCar OV5647 unit {unit}: {isp} disabled"
    active = block(current, name)
    if active.group() == stock:
        active_isp = block(current, isp)
        if active_isp.group() != old_isp or marker in current:
            raise ValueError(f"{isp} differs from its backup; inspect the config before installing")
        if rollback:
            return current
        new = current[:active.start()] + target + current[active.end():]
        return new.replace(old_isp, marker, 1)
    if active.group() != target or current.count(marker) != 1 or re.search(rf"(?m)^begin {isp}\b", current):
        raise ValueError(f"{name} differs from both the saved and installed configuration")
    if not rollback:
        return current
    new = current[:active.start()] + stock + current[active.end():]
    return new.replace(marker, old_isp, 1)


def atomic_write(path, data, mode, *, exclusive=False):
    """Write beside the destination. A backup is linked into place only once."""
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            os.fchmod(out.fileno(), mode)
            out.flush()
            os.fsync(out.fileno())
        if exclusive:
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def run(args):
    cfg = CONFIG.resolve(strict=True)
    backup = cfg.with_name(f"{cfg.name}.before-ov5647-unit{args.unit}")
    current = cfg.read_bytes()
    if args.rollback and not backup.is_file():
        raise ValueError(f"No initial configuration backup at {backup}")
    original = backup.read_bytes() if backup.exists() else current
    before = current.decode("utf-8")
    after = transform(before, original.decode("utf-8"), args.unit, args.rollback)
    print("".join(unified_diff(before.splitlines(True), after.splitlines(True),
                               fromfile=str(cfg), tofile=str(cfg))), end="")
    if not args.rollback:
        print(f"Plugin: {args.plugin} -> {LIBRARY}")
    print(f"Configuration backup: {backup}")
    if not args.apply:
        print("Dry run. Pass --apply to write the changes.")
        return
    if platform.system() != "QNX" or os.geteuid() != 0:
        raise ValueError("--apply requires root on the QNX target")
    # A fixed lock inode serializes installs for both units across config renames.
    import fcntl
    with cfg.with_suffix(".ov5647.lock").open("a+b") as lock:
        fcntl.lockf(lock, fcntl.LOCK_EX)
        if cfg.read_bytes() != current:
            raise ValueError("The configuration changed during setup; run the command again")
        if not backup.exists():
            atomic_write(backup, original, stat.S_IMODE(cfg.stat().st_mode), exclusive=True)
        if not args.rollback:
            data = args.plugin.read_bytes()
            # ELF64 little-endian shared object for AArch64.
            if data[:6] != b"\x7fELF\x02\x01" or data[16:20] != b"\x03\x00\xb7\x00":
                raise ValueError(f"{args.plugin} is not an AArch64 shared object")
            atomic_write(LIBRARY, data, 0o755)
        if before != after:
            atomic_write(cfg, after.encode("utf-8"), stat.S_IMODE(cfg.stat().st_mode))
    print("Close camera clients. Reboot the idle robot or restart its sensor service "
          "from the console to load the configuration.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unit", required=True, type=int, choices=(3, 4))
    parser.add_argument("--plugin", type=Path, default=Path(__file__).with_name(PLUGIN))
    parser.add_argument("--rollback", action="store_true", help="restore just this unit from its initial backup")
    parser.add_argument("--apply", action="store_true", help="write changes (the default prints a preview)")
    try:
        run(parser.parse_args())
    except (OSError, ValueError) as error:
        parser.exit(1, f"configure_ov5647: {error}\n")


if __name__ == "__main__":
    main()
