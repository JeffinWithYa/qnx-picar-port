# PiCar-X on QNX 8

Drive and instrument a SunFounder PiCar-X on a Raspberry Pi running QNX 8.0.
The port exposes `from picarx import Picarx`, a teaching CLI, native QNX I²C
commands, and the Quick Start image's `rpi_gpio` interface.

Start with the [browser codelab](https://jeffinwithya.github.io/qnx-picar-port/)
for flashing, deployment, code walkthroughs and a steering PWM exercise.
The [compatibility matrix](docs/compatibility.md) tracks physical coverage.

On a Raspberry Pi 5 running QNX 8.0, the Robot HAT V4 bench test verified
steering, camera pan and tilt, both rear motors, grayscale ADC, battery
readout and ultrasonic echo. The same target ran the QNX camera test
pattern and generated a WAV. The stock CSI camera and HAT audio need
drivers or routes beyond those available on that image.

## Build and deploy

Install QNX SDP 8.0 with the AArch64 compiler, Git, GNU Make and Python 3.11
or later. Flash the QNX 8.0 Quick Start Target Image for your Raspberry Pi.

```sh
git clone https://github.com/JeffinWithYa/qnx-picar-port.git
cd qnx-picar-port
source ~/qnx800/qnxsdp-env.sh
make
python3 scripts/bundle.py --native build/libpicar-qnx.so --archive build/picar-qnx.tar
scp build/picar-qnx.tar qnxuser@qnxpi.local:
ssh qnxuser@qnxpi.local
tar -xf picar-qnx.tar
cd picar-qnx
python3 -m qnx_picar --hardware doctor
```

Substitute your target's host or IP. On Windows, run
`call "%USERPROFILE%\qnx800\qnxsdp-env.bat"` from Command Prompt and use
`make PYTHON=python` and `python scripts\bundle.py` on the host.
The native compile uses `qcc -Vgcc_ntoaarch64le`.

## Run the kit

`doctor` reads the HAT, battery, three ADC channels and range with the
steering, gimbal and drive motors idle. Use `sensors` to sample repeatedly.
Use `servo` to position one of `steering`, `pan` or `tilt`.

```sh
python3 -m qnx_picar --hardware sensors --samples 5
python3 -m qnx_picar --hardware servo pan 20
```

Before drive tests, read the Robot HAT PCB revision and lift the drive wheels
clear of the bench. V4 uses direction GPIO plus PWM and V5 uses dual PWM.
Select your revision with `--hat` or `PICAR_HAT`.

```sh
python3 -m qnx_picar --hardware --hat v5 drive --speed 20 --seconds 0.4
python3 -m qnx_picar --hardware --hat v5 stop
```

A positive speed requests forward. Verify both wheels with the first short
test. Use `motor-direction 1 -1` or `motor-direction 2 -1` to save an
individual polarity correction. `follow-line` and `approach` are short
sensor-guarded examples. Keep `drive` and the feedback examples within
supervised kit operation. The [codelab](docs/codelab.md) explains the
threshold and distance checks.

The Python API accepts SunFounder's existing calibration keys via
`PICAR_CONFIG=/path/to/picar-x.conf`. Calls use linear motor duty and
initialize actuators when commanded. Use a context manager to release
resources and stop the motors.

```python
from picarx import Picarx

with Picarx() as car:
    print(car.get_grayscale_data(), car.get_distance())
```

## Test

```sh
python3 -m unittest discover -s tests -v
python3 -m qnx_picar doctor
python3 -m qnx_picar pwm-preview steering 0
python3 -m qnx_picar --hat v5 follow-line --seconds 0.4
```

The CLI defaults to a simulated transport. CI tests exact register writes
for both HAT versions, reversal and failure cleanup, calibration and
sensor decisions. The QNX workflow builds the native library on a licensed
SDP runner. GitHub Pages builds the codelab from [its source](docs/codelab.md)
and tests the browser experience before publishing it.

## Upstream and license

This MIT port implements the documented PiCar-X hardware and Python interface.
It keeps the SunFounder codebase separate. The compatibility reference is
[SunFounder PiCar-X 2.1.x at 897698d](https://github.com/sunfounder/picar-x/tree/897698daf2719d830a5fb0b83951704bfee07d0c).
The QNX I²C, media and codelab foundations come from the MIT-licensed
[PiDog port](https://github.com/JeffinWithYa/qnx-pidog-port). See [LICENSE](LICENSE).
