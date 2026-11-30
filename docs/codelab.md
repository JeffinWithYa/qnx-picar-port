# Boot QNX 8.0 and trace PiCar-X

Bring up a SunFounder PiCar-X from a freshly flashed QNX image. Copy a
Python script over SSH, build a native QNX library, and follow sensor
readings and motor commands to the drivers that handle them. Then use the
sensor data to make and verify a driving decision.

Use a PiCar-X, its Robot HAT and battery, a microSD card and reader, and a
Linux or Windows computer. Use the QNX image that matches the Raspberry Pi
installed in your kit. Ethernet helps on first boot. A USB audio device
with input and output lets you complete the optional physical audio exercise.

## 1. Flash QNX on the Raspberry Pi

1. Sign into myQNX, deploy a QNX Everywhere license, and install the QNX
   Software Center.
2. Install **QNX SDP 8.0** and the **Quick Start Target Image** for your
   board. The package IDs are `com.qnx.qnx800.quickstart.rpi4` and
   `com.qnx.qnx800.quickstart.rpi5`. The host SDP supplies the compiler
   and headers. The image is the operating system for the Pi.
3. Open the SDP installation's `images` directory and unpack the board's
   `.img` as directed in the package README. On an image distributed as
   split archives, run the included unpack script from the archive directory
   using a Linux shell or Git Bash on Windows.
4. Open Raspberry Pi Imager. Choose the Pi model, select **Use custom**,
   and load the QNX image. Select the microSD card and verify its capacity.
   Writing the image erases the selected card. Decline Raspberry Pi Imager's
   customization prompt. Wait for the write and verification to finish.
5. Eject the card and insert it into the powered-off PiCar. Plug in Ethernet
   and switch on the kit. Use a monitor and keyboard if you need the console.

For Wi-Fi, edit the boot partition's `wpa_supplicant.conf` before first boot.
The `network` file on the same partition sets the hostname. Use the QNX
instructions matching your image. [QNX image installation](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/install.html)

**Checkpoint** The Pi reaches the QNX welcome screen or appears on your
network. The Pi firmware reads the FAT boot partition. Your files and
calibration will live in the writable QNX data partition.

## 2. Connect and deploy a first script

On a fresh image, the documented console login is `qnxuser` with the initial
password `qnxuser`. Change it with `passwd`. Read the Pi's address with
`ifconfig` at the local console if `qnxpi.local` fails or more than one Pi
advertises that hostname. [QNX console and SSH instructions](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/interacting-with-the-system.html)

Add a PiCar host entry to `~/.ssh/config` on Linux or
`%USERPROFILE%\.ssh\config` on Windows. Use your car's IP or hostname.
The documented MAC option helps Windows OpenSSH connect to the Quick
Start image. Add `Ciphers aes128-ctr` if a MAC error persists on Windows.

```sshconfig
Host picar-qnx
    HostName qnxpi.local
    User qnxuser
    MACs hmac-sha2-256
```

**On your computer**

```sh
git clone https://github.com/JeffinWithYa/qnx-picar-port.git
cd qnx-picar-port
ssh picar-qnx
```

**On the Pi**

```sh
uname -a
id
mkdir -p "$HOME/picar-lab"
exit
```

**On your computer**

```sh
scp lab/hello_qnx.py picar-qnx:picar-lab/
ssh picar-qnx
```

**On the Pi**

```sh
cd "$HOME/picar-lab"
python3 hello_qnx.py
```

Read the script you just transferred. The first three calls identify the
interpreter environment. `Path.home()` shows which account owns the
deployment directory. `find_spec()` checks for the GPIO extension without
configuring a pin.

```python lab/hello_qnx.py
def main():
    print(f"OS: {platform.system()} {platform.release()}")
    print(f"CPU: {platform.machine()}")
    print(f"Python: {platform.python_version()}")
    print(f"Home: {Path.home()}")
    print(f"rpi_gpio module: {'found' if find_spec('rpi_gpio') else 'missing'}")
```

**Checkpoint** The Pi reports QNX 8 and finds `rpi_gpio`. Run the same
file on your development machine and compare its OS and CPU.

## 3. Build and deploy the QNX transport

Start from the Pi shell by looking at the devices and their servers.

```sh
ls -ld /dev/gpio
ls -l /dev/i2c1
sudo pidin ar | grep -E 'procnto|rpi_gpio|i2c|io-snd|sensor'
exit
```

QNX resource managers are separate server processes. An app opens a path
such as `/dev/i2c1` and submits a device-control message with `devctl()`.
The server performs the bus operation and replies. Compare the account's
groups from `id` with the device's owner and group to reason about access.
[QNX IPC and resource managers](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/sysarch_IPC_and_resmgr.html)

**On a Linux development machine**

```sh
source ~/qnx800/qnxsdp-env.sh
qcc -V
make
python3 scripts/bundle.py --native build/libpicar-qnx.so --archive build/picar-qnx.tar
```

**On Windows Command Prompt**

```bat
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
qcc -V
make PYTHON=python
python scripts\bundle.py --native build/libpicar-qnx.so --archive build/picar-qnx.tar
```

Use your actual SDP path if it differs. The build selects
`gcc_ntoaarch64le`, the QNX AArch64 target. The code in `bus.py` uses
`ctypes` to call that shared library. It declares the argument types and
returns QNX status codes as Python exceptions. The bundle stages the port
and the optional native dependencies in a self-contained directory.

```sh
scp build/picar-qnx.tar picar-qnx:picar-lab/
ssh picar-qnx
```

**On the Pi**

```sh
cd "$HOME/picar-lab"
tar -xf picar-qnx.tar
cd picar-qnx
python3 -m qnx_picar --hardware doctor
```

**Checkpoint** `doctor` reads the HAT, battery, reflectance and range
without sending PWM commands. The motor profile can be unset here.
`Permission denied` on the device path points to the user and resource
manager boundary. An I²C error after the file opens points to a transaction,
its address or its wiring. An error loading `.so` points to the target ABI
or bundle.

## 4. Read the Robot HAT battery ADC

Run the diagnostic with the kit powered. The HAT address it reports is a
seven-bit I²C address. It is separate from the ADC selection byte.

```sh
python3 -m qnx_picar --hardware doctor
```

On the Raspberry Pi 5 bench kit, `doctor` reported HAT address `0x14`,
8.345 V and three grayscale readings. A successful HAT probe checks the
I²C path. The separate ultrasonic reading exercises GPIO instead.

```python qnx_picar/hat.py
with self.bus.lock:
    address = self.address
    self.bus.send(address, bytes((0x17 - channel, 0, 0)))
    high = self.bus.receive(address, 1)[0]
    low = self.bus.receive(address, 1)[0]
counts = (high << 8) | low
```

For A4, the packet is `13 00 00`. The port issues `DCMD_I2C_SEND` then
two `DCMD_I2C_RECV` calls. The HAT returns the high byte first. The lock
keeps another in-process ADC request from changing the selected channel
before both bytes arrive. The result is 12 bits, or 0–4095.
[Robot HAT MCU register reference](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/onboard_mcu.html)

```c native/transport.c
message.header = (i2c_send_t){ .slave = {address, I2C_ADDRFMT_7BIT},
                              .len = size, .stop = 1 };
memcpy(message.data, bytes, size);
return devctl(fd, DCMD_I2C_SEND, &message, sizeof(message.header) + size, NULL);
```

The C message stores the slave address and the one-byte register or command
at different layers. The address lives in the QNX SDK header. The command
is the first payload byte. QNX `devctl()` returns zero on success, and the
Python layer raises on the error code.
[QNX I²C send](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SEND.html)

**Exercise** In simulation, the A4 reply is `0c 80`, or 3200.
Calculate `3200 × 3.3 × 3 / 4095` to account for the reference voltage
and the battery's divider. Compare the result with the simulated `doctor`
output of about 7.736 V.

## 5. Interpret three reflectance channels

Slide a dark strip under each sensor while sampling. Keep the robot
stationary and compare the left, center and right ADC counts.

```sh
python3 -m qnx_picar --hardware sensors --samples 20
```

```python qnx_picar/car.py
def get_grayscale_data(self):
    with self.bus.lock:
        self._require_open()
        return [self.hat.adc(channel) for channel in self.adc_channels]

def get_line_status(self, values):
    return [int(value >= limit) for value, limit in zip(references(values), self.line_reference)]

def get_cliff_status(self, values):
    return any(value <= limit for value, limit in zip(references(values), self.cliff_reference))
```

The ADC sequence is the same as for the battery. A0, A1 and A2 use command
bytes `17`, `16` and `15` followed by two zero bytes. The return
values reflect how much light bounced back from the surface. Under the
line threshold, a channel is classified as dark (`0`). The independent
cliff threshold stops movement when any channel reaches a lower reading
that could indicate a drop. The two thresholds answer different questions.
[SunFounder grayscale module](https://docs.sunfounder.com/projects/picar-x-v20/en/latest/ezblock/ezblock_grayscale.html)

```text
{"adc": [2550, 780, 2570], "line": [1, 0, 1], "cliff": false, "distance_cm": 42.0}
```

This is the simulated example. It sees a dark center strip, with all
three readings above the default cliff thresholds.

**Exercise** With the wheels stationary, collect readings over a bright
surface, over the dark line and in the air. Pick thresholds using the
readings from your own surface. If dark and air overlap, adjust the
surface, height or lighting before enabling feedback driving.

```sh
python3 -m qnx_picar --hardware thresholds line 1000 1000 1000
python3 -m qnx_picar --hardware thresholds cliff 500 500 500
```

The commands show default values. Substitute your measured thresholds.
The port saves familiar upstream calibration keys in
`~/.config/picar-x/picar-x.conf`.

## 6. Time an ultrasonic echo with QNX GPIO

Place a flat object in front of the transducers. Compare samples for two
known distances and then move the object away.

```sh
python3 -m qnx_picar --hardware sensors --samples 15
```

The ultrasonic probe configures D2 (BCM 27) as an output and D3 (BCM 22)
as an input with pull-down through QNX `rpi_gpio`. It requests at least
10 μs high on the trigger. The echo stays high for the sound's round trip.
Here is the receive portion of the measurement.

```python qnx_picar/hat.py
deadline = clock() + timeout
while not bus.read_pin(echo):
    if clock() >= deadline:
        return -1.0
    pause(0)
started = clock()
while bus.read_pin(echo):
    if clock() - started >= timeout:
        return -1.0
return (clock() - started) * 17_150
```

The first loop waits for the rising edge. The second times how long it
stays high. Convert at about 343 m/s and divide by two for a one-way
distance. A 2 ms echo is about 34 cm. The monotonic deadline makes a
missing echo return `-1.0`. That value drives the feedback example to
stop. The code measures time at user-space GPIO reads. Scheduling and
reflection affect the reported distance.
[QNX GPIO Python interface](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.interfacing/topic/rpi/rpi_GPIO_python_qnx.html)

## 7. Trace steering, pan and tilt to servo PWM

```sh
python3 -m qnx_picar pwm-preview steering 0
```

This command uses simulation and prints the actual register payloads. The
first probe identifies the HAT. The next two commands set timer 0's period
and prescaler, and `22 01 33` sets the neutral pulse for steering on P2.

```python qnx_picar/hat.py
def servo_ticks(angle):
    angle = bounded(angle, -90, 90)
    pulse_us = 500 + (angle + 90) * 2000 / 180
    return int(pulse_us * PWM_PERIOD / 20_000)
```

`Servo.angle()` runs timer 0 at 50 Hz and writes the count to
`0x20 + channel`. The HAT generates the repeating electrical waveform.
At 0°, the port requests a 1500 μs pulse, or 307 of 4095 ticks. Try the
slider and confirm the low two bytes.

| Axis | HAT pin | API request |
| --- | --- | --- |
| Camera pan | P0 | −90° to 90°, reversed relative to the raw servo |
| Camera tilt | P1 | −35° to 65°, reversed relative to the raw servo |
| Steering | P2 | −30° to 30°, plus the stored neutral offset |

Keep the car stable and allow the linkages to move freely. Confirm the
mechanical setup and center before moving any servo near a limit.

```sh
python3 -m qnx_picar --hardware servo steering 0
python3 -m qnx_picar --hardware servo pan 15
python3 -m qnx_picar --hardware servo tilt -10
```

`calibrate steering 3` would store a neutral offset of +3° using
`picarx_dir_servo`. Choose your own measured value. Pan and tilt have
individual neutral offsets. The requested angle and the calibrated shaft
angle are separate quantities.

## 8. Drive the rear motors on the correct HAT

Identify the revision printed on the HAT. Both revisions can use the
same I²C address range, so that address cannot identify the motor circuit.
Keep the rear wheels lifted for the first motor test.

| Revision | Motor 1 | Motor 2 | QNX interface |
| --- | --- | --- | --- |
| V4 | PWM P13, direction BCM 23 | PWM P12, direction BCM 24 | GPIO level plus one I²C PWM value |
| V5 | PWM P12 and P13 | PWM P14 and P15 | Two I²C PWM values per motor |

On V4 a direction-level change reverses the motor. On V5 the HAT uses
separate A and B inputs. To reverse, switch which channel receives duty
and keep the other at zero. Timer 3 feeds the rear motor outputs. Servo
timer 0 therefore keeps its separate 50 Hz period.
[Robot HAT V4 wiring](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/hardware_introduction.html) · [Robot HAT V5 wiring](https://docs.sunfounder.com/projects/robot-hat-v4/en/latest/robot_hat_v5/hardware_introduction.html)

```python qnx_picar/motors.py
def _write(self, motor, speed):
    ticks = int(abs(speed) * PWM_PERIOD / 100)
    channels = self.profile.channels[motor]
    if self.profile.directions:
        if speed:
            self.hat.bus.write_pin(self.profile.directions[motor], speed < 0)
        self.hat.pwm(channels[0], ticks)
    else:
        active, inactive = channels if speed >= 0 else channels[::-1]
        self.hat.pwm(inactive, 0)
        self.hat.pwm(active, ticks)
```

Try a short pulse in simulation. Then, with the rear wheels clear and
after checking your board, try the corresponding hardware command.

```sh
python3 -m qnx_picar --hat v5 drive --speed 20 --seconds 0.4
python3 -m qnx_picar --hardware --hat v5 drive --speed 20 --seconds 0.4
python3 -m qnx_picar --hardware --hat v5 stop
```

Substitute `v4` for a V4 board. The Python port sends signed duty
commands to the two wheels, using opposite motor signs for forward by
default. During a sign change it first zeroes both motors and waits
20 ms. The `finally` path attempts to zero the outputs on exit. If a
bus error prevents the stop writes from reaching the HAT, use the HAT
power switch. Confirm each wheel's actual rotation before running on a
surface. The `motor-direction` command can save a correction per wheel.

## 9. Turn sensor samples into a driving decision

Use simulation to see how steering and braking depend on sensor values.
The example reads range first, then reflectance. It stops on a missing
echo, nearby object, cliff reading or ambiguous line.

```sh
python3 -m qnx_picar --hat v5 follow-line --seconds 0.4
```

```python qnx_picar/navigation.py
def line_angle(reflectance, cliff):
    """Return a steering angle for one dark line. None means stop."""
    if cliff:
        return None
    dark = [position for position, bright in zip((-20, 0, 20), reflectance) if not bright]
    if not dark or dark == [-20, 20] or len(dark) == 3:
        return None
    return sum(dark) / len(dark)
```

A dark sensor to the left requests −20°. A dark center requests zero.
A dark center and right requests the average, +10°. A clear surface
without a line returns `None` and the feedback loop stops the motors.
The loop tracks the next sample on a monotonic clock and targets a
100 ms interval. A slow GPIO or I²C call can delay that sample.

**Exercise** Load the simulator with a missing echo, then a right-side
line. Compare outcomes without using `--hardware`.

```python
from picarx import Picarx
from qnx_picar.navigation import run_feedback
from qnx_picar.sim import SimBus

bus = SimBus()
with Picarx(bus=bus) as car:
    bus.distance_cm = -1
    run_feedback(car, 20, 0.4, 25, follow_line=True)
    bus.distance_cm = 42
    bus.adc_counts[:3] = [2550, 2600, 780]
    run_feedback(car, 20, 0.4, 25, follow_line=True)
```

## 10. Follow audio through QNX services

Check the QNX audio service and the endpoints it enumerates.

```sh
sudo pidin ar | grep -E 'io-snd|mm-renderer'
aplay -l
arecord -l
```

Audio commands need an output or capture endpoint. A supported USB audio
device is useful if the stock HAT route is absent. A player executable and
a running audio server can both exist with no compatible audio device.
On the bench Pi 5, both list commands printed only their headings while
`io-snd` and `mm-renderer` were running. The generated WAV was valid,
but `mmrplay` reported that it could not build the playback graph.
[QNX Quick Start audio configuration](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#audio)

**Generate a WAV on QNX.** This exercise runs with or without a sound card.

```sh
python3 -c "from qnx_picar.media import tone; tone('lab-tone.wav')"
python3 -c "import wave; w=wave.open('lab-tone.wav','rb'); print(w.getparams()); w.close()"
```

```python qnx_picar/media.py
with wave.open(os.fspath(path), "wb") as wav:
    wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
    wav.writeframes(struct.pack(f"<{samples}h", *values))
```

The WAV header describes one channel, two bytes per sample and 16,000
frames per second. The sample values are signed little-endian PCM. The
port generates 3,200 frames, enough for a fifth of a second.

**Play and capture when an endpoint is available.**

```sh
python3 -m qnx_picar --hardware play ./lab-tone.wav
python3 -m qnx_picar --hardware record voice.wav --seconds 3
python3 -m qnx_picar --hardware play ./voice.wav
```

```python qnx_picar/media.py
command = [os.environ.get("PICAR_PLAYER", "mmrplay")]
device = os.environ.get("PICAR_AUDIO_OUT")
if device:
    command.extend(["-a", device])
self._player = subprocess.Popen([*command, str(path)])
return self._player
```

`mmrplay` sends the file to the QNX multimedia renderer. `PICAR_AUDIO_OUT`
selects the output route. The helper that plays synchronously checks the
child's exit status. The HAT's amplifier enable, when configured through
`PICAR_SPEAKER_GPIO`, is a separate GPIO control from the audio data.

```python qnx_picar/media.py
command = [os.environ.get("PICAR_RECORDER", "arecord"),
           "-d", str(seconds)]
device = os.environ.get("PICAR_AUDIO_IN")
if device:
    command.extend(["-D", device])
subprocess.run([*command, str(output)], check=True, timeout=seconds + 10)
with wave.open(os.fspath(output), "rb") as wav:
    if not wav.getnframes():
        raise OSError("the recorder produced an empty WAV file")
```

For capture, `arecord` reads from a QNX PCM endpoint and writes the WAV
file. The port passes `-D` if `PICAR_AUDIO_IN` is set, checks the tool
status, and validates the file. A WAV with nonzero frames could still
contain silence. Speak during recording and listen to confirm the route.

**Trace a USB microphone through the stack.** Run these commands on the target.

```sh
sudo usb -avvv
sudo slog2info -b io_snd | grep -E 'BLOCK_TRANSFER|audio_build_interface'
```

The bench microphone `08bb:2902` enumerated with a mono input endpoint
at `0x82`, on interface 1, alternate setting 1. `io-snd` attached to it
and failed to create its PCM node. The port includes an explicit direct
capture option for this device. Build with `make usb-mic` and bundle
with `--usb-mic build/picar-usb-mic`.

```c native/usb_mic.c
int status = usbd_setup_isochronous_stream(urb, URB_DIR_IN | URB_ISOCH_ASAP
                                           | URB_SHORT_XFER_OK, 0, bytes,
                                           PACKET_BYTES * PACKETS_PER_REQUEST, packets,
                                           PACKETS_PER_REQUEST);
if (status == 0) {
    status = usbd_io(urb, pipe, completed, ready, 1000);
}
```

`usbd_io()` submits the USB request block to the QNX USB manager. The
completion callback posts a semaphore. Once it arrives, the recording
thread inspects each USB packet's actual length and status, then writes
the PCM samples. This device needs root access to the USB manager on the
Quick Start image.

```sh
sudo python3 -m qnx_picar --hardware record usb-mic.wav --seconds 1 --usb-mic
python3 -c "import wave; w=wave.open('usb-mic.wav','rb'); print(w.getparams()); w.close()"
```

**Checkpoint** One second contains 48,000 frames of mono 16-bit PCM.
The microphone is capture-only. Playback uses a separate audio endpoint.
[QNX endpoint I/O](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_USB_IO_endpoints.html)

## 11. Follow camera data through QNX pulses

On QNX, a camera capture path starts at a configured Sensor Framework unit.
Use the QNX example to discover units, then start the test-pattern source
if unit 1 is listed.

```sh
camera_example2_events
camera_example2_events -u 1
```

Wait for `CAMERA_STATUS_VIEWFINDER_ACTIVE` and channel averages. Press a
key to exit. The PiCar kit's OV5647 module uses CSI. It needs a
compatible QNX sensor and CSI driver. The Quick Start image documents the
Camera Module 3 and certain USB cameras. On the bench PiCar, Sensor
Framework listed units 1 and 2 only. Unit 1 printed the viewfinder
status and steady channel averages from its color bars.
[QNX camera units and drivers](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#camera)

On the bench, the attached OV5647 reported its chip ID over its control
bus at `/dev/i2c4`, address `0x36`. Capturing pixels also needs a QNX
sensor driver that configures that module and the Pi's CSI receiver.
The Linux `Picamera2` script depends on the Raspberry Pi OS camera
drivers.
[QNX external camera driver model](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_Camera_sensor.html)

The port's optional snapshot helper opens a camera unit, requests
RGB8888, then creates its own QNX receive channel. After `ConnectAttach()`,
this code registers a pulse that the camera service can deliver when a
buffer is ready.

```c native/snapshot.c
struct sigevent event;
camera_eventkey_t key;
SIGEV_PULSE_INIT(&event, connection, -1, _PULSE_CODE_MINAVAIL, 0);
int result = camera_enable_viewfinder_event(camera, CAMERA_EVENTMODE_READONLY, &key, &event);
```

The event key identifies the registered camera event. The connection ID
identifies the application's destination. `camera_start_viewfinder()`
starts production. The thread can then block instead of polling for pixels.

```c native/snapshot.c
struct _pulse pulse;
uint64_t timeout = UINT64_C(5000000000);
if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, NULL, &timeout, NULL) < 0
    || MsgReceivePulse(channel, &pulse, sizeof(pulse), NULL) < 0) {
    result = errno;
} else {
    camera_buffer_t frame;
    result = camera_get_viewfinder_buffers(camera, key, &frame, NULL);
    if (result == CAMERA_EOK) {
        result = save_frame(&frame, path);
        int returned = camera_return_buffer(camera, &frame);
        if (result == 0) {
            result = returned;
        }
    }
}
```

1. `TimerTimeout()` sets a five-second bound on the blocking receive.
   `MsgReceivePulse()` returns `-1` and sets `errno` when it fails.
   Compare this with the returned error number from `devctl()`.
   [QNX pulse receive](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceivepulse.html)
2. The pulse signals availability. The frame bytes live in the buffer
   obtained by `camera_get_viewfinder_buffers()`. Keeping the buffer too
   long reduces the count available to the producer.
3. `save_frame()` walks rows using their stride, strips the fourth byte
   of each RGB8888 pixel and writes three RGB bytes per pixel into a PPM.
   The client then returns the buffer for reuse.

The supplied QNX event sample runs directly on the target. On your host,
`make camera` requires `camera/camera_api.h` and `libcamapi` for the
SDP target architecture. Add `--camera build/picar-snapshot` when
creating the bundle. On the Pi, run
`python3 -m qnx_picar --hardware snapshot frame.ppm --unit 1`. The
bench capture produced a 1280×720 P6 image. Substitute a physical unit
listed by the QNX example when available.

**Exercise** Stream MJPEG from that same viewfinder.

```sh
python3 -m qnx_picar --hardware stream --unit 1
```

From the workstation, tunnel port 8080 over SSH and open
`http://127.0.0.1:8080/` in the browser.

```sh
ssh -N -L 8080:127.0.0.1:8080 qnxuser@qnxpi.local
```

The Python client reads consecutive RGB frames from a pipe, encodes
them with TurboJPEG, and shares each JPEG with connected browsers. The
server exposes a single frame at `/snapshot.jpg` and continuous
multipart JPEGs at `/stream.mjpg`. Every browser shares one Sensor
Framework session and one encoder.

```python qnx_picar/stream.py
while True:
    jpeg = encoder.encode(*read_frame(pipe))
    with self.condition:
        self.sequence += 1
        self.jpeg = jpeg
        self.condition.notify_all()
```

The capture worker advances the sequence once per encoded frame. A
browser waits for the sequence to change before it sends another
multipart segment. The worker keeps the latest frame ready while a slow
client can skip earlier frames.

## 12. Trace a complete drive

Start with a simulated drive. Follow one control iteration from sensor
properties to a commanded duty cycle.

```sh
python3 -m qnx_picar --hat v5 follow-line --seconds 1
```

| Stage | Code | Observation |
| --- | --- | --- |
| Measure clearance | `measure_echo()` in [`hat.py`](../qnx_picar/hat.py) | A timed pair of GPIO edges becomes centimeters. |
| Read the surface | `RobotHat.adc()` in [`hat.py`](../qnx_picar/hat.py) | Three command-and-reply pairs become three ADC counts. |
| Choose an action | `run_feedback()` in [`navigation.py`](../qnx_picar/navigation.py) | Range, cliff and line state produce a stop or a steering angle. |
| Drive and exit | `Motors.command()` in [`motors.py`](../qnx_picar/motors.py) | The board profile determines the native writes. Cleanup requests zero duty. |

Before driving on a surface, verify motor polarity with the wheels
lifted and calibrate the line and cliff thresholds. Place the car on a
clear floor with a dark tape line and a target ahead. Use the appropriate
revision and a supervised short run.

```sh
python3 -m qnx_picar --hardware --hat v5 follow-line --speed 20 --seconds 2 --stop-cm 25
```

**Final exercise** Center the car over the line, then shift it to the
right. Predict the two steering decisions and observe the sample output.
Place an obstacle within the threshold before a third run and verify that
the drive does not start. Record your HAT revision, ADC thresholds and
the observed stop condition.

See the [compatibility matrix](compatibility.md) for the stock camera
and audio paths, supported calibrations and remaining upstream integrations.
