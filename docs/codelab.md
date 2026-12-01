# Build and control PiCar-X with C++ on QNX

Flash QNX, deploy a native AArch64 executable, and follow each PiCar-X peripheral from its QNX interface to something you can see or measure. Finish with a timed drive, an on-device LLM mission, and a ROS 2 handoff to PiDog.

Use a PiCar-X with a Raspberry Pi 5 and Robot HAT, its stock OV5647 ribbon camera, a microSD card, a Linux or Windows workstation, and a local network. Start on the bench with the rear wheels raised. Chapter 11 brings up the physical camera. The agent lesson supplies a repeatable marker frame for a first run. Bring a second QNX target with the PiDog port for the two-board exercise.

## 1. Flash QNX on the Raspberry Pi

1. Activate a QNX Everywhere license. Install QNX SDP 8.0 and the Raspberry Pi 5 Quick Start Target Image (`com.qnx.qnx800.quickstart.rpi5`) in QNX Software Center.
2. Unpack the image from the SDP images directory as directed by its README. In Raspberry Pi Imager select **Use custom**, load the image, and verify the card you are about to overwrite. Decline Imager customization.
3. Insert the card with the Pi powered off. Connect Ethernet, or configure Wi-Fi in the boot partition's `wpa_supplicant.conf`, then turn the kit on.

The Pi firmware reads the FAT boot partition and boots the QNX image. `procnto` provides the kernel and process manager. Drivers such as the I²C resource manager run in separate processes. Deploy executables to your home directory on the writable data partition. [QNX image installation](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/install.html)

**Two robots on Wi-Fi** Run `ifconfig bcm0` on each board's console and
compare the `ether` lines. Some Pi 5 Quick Start images ship with the same
Wi-Fi MAC address. An access point can then treat both robots as one station
and disconnect the first when the second joins, even if their IP addresses
differ. QNX tracks this as QNXE-2016. [QNX Everywhere release notes](https://qnx.com/developers/docs/qnxeverywhere/rel_notes.html)

If the addresses match, use the console or SSH over Ethernet
(`ifconfig cgem0` shows the wired address). On each affected board, save a
backup and open its Wi-Fi firmware settings.

```sh
wifi_cfg='/etc/wifi/firmware/brcmfmac43455-sdio.raspberrypi,5-model-b.txt'
grep '^macaddr=' "$wifi_cfg"
test -f "$HOME/wifi-nvram.original" || cp "$wifi_cfg" "$HOME/wifi-nvram.original"
sudo vim "$wifi_cfg"
```

Set the `macaddr=` line to a locally administered unicast address assigned
to that robot. For example, a lab could reserve `02:00:00:00:10:01` for
PiCar and `02:00:00:00:10:02` for PiDog. Check both are unused on your LAN.
Save and reboot. On each console run `ifconfig bcm0` again and record the
new `ether` and `inet` values. DHCP may assign a new IP. With both robots
powered on, ping each numeric IP from your workstation. To recover, use the
console or Ethernet to copy `$HOME/wifi-nvram.original` back to the firmware
settings file with `sudo cp`, then reboot.

**Checkpoint** Run `uname -a` and `ifconfig` on the QNX console and note the PiCar's address.

## 2. Connect and deploy a first C++ executable

Use `qnxuser` on a fresh image. The initial console password is `qnxuser`. Change it with `passwd` and configure SSH key access. Set a separate SSH alias for each board so two kits advertising `qnxpi.local` are easy to distinguish. [QNX console and SSH](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/interacting-with-the-system.html)

Add this entry to `~/.ssh/config` or `%USERPROFILE%\.ssh\config`. Set `HostName` to your car's address.

```sshconfig
Host picar-qnx
    HostName PICAR_IP
    User qnxuser
    MACs hmac-sha2-256
```

From the cloned repository, activate the SDP. On Windows run `call "%USERPROFILE%\qnx800\qnxsdp-env.bat"` in Command Prompt in place of `source`.

```sh
source ~/qnx800/qnxsdp-env.sh
q++ -Vgcc_ntoaarch64le -std=c++17 -D_QNX_SOURCE lab/hello_qnx.cpp -o hello-qnx
scp hello-qnx picar-qnx:
ssh picar-qnx 'chmod u+x hello-qnx && ./hello-qnx'
```

```cpp lab/hello_qnx.cpp
utsname target{};
if (uname(&target) != 0) {
    std::cerr << "uname failed\n";
    return 1;
}
std::cout << target.sysname << " " << target.release << " " << target.machine << "\n";
```

The compiler selects QNX headers and an AArch64 target ABI. `uname()` executes on the Pi and supplies the target identity. [QNX C++ compiler reference](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/g/gcc.html)

**Checkpoint** The deployed executable prints `QNX 8.0.0 RaspberryPi5` on the tested image.

## 3. Build and deploy the QNX transport

```sh
make all
python3 scripts/bundle.py --controller build/picar-native --native build/libpicar-qnx.so --archive build/picar-qnx.tar
scp build/picar-qnx.tar picar-qnx:
ssh picar-qnx
tar -xf picar-qnx.tar
cd picar-qnx
./picar-native --hardware doctor
```

On Windows use `make PYTHON=python all` and `python scripts\bundle.py`. The application opens QNX resource-manager paths as file descriptors. Check your user groups and inspect which processes own those device interfaces.

```sh
id
ls -l /dev/i2c1 /dev/gpio/msg
sudo pidin ar | grep -E 'i2c|rpi_gpio|io-snd|sensor'
```

```cpp native/qnx_io.cpp
bound_message();
check(picar_i2c_send(i2c_.get(), address, bytes, size), "DCMD_I2C_SEND");
```

The C++ client sets a send/reply timeout, then asks the C transport to pack a `devctl()` request. The I²C manager handles the transaction in its own process. `devctl()` reports an error number directly. As you will see in the GPIO chapter, `MsgSend()` reports errors through `errno`. [QNX I²C SEND command](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SEND.html)

**Checkpoint** `doctor` prints voltage, three reflectance values, and range with the servos and drive motors idle. Set `PICAR_HAT_ADDRESS=0x15` or `0x16` if your HAT uses an alternate address.

## 4. Read the Robot HAT battery ADC

```sh
./picar-native --hardware battery
```

```cpp native/control.cpp
word(0x17 - channel, 0);
const unsigned high = io_.read_byte(address_);
const unsigned low = io_.read_byte(address_);
const unsigned counts = (high << 8) | low;
```

The HAT MCU selects analog channel A4 with `13 00 00`. It returns a 12-bit sample in two independent byte reads. The conversion is `counts × 3.3 × 3 / 4095`. The slave address sits in the QNX request header and the ADC select byte starts the payload. Give one process ownership of the HAT to keep other clients from changing the selected channel mid-read. [Robot HAT registers](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/onboard_mcu.html)

```c native/transport.c
message.header = (i2c_send_t){ .slave = {address, I2C_ADDRFMT_7BIT},
                              .len = size, .stop = 1 };
memcpy(message.data, bytes, size);
return devctl(fd, DCMD_I2C_SEND, &message, sizeof(message.header) + size, NULL);
```

**Exercise** Run `./picar-native battery` in simulation. Convert the fixture count of 3200 and compare it with 7.74 V.

## 5. Interpret three reflectance channels

```sh
./picar-native --hardware grayscale
```

```cpp native/control.cpp
Counts Car::grayscale()
{
    return {adc(0), adc(1), adc(2)};
}
```

Hold a bright surface below the module and slide a dark strip under the left, center and right channels. Record the three readings each time. Support the car and measure the readings with the floor farther away to identify a cliff signal. Keep the motors idle during calibration.

Choose a line threshold between the dark and bright readings for each sensor, and a lower cliff threshold using your measurements. The native client reads the same key/value format as the SunFounder calibration file.

```sh
cat > course.conf <<'EOF'
line_reference = [1000, 1000, 1000]
cliff_reference = [500, 500, 500]
EOF
```

Replace the example numbers with your measurements. Pass `--config course.conf` in the driving lessons. The C++ controller applies these thresholds with either the QNX bus or simulated inputs.

**Checkpoint** Identify which sensor is over the dark strip from the printed values. Show how raising the module changes your cliff readings.

## 6. Time an ultrasonic echo with QNX GPIO

```sh
./picar-native --hardware sonar
```

D2 is BCM 27 for trigger and D3 is BCM 22 for echo. Move a flat target between two marked distances. The client generates a short trigger and measures the interval between echo edges.

```cpp native/qnx_io.cpp
GpioMessage* reply = operation == read_level ? &message : nullptr;
if (MsgSend(gpio_.get(), &message, sizeof(message),
            reply, reply ? sizeof(message) : 0) == -1) {
    check(errno, "GPIO MsgSend");
}
```

The opened `/dev/gpio/msg` descriptor is a connection to the GPIO resource manager. The thread blocks for the reply or times out. This implementation polls levels through bounded IPC. Its measured edge time includes scheduling and message overhead. A system with tighter ranging requirements could timestamp edges closer to the hardware. [QNX Raspberry Pi GPIO ABI](https://github.com/qnx/Raspberry-Pi-Hardware-Component-Samples/blob/main/common/system/gpio/sys/rpi_gpio.h)

**Exercise** Run `./picar-native --scenario no-echo sonar` and explain why unavailable range makes the motion loop hold.

## 7. Trace steering, pan and tilt to servo PWM

Keep the linkage and gimbal clear. Use your saved servo offsets if your kit requires them.

```sh
./picar-native --hardware --arm servo steering 10
./picar-native --hardware --arm servo steering 0
./picar-native --hardware --arm servo tilt 10
./picar-native --hardware --arm servo tilt 0
./picar-native --hardware --arm look
```

```cpp native/control.cpp
const double angle = limit(degrees, -90, 90);
const double pulse_us = 500 + (angle + 90) * 2000 / 180;
return static_cast<unsigned>(pulse_us * period / 20'000);
```

Pan is P0, tilt P1 and steering P2. The app applies axis limits and offsets and sends a PWM value to the HAT MCU. The MCU maintains its 50 Hz pulse train between writes, leaving QNX to schedule sensor acquisition and control.

**Exercise** Use the slider to predict the steering packet at 0° and +30°. Compare its register byte with `0x20 + 2`.

## 8. Drive the rear motors on the correct HAT

Check the version printed on your board. V4 sends direction to BCM 23/24 and PWM to P13/P12. V5 drives P12/P13 and P14/P15. Raise both rear wheels off the bench before the pulse tests and substitute `v5` for V5 hardware.

```sh
./picar-native --hardware --arm --hat v4 drive 25 0.4
./picar-native --hardware --arm --hat v4 drive -25 0.4
./picar-native --hardware --hat v4 stop
```

```cpp native/control.cpp
if (target[0] * previous_[0] < 0 || target[1] * previous_[1] < 0) {
    stop();
    std::this_thread::sleep_for(std::chrono::milliseconds(20));
}
```

The controller zeros duty before reversing an active motor. If a stop write fails, it still attempts the other motor outputs. An explicit stop reports I²C errors. The destructor also attempts cleanup during unwinding. A product designer would evaluate an independent hardware inhibit for loss of the process or bus. [Robot HAT V4 wiring](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/hardware_introduction.html) · [Robot HAT V5 wiring](https://docs.sunfounder.com/projects/robot-hat-v4/en/latest/robot_hat_v5/hardware_introduction.html)

**Checkpoint** Both rear wheels reverse between commands and stop after each pulse.

## 9. Turn sensor samples into a driving decision

```sh
./picar-native --scenario obstacle follow 0.75
./picar-native --scenario cliff follow 0.75
./picar-native --scenario no-echo follow 0.75
```

```cpp native/control.cpp
if (now - sample.taken > 100ms) {
    return {Stop::stale};
}
if (!sample.range_cm || !std::isfinite(*sample.range_cm) || *sample.range_cm <= 0) {
    return {Stop::no_echo};
}
if (*sample.range_cm <= stop_cm) {
    return {Stop::obstacle};
}
```

On QNX, a monotonic timer delivers one pulse every 100 ms. The controller waits for the pulse, reads the sensors, and applies a steering and duty update only while the inputs and time budget permit it. Run the fixtures directly on QNX to exercise the same kernel timer with repeatable inputs.

```cpp native/lab.cpp
if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, nullptr, &timeout, nullptr) == -1
    || MsgReceivePulse(channel_, &pulse, sizeof(pulse), nullptr) == -1) {
    if (!interrupted) {
        throw std::system_error(errno, std::generic_category(), "control pulse");
    }
}
```

Compare `worst_wakeup_us` and `worst_sample_to_motor_us` with and without a camera stream. These are observed wake-up lateness and sample-to-write times. On an instrumented target, inspect thread scheduling and blocking in QNX System Profiler. [QNX pulse receive](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.getting_started/topic/s1_msg_MsgReceivePulse.html) · [QNX System Profiler](https://qnx.com/developers/docs/8.0/com.qnx.doc.ide.userguide/topic/sysprof_editor.html)

**Checkpoint** The obstacle fixture permits three updates and then stops. The cliff and no-echo fixtures hold before applying duty.

## 10. Follow audio through QNX services

```sh
sudo pidin ar | grep -E 'io-snd|mm-renderer'
aplay -l
arecord -l
sudo usb -avvv
```

`io-snd` exposes supported playback and capture endpoints. With an endpoint present, record using `arecord -d 1 pcm.wav` and play through `mmrplay pcm.wav`. The stock V4 speaker uses I²S and needs an audio route beyond the tested USB configuration. [QNX Quick Start audio](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#audio)

The tested `08bb:2902` mic enumerated at the USB layer. Its PCM driver logged a `BLOCK_TRANSFER` error. Try the native helper for this device. On the workstation, build and deploy it to the directory created in chapter 3.

```sh
make usb-mic
scp build/picar-usb-mic picar-qnx:picar-qnx/
```

```sh
chmod u+x picar-usb-mic
sudo ./picar-usb-mic 1 usb-mic.wav
```

```c native/usb_mic.c
int status = usbd_setup_isochronous_stream(urb, URB_DIR_IN | URB_ISOCH_ASAP
                                           | URB_SHORT_XFER_OK, 0, bytes,
                                           PACKET_BYTES * PACKETS_PER_REQUEST, packets,
                                           PACKETS_PER_REQUEST);
if (status == 0) {
    status = usbd_io(urb, pipe, completed, ready, 1000);
}
```

`io-usb-otg` executes the transfer. A completion callback posts a semaphore, so the waiting thread can inspect packet lengths and write PCM. [QNX USB endpoint I/O](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_USB_IO_endpoints.html)

**Checkpoint** A one-second recording contains 48,000 mono 16-bit samples. Explain which service handles USB discovery and which layer exposes a PCM device.

## 11. Follow camera data through QNX pulses

The camera ribbon carries two kinds of traffic. I²C sets registers on the OV5647, including its exposure and stream enable. Two high-speed CSI-2 lanes carry the pixels into the Pi 5's RP1 receiver. Reading the chip ID proves the control bus works. Seeing your scene in successive frames also exercises the lanes, DMA buffers, image processor and QNX client.

Install the Sensor Framework Base and Camera API SDK packages in your workstation's QNX SDP. From the repository, build the plugin and native client, then deploy them together. Include any other helpers your deployed exercises use.

```sh
make all camera camera-plugin usb-mic
python3 scripts/bundle.py --controller build/picar-native --native build/libpicar-qnx.so \
  --camera build/picar-snapshot --camera-plugin build/libov5647_external_camera.so \
  --usb-mic build/picar-usb-mic --archive build/picar-qnx.tar
scp build/picar-qnx.tar picar-qnx:
```

```sh
ssh picar-qnx
tar -xf picar-qnx.tar
cd picar-qnx
python3 configure_ov5647.py --unit 4
sudo python3 configure_ov5647.py --unit 4 --apply
sudo shutdown -S reboot
```

The first command in the deployed directory previews the configuration diff. On this image, unit 4 is CAM/DISP1 on `/dev/i2c4`; unit 3 is CAM/DISP0 on `/dev/i2c6`. Use the number for your ribbon connector throughout setup. The installer backs up the configuration and registers the OV5647 shared library. At boot, the Sensor service loads it alongside the Pi 5 platform driver. [Installer source](../scripts/configure_ov5647.py) · [QNX external camera and platform drivers](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_Camera_platform_serdes.html)

During initialization the plugin checks the two ID registers at `0x300a` and `0x300b`. It checks again before programming the capture mode. Each access goes through the QNX I²C resource manager. In the excerpt, `DCMD_I2C_SENDRECV` sends the high and low bytes of a register address and reads its value as one transaction. [Sensor initialization and register table](../native/ov5647_sensor.c)

```cpp native/ov5647_camera.cpp
const int result = devctl(camera.fd, DCMD_I2C_SENDRECV, &message,
                          sizeof(message.header) + sizeof(message.bytes), nullptr);
```

The QNX Pi 5 platform arms its receiver after the plugin's start callback returns. The C++ worker waits for that handoff, verifies the active port and RAW10 frame geometry, and configures the D-PHY for the OV5647 lane rate. Only then does it start the sensor. This ordering matters: on the bench, using the image's Module 3 receiver timing produced black buffers despite a successful chip-ID read. The QNX platform owns CSI interrupts, DMA and image processing and delivers 1536×864 NV12 frames on the tested port. [C++ receiver setup](../native/ov5647_link.cpp) · [Stream lifecycle](../native/ov5647_camera.cpp)

Reconnect over SSH and run the native client in the deployed directory. Cover and uncover the lens between shots. Unit 1 is available separately for a generated test pattern.

```sh
cd ~/picar-qnx
./picar-snapshot 4 scene.ppm
python3 -m qnx_picar --hardware snapshot second.ppm
python3 -m qnx_picar --hardware stream
```

The CLI selects a registered CSI camera by default. Pass `--unit 4` to either command when you want the CAM/DISP1 connector specifically.

The bench stream delivered 100 distinct 1536×864 JPEGs in 4.23 seconds over loopback. When you repeat the exercise, compare a matte white object and your mission marker in the same light. The bench's low-light sample showed a red cast that can affect color thresholds.

```c native/snapshot.c
struct sigevent event;
camera_eventkey_t key;
SIGEV_PULSE_INIT(&event, connection, -1, _PULSE_CODE_MINAVAIL, 0);
int result = camera_enable_viewfinder_event(camera, CAMERA_EVENTMODE_READONLY, &key, &event);
```

Sensor Framework delivers a pulse on the client's QNX channel when a frame is ready. The pulse wakes the waiting thread. The key identifies which viewfinder buffer it can borrow.

```c native/snapshot.c
camera_buffer_t frame;
result = camera_get_viewfinder_buffers(camera, key, &frame, NULL);
if (result == CAMERA_EOK) {
    if (settle_frames > 0) {
        --settle_frames;
    } else {
        result = save_frame(&frame, path);
        saved_photo = result == 0 && strcmp(path, "-") != 0;
    }
    int returned = camera_return_buffer(camera, &frame);
    if (result == 0) {
        result = returned;
    }
}
```

The client releases the first NV12 buffers while exposure settles. For each following frame, it reads the luma rows by stride, then locates their shared U/V rows using the chroma offset and chroma stride. It converts the samples to RGB for the PPM. Returning the borrowed buffer even when output fails lets the producer reuse it on the next frame.

On the workstation, run `ssh -N -L 8080:127.0.0.1:8080 picar-qnx` and open `http://127.0.0.1:8080/`. The browser server keeps the native client running and encodes successive frames with TurboJPEG. Compare the current JPEG at `/snapshot.jpg` to the changing scene at `/stream.mjpg`. [Stream implementation](../qnx_picar/stream.py)

**Checkpoint** Move a colored object into view. Confirm it appears in the physical photo and moves in the browser stream, then repeat chapter 9 while streaming. To restore the camera configuration, stop the clients, run `sudo python3 configure_ov5647.py --unit 4 --rollback --apply` in the deployed directory and reboot the idle robot.

## 11.1 Write a QNX camera driver

The PiCar camera answered on I²C long before it produced a usable picture. In this lab you will write the part that identifies the sensor, connect it to an actual QNX bus, and trace how the finished driver gets the first frame to a client. The first exercise runs on Linux or WSL with a C++17 compiler. The target exercise adds a QNX SDP 8 toolchain and a Pi 5 with an OV5647.

### Decide which interface to implement

Start with the interface your application's client already uses. On this image, `picar-snapshot` opens a camera unit through the QNX Camera API. The Sensor service owns that unit and loads a shared library for the sensor named in its configuration. The library runs inside the service process. A crash in the plugin can take the other camera units in that process offline. [QNX external camera and platform drivers](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_Camera_platform_serdes.html)

| Component | What it owns in this port |
| --- | --- |
| QNX I²C resource manager | The bus controller and its pathname. A client opens `/dev/i2c4` and sends it a device-control request. |
| OV5647 plugin | Chip identification, sensor registers, supported mode, start/stop and the receiver rate adjustment for this board. |
| QNX Pi 5 platform driver | CSI capture, interrupts, DMA buffers and image processing. It delivers NV12 frames to Sensor Framework. |
| Capture application | Opens `/dev/sensor/camera4` through the API, waits for a frame event, uses the buffer and returns it. |

On a different peripheral, ask whether a QNX subsystem already defines the driver interface. If your device needs its own pathname and request protocol, a standalone resource manager is another design. Its process initializes connect and I/O handler tables, registers a path with `resmgr_attach()`, and dispatches client messages to those handlers. In the camera design, the existing bus manager and Sensor service already supply both application-facing interfaces. [QNX resource manager skeleton](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.resmgr/topic/skeleton_SIMPLE_ST_EG.html)

### Write the probe on your workstation

Use the repository root or unzip the [probe exercise files](../codelab/driver-probe/) and work from the extracted root. Open `codelab/driver-probe/probe.cpp`. Its argument pairs an opaque context with two functions. A test can supply a fake sensor at that boundary. On QNX the context carries the open bus descriptor. [Bus contract](../native/ov5647_sensor.h)

```c native/ov5647_sensor.h
struct ov5647_bus {
    void *context;
    int (*read_reg)(void *context, uint16_t reg, uint8_t *value);
    int (*write_reg)(void *context, uint16_t reg, uint8_t value);
};
```

```sh
mkdir -p build
c++ -std=c++17 -Inative codelab/driver-probe/check_probe.cpp \
    codelab/driver-probe/probe.cpp -o build/check-probe
./build/check-probe
```

The starter compiles. The matching-chip test fails because the stub returns `ENOSYS`. Replace that return with the following behavior, then repeat the compile and run.

1. Call `bus->read_reg(bus->context, 0x300a, &high)`. On error, immediately return the callback's status. Otherwise read `0x300b` into `low` with the same error handling.
2. Return zero for `high == 0x56` and `low == 0x47`. Return `ENODEV` for any other pair of successfully read bytes. Keep the argument validation in the starter.
3. Give the probe no register writes. Several chips can acknowledge the same bus address. A mode write intended for another chip could change its operating state.

**Checkpoint** The checker prints five `PASS` lines and exits zero. Inspect the timeout case. The first read succeeded, the second timed out, and the caller must receive `ETIMEDOUT`. Compare your implementation with the production function `ov5647_probe`. [Checker](../codelab/driver-probe/check_probe.cpp) · [Reference implementation](../native/ov5647_sensor.c)

### Connect the same probe to QNX

In `codelab/driver-probe/qnx_probe.cpp`, replace the `ENOSYS` assigned to `status` with a `devctl()` call using the starter's `port.fd`. The sensor has a 7-bit slave address of `0x36`, a 16-bit register address and 8-bit values. To read its high ID byte, send the two bytes `30 0a` to the slave, then receive one byte in the same transaction. This is the corresponding code in the production adapter.

```cpp native/ov5647_camera.cpp
message.header.send_len = 2;
message.header.recv_len = 1;
message.header.stop = 1;
message.bytes[0] = static_cast<uint8_t>(reg >> 8);
message.bytes[1] = static_cast<uint8_t>(reg);
const int result = devctl(camera.fd, DCMD_I2C_SENDRECV, &message,
                          sizeof(message.header) + sizeof(message.bytes), nullptr);
if (result == EOK) *value = message.bytes[0];
return result;
```

The resource manager receives an `i2c_sendrecv_t` followed by a buffer large enough for either direction. It executes the send and receive together, so another client's transaction cannot slip between register selection and readback. The returned byte occupies the start of that same buffer. Read it only after `EOK`. An `open()` failure supplies `errno`; this `devctl()` call returns the error number directly. [QNX combined I²C transaction](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SENDRECV.html)

With the QNX environment loaded on the workstation, build the target reader with **your** probe. On the tested PiCar, CAM/DISP1 uses `/dev/i2c4`. Use `/dev/i2c6` for CAM/DISP0. Run it with the camera idle. The elevated command gives this diagnostic access to the bus on the stock image.

```sh
q++ -Vgcc_ntoaarch64le -std=c++17 -D_QNX_SOURCE -Inative \
    codelab/driver-probe/qnx_probe.cpp codelab/driver-probe/probe.cpp -o build/bench-probe
scp build/bench-probe picar-qnx:
ssh -t picar-qnx 'chmod u+x bench-probe && sudo ./bench-probe /dev/i2c4'
```

The completed reader produced this output on the PiCar.

```text
0x300a -> 0x56
0x300b -> 0x47
OV5647 detected on /dev/i2c4
```

**Checkpoint** A successful target probe identifies `0x5647` using the same function that passed the host tests. This establishes that the sensor responds on the control bus. Pixel delivery requires a separate check on the CSI link.

### Turn register access into a loadable driver

Back in the full repository, follow the C++ adapter into its exported function table. The Sensor service resolves the C-linkage symbol `external_camera_defs`. Its callbacks create a context for each unit, parse the configured bus path, initialize the device, advertise the supported frame format and manage its lifetime. The plugin's `init_camera` probes before mapping the receiver registers. [Callback definitions and exported symbol](../native/ov5647_camera.cpp)

```cpp native/ov5647_camera.cpp
api.configure_preview = configure_camera;
api.start_preview = start_camera;
api.stop_preview = stop_camera;
```

The order of those calls matters. Configuration programs a 1536×864 RAW10 sensor mode and leaves the transmitter idle. On this QNX Pi 5 platform, the service arms CSI **after** the start callback returns. Waiting inside that callback would prevent the very event the driver needs. The callback starts a worker. Its steady-clock deadline bounds the wait to two seconds, and its condition variable lets a close request wake it early.

```cpp native/ov5647_camera.cpp
if (!camera.requested) return;
if (result == EOK) result = ov5647_start(&camera.bus);
```

Here, `result` comes from `camera.link.start()`. That board-specific method checks the active lanes, virtual channel, RAW10 type and frame geometry. It selects the 400–449 Mb/s receiver range for the sensor's roughly 408 Mb/s per lane. Once the receiver is ready, the worker enables the sensor stream. During shutdown, the driver clears the request, wakes and joins the worker, then releases hardware. Joining while holding the worker's mutex would deadlock teardown. [Receiver checks](../native/ov5647_link.cpp) · [Start and stop implementation](../native/ov5647_camera.cpp)

### Check the driver at each boundary

From the full checkout, run the production register tests on the host. With the QNX SDP and Sensor Framework headers installed as in chapter 11, build the AArch64 shared library and check the symbol the loader needs.

```sh
make test-ov5647
make camera-plugin
ntoaarch64-nm -D --defined-only build/libov5647_external_camera.so | grep external_camera_defs
```

Expect `OV5647 sensor register tests passed` and a defined data symbol named `external_camera_defs`. The first checks register sequences and failure cleanup. The second checks the plugin's exported name. For the board check, use the bundle, installer preview and rollback commands in [the camera bring-up chapter](#11-follow-camera-data-through-qnx-pulses).

On the target, inspect `ls -l /dev/sensor/camera4` and `slog2info -b sensor_service` after loading the plugin. A missing node sends you back to the unit configuration, library loading and probe. If the node exists, take a photo, cover the lens and take a second photo. Verify that the scene changes, then stop and reopen the client. That final sequence exercises the receiver, buffer delivery and teardown across two sessions.

## 12. Trace a complete drive

Verify the wheel direction on the raised car. After calibration, place the car on a level course with a line, clear space and a flat obstacle. Supervise a short run.

```sh
./picar-native --hardware --arm --hat v4 --config course.conf follow 2
```

Watch the steering correct toward the line, then repeat with the obstacle in view of the range sensor. Use the stop reason and timing counters to explain what happened. The GPIO service delivered echo levels, the C++ loop chose a steering and duty update, and the I²C client sent the command to the HAT.

**Exercise** Lower one of the simulated sensor values beneath its cliff threshold or move a target within range on the bench. Compare the two stop paths.

## 13. Give the PiCar a local LLM mission

Use QNX's AArch64 `llama-server` package and CPU inference. The official 8.0.3 extra repository supplies the version below. The Quick Start 8.0.5 image lists that repository alongside its own. [QNX llama.cpp codelab](https://qnx.github.io/codelabs/running-llama-cpp-qnx/index.html) · [QNX packages](https://repo.oss.qnx.com/8.0.3/extra/aarch64/)

`llama.cpp` supplies the GGUF loader, text generation, grammar and local HTTP server in one runtime. QNX also packages ONNX Runtime for executing ONNX graphs, which fits a separate vision model. TensorRT Edge-LLM supports QNX deployments on compatible NVIDIA targets. This exercise uses the Pi 5's CPU with no GPU dependency. [QNX ONNX Runtime packages](https://repo.oss.qnx.com/8.0.5/extra/aarch64/) · [NVIDIA TensorRT Edge-LLM for QNX](https://nvidia.github.io/TensorRT-Edge-LLM/0.11.0/user_guide/getting_started/installation.html)

```sh
sudo apk --no-cache add llama.cpp=0.0.9006-r1 llama-server=0.0.9006-r1
```

Download the [Qwen2.5 0.5B Instruct Q4_K_M GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) on the workstation, copy it to the PiCar bundle, and start a loopback server in a separate PiCar session.

```sh
export LD_LIBRARY_PATH="/usr/lib/llama.cpp${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
llama-server -m qwen2.5-0.5b-instruct-q4_k_m.gguf -ngl 0 --device BLAS -c 1024 -t 2 --host 127.0.0.1 --port 8081
```

Ask the robot to approach a blue marker it can see and look around when it stops. The first run supplies a generated camera frame and simulates motion.

```sh
python3 lab/agent_mission.py --require-standoff --task 'Drive toward the blue marker and look around there.'
python3 lab/agent_mission.py --require-standoff --hide-marker
```

```cpp native/perception.cpp
const auto [red, green, blue] = pixel;
if (blue > 110 && blue >= red + 45 && blue >= green + 45) {
    column_sum += x;
    ++hits;
}
```

The C++ detector reports marker visibility, bearing, and image coverage. The model gets marker visibility and the instruction. A grammar restricts its response to a digit, which the client maps to `HOLD`, `LOOK`, or `APPROACH_AND_LOOK`. The client removes the approach choice when no marker is visible. `--require-standoff` also holds if the model picks a stationary scan for an approach task. [llama.cpp grammars](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md)

```python lab/agent_mission.py
with urlopen(request, timeout=45) as response:
    result = json.loads(response.read(65537))
generated = result.get("content")
if not isinstance(generated, str) or generated.strip() not in allowed:
    raise ValueError("model returned an unrecognized mission")
return allowed[generated.strip()]
```

The model runs outside the 100 ms control loop. After inference and before each short approach, the mission takes a fresh image. The C++ controller limits motion and applies its range, cliff and timing checks. At sonar stand-off, the car stops and pans.

**Exercise** Run `python3 lab/agent_mission.py --replay-intent APPROACH_AND_LOOK --scenario no-echo`. Confirm that the C++ guard holds. For a physical run, verify that the blue marker is visible in a chapter 11 photo and stop the browser stream to release the camera. Add `--hardware --arm --hat v4 --config course.conf --camera-unit 4` for the tested CAM/DISP1 connector. Use a single blue marker attached to a flat obstacle and verify the sonar can see that same obstacle.

## 14. Coordinate PiCar and PiDog over ROS 2

Use **ROS 2 Jazzy with Fast DDS** between devices. It gives the agents a typed topic, discovery, explicit QoS, and tools for inspecting live traffic. Fast DDS carries those topics on the DDSI-RTPS wire protocol. QNX messages and pulses handle local I/O and timing. QNX POSIX Publish Subscribe fits state shared between local processes. Direct DDS fits systems that need DDS interoperability with a smaller application stack. [QNX ROS 2 port](https://github.com/qnx-ports/build-files/blob/main/ports/ros2/ros2-jazzy/README.md) · [OMG DDSI-RTPS](https://www.omg.org/spec/DDSI-RTPS/) · [QNX POSIX Publish Subscribe](https://github.com/qnx/qnx-posix-publish-subscribe)

Copy the PiCar lab bundle to PiDog as well as PiCar. Deploy the separate [PiDog port](https://github.com/JeffinWithYa/qnx-pidog-port) on the PiDog for its head worker. Install Jazzy on each QNX host. Build the package in each deployed lab bundle, set a common ROS domain, and use a new mission ID for each exercise.

```sh
sudo apk --no-cache add ros2-jazzy=20260128-r1 python3-dev python3-numpy-dev
. /opt/ros/jazzy/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=24 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
colcon build --merge-install --base-paths ros2 --cmake-args -DCMAKE_BUILD_TYPE=Release
. install/setup.sh
```

The [Fast DDS profile](../ros2/fastdds-qnx.xml) selects UDPv4 for the participant. The QNX Fast DDS build reported shared memory transport unavailable during bring-up. Start the roles in separate SSH sessions with the same domain and profile. On each board, set `ROS_STATIC_PEERS` to the other board's current IP to give discovery a unicast destination. Use `route -n get PEER_IP` to see whether the selected interface is Wi-Fi (`bcm0`) or Ethernet (`cgem0`). You can also run both roles on one target. These commands select simulated workers.

```sh
# PiDog terminal
ros2 run qnx_robot_mission mission_peer pidog survey01
# PiCar terminal
ros2 run qnx_robot_mission mission_peer picar survey01
```

PiDog publishes readiness. PiCar starts its local mission and publishes stand-off after its worker completes. PiDog starts a head survey and acknowledges completion. For a model-backed handoff, start the chapter 13 loopback model server on each board. The following commands use live inference with simulated motion.

```sh
# PiDog terminal, with the PiDog port bundle deployed
ros2 run qnx_robot_mission mission_peer pidog survey02 python3 lab/pidog_survey.py --pidog-root "$HOME/pidog-qnx" --model-port 8081
# PiCar terminal, with llama-server running
ros2 run qnx_robot_mission mission_peer picar survey02 python3 lab/agent_mission.py --require-standoff
```

```cpp ros2/qnx_robot_mission/src/mission_peer.cpp
auto qos = rclcpp::QoS(rclcpp::KeepLast(1)).reliable().durability_volatile()
               .deadline(400ms).lifespan(lease);
```

The topic keeps the latest status with reliable, volatile delivery and sample expiration. Each node also checks role, mission ID, increasing sequence, and a peer lease measured on its steady clock. If that lease expires during work, it cancels the local worker and holds. Remote messages do not supply an actuator value or executable. PiDog's hardware worker takes `--hardware --arm --config PATH` and exercises its head group. PiCar uses the local gates from chapter 13. [ROS 2 QoS policies](https://github.com/ros2/ros2_documentation/blob/rolling/source/ROS-Framework/interfaces/topics/About-Quality-of-Service-Settings.rst)

Read the two terminal logs together. PiCar should report `intent=APPROACH_AND_LOOK source=llama-server` and `local stand-off`. PiDog should receive `peer stand-off`, report `intent=LOOK`, and publish `local surveyed`. Seeing `peer surveyed` on PiCar confirms the acknowledgment made the return trip.

**Final exercise** Watch the exchange with `ros2 topic echo`. With a fresh ID, stop the PiDog peer while PiCar's local worker is active and check for `local hold`. The Quick Start lab demonstrates bounded commands and fault handling. A production safety case also requires hazard analysis, the appropriate certified platform, and independent safety mechanisms. [QNX OS for Safety](https://qnx.software/en/software/products-and-solutions/qnx-os-and-os-for-safety)
