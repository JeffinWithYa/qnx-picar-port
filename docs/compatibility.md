# PiCar-X compatibility

The standard kit uses the Robot HAT to drive all three servos and the
rear motors, scan three reflectance voltages and report the battery.
An ultrasonic module uses Raspberry Pi GPIO. Camera frames and audio
samples require the QNX image's multimedia device drivers.

| Peripheral | QNX path | Coverage |
| --- | --- | --- |
| Camera pan and tilt, steering | HAT P0, P1 and P2 via I²C PWM timer 0 | All three axes moved and returned to neutral on a V4 kit. Host tests check byte mapping and calibration. |
| Rear drive motors, HAT V4 | BCM 23/24 direction and P13/P12 PWM | Both wheels spun in each direction and stopped on the raised kit. Host tests check direction, PWM and shutdown. |
| Rear drive motors, HAT V5 | Motor 1 P12/P13 and motor 2 P14/P15, I²C PWM timer 3 | PWM pairing, break-before-reverse and shutdown tested in simulation. |
| Grayscale module | HAT A0–A2 via I²C command bytes `0x17`, `0x16`, `0x15` | All three channels returned samples on the kit. Host tests check 12-bit decoding and line and cliff thresholds. |
| Ultrasonic | D2/BCM 27 trigger, D3/BCM 22 echo | Repeated echo readings on the kit. Host tests check bounded timeout and trigger cleanup. |
| Battery | HAT A4 ADC, command byte `0x13` | The kit reported 8.345 V. Host tests check the independent byte reads and conversion to volts. |
| Camera | QNX Sensor Framework, PPM and browser MJPEG | Unit 1 produced a 1280×720 PPM, HTTP JPEG, and consecutive MJPEG frames. The stock OV5647 needs a QNX CSI sensor driver. |
| USB microphone | QNX `io-usb-otg` and `libusbdi` | The `08bb:2902` microphone recorded mono 16-bit WAV at 48 kHz with the direct USB helper. The stock PCM driver failed to open this device. |
| Speaker | QNX `mmrplay`, optional amplifier GPIO | WAV generation passed. The tested Pi 5 image has USB audio configured. The V4 HAT's I²S speaker needs an RP1 I²S audio route. |
| Vision models, mobile app and Linux voice helpers | SunFounder Vilib, camera and voice integrations | These remain open on QNX. |

## Raspberry Pi 5 bench run

The target used QNX 8.0.0 on AArch64, Python 3.14, the native I²C library
and Robot HAT V4 at `0x14`. On November 30, 2026, the deployed port
reported grayscale counts of `[586, 471, 650]` in `doctor`, and five
subsequent ultrasonic readings from 132.15 cm to 132.78 cm. These are
example readings from the bench setup. Set reflectance thresholds on
your own course before running the motion exercises.

With the rear wheels raised, each servo moved through 0°, +10°, −10°
and back to 0°. Both rear wheels spun, reversed on the second pulse,
and stopped. Each pulse ran at 25% duty for 0.45 seconds.

`camera_example2_events` listed the simulator and file playback units.
The simulator reported `CAMERA_STATUS_VIEWFINDER_ACTIVE`. The native
client built with Sensor Framework Base and Camera API SDK files.
An I²C identification read on `/dev/i2c4` returned `0x5647` from
register `0x300a` at address `0x36`. This confirms that the camera
responds on the control bus. The Quick Start configuration uses an
IMX708 driver for CSI units 3 and 4. Attempts to open either of those
units for capture returned status 2.
[QNX Quick Start camera configuration](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#camera)

`aplay -l` and `arecord -l` listed no PCM devices even though the
USB-configured sound service and multimedia renderer were running.
The USB microphone was present as a capture-only audio device. Its
driver attached to the control and streaming interfaces and failed at
PCM creation with a `BLOCK_TRANSFER` diagnostic. Disabling the input
splitter and software mixer reproduced the failure. The direct driver
path recorded 48,000 samples in a one-second WAV and left the stock
service configuration intact. `mmrplay` reached the renderer and
reported that it could not build the playback graph.
[QNX Quick Start audio configuration](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#audio)

## Settings

| Variable | Meaning |
| --- | --- |
| `PICAR_HAT` | `v4` or `v5` from the Robot HAT PCB. Required for physical motor outputs because the boards share the same I²C address range. |
| `PICAR_HAT_ADDRESS` | Override the `0x14`–`0x16` probe. |
| `PICAR_I2C` | Defaults to `/dev/i2c1`. |
| `PICAR_NATIVE_LIB` | Override the native shared library path. |
| `PICAR_CONFIG` | Defaults to `~/.config/picar-x/picar-x.conf`. Supports `picarx_dir_servo`, `picarx_cam_pan_servo`, `picarx_cam_tilt_servo`, `picarx_dir_motor`, `line_reference` and `cliff_reference`. |
| `PICAR_AUDIO_OUT`, `PICAR_AUDIO_IN` | Optional QNX output and input route arguments. |
| `PICAR_USB_MIC` | Override the direct USB capture helper used with `record --usb-mic`. |
| `PICAR_SPEAKER_GPIO` | Optional amplifier enable for a proven audio route, BCM 20 on HAT V4 or BCM 12 on HAT V5. |
| `PICAR_CAMERA` | Path to a helper that accepts a camera unit and PPM output path. |
| `PICAR_JPEG_LIB` | Override the TurboJPEG library used by the browser stream. |

See the [PiCar-X documentation](https://docs.sunfounder.com/projects/picar-x-v20/en/latest/)
for the assembly, pinouts and upstream integrations.

## Native C++ and agent exercises

The C++ controller builds with the QNX AArch64 SDP. On the PiCar it read
the battery, all three grayscale channels, and ultrasonic range through
the QNX resource managers. The V4 bench program issued bounded forward
and reverse pulses, steering and gimbal commands, and explicit zero duty.
Both HAT profiles and the stop paths also have host tests.

On the QNX Pi 5, the packaged llama.cpp server ran Qwen2.5 0.5B Instruct
on the CPU. With the marker fixture and simulated motors, the local agent
approached the stand-off and panned. A missing marker and an unavailable
ultrasonic echo held the vehicle. A stationary survey selected the pan skill.

Both C++ ROS 2 Jazzy nodes built on their respective QNX Pi 5 boards.
With Ethernet disabled on the PiDog and disconnected on the PiCar, each
board ran its own loopback llama.cpp server. The PiCar selected
`APPROACH_AND_LOOK` from a marker fixture and published stand-off after
its simulated range guard stopped the approach. The PiDog selected
`LOOK`, simulated a head survey and acknowledged completion. The PiCar
received that acknowledgment over Fast DDS UDPv4. In a second two-board
run, the PiDog peer exited while the PiCar had an active test worker.
The PiCar detected lease loss, cancelled the worker and entered hold.
The test checked that the worker process had exited. A physical camera
mission requires a supported capture unit.

The two fresh images initially had identical Wi-Fi MAC addresses. The
PiDog kept its assigned replacement after reboot and both boards then
communicated over Wi-Fi. Chapter 1 of the [codelab](codelab.md) covers
per-board provisioning and recovery. [QNX issue QNXE-2016](https://qnx.com/developers/docs/qnxeverywhere/rel_notes.html)
