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
| Camera | Stock OV5647, Pi 5 CSI-2 and QNX Sensor Framework | CAM/DISP1 (unit 4) delivered 1536×864 NV12 scene frames. The native client produces PPM stills and supplies frames to the browser JPEG/MJPEG server. Unit 1 provides a separate 1280×720 QNX test pattern. |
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

The camera plugin read chip ID `0x5647` at slave address `0x36` on
`/dev/i2c4`. A frame initially arrived black with the stock receiver
timing. Setting the RP1 D-PHY for the OV5647's two RAW10 data lanes
yielded a physical scene through the QNX image processor. Unit 4
delivered NV12 frames and the native client converted them to RGB PPM.
After a reboot, two independent opens produced different 1536×864 stills.
The sensor mode targets 30 fps. The loopback MJPEG client received
100 distinct JPEGs in 4.23 seconds (about 23 fps). Wi-Fi delivery and
browser decoding add to this cost. Without OV5647 tuning, the low-light
bench scene showed a red cast and visible noise. With the tuning in
`config/rpi5_algorithm_ov5647.json` and the plugin's exposure loop, a
white board in indoor light read within 5% of green in red and 8% in
blue. A color chart measurement remains open for color-sensitive vision
tasks.
[Camera setup and driver walkthrough](codelab.md#11-follow-camera-data-through-qnx-pulses) · [QNX Quick Start camera configuration](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#camera)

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

The earlier template-matching voice demo ran Whisper Tiny English, OpenCV 4.12 and Qwen3.5-0.8B on the 8 GB QNX
Pi 5 with the V4 HAT. Three stationary replays of a six-second real microphone recording and
physical camera views selected the forward tree. Time from the end of recording through visual
confirmation was 15.66 seconds with an empty planner prompt cache and 12.11 and 12.55 seconds on
identical repeats. A live preview with a dark camera image heard the command, swept the head and
held. The CPU-only Qwen planner also selected right for Charizard in a two-object action menu and left when we supplied a left bearing for the figure. Those two checks used text instructions. The OpenCV tests checked a moved reference, two copies of an object and a dark frame.
[Voice and vision module](codelab.md#13-give-the-picar-a-local-llm-mission)

We also tested giving Qwen3.5-0.8B the camera image directly on this Pi. A separate CPU-only
`llama-server` (build 9006, three inference threads) loaded the same four-bit language model
and its matching F16 vision projector in 10.75 seconds. With the server ready, we sent three
different 320 × 180 JPEGs from the orchard rehearsal. Each request asked which figurine was
visible and allowed the same three answers. The deer photo returned **DEER** in 8.61 seconds,
the Charizard close-up returned **NEITHER** in 8.61 seconds, and the tree-lined lane returned
**NEITHER** in 8.62 seconds. Each reply used three output tokens and zero cached prompt tokens.
On the lane photo the server logged 4.49 seconds for the image portion of the request. The
8.62-second measurement runs from submitting the prepared photo through receiving the answer.
Camera capture, speech and motor control were outside this test. [Matching model and projector files](https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/tree/6ab461498e2023f6e3c1baea90a8f0fe38ab64d0)

In the tool-calling demo, PiCar heard “Patrol the forest” and issued 36 physical steering and
drive updates across two segments. Thirteen ticks requested right steering before the original
controller stopped on bare floor. The revised native tracker was tested on the same QNX board
with simulated sensor inputs. A tape-gap replay logged ten search ticks and one reacquisition.
An uninterrupted bare-floor replay exhausted both arcs in 21 ticks. Cliff and missing-echo
replays stopped with zero motor updates. Physical completion of the bend with the revised
tracker remains unverified. [Native tracker](../native/control.cpp) · [Replay inputs](../native/sim_io.cpp)

In the earlier version with a fixed set of prop labels, a saved deer image and a preview station on the physical PiDog, Qwen made three successive
calls: `deer_alert()`, `call_pidog()` and `finish()`. PiDog acknowledged in 0.07 seconds
with its servos idle. The projector and prompt cache were already warm. Tool selection took
2.72, 16.18 and 18.35 seconds respectively. [Agent](../lab/vision_agent.py) · [Station](../lab/stage_peer.py)

On December 9, 2026, the goal-based agent received “When a dragon figurine is in sight, report it and call PiDog.”
On PiCar it inferred one visibility condition shared by the report and station call. With a saved image of the
Charizard figure, Qwen chose `report_observation()` in 3.53 seconds and `call_pidog()` in 3.13 seconds.
PiDog’s preview service acknowledged in 0.01 seconds. The complete parked replay took 77.8 seconds.
The initial visual check took 23.85 seconds. By the time Qwen requested the station, the 30-second freshness
window had elapsed, so a second visual check took 23.74 seconds. The test used a supplied transcript and a saved
PiCar JPEG. Speech capture, wheel travel and physical head movement were outside that timing.
In the same session, the identical instruction with the empty-lane JPEG produced the same plan. The visual
checks disagreed, so the observation was `UNKNOWN`. Qwen finished after 50.0 seconds with both conditional
actions unfulfilled. PiDog received no second request.
The same planner can reverse a condition or choose an extra action. The log shows its interpretation and
whether each request actually ran. [Mission interpreter and dispatcher](../lab/vision_agent.py) · [Two-robot rehearsal](stage-demo.md)

In the earlier multimodal implementation, Qwen2.5-Omni-3B transcribed a real USB microphone recording
and classified physical camera images from unit 4 through the board’s loopback llama-server.
With the tree ahead and a Charizard figure to the right, only the forward view matched “tree.”
The confirmed, armed approach issued five updates in a 0.55-second budget, then requested zero
motor duty. The median forward sonar reading changed from 66.7 to 64.4 cm and the objects appeared
larger in the after-frame. A separate check on stored camera views matched “Charizard” only on
the right. That physical test covered one forward step using the earlier planner.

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
The test checked that the worker process had exited. For a physical
camera run, select the configured OV5647 unit as described in chapter 11.

The two fresh images initially had identical Wi-Fi MAC addresses. The
PiDog kept its assigned replacement after reboot and both boards then
communicated over Wi-Fi. Chapter 1 of the [codelab](codelab.md) covers
per-board provisioning and recovery. [QNX issue QNXE-2016](https://qnx.com/developers/docs/qnxeverywhere/rel_notes.html)
