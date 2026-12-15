# PiCar-X on QNX 8

Drive and instrument a SunFounder PiCar-X on a Raspberry Pi running QNX 8.0.
The C++ controller uses QNX resource managers for I²C and GPIO, and QNX
timer pulses for its feedback loop. Existing SunFounder Python scripts
can use the compatibility API `from picarx import Picarx`.

**[Start the PiCar-X codelab](https://jeffinwithya.github.io/qnx-picar-port/)** · [Watch the hackathon submission on YouTube (2:55)](https://youtu.be/13ix7YNEkto) · [PiDog README](https://github.com/JeffinWithYa/qnx-pidog-port/blob/main/README.md)

<p align="center">
  <a href="https://jeffinwithya.github.io/qnx-picar-port/"><img src="production/media/picar-overview.gif" width="49%" alt="PiCar-X turns and drives toward the camera on a marked course. Open the PiCar-X codelab."></a>
  <a href="https://youtu.be/13ix7YNEkto"><img src="codelab/videos/overview.jpg" width="49%" alt="Watch PiDog and PiCar-X in the QNX Global Hackathon submission on YouTube."></a>
</p>

Start with the [browser codelab](https://jeffinwithya.github.io/qnx-picar-port/)
for flashing, native C++ deployment, a chapter per peripheral, a hands-on
camera driver lab, [local LLM integration](docs/codelab.md#12-integrate-a-local-llm-on-picar),
[voice and vision](docs/codelab.md#13-give-the-picar-a-local-llm-mission), the ROS 2 orchard patrol with the [PiDog codelab](https://jeffinwithya.github.io/qnx-pidog-port/),
[deploying PiDog + PiCar Patrol](docs/codelab.md#141-deploy-pidog--picar-patrol),
a [Mender configuration update with verified rollback](docs/codelab.md#15-update-picar-motor-duty-over-the-air-with-mender),
and a [30-second drive that tests the ultrasonic stop after an agent crash](docs/codelab.md#16-stop-picar-after-the-agent-crashes).
The [compatibility matrix](docs/compatibility.md) tracks physical coverage.

On a Raspberry Pi 5 running QNX 8.0, the Robot HAT V4 bench test verified
steering, camera pan and tilt, both rear motors, grayscale ADC, battery
readout and ultrasonic echo. The same target recorded a WAV from a USB
microphone and captured 1536×864 frames from the stock OV5647 ribbon
camera through QNX Sensor Framework. The native camera client supplies
both still photos and the browser stream. The V4 HAT speaker needs an
RP1 I²S audio route.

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

Install the QNX Sensor Framework Base and Camera API SDK packages on
the host. Build and deploy the camera-enabled bundle using the steps
above. The OV5647 plugin runs in the QNX Sensor service on the Raspberry
Pi 5 Quick Start image. The tested kit uses the CAM/DISP1 connector,
which the image maps to unit 4 and `/dev/i2c4`.

```sh
make all camera camera-plugin usb-mic
python3 scripts/bundle.py --controller build/picar-native --native build/libpicar-qnx.so --camera build/picar-snapshot \
  --camera-plugin build/libov5647_external_camera.so --usb-mic build/picar-usb-mic --archive build/picar-qnx.tar
```

In the extracted `picar-qnx` directory on the Pi, preview and apply
the camera settings. Reboot the idle robot to reload the Sensor service.
For CAM/DISP0 use unit 3. The installer saves the original configuration.

```sh
python3 configure_ov5647.py --unit 4
sudo python3 configure_ov5647.py --unit 4 --apply
sudo shutdown -S reboot
```

Reconnect and run these commands in the deployed directory. The CLI
selects a registered CSI camera by default. Pass `--unit 4` to select
the tested port explicitly. Unit 1 is the QNX test pattern.

```sh
python3 -m qnx_picar --hardware snapshot scene.ppm
python3 -m qnx_picar --hardware stream
```

The stream listens on `127.0.0.1:8080` by default. Run
`ssh -N -L 8080:127.0.0.1:8080 qnxuser@qnxpi.local` on your workstation
and open `http://127.0.0.1:8080/`. Substitute your Pi's host name as
needed. The server offers a JPEG at `/snapshot.jpg` and consecutive
MJPEG frames at `/stream.mjpg` using the target's `libturbojpeg.so.0`.
To restore the original camera configuration, run
`sudo python3 configure_ov5647.py --unit 4 --rollback --apply` and
reboot. To write the chip-ID probe yourself and follow it into the C++
Sensor Framework plugin, open the [QNX driver development lab](docs/codelab.md#111-write-a-qnx-camera-driver).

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
GitHub Pages tests the browser lessons before publishing. In chapter 13,
Whisper Tiny English transcribes the command. Qwen3.5-0.8B infers which actions
the operator wants and under what conditions. It inspects a PiCar snapshot for
the requested subject and reads each tool result before choosing the next call.
The native controller steers along the tape and checks the floor and sonar.
In [chapter 14](docs/codelab.md#14-coordinate-picar-and-pidog-over-ros-2), replay
the orchard patrol in the browser and run two C++ nodes on one or two QNX boards.
PiCar requests an inspection over ROS 2. PiDog measures the simulated range,
walks to a 10 cm gap, sits and howls before replying.
Steps 7 and 8 switch to the dashboard for a supervised run on the physical
robots. Use **Pause both robots** when PiDog finishes. PiCar can keep driving.
For two consecutive spoken missions with the same PiCar coordinator and PiDog
station, follow the [voice-to-vision demo](docs/stage-demo.md).

## Codelab videos

From this repo, run `python scripts/build_codelab.py` and open
`build/codelab/index.html`. The builder looks for the finished MP4s in
`../PiDog-Walkthrough`. Set `CODELAB_VIDEO_DIR` to use another folder with
the same filenames. Keep the original recordings outside Git. Local videos
are copied into the ignored `build/codelab/videos` folder.

GitHub Pages uses the YouTube IDs in [videos.json](codelab/videos.json).
PiCar and PiDog share the flash, SSH, boot and Orchard Patrol videos.
The player loads YouTube only when you select a video. A local build uses
the MP4 when available and keeps a **Watch on YouTube** link in the player.
To preview the hosted version, build into a fresh output folder with
`CODELAB_VIDEO_DIR` set to an empty directory. When replacing a video,
upload any matching [WebVTT file](codelab/videos) as English captions.

## Upstream and license

This MIT port implements the documented PiCar-X hardware and Python interface.
It keeps the SunFounder codebase separate. The compatibility reference is
[SunFounder PiCar-X 2.1.x at 897698d](https://github.com/sunfounder/picar-x/tree/897698daf2719d830a5fb0b83951704bfee07d0c).
The QNX I²C, media and codelab foundations come from the MIT-licensed
[PiDog port](https://github.com/JeffinWithYa/qnx-pidog-port). See [LICENSE](LICENSE).
