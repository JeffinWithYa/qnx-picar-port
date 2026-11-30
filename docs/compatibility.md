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
| Camera | QNX Sensor Framework, optional PPM snapshot client | QNX unit 1 delivered test-pattern frames. The stock OV5647 CSI camera was unavailable on the tested image. |
| Speaker and microphone | QNX `mmrplay` and `arecord`, optional amplifier GPIO | WAV generation passed on QNX. The tested image exposed no playback or capture device. |
| Vision models, live MJPEG, mobile app and Linux voice helpers | SunFounder Vilib, camera and voice integrations | These remain open on QNX. |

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
The simulator reported `CAMERA_STATUS_VIEWFINDER_ACTIVE` and delivered
frame events. Use `make camera` with an SDP installation that includes
the Camera API header and library to build the optional PPM client.
The SDP used in this run lacked those development files.

`aplay -l` and `arecord -l` listed no PCM devices even though the
USB-configured sound service and multimedia renderer were running.
The generated mono 16-bit WAV contained 3,200 samples at 16 kHz.
`mmrplay` reached the renderer and reported that it could not build
the playback graph. The QNX guide lists physical camera and USB
audio options for the Pi 5.
[QNX Quick Start device configuration](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html)

## Settings

| Variable | Meaning |
| --- | --- |
| `PICAR_HAT` | `v4` or `v5` from the Robot HAT PCB. Required for physical motor outputs because the boards share the same I²C address range. |
| `PICAR_HAT_ADDRESS` | Override the `0x14`–`0x16` probe. |
| `PICAR_I2C` | Defaults to `/dev/i2c1`. |
| `PICAR_NATIVE_LIB` | Override the native shared library path. |
| `PICAR_CONFIG` | Defaults to `~/.config/picar-x/picar-x.conf`. Supports `picarx_dir_servo`, `picarx_cam_pan_servo`, `picarx_cam_tilt_servo`, `picarx_dir_motor`, `line_reference` and `cliff_reference`. |
| `PICAR_AUDIO_OUT`, `PICAR_AUDIO_IN` | Optional QNX output and input route arguments. |
| `PICAR_SPEAKER_GPIO` | Optional amplifier enable for a proven audio route, BCM 20 on HAT V4 or BCM 12 on HAT V5. |
| `PICAR_CAMERA` | Path to a helper that accepts a camera unit and PPM output path. |

See the [PiCar-X documentation](https://docs.sunfounder.com/projects/picar-x-v20/en/latest/)
for the assembly, pinouts and upstream integrations.
