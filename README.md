# PiCar-X on QNX 8

Drive and instrument a SunFounder PiCar-X on a Raspberry Pi running QNX 8.0.
The C++ controller uses QNX resource managers for I²C and GPIO, and QNX
timer pulses for its feedback loop. Existing SunFounder Python scripts
can use the compatibility API `from picarx import Picarx`.

Start with the [browser codelab](https://jeffinwithya.github.io/qnx-picar-port/)
for flashing, native C++ deployment, a chapter per peripheral, an on-device
llama.cpp mission, and ROS 2 coordination with PiDog.
The [compatibility matrix](docs/compatibility.md) tracks physical coverage.

On a Raspberry Pi 5 running QNX 8.0, the Robot HAT V4 bench test verified
steering, camera pan and tilt, both rear motors, grayscale ADC, battery
readout and ultrasonic echo. The same target recorded a WAV from a USB
microphone and served QNX test-pattern frames as MJPEG. The stock OV5647
camera and V4 HAT speaker still need compatible QNX drivers.

## Build and deploy

Install QNX SDP 8.0 with the AArch64 compiler, Git, GNU Make and Python 3.11
or later. Flash the QNX 8.0 Quick Start Target Image for your Raspberry Pi.

```sh
git clone https://github.com/JeffinWithYa/qnx-picar-port.git
cd qnx-picar-port
source ~/qnx800/qnxsdp-env.sh
make
python3 scripts/bundle.py --controller build/picar-native --native build/libpicar-qnx.so --archive build/picar-qnx.tar
scp build/picar-qnx.tar qnxuser@qnxpi.local:
ssh qnxuser@qnxpi.local
tar -xf picar-qnx.tar
cd picar-qnx
./picar-native --hardware doctor
```

Substitute your target's host or IP. On Windows, run
`call "%USERPROFILE%\qnx800\qnxsdp-env.bat"` from Command Prompt and use
`make PYTHON=python` and `python scripts\bundle.py` on the host.
The native build uses `q++ -Vgcc_ntoaarch64le` and `qcc` for the C ABI helpers.

## Run the kit

`doctor` reads the battery, three ADC channels and range with the servos and
drive motors idle. Separate `battery`, `grayscale`, and `sonar` commands
read each device. Use `servo` to position `steering`, `pan` or `tilt`.

```sh
./picar-native --hardware grayscale
./picar-native --hardware --arm servo pan 15
```

Before drive tests, read the Robot HAT PCB revision and lift the drive wheels
clear of the bench. V4 uses direction GPIO plus PWM and V5 uses dual PWM.
Select the actual board revision with `--hat`.

```sh
./picar-native --hardware --arm --hat v4 drive 20 0.4
./picar-native --hardware --hat v4 stop
```

A positive speed requests forward. Verify both wheels with the first short
test. Read the saved polarity and reflectance thresholds with `--config`.
`follow` and `approach` apply the local sensor and timing checks. See the
[codelab](docs/codelab.md) for calibration and the supervised floor exercise.

The Python API accepts SunFounder's existing calibration keys via
`PICAR_CONFIG=/path/to/picar-x.conf`. Calls use linear motor duty and
initialize actuators when commanded. Use a context manager to release
resources and stop the motors.

```python
from picarx import Picarx

with Picarx() as car:
    print(car.get_grayscale_data(), car.get_distance())
```

## Camera and microphone

Install the QNX Sensor Framework Base and Camera API SDK packages to
build the camera client. QNX Quick Start provides unit 1 as a test
pattern. Run `camera_example2_events` on the Pi to list available units.
The Raspberry Pi 5 image documents Camera Module 3 and specific USB
cameras as physical sources.
[QNX camera configuration](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#camera)

```sh
make all camera usb-mic
python3 scripts/bundle.py --controller build/picar-native --native build/libpicar-qnx.so --camera build/picar-snapshot \
  --usb-mic build/picar-usb-mic --archive build/picar-qnx.tar
```

After deployment, try a snapshot and the browser feed with an available unit.

```sh
python3 -m qnx_picar --hardware snapshot color-bars.ppm --unit 1
python3 -m qnx_picar --hardware stream --unit 1
```

The stream listens on `127.0.0.1:8080` by default. Run
`ssh -N -L 8080:127.0.0.1:8080 qnxuser@qnxpi.local` on your workstation
and open `http://127.0.0.1:8080/`. Substitute your Pi's host name as
needed. Streaming uses the target's `libturbojpeg.so.0`.

```sh
python3 -m qnx_picar --hardware record mic.wav --seconds 3
sudo python3 -m qnx_picar --hardware record usb-mic.wav --seconds 3 --usb-mic
```

Use the first command for a QNX PCM capture device. The second uses the
USB driver API for the tested `08bb:2902` microphone. Direct access to
`/dev/usb/io-usb-otg` requires elevated permissions on the Quick Start image.

## Test

```sh
make test-native
./build/picar-native-host --scenario obstacle follow 0.75
python3 lab/agent_mission.py --controller build/picar-native-host --replay-intent APPROACH_AND_LOOK
python3 -m unittest discover -s tests -v
python3 -m qnx_picar doctor
python3 -m qnx_picar pwm-preview steering 0
python3 -m qnx_picar --hat v5 follow-line --seconds 0.4
```

The native and Python CLIs default to simulated hardware. CI exercises
both HAT versions, stop paths, and the replayed mission. The QNX workflow
cross-compiles the controller and transport helpers on a licensed SDP runner.
GitHub Pages tests the browser lessons before publishing. Chapter 13 runs
inference on the Pi. Chapter 14 builds the typed ROS 2 nodes on QNX. Use
the [codelab](docs/codelab.md) for packages and commands.

## Upstream and license

This MIT port implements the documented PiCar-X hardware and Python interface.
It keeps the SunFounder codebase separate. The compatibility reference is
[SunFounder PiCar-X 2.1.x at 897698d](https://github.com/sunfounder/picar-x/tree/897698daf2719d830a5fb0b83951704bfee07d0c).
The QNX I²C, media and codelab foundations come from the MIT-licensed
[PiDog port](https://github.com/JeffinWithYa/qnx-pidog-port). See [LICENSE](LICENSE).
