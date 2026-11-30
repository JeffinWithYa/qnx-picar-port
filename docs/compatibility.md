# PiCar-X compatibility

The standard kit uses the Robot HAT to drive all three servos and the
rear motors, scan three reflectance voltages and report the battery.
An ultrasonic module uses Raspberry Pi GPIO. Camera frames and audio
samples require the QNX image's multimedia device drivers.

| Peripheral | QNX path | Coverage |
| --- | --- | --- |
| Camera pan and tilt, steering | HAT P0, P1 and P2 via I²C PWM timer 0 | Byte mapping and calibration tested in simulation. |
| Rear drive motors, HAT V4 | BCM 23/24 direction and P13/P12 PWM | GPIO direction, PWM writes and shutdown tested in simulation. |
| Rear drive motors, HAT V5 | Motor 1 P12/P13 and motor 2 P14/P15, I²C PWM timer 3 | PWM pairing, break-before-reverse and shutdown tested in simulation. |
| Grayscale module | HAT A0–A2 via I²C command bytes `0x17`, `0x16`, `0x15` | Host tests validate 12-bit decoding, line and cliff thresholds. |
| Ultrasonic | D2/BCM 27 trigger, D3/BCM 22 echo | Host tests validate bounded timeout and trigger cleanup. |
| Battery | HAT A4 ADC, command byte `0x13` | Host tests validate the two independent byte reads and conversion to volts. |
| Camera | QNX Sensor Framework, optional PPM snapshot client | Stock OV5647 CSI capture requires an appropriate QNX driver. QNX test pattern teaches the frame-ready event path. |
| Speaker and microphone | QNX `mmrplay` and `arecord`, optional amplifier GPIO | WAV generation is tested. Playback and capture depend on an enumerated QNX device. |
| Vision models, live MJPEG, mobile app and Linux voice helpers | SunFounder Vilib, camera and voice integrations | These remain open on QNX. |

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
