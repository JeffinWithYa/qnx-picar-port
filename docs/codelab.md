# Build and control PiCar-X with C++ on QNX

> ## Learning outcomes
>
> - Deploy a C++ program to PiCar-X.
> - Explain how QNX connects the program to the robot’s sensors and motors.
> - Verify that PiCar and PiDog complete a shared mission.
> - Deliver a motor configuration update to PiCar over the network and verify rollback.
> - Verify that the ultrasonic controller stops PiCar after the local AI agent crashes.

We ported the driving and sensor controls from SunFounder’s original PiCar-X kit libraries to QNX 8. On Raspberry Pi OS, the **PiCar-X** Python library provides car commands such as `set_dir_servo_angle(10)`. It uses SunFounder’s **Robot HAT** library to send that steering command to the servo through the add-on board. Our port keeps familiar Python calls and implements the hardware access through QNX device services.

- [PiCar-X on QNX](https://github.com/JeffinWithYa/qnx-picar-port) **(full codelab source)**
- [QNX Python port](../qnx_picar/car.py)
- [Original SunFounder PiCar-X library](https://github.com/sunfounder/picar-x)
- [Original SunFounder Robot HAT library](https://github.com/sunfounder/robot-hat)

The lessons link to the source files they use for the sensors, motors, audio, camera, and robot coordination.

### Prerequisites

- An assembled PiCar-X: a Raspberry Pi 5, Robot HAT with its battery installed, the stock OV5647 ribbon camera connected, and the kit sensors, servos, and motors mounted and wired.

<div class="photo-pair">
<figure>
<img src="../production/media/picar-x-front.jpg" alt="PiCar-X on the bench. The camera gimbal, ultrasonic sensors, and grayscale module are at the front, and the monitor shows the QNX 8.0 Quick Start welcome screen.">
<figcaption>Front view, with the QNX welcome screen</figcaption>
</figure>
<figure>
<img src="../production/media/picar-x-top.jpg" alt="Top view of the assembled PiCar-X. The Robot HAT is on the chassis, the camera ribbon runs to the gimbal, and the steering servo and wheels are mounted.">
<figcaption>Robot HAT, camera ribbon, and steering servo</figcaption>
</figure>
</div>

- Optionally, verify the car on Raspberry Pi OS with the original [SunFounder PiCar-X](https://github.com/sunfounder/picar-x) and [Robot HAT](https://github.com/sunfounder/robot-hat) libraries before you flash this QNX version onto the same board.
- A microSD card you can overwrite and a Windows or Linux workstation.
- Python 3.11 or later, GNU Make, Git, OpenSSH, and Raspberry Pi Imager on the workstation. Chapter 1 activates a QNX Everywhere license and installs SDP 8.0 with the Raspberry Pi 5 Quick Start image.
- A clear bench. Keep the rear wheels of the PiCar-X raised until a lesson asks you to drive.
- For later lessons: the kit camera in chapter 11, a USB microphone if you record audio, and a second QNX target running the [PiDog port](https://github.com/JeffinWithYa/qnx-pidog-port) for the two-board exercise. The agent lesson can start from a supplied marker frame.

## 1. Flash QNX on the Raspberry Pi

> ### Learning outcomes
>
> - Boot the Raspberry Pi 5 from a QNX microSD card.
> - Confirm QNX is running and find the Pi’s network address.
> - Locate the boot image in the memory map that startup gives QNX.

These QNX Everywhere videos follow the same setup: [get a license](https://youtu.be/iX4iWnKJRaA), [install SDP 8 on the workstation](https://youtu.be/JJ8kQssB6TU), and [flash and boot the Raspberry Pi 5 Quick Start image](https://youtu.be/zrk8L-q_fCU).

1. Activate a QNX Everywhere license. In QNX Software Center, install the QNX Software Development Platform (SDP) 8.0, which provides the workstation tools, and the Raspberry Pi 5 Quick Start Target Image (`com.qnx.qnx800.quickstart.rpi5`), which goes on the card.
2. Unpack the image from the SDP images directory as directed by its README. In Raspberry Pi Imager select **Use custom**, load the image, and verify the card you are about to overwrite. Decline Imager customization.
3. Insert the card with the Pi powered off. Connect Ethernet, or configure Wi-Fi in the boot partition's `wpa_supplicant.conf`, then turn the kit on.

The Pi firmware reads the boot partition on the card. QNX then runs startup code written for this board. It records such details as available memory and timer hardware in a **system page** that it hands to `procnto`. That program contains the microkernel, which schedules work, and the process manager, which starts programs. The boot script can now launch services such as device drivers.[^1]

On a PC, startup is often reached from the BIOS or a small initial program loader. On this Pi, the board firmware is that earlier step.

![Boot sequence on the Raspberry Pi 5 Quick Start image. Pi firmware reads the card, QNX startup fills the system page, procnto starts the microkernel and process manager, the boot script launches drivers, and your program runs later from writable storage.](../production/diagrams/picar-qnx-boot.svg)

On the **Pi console**, find the early image filesystem, a set of files packaged with QNX so it can start before mounting writable storage.

```sh
pidin syspage=asinfo | grep imagefs
ls /proc/boot
df
```

The first line asks QNX’s inspection tool, `pidin`, for the system page’s address-space information. Look for the memory range labeled `imagefs`. The second command lets you browse files from that image. Use `df` to locate the separately mounted data filesystem. Your home directory on that writable storage is where you will copy the car program in the next lesson.[^2][^3]

**Two robots on Wi-Fi** As of the September 16, 2026 QNX Everywhere release notes, duplicate Wi-Fi MAC addresses are a known issue on the Raspberry Pi 5 Quick Start image (QNXE-2016). That update’s image package is `com.qnx.qnx800.quickstart.rpi5` version 0.5.0, and it supports SDP 8.0.5.[^4] Run `ifconfig bcm0` on each board and compare the `ether` lines. Some Pi 5 Quick Start images ship with the same Wi-Fi MAC address. An access point can then treat both robots as one station and disconnect the first when the second joins, even if their IP addresses differ.

The `picar-qnx` SSH name is created in the next lesson, so these commands use each board’s address. The Quick Start SSH server accepts the `hmac-sha2-256` algorithm. The first password is `qnxuser`. If Wi-Fi has already dropped a board, read its Ethernet address on the console with `ifconfig cgem0` and use that address.

**On the workstation** Accept the host key when SSH asks.

```bat tab=windows
ssh -o MACs=hmac-sha2-256 qnxuser@PICAR_IP "ifconfig bcm0"
ssh -o MACs=hmac-sha2-256 qnxuser@PIDOG_IP "ifconfig bcm0"
```

```sh tab=linux
ssh -o MACs=hmac-sha2-256 qnxuser@PICAR_IP 'ifconfig bcm0'
ssh -o MACs=hmac-sha2-256 qnxuser@PIDOG_IP 'ifconfig bcm0'
```

If the `ether` values match, give each board a locally administered unicast address. For example, a lab could reserve `02:00:00:00:10:01` for PiCar and `02:00:00:00:10:02` for PiDog. Check both are unused on your LAN. `BOARD_IP` below is the Ethernet address of the board you are changing. The editor needs an interactive session, so connect first.

```bat tab=windows
ssh -o MACs=hmac-sha2-256 qnxuser@BOARD_IP
```

```sh tab=linux
ssh -o MACs=hmac-sha2-256 qnxuser@BOARD_IP
```

**On the board** In that SSH session, save a backup and open the Wi-Fi firmware settings.

```sh
wifi_cfg='/etc/wifi/firmware/brcmfmac43455-sdio.raspberrypi,5-model-b.txt'
grep '^macaddr=' "$wifi_cfg"
test -f "$HOME/wifi-nvram.original" || cp "$wifi_cfg" "$HOME/wifi-nvram.original"
sudo vim "$wifi_cfg"
```

Set the `macaddr=` line to the address you reserved for this robot. Save the file, then reboot.

```sh
sudo shutdown -S reboot
```

Reconnect after the reboot. DHCP may assign a new IP, so use the Ethernet address again if Wi-Fi is not up yet. Record the new `ether` and `inet` values from `ifconfig bcm0`. Substitute those `inet` values for the ping targets. Repeat for the other board.

```bat tab=windows
ssh -o MACs=hmac-sha2-256 qnxuser@BOARD_IP "ifconfig bcm0"
ping -n 2 PICAR_IP
ping -n 2 PIDOG_IP
```

```sh tab=linux
ssh -o MACs=hmac-sha2-256 qnxuser@BOARD_IP 'ifconfig bcm0'
ping -c 2 PICAR_IP
ping -c 2 PIDOG_IP
```

To restore the original firmware settings, connect over Ethernet and copy the backup back. The Windows command is for Command Prompt, where `$HOME` is left for the QNX shell to expand.

```bat tab=windows
ssh -o MACs=hmac-sha2-256 qnxuser@BOARD_IP "sudo cp $HOME/wifi-nvram.original /etc/wifi/firmware/brcmfmac43455-sdio.raspberrypi,5-model-b.txt && sudo shutdown -S reboot"
```

```sh tab=linux
ssh -o MACs=hmac-sha2-256 qnxuser@BOARD_IP 'sudo cp "$HOME/wifi-nvram.original" /etc/wifi/firmware/brcmfmac43455-sdio.raspberrypi,5-model-b.txt && sudo shutdown -S reboot'
```

**Checkpoint** Run `uname -a` and `ifconfig` on the QNX console and note the PiCar's address.

[^1]: [QNX startup tasks](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.building/topic/startup/startup_tasks.html)
[^2]: [QNX pidin](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/p/pidin.html)
[^3]: [Pi Quick Start filesystem layout](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/qnxos_on_rpi.html)
[^4]: [QNX Everywhere release notes](https://qnx.com/developers/docs/qnxeverywhere/rel_notes.html)

## 2. Connect and deploy a first C++ executable

> ### Learning outcomes
>
> - Build a C++ program on your workstation for the Raspberry Pi.
> - Copy the program to the Pi, run it, and verify from its output that it ran on QNX.

In the next few steps you will sign in to the fresh QNX image, give PiCar its own SSH name, build a small C++ program on your workstation, and run that program on the Pi. Use `qnxuser` on a fresh image. The initial console password is `qnxuser`. Change it with `passwd` and configure SSH key access. Set a separate SSH alias for each board so two kits advertising `qnxpi.local` are easy to distinguish.[^1]

Open your SSH configuration file on the workstation.

```bat tab=windows
if not exist "%USERPROFILE%\.ssh" mkdir "%USERPROFILE%\.ssh"
if not exist "%USERPROFILE%\.ssh\config" (type nul > "%USERPROFILE%\.ssh\config")
notepad "%USERPROFILE%\.ssh\config"
```

```sh tab=linux
mkdir -p ~/.ssh
vi ~/.ssh/config
```

Add this entry and set `HostName` to your car's address.

```sshconfig
Host picar-qnx
    HostName PICAR_IP
    User qnxuser
    MACs hmac-sha2-256
```

Clone the [PiCar-X QNX repository](https://github.com/JeffinWithYa/qnx-picar-port) on your workstation if you haven’t already.

```sh
git clone https://github.com/JeffinWithYa/qnx-picar-port.git
cd qnx-picar-port
```

From the repository root, activate the SDP, build the executable and run it on the PiCar. Adjust the SDP path if you installed it elsewhere.

**Source** [`lab/hello_qnx.cpp`](../lab/hello_qnx.cpp). QNX supplies the environment script with the installed SDP.[^2]

```bat tab=windows
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
q++ -Vgcc_ntoaarch64le -std=c++17 -D_QNX_SOURCE lab/hello_qnx.cpp -o hello-qnx
scp hello-qnx picar-qnx:
ssh picar-qnx "chmod u+x hello-qnx && ./hello-qnx"
```

```sh tab=linux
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

The compiler builds for the Pi’s 64-bit Arm processor and the QNX rules for loading and linking programs. The workstation’s `scp` command copies the file over Secure Shell (SSH). The last line uses SSH to start it on the board, where `uname()` asks the running operating system for its identity. These steps work from a terminal with the QNX toolchain and SSH.[^3][^4]

You can also build and debug from an IDE. The QNX Toolkit for Visual Studio Code is the SDP 8 extension for editing, building, running, and debugging a program on the Pi. Watch the toolkit video for a Hello World session, then use the guide and the Marketplace page to install the extension.[^5][^6][^7] QNX Momentics is the other development environment. If you use either IDE to inspect the target, its target agent, `qconn`, provides debugging and system information. It plays a different role from the SSH server used here.[^8]

**Checkpoint** The deployed executable prints `QNX 8.0.0 RaspberryPi5` on the tested image.

[^1]: [QNX console and SSH](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/interacting-with-the-system.html)
[^2]: [QNX environment setup](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.prog/topic/devel_OS_version.html)
[^3]: [Hello program](../lab/hello_qnx.cpp)
[^4]: [QNX compiler driver](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/q/qcc.html)
[^5]: [How to build, run, and debug QNX apps in VS Code](https://youtu.be/MKWECQRyKpE)
[^6]: [QNX Toolkit for VS Code](https://www.qnx.com/developers/docs/qnxtoolkit/)
[^7]: [QNX Toolkit on the Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=qnx.qnx-vscode)
[^8]: [QNX target agent](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/q/qconn.html)

## 3. Build and deploy the QNX transport

> ### Learning outcomes
>
> - Deploy the PiCar software and run its diagnostics with the car stationary.
> - Identify the QNX services that connect the program to the Robot HAT and the Pi’s pins.
> - Use the SEND and REPLY thread states to tell which part of a request is still waiting.

**On the workstation** Use the SDP shell from chapter 2. Build the port, copy the bundle and connect to PiCar.

**Sources** [`Makefile`](../Makefile) · [`scripts/bundle.py`](../scripts/bundle.py)

```bat tab=windows
make PYTHON=python all
python scripts\bundle.py --controller build/picar-native --native build/libpicar-qnx.so --archive build/picar-qnx.tar
scp build/picar-qnx.tar picar-qnx:
ssh picar-qnx
```

```sh tab=linux
make all
python3 scripts/bundle.py --controller build/picar-native --native build/libpicar-qnx.so --archive build/picar-qnx.tar
scp build/picar-qnx.tar picar-qnx:
ssh picar-qnx
```

**On PiCar** In that SSH session, unpack the bundle and run the hardware check.

**Source** [`picar-native` command-line program](../native/lab.cpp)

```sh
tar -xf picar-qnx.tar
cd picar-qnx
./picar-native --hardware doctor
```

The Robot HAT is the add-on board that controls the car’s sensors and motors. It talks to the Pi over **I²C** (Inter-Integrated Circuit), a two-wire bus. The sonar uses **GPIO** (general-purpose input/output), pins the Pi can read or drive high or low.

A QNX **resource manager** is an ordinary program that behaves like part of the operating system. It registers a name in the pathname space, which the process manager maintains, and then serves POSIX calls such as `open()` and `devctl()` on that name. The manager can front real hardware, which is what the I²C and GPIO services do, or it can be a software service with no pins behind it. The car program and the manager are separate processes, each with its own memory. The microkernel carries each request and reply between them. The process manager resolves `open()` to the longest matching name, so `/dev/i2c1` reaches the I²C manager rather than a manager registered only at `/dev`.

Running `./picar-native` is the step before any of those calls. The shell asks `procnto` for a new process. The process manager reads the ELF, builds that process’s address space, and starts a thread. That thread is the car. Its device calls leave the process as messages.

![How picar-native executes on QNX. The workstation builds an ELF, scp copies it to the Pi, procnto loads it as a process, and the process messages the I²C and GPIO resource managers.](../production/diagrams/picar-qnx-program-execution.svg)

On PiCar, check the account, the two device paths and the running managers.

```sh
id
ls -l /dev/i2c1 /dev/gpio/msg
sudo pidin ar | grep -E 'i2c|rpi_gpio|io-snd|sensor'
```

```cpp native/qnx_io.cpp
bound_message();
check(picar_i2c_send(i2c_.get(), address, bytes, size), "DCMD_I2C_SEND");
```

Follow one battery request across the process boundary. First, `open("/dev/i2c1", O_RDWR)` resolves the name and asks the manager to open it for reading and writing. The returned **file descriptor** is a number the car keeps for that connection. Next, `devctl()` sends a device-control message on the connection. The manager receives the message, carries out the bus transfer and replies. Only the payload specified for the HAT goes out on the wires. On Linux the comparable device is `/dev/i2c-N`, where the request goes through the kernel’s I²C driver.[^1][^2][^3]

![I²C access on QNX and Linux. On QNX the PiCar controller and the I²C resource manager are separate user processes, and the microkernel carries the request and reply. On Linux the application enters the kernel through ioctl.](../production/diagrams/picar-i2c-qnx-linux.svg)

If the call is slow, ask **who is waiting for whom?** A car thread shown as `SEND` is waiting for a server thread to accept its request. In `REPLY`, the server has accepted the request and the car is waiting for the result. If the server was already waiting, the car can go straight to `REPLY`. QNX can temporarily give a serving thread the caller’s scheduling priority so it can finish work the caller depends on. The bus still takes time to transfer the bytes.[^4][^5]

`bound_message()` calls `TimerTimeout()` just before the operation. It asks QNX to interrupt a send or reply wait after 20 milliseconds. If a server has already accepted the message and requested control of unblocking, the kernel notifies that server to finish the request. A timeout therefore cannot promise when the motor hardware will respond. On an error, this I²C wrapper checks the number returned by `devctl()`. The GPIO wrapper in chapter 6 checks `errno` when `MsgSend()` returns −1.[^6][^7]

**Checkpoint** `doctor` prints voltage, three reflectance values, and range with the servos and drive motors idle. Set `PICAR_HAT_ADDRESS=0x15` or `0x16` if your HAT uses an alternate address.

[^1]: [How QNX opens a resource](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.resmgr/topic/skeleton_ClientSide.html)
[^2]: [QNX I²C send](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SEND.html)
[^3]: [Linux I²C device interface](https://docs.kernel.org/i2c/dev-interface.html)
[^4]: [QNX message states](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsend.html)
[^5]: [Message-driven priority inheritance](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/ipc_Priority_inheritance_messages.html)
[^6]: [Port’s timeout and error handling](../native/qnx_io.cpp)
[^7]: [QNX kernel timeout rules](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html)

## 4. Read the Robot HAT battery ADC

> ### Learning outcomes
>
> - Explain how the car turns a raw sensor reading into battery voltage.
> - Check the calculation using a simulated reading.
> - Measure the live voltage on QNX and compare it with the Robot HAT V4’s battery lights.

The **Robot HAT** is the expansion board that sits on the Raspberry Pi and connects it to the car’s hardware. The blue cylinder on the underside is the battery pack. The HAT measures it through an input labeled **A4**. An **analog-to-digital converter (ADC)** turns the electrical voltage at that input into a whole number called a **count**. Two green lights on the HAT show a rough charge level.[^1]

<div class="photo-pair">
<figure>
<img src="../production/media/picar-battery-underside.jpg" alt="Underside of the PiCar-X, with the blue battery pack between the wheels and the yellow rear motors.">
<figcaption>Battery pack on the underside</figcaption>
</figure>
<figure>
<img src="../production/media/picar-robot-hat.jpg" alt="Top view of the PiCar-X with the Robot HAT mounted on the chassis and the camera ribbon running to the gimbal.">
<figcaption>Robot HAT on the chassis</figcaption>
</figure>
<figure>
<img src="../production/media/picar-battery-lights.jpg" alt="Close-up of the Robot HAT with the battery indicator lights lit.">
<figcaption>Battery indicator lights on the HAT</figcaption>
</figure>
</div>

### Check the number with a known input

On PiCar, open the directory you deployed in chapter 3. Run the battery command in simulation first. In this mode the program uses a built-in test reading of 3200 counts and prints each step of the conversion.

**Sources** [`picar-native` battery command](../native/lab.cpp) · [Simulated readings](../native/sim_io.cpp)

```sh
cd ~/picar-qnx
./picar-native battery
```

```text
counts=3200
high=0x0c
low=0x80
assembled=12*256+128=3200
register=0x13
bytes=13 00 00
pin_v=2.58
battery_v=7.74
lights=2
```

Read the lines in order. `counts` is the 12-bit measurement, on a scale from 0 to 4095. `high` and `low` are the two bytes the HAT returns, and `assembled` puts them back together. The high byte counts groups of 256. `register` is the channel code for A4, from `0x17 - 4`, and `bytes` is the three-byte write that selects that input. `pin_v` is the voltage at A4, `counts / 4095 × 3.3`. A **voltage divider** feeds A4 one third of the pack, so `battery_v` multiplies that pin voltage by three. `lights` is how many V4 battery lights that voltage calls for.[^2]

### Read the live battery

With the battery connected and the car stationary, run the same command with `--hardware`. The lines are the same shape, filled in from the count the HAT returns this time. Compare `lights` with the two green indicators on your board while the motors are idle.[^3]

**Sources** [`picar-native` battery command](../native/lab.cpp) · [Battery voltage conversion](../native/control.cpp)

```sh
./picar-native --hardware battery
```

| Battery voltage | Battery lights on V4 |
| --- | --- |
| Above 7.6 V | Two |
| 7.15 to 7.6 V | One |
| Below 7.15 V | Zero |

The simulated run prints `lights=2` because 7.74 V is above 7.6 V. If both battery lights are off while the board is powered, charge the pack before the next driving exercise.[^4]

### Follow the reading through QNX

The program talks to the small controller chip on the HAT over **I²C** (Inter-Integrated Circuit), a two-wire connection that lets chips exchange data. On the default setup, PiCar opens `/dev/i2c1`, the device file for that connection. QNX’s **resource manager**, a separate service process, receives the program’s requests and carries out the transfers.

1. **Choose the battery input.** The HAT normally answers at device address `0x14`. The `0x` prefix means hexadecimal, a way to write numbers in base 16. The code uses `0x17 - channel` because the HAT’s channel codes count down from `0x17` for A0. That is the `register` line. `word()` sends that byte followed by two zeros, which is the `bytes` line. The device address chooses the HAT on the shared wires. The three bytes tell the HAT which input to read.[^5]
2. **Ask for the two pieces of the count.** A byte holds eight bits, so a 12-bit measurement needs two bytes. The HAT returns the high byte first and the low byte second, in two separate reads. Those are the `high` and `low` lines.
3. **Put them together.** In C++, `high << 8` moves the high byte into position, like multiplying it by 256. The `|` operator inserts the low byte in the eight positions just left empty. That is the `assembled` line. `Car::battery()` then applies the same scale the program printed as `pin_v` and `battery_v`.

```cpp native/control.cpp
word(0x17 - channel, 0);
const unsigned high = io_.read_byte(address_);
const unsigned low = io_.read_byte(address_);
const unsigned counts = (high << 8) | low;
```

The transport uses the QNX function `devctl()` to ask the resource manager to operate the device. The send request, `DCMD_I2C_SEND`, has two parts. The **header** gives the service its instructions. It contains the HAT’s address (`.slave` in the QNX structure), the number of bytes (`.len`), and a request to end this transfer with an I²C stop signal (`.stop = 1`). The **data** after the header holds the `bytes` line, the bytes the service writes to the HAT. Each subsequent `DCMD_I2C_RECV` request specifies the HAT address again and asks for one byte back.[^6][^7]

```c native/transport.c
message.header = (i2c_send_t){ .slave = {address, I2C_ADDRFMT_7BIT},
                              .len = size, .stop = 1 };
memcpy(message.data, bytes, size);
return devctl(fd, DCMD_I2C_SEND, &message, sizeof(message.header) + size, NULL);
```

Pause other programs that talk to the HAT for the live check. Imagine that the battery program selects A4, a second program selects reflectance input A0, and the battery program then asks for its two bytes. Every QNX request could succeed and the number could still describe the wrong input. The HAT remembers the most recent selection. The resource manager sees three separate requests and can serve another client between them.[^8][^9]

[^1]: [Robot HAT battery input](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/hardware_introduction.html#adc)
[^2]: [SunFounder’s conversion formula](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/hardware_introduction.html)
[^3]: [Robot HAT V4 battery indicators](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/hardware_introduction.html#battery-level-indicator)
[^4]: [PiCar-X power and battery guidance](https://docs.sunfounder.com/projects/picar-x-v20/en/latest/_shared/pi_start/power_supply_robot_hat.html#power-on)
[^5]: [Robot HAT channel selections](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/onboard_mcu.html)
[^6]: [QNX I²C send](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SEND.html)
[^7]: [QNX I²C receive](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_RECV.html)
[^8]: [Channel selection and reads](../native/control.cpp)
[^9]: [QNX transport](../native/transport.c)

## 5. Interpret three reflectance channels

> ### Learning outcomes
>
> - Measure how the three downward-facing sensors respond to a bright surface, a dark line, and a drop-off.
> - Use your readings to set thresholds the driving code can use to tell them apart.
> - Follow a strip of tape and use the controller’s output to tell why the car stopped.

The three channels are the downward-facing sensors on the black board at the front of the chassis. From the car’s point of view they are left, center, and right, which the program reads as A0, A1, and A2.

<div class="photo-pair">
<figure>
<img src="../production/media/picar-grayscale-sensor.jpg" alt="The PiCar-X three-channel infrared line sensor, mounted facing downward at the front of the chassis.">
<figcaption>Three-channel line sensor, facing the ground</figcaption>
</figure>
</div>

**Sources** [`picar-native` grayscale command](../native/lab.cpp) · [Reflectance readings](../native/control.cpp)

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

How many times does the program wait for the bus manager to reply? Each of A0, A1 and A2 needs one selection and two byte reads. The three numbers on one output line therefore took **nine separate requests**, one after the other. Keep the strip still while collecting a reference value. If it moves during the read, the left and right values can describe different positions. Later the drive loop measures its total time even when each individual bus request succeeds.[^1][^2]

Choose a line threshold between the dark and bright readings for each sensor, and a lower cliff threshold using your measurements. The native client reads the same key/value format as the SunFounder calibration file.

```sh
cat > course.conf <<'EOF'
line_reference = [1000, 1000, 1000]
cliff_reference = [500, 500, 500]
EOF
```

Replace the example numbers with your measurements. Pass `--config course.conf` in the driving lessons. The C++ controller applies these thresholds with either the QNX bus or simulated inputs.

### Follow a straight tape line

<figure class="motion-demo">
<details>
<summary>Watch PiCar follow the tape <span>11 seconds · real time</span></summary>
<img src="../production/media/picar-line-follow.gif" width="400" height="166" loading="lazy" alt="PiCar-X follows a black strip across a wood floor between rows of model trees. The tape stays beneath the front of the car as it moves.">
</details>
<figcaption>Watch where the tape meets the front of the chassis. That is where the three downward-facing sensors read the floor as PiCar drives.</figcaption>
</figure>

Lay a straight strip of black tape on the level floor you calibrated. Place PiCar with its center sensor over the tape and its outer sensors over bare floor. When only the center sensor sees tape, the car steers straight. If the tape shifts under the left or right sensor, the front wheels steer toward that side to bring the tape back to the center.

Leave the path clear and run this two-second test in the PiCar terminal. Use the HAT revision printed on your board (`v4` or `v5`).

**Sources** [`picar-native` follow command](../native/lab.cpp) · [Steering and stop decisions](../native/control.cpp)

```sh
./picar-native --hardware --arm --hat v4 --config course.conf follow 2
```

Read the line starting with `stop=`. A normal run ends with `stop=time budget`. If all three sensors see bare floor, the car stops early with `stop=line lost or ambiguous`. If any sensor reads at or below its calibrated cliff threshold, it stops with `stop=cliff threshold`.

Try the cliff case with simulated sensor readings. The wheels stay still, and `updates=0` shows that the controller detected the drop before its first drive command.

**Sources** [`picar-native` simulated follow command](../native/lab.cpp) · [Simulated sensor readings](../native/sim_io.cpp)

```sh
./picar-native --scenario cliff follow 2
```

[^1]: [Reflectance sampling](../native/control.cpp)
[^2]: [QNX bus requests](../native/qnx_io.cpp)
## 6. Time an ultrasonic echo with QNX GPIO

> ### Learning outcomes
>
> - Use the time between a sound pulse and its echo to measure the distance to a target.
> - Check how the program handles a missing echo.
> - Explain why repeated readings can differ with the target held still.

The two round transducers at the front of the car are the ultrasonic pair. One sends the pulse and the other hears the echo.

<div class="photo-pair">
<figure>
<img src="../production/media/picar-x-front.jpg" alt="Front view of the PiCar-X. The two round ultrasonic transducers face forward at the front of the car.">
<figcaption>Front view of the PiCar-X, showing the ultrasonic sensor facing forward</figcaption>
</figure>
</div>

**Sources** [`picar-native` sonar command](../native/lab.cpp) · [QNX echo measurement](../native/qnx_io.cpp)

```sh
./picar-native --hardware sonar
```

The HAT connector labeled D2 drives the trigger on GPIO pin 27. D3 reads the echo on GPIO pin 22. These are the Pi’s GPIO signal numbers. Move a flat target between two marked distances. The client briefly drives the trigger high to start a sound burst. The sensor then holds the echo pin high for the time the sound takes to reach the target and come back.

```cpp native/qnx_io.cpp
GpioMessage* reply = operation == read_level ? &message : nullptr;
if (MsgSend(gpio_.get(), &message, sizeof(message),
            reply, reply ? sizeof(message) : 0) == -1) {
    check(errno, "GPIO MsgSend");
}
```

Trace a **read** through `MsgSend()`. QNX copies the request to the GPIO manager. The manager samples the pin and replies. QNX copies the reply into the car’s `message` variable, where the client reads `value`. A **write** passes zero bytes of reply space and still waits for the manager’s success or error. That is why a successful write lets the client move on to its next instruction.[^1][^2][^3]

Where does the stopwatch start? The client repeatedly asks for the pin level, an approach called **polling**. It timestamps the replies that first report high and low. A two-millisecond high interval corresponds to about 34 cm. The delays between each electrical edge and the corresponding reply can differ, so the distance can vary even with the card held still. In a QNX driver that owns a hardware interrupt, a thread can sleep in `InterruptWait()` until the hardware signals an event. This PiCar client samples through the existing GPIO manager. Hold the card at one mark, take three readings and compare their spread with the change when you move the card to the second mark.[^4]

[^1]: [PiCar GPIO client](../native/qnx_io.cpp)
[^2]: [QNX MsgSend](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsend.html)
[^3]: [Pi GPIO message layout](https://github.com/qnx/Raspberry-Pi-Hardware-Component-Samples/blob/main/common/system/gpio/sys/rpi_gpio.h)
[^4]: [QNX interrupt wait](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/i/interruptwait.html)
## 7. Trace steering, pan and tilt to servo PWM

> ### Learning outcomes
>
> - Move the steering and camera servos and explain how a requested angle becomes an electrical pulse.
> - Use the slider to predict the bytes in a steering command.

<figure class="motion-demo">
<details>
<summary>Watch the servo sweep <span>11 seconds · 4× speed</span></summary>
<img src="../production/media/picar-servo-sweep.gif" width="360" height="396" loading="lazy" alt="On a stationary PiCar-X, the front wheels steer left and right. The camera then turns side to side and tips up and down before returning to center.">
</details>
<figcaption>Watch the front tires for steering (P2), then the camera bracket for pan (P0, side to side) and tilt (P1, up and down). The filmed sweeps use wider angles than the commands below.</figcaption>
</figure>

Keep the linkage clear. Use your saved servo offsets if your kit requires them.

**Sources** [`picar-native` servo and look commands](../native/lab.cpp) · [Servo control](../native/control.cpp)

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

Pan is P0, tilt P1 and steering P2. **Pulse-width modulation (PWM)** sets an angle by varying how long the electrical signal stays high. After applying limits and calibration, the app sends the setting to the HAT’s microcontroller, the chip that controls its outputs. The chip repeats the servo signal every 20 milliseconds. You can finish the steering command and still see the pulses on an instrument connected to P2. In chapter 9 a QNX *pulse* means a software notification that wakes a thread. Only the HAT’s electrical pulse goes to the servo pin.[^1]

**Exercise** Use the slider to predict the steering packet at 0° and +30°. Compare its register byte with `0x20 + 2`.

[^1]: [Servo timing and HAT register writes](../native/control.cpp)
## 8. Drive the rear motors on the correct HAT

> ### Learning outcomes
>
> - Identify your Robot HAT revision and check that the rear wheels turn in both directions on the bench.
> - Explain how the code stops the motors before reversing them.

Check the version printed on your board. V4 sends direction to BCM 23/24 and PWM to P13/P12. V5 drives P12/P13 and P14/P15. Raise both rear wheels off the bench before the pulse tests and substitute `v5` for V5 hardware.

<figure class="motion-demo">
<details>
<summary>Watch the rear wheels reverse <span>13 seconds · real time</span></summary>
<img src="../production/media/picar-rear-motors.gif" width="420" height="252" loading="lazy" alt="Overhead view of the two raised rear wheels spinning forward, coming to rest, then spinning in reverse and stopping again.">
</details>
<figcaption>Watch the tread on either tire. The V4 runs four seconds forward, pauses for three, then reverses for four. During each run, the motors receive power for 40% of each electrical cycle. The commands below use shorter pulses.</figcaption>
</figure>

**Sources** [`picar-native` drive and stop commands](../native/lab.cpp) · [Motor control](../native/control.cpp)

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

The controller zeros duty before reversing an active motor. If a stop write fails, it still attempts the other motor outputs. An explicit stop reports I²C errors. The destructor also attempts cleanup during unwinding. A product designer would evaluate an independent hardware inhibit for loss of the process or bus.[^1][^2]

**Checkpoint** Both rear wheels reverse between commands and stop after each pulse.

[^1]: [Robot HAT V4 wiring](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/hardware_introduction.html)
[^2]: [Robot HAT V5 wiring](https://docs.sunfounder.com/projects/robot-hat-v4/en/latest/robot_hat_v5/hardware_introduction.html)
## 9. Turn sensor samples into a driving decision

> ### Learning outcomes
>
> - Explain how a recurring QNX timer notification sets the pace of the driving loop.
> - Predict how the car handles a simulated obstacle, a drop-off, or a missing distance reading.
> - Observe the waiting thread and distinguish a late wake-up from time spent reading sensors and writing motors.

**Sources** [`picar-native` follow command](../native/lab.cpp) · [Simulated scenarios](../native/sim_io.cpp)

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

PiCar uses the repeating-timer pattern from the QNX course. `ChannelCreate()` creates a private **channel**, a place where the driving thread can receive notifications. `ConnectAttach()` connects PiCar to its own channel. `SIGEV_PULSE_INIT()` prepares a **pulse**, a small one-way notification that the timer will send over that connection. `timer_create()` pairs that event with a monotonic clock, which measures elapsed time independently of the date. `timer_settime()` asks for the first pulse after 100 milliseconds and another every 100 milliseconds after that.[^1][^2][^3]

<figure class="feedback-diagram">
<img src="../production/diagrams/picar-feedback-pulse.svg" width="440" height="409" alt="Every 100 milliseconds the QNX timer sends a pulse to PiCar’s private channel. A waiting thread becomes ready. It starts sampling once the scheduler gives it a processor.">
<figcaption>The pulse tells the thread when to sample. The thread itself reads the distance and the three ground sensors after it resumes.</figcaption>
</figure>

```cpp native/lab.cpp
if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, nullptr, &timeout, nullptr) == -1
    || MsgReceivePulse(channel_, &pulse, sizeof(pulse), nullptr) == -1) {
    if (!interrupted) {
        throw std::system_error(errno, std::generic_category(), "control pulse");
    }
}
```

`MsgReceivePulse()` takes a pulse immediately if one is already queued. Otherwise the thread waits in the `RECEIVE` state shown above. `TimerTimeout()` limits that receive wait to **200 milliseconds**. The **100-millisecond control period** is measured from the scheduled tick. If the thread resumes a full period late, the loop requests a stop before reading any sensors.[^4][^5]

**Observe a waiting thread.** Paste this block into the QNX shell from the deployed directory. It runs five seconds of simulated clear-road input. The real QNX kernel supplies the timer. The shell’s `$!` is the process ID of the program just started in the background.

**Sources** [Simulated clear road](../native/sim_io.cpp) · [Controller and timing counters](../native/lab.cpp)

```sh
./picar-native --scenario clear follow 5 &
car_pid=$!
sleep 1
pidin -p "$car_pid" threads
pidin -p "$car_pid" timers
wait "$car_pid"
```

Look in the thread-state column for `RECEIVE` between ticks. A snapshot might catch the thread running instead. In the timer listing, look for the repeating interval.[^6]

<figure class="feedback-diagram">
<img src="../production/diagrams/picar-feedback-timeline.svg" width="440" height="410" alt="Example cycle with a tick due at 0 milliseconds, sampling starting at 20, the drive command returning at 50, and the next tick due at 100. Wake-up delay is 20 milliseconds and the motor update takes another 30.">
<figcaption>In this example, reading sonar and the ground sensors, deciding where to steer, writing the steering angle, and sending the motor command all fit between the 20 and 50 ms marks.</figcaption>
</figure>

Read the final summary in **microseconds** (one thousand per millisecond). If this were the only tick, the program would print `worst_wakeup_us=20000` and `worst_sample_to_motor_us=30000`. Across a run, each counter keeps its own maximum. Compare with the `cliff` simulation above. The thread wakes and reads the sensors, but it stops before calling `drive()`. With zero completed drive updates, the second counter stays at zero.

Repeat the clear-road simulation while streaming the camera in chapter 11 and compare each counter with its earlier value. For a recording of which thread ran or waited at each instant, use System Profiler on an instrumented QNX image.[^7]

[^1]: [QNX Realtime Programming course](https://qnx.software/en/developers/get-started/training/catalog/realtime-programming-for-the-qnx-os) · “Timers, Clocks and Timeouts,” repeating-timer exercise (`reptimer.c`), and “QNX Interprocess Communication,” pulses.
[^2]: [QNX timer creation](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timer_create.html)
[^3]: [PiCar timer and drive loop](../native/lab.cpp)
[^4]: [QNX pulse receive](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceivepulse.html)
[^5]: [QNX TimerTimeout and the receive-blocked state](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html)
[^6]: [QNX pidin](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/p/pidin.html)
[^7]: [QNX System Profiler](https://qnx.com/developers/docs/8.0/com.qnx.doc.ide.userguide/topic/sysprof_editor.html)
## 10. Follow audio through QNX services

> ### Learning outcomes
>
> - Check whether QNX detects the USB microphone and exposes an audio interface.
> - Record and play back a clip to verify you captured recognizable sound.
> - Distinguish submitting a USB request from receiving its samples.

The oval speaker is mounted on the Robot HAT. The USB microphone is the small adapter plugged in beside it.

<div class="photo-pair">
<figure>
<img src="../production/media/picar-speaker-mic.jpg" alt="Close-up of the Robot HAT speaker and a USB microphone plugged in beside it.">
<figcaption>Robot HAT speaker and the USB microphone plugged in beside it</figcaption>
</figure>
</div>

```sh
sudo pidin ar | grep -E 'io-snd|mm-renderer'
aplay -l
arecord -l
sudo usb -avvv
```

Digital audio stores the level of a sound wave as a sequence of numbers, or **samples**. This representation is called **pulse-code modulation (PCM)**. A PCM endpoint is an input or output that a program can open to read or play those samples. The USB listing shows whether the bus detected the microphone. The QNX sound service, `io-snd`, supplies supported audio endpoints. Check `arecord -l` for an input and `aplay -l` for an output. With both available, record a word using `arecord -d 1 pcm.wav` and listen for it using `mmrplay pcm.wav`. The stock V4 speaker uses Inter-IC Sound (I²S), a separate digital audio connection.[^1]

The tested `08bb:2902` mic enumerated at the USB layer. Its PCM driver logged a `BLOCK_TRANSFER` error. Try the native helper for this device. On the workstation, build and deploy it to the directory created in chapter 3.

**Sources** [`Makefile`](../Makefile) · [`native/usb_mic.c`](../native/usb_mic.c)

```bat tab=windows
make PYTHON=python usb-mic
scp build/picar-usb-mic picar-qnx:picar-qnx/
```

```sh tab=linux
make usb-mic
scp build/picar-usb-mic picar-qnx:picar-qnx/
```

**On PiCar** Run the helper from the deployed directory.

**Source** [`picar-usb-mic` implementation](../native/usb_mic.c)

```sh
cd ~/picar-qnx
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

Follow one group of packets. `usbd_io()` submits the request to QNX’s USB service, `io-usb-otg`. Success here means the service accepted the work. Later the USB library calls `completed()`. It calls `sem_post()` to increment a **semaphore**, a counter the recording thread can wait on. Even if the callback runs first, that count is available when the recorder reaches its wait. Once awake, the recorder checks the transfer status and each packet’s length before writing any samples.[^2][^3]

There are two time limits to point out in the code. The `1000` in `usbd_io()` gives the USB request one second. The helper separately gives the recording thread two seconds to hear from the callback. `sem_clockwait()` uses an absolute deadline on `CLOCK_MONOTONIC`, the elapsed-time clock. Correcting the Pi’s date while it records leaves the waiting budget intact. An interrupted wait retries against that same deadline. If the wait times out, the helper asks the USB stack to abort the pipe.[^4]

[^1]: [QNX Quick Start audio](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#audio)
[^2]: [USB helper and completion callback](../native/usb_mic.c)
[^3]: [QNX USB endpoint I/O](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_USB_IO_endpoints.html)
[^4]: [QNX sem_clockwait](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/sem_clockwait.html)
## 11. Follow camera data through QNX pulses

> ### Learning outcomes
>
> - Capture a still image and verify the live camera stream.
> - Trace how a QNX pulse signals that a frame is ready and how the program turns it into an image.

The camera is the module at the front of the car, above the two ultrasonic transducers.

<div class="photo-pair">
<figure>
<img src="../production/media/picar-x-front.jpg" alt="Front view of the PiCar-X. The camera faces forward above the ultrasonic transducers.">
<figcaption>Front view of the PiCar-X, showing the camera facing forward</figcaption>
</figure>
</div>

The camera ribbon carries two kinds of traffic. I²C lets the Pi read and change settings on the OV5647 sensor, including exposure. Two high-speed lanes carry the pixels to RP1, the Pi 5’s input/output chip. That link is called Camera Serial Interface 2 (CSI-2). The platform uses direct memory access (DMA) to place image data in memory for processing. Reading the chip’s identification number checks the settings connection. Seeing your scene change in successive pictures checks the pixel path all the way to the QNX client.

Install the Sensor Framework Base and Camera API SDK packages in your workstation's QNX SDP. From the repository, build the plugin and native client, then deploy them together. Include any other helpers your deployed exercises use.

**Sources** [`Makefile`](../Makefile) · [`scripts/bundle.py`](../scripts/bundle.py) · [Camera plugin](../native/ov5647_camera.cpp) · [Snapshot client](../native/snapshot.c)

```bat tab=windows
make PYTHON=python all camera camera-plugin usb-mic
python scripts\bundle.py --controller build/picar-native --native build/libpicar-qnx.so ^
  --camera build/picar-snapshot --camera-plugin build/libov5647_external_camera.so ^
  --usb-mic build/picar-usb-mic --archive build/picar-qnx.tar
scp build/picar-qnx.tar picar-qnx:
ssh picar-qnx
```

```sh tab=linux
make all camera camera-plugin usb-mic
python3 scripts/bundle.py --controller build/picar-native --native build/libpicar-qnx.so \
  --camera build/picar-snapshot --camera-plugin build/libov5647_external_camera.so \
  --usb-mic build/picar-usb-mic --archive build/picar-qnx.tar
scp build/picar-qnx.tar picar-qnx:
ssh picar-qnx
```

**On PiCar** Preview the camera settings before applying them.

**Source** [`configure_ov5647.py`](../scripts/configure_ov5647.py)

```sh
tar -xf picar-qnx.tar
cd picar-qnx
python3 configure_ov5647.py --unit 4
sudo python3 configure_ov5647.py --unit 4 --apply
sudo shutdown -S reboot
```

The first command in the deployed directory previews the configuration diff. On this image, unit 4 is CAM/DISP1 on `/dev/i2c4`; unit 3 is CAM/DISP0 on `/dev/i2c6`. Use the number for your ribbon connector throughout setup. The installer backs up the configuration and registers the OV5647 shared library. At boot, the Sensor service loads it alongside the Pi 5 platform driver.[^1]

During initialization the plugin checks the two ID registers at `0x300a` and `0x300b`. It checks again before programming the capture mode. Each access goes through the QNX I²C resource manager. In the excerpt, `DCMD_I2C_SENDRECV` sends the high and low bytes of a register address and reads its value as one transaction.[^2]

```cpp native/ov5647_camera.cpp
const int result = devctl(camera.fd, DCMD_I2C_SENDRECV, &message,
                          sizeof(message.header) + sizeof(message.bytes), nullptr);
```

The QNX Pi 5 platform arms its receiver after the plugin's start callback returns. The C++ worker waits for that handoff, verifies the active port and RAW10 frame geometry, and configures the D-PHY for the OV5647 lane rate. Only then does it start the sensor. This ordering matters: on the bench, using the image's Module 3 receiver timing produced black buffers despite a successful chip-ID read. The QNX platform owns CSI interrupts, DMA and image processing and delivers 1536×864 NV12 frames on the tested port.[^3][^4]

Reconnect over SSH and run the native client in the deployed directory. Cover and uncover the lens between shots. Unit 1 is available separately for a generated test pattern.

**Sources** [`picar-snapshot`](../native/snapshot.c) · [`qnx_picar` command-line entry point](../qnx_picar/__main__.py) · [Camera stream](../qnx_picar/stream.py)

```sh
cd ~/picar-qnx
./picar-snapshot 4 scene.ppm
python3 -m qnx_picar --hardware snapshot second.ppm
python3 -m qnx_picar --hardware stream
```

The CLI selects a registered CSI camera by default. Pass `--unit 4` to either command when you want the CAM/DISP1 connector specifically.

The bench stream delivered 100 distinct 1536×864 JPEGs in 4.23 seconds over loopback. When you repeat the exercise, compare a matte white object and your mission marker in the same light. Before the OV5647 tuning was installed, the bench's low-light sample showed a red cast. With the tuning, whites still read a few percent blue, so set color thresholds in the light your mission uses.

```c native/snapshot.c
struct sigevent event;
camera_eventkey_t key;
SIGEV_PULSE_INIT(&event, connection, -1, _PULSE_CODE_MINAVAIL, 0);
int result = camera_enable_viewfinder_event(camera, CAMERA_EVENTMODE_READONLY, &key, &event);
```

Chapter 9 used a pulse to say “time for another control cycle.” Here it means “a preview frame is ready.” `SIGEV_PULSE_INIT()` describes the notification, and `camera_enable_viewfinder_event()` subscribes to it and returns an **event key**, a handle for that subscription. The small pulse carries a code. The pixels stay in a separate image buffer. After receiving the pulse, the application passes the key to `camera_get_viewfinder_buffers()` to borrow the available image. That same key works for successive frames.[^5][^6]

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

The client returns the first NV12 image buffers while exposure settles. For each following frame, it uses the row spacing (stride) to locate brightness and color samples and converts them to red, green and blue values for the image file. **Trace a failed save:** if `save_frame()` reports a disk error, which call still runs? `camera_return_buffer()` releases the borrowed image for reuse. Keeping buffers indefinitely would eventually leave the producer with nowhere to put the next image. Returning the image and receiving the pulse are separate steps.[^7][^8]

On the workstation, run `ssh -N -L 8080:127.0.0.1:8080 picar-qnx` and open `http://127.0.0.1:8080/`. The browser server keeps the native client running and encodes successive frames with TurboJPEG. Compare the current JPEG at `/snapshot.jpg` to the changing scene at `/stream.mjpg`.[^9]

**Checkpoint** Move a colored object into view. Confirm it appears in the physical photo and moves in the browser stream, then repeat chapter 9 while streaming. To restore the camera configuration, stop the clients, run `sudo python3 configure_ov5647.py --unit 4 --rollback --apply` in the deployed directory and reboot the idle robot.[^10]

[^1]: [QNX external camera and platform drivers](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_Camera_platform_serdes.html)
[^2]: [Sensor initialization and register table](../native/ov5647_sensor.c)
[^3]: [C++ receiver setup](../native/ov5647_link.cpp)
[^4]: [Stream lifecycle](../native/ov5647_camera.cpp)
[^5]: [Snapshot client](../native/snapshot.c)
[^6]: [QNX Camera API buffer retrieval](https://qnx.com/developers/docs/7.1/com.qnx.doc.camera/topic/camera_get_viewfinder_buffers.html)
[^7]: [Snapshot client](../native/snapshot.c)
[^8]: [QNX Camera API event mode](https://qnx.com/developers/docs/7.1/com.qnx.doc.camera/topic/manual/camera_event_mode.html)
[^9]: [Stream implementation](../qnx_picar/stream.py)
[^10]: [`configure_ov5647.py` source](../scripts/configure_ov5647.py)
## 11.1 Write a QNX camera driver

> ### Learning outcomes
>
> - Write and test code that reads the camera sensor’s identification number.
> - Verify the sensor responds on the Pi and explain what a separate image capture checks.
> - Trace how closing the camera wakes the worker and lets it finish before releasing the hardware.

The PiCar camera answered on I²C long before it produced a usable picture. In this lab you will write the part that identifies the sensor, connect it to an actual QNX bus, and trace how the finished driver gets the first frame to a client. The first exercise uses a workstation C++17 compiler. The Windows tab for that exercise uses the Windows Subsystem for Linux (WSL). The target exercise adds a QNX SDP 8 toolchain and a Pi 5 with an OV5647.

### Decide which interface to implement

Start with the interface your application's client already uses. On this image, `picar-snapshot` opens a camera unit through the QNX Camera API. The Sensor service owns that unit and loads a shared library for the sensor named in its configuration. The library runs inside the service process. A crash in the plugin can take the other camera units in that process offline.[^1]

| Component | What it owns in this port |
| --- | --- |
| QNX I²C resource manager | The bus controller and its pathname. A client opens `/dev/i2c4` and sends it a device-control request. |
| OV5647 plugin | Chip identification, sensor registers, supported mode, start/stop and the receiver rate adjustment for this board. |
| QNX Pi 5 platform driver | CSI capture, interrupts, DMA buffers and image processing. It delivers NV12 frames to Sensor Framework. |
| Capture application | Opens `/dev/sensor/camera4` through the API, waits for a frame event, uses the buffer and returns it. |

On a different peripheral, ask whether a QNX subsystem already defines the driver interface. If your device needs its own pathname and request protocol, a standalone resource manager is another design. Its process initializes connect and I/O handler tables, registers a path with `resmgr_attach()`, and dispatches client messages to those handlers. In the camera design, the existing bus manager and Sensor service already supply both application-facing interfaces.[^2]

### Write the probe on your workstation

Use the repository root or unzip the [probe exercise files](../codelab/driver-probe/) and work from the extracted root. Open [`codelab/driver-probe/probe.cpp`](../codelab/driver-probe/probe.cpp). Its argument pairs an opaque context with two functions. A test can supply a fake sensor at that boundary. On QNX the context carries the open bus descriptor.[^3]

```c native/ov5647_sensor.h
struct ov5647_bus {
    void *context;
    int (*read_reg)(void *context, uint16_t reg, uint8_t *value);
    int (*write_reg)(void *context, uint16_t reg, uint8_t value);
};
```

**Sources** [`check_probe.cpp`](../codelab/driver-probe/check_probe.cpp) · [`probe.cpp`](../codelab/driver-probe/probe.cpp)

```wsl tab=windows
mkdir -p build
c++ -std=c++17 -Inative codelab/driver-probe/check_probe.cpp \
    codelab/driver-probe/probe.cpp -o build/check-probe
./build/check-probe
```

```sh tab=linux
mkdir -p build
c++ -std=c++17 -Inative codelab/driver-probe/check_probe.cpp \
    codelab/driver-probe/probe.cpp -o build/check-probe
./build/check-probe
```

The starter compiles. The matching-chip test fails because the stub returns `ENOSYS`. Replace that return with the following behavior, then repeat the compile and run.

1. Call `bus->read_reg(bus->context, 0x300a, &high)`. On error, immediately return the callback's status. Otherwise read `0x300b` into `low` with the same error handling.
2. Return zero for `high == 0x56` and `low == 0x47`. Return `ENODEV` for any other pair of successfully read bytes. Keep the argument validation in the starter.
3. Give the probe no register writes. Several chips can acknowledge the same bus address. A mode write intended for another chip could change its operating state.

**Checkpoint** The checker prints five `PASS` lines and exits zero. Inspect the timeout case. The first read succeeded, the second timed out, and the caller must receive `ETIMEDOUT`. Compare your implementation with the production function `ov5647_probe`.[^4][^5]

### Connect the same probe to QNX

In [`codelab/driver-probe/qnx_probe.cpp`](../codelab/driver-probe/qnx_probe.cpp), replace the `ENOSYS` assigned to `status` with a `devctl()` call using the starter's `port.fd`. The sensor has a 7-bit slave address of `0x36`, a 16-bit register address and 8-bit values. To read its high ID byte, send the two bytes `30 0a` to the slave, then receive one byte in the same transaction. This is the corresponding code in the production adapter.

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

The resource manager receives an `i2c_sendrecv_t` followed by a buffer large enough for either direction. It executes the send and receive together, so another client's transaction cannot slip between register selection and readback. The returned byte occupies the start of that same buffer. Read it only after `EOK`. An `open()` failure supplies `errno`; this `devctl()` call returns the error number directly.[^6]

With the QNX environment loaded on the workstation, build the target reader with **your** probe. On the tested PiCar, CAM/DISP1 uses `/dev/i2c4`. Use `/dev/i2c6` for CAM/DISP0. Run it with the camera idle. The elevated command gives this diagnostic access to the bus on the stock image.

**Sources** [`qnx_probe.cpp`](../codelab/driver-probe/qnx_probe.cpp) · [`probe.cpp`](../codelab/driver-probe/probe.cpp)

```bat tab=windows
if not exist build mkdir build
q++ -Vgcc_ntoaarch64le -std=c++17 -D_QNX_SOURCE -Inative ^
    codelab/driver-probe/qnx_probe.cpp codelab/driver-probe/probe.cpp -o build/bench-probe
scp build/bench-probe picar-qnx:
ssh -t picar-qnx "chmod u+x bench-probe && sudo ./bench-probe /dev/i2c4"
```

```sh tab=linux
mkdir -p build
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

Back in the full repository, follow the C++ adapter into its exported function table. The Sensor service resolves the C-linkage symbol `external_camera_defs`. Its callbacks create a context for each unit, parse the configured bus path, initialize the device, advertise the supported frame format and manage its lifetime. The plugin's `init_camera` probes before mapping the receiver registers.[^7]

```cpp native/ov5647_camera.cpp
api.configure_preview = configure_camera;
api.start_preview = start_camera;
api.stop_preview = stop_camera;
```

Configuration sets the sensor to send 1536×864 raw images with ten bits per sample (RAW10) and leaves its transmitter idle. On this QNX Pi 5 platform, the service prepares the camera receiver **after** the start callback returns. Waiting inside that callback would prevent the service from reaching the step that makes the receiver ready. The callback starts a worker thread and returns. The worker gives the receiver two seconds to become ready, checking elapsed time between attempts.

```cpp native/ov5647_camera.cpp
if (!camera.requested) return;
if (result == EOK) result = ov5647_start(&camera.bus);
```

Here, `result` comes from `camera.link.start()`. That board-specific method checks the active lanes, virtual channel, RAW10 type and frame geometry. It selects the 400–449 Mb/s receiver range for the sensor's roughly 408 Mb/s per lane. Once the receiver is ready, the worker enables the sensor stream.[^8]

**What if you close the camera while the worker is waiting?** The worker and the stop callback run in the same process and share a flag called `requested`. A **mutex** is a lock that lets one thread at a time inspect or change that state. A **condition variable** lets the worker release the lock and sleep while another thread can change the flag. Look at the exact condition in the wait.

```cpp native/ov5647_camera.cpp
camera.changed.wait_for(lock, 5ms, [&camera] { return !camera.requested; });
```

The worker checks the flag with the lock held. On a five-millisecond timeout it can poll the receiver again. On close, `join_starter()` clears the flag under the same lock, releases it, and wakes the worker. The worker reacquires the lock, sees the stop request and exits. Then `join()` returns, so the driver can release the hardware. Holding the worker’s lock during `join()` would leave each thread waiting for the other. This same-process synchronization pattern works on Linux too. The reason PiCar needs it here is the order of the QNX camera callbacks.[^9][^10]

### Check the driver at each boundary

From the full checkout, run the production register tests on the workstation.

**Sources** [`Makefile`](../Makefile) · [`tests/test_ov5647.c`](../tests/test_ov5647.c)

```wsl tab=windows
make test-ov5647
```

```sh tab=linux
make test-ov5647
```

In your QNX SDP shell with the Sensor Framework headers installed as in chapter 11, build the AArch64 shared library and check the symbol the loader needs.

**Sources** [`Makefile`](../Makefile) · [Camera plugin](../native/ov5647_camera.cpp)

```bat tab=windows
make PYTHON=python camera-plugin
ntoaarch64-nm -D --defined-only build/libov5647_external_camera.so | findstr /c:"external_camera_defs"
```

```sh tab=linux
make camera-plugin
ntoaarch64-nm -D --defined-only build/libov5647_external_camera.so | grep external_camera_defs
```

Expect `OV5647 sensor register tests passed` and a defined data symbol named `external_camera_defs`. The first checks register sequences and failure cleanup. The second checks the plugin's exported name. For the board check, use the bundle, installer preview and rollback commands in [the camera bring-up chapter](#11-follow-camera-data-through-qnx-pulses).

On the target, inspect `ls -l /dev/sensor/camera4` and `slog2info -b sensor_service` after loading the plugin. A missing node sends you back to the unit configuration, library loading and probe. If the node exists, take a photo, cover the lens and take a second photo. Verify that the scene changes, then stop and reopen the client. That final sequence exercises the receiver, buffer delivery and teardown across two sessions.

[^1]: [QNX external camera and platform drivers](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_Camera_platform_serdes.html)
[^2]: [QNX resource manager skeleton](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.resmgr/topic/skeleton_SIMPLE_ST_EG.html)
[^3]: [Bus contract](../native/ov5647_sensor.h)
[^4]: [Checker](../codelab/driver-probe/check_probe.cpp)
[^5]: [Reference implementation](../native/ov5647_sensor.c)
[^6]: [QNX combined I²C transaction](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SENDRECV.html)
[^7]: [Callback definitions and exported symbol](../native/ov5647_camera.cpp)
[^8]: [Receiver checks](../native/ov5647_link.cpp)
[^9]: [Plugin startup and shutdown](../native/ov5647_camera.cpp)
[^10]: [QNX condition-variable wait](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/pthread_cond_wait.html)
## 13. Give the PiCar a local LLM mission

> ### Learning outcomes
>
> - Give PiCar a spoken task and trace it from the microphone to a camera observation.
> - Follow a sequence of tool calls from Qwen and see how each result affects its next decision.
> - Explain which decisions depend on the camera and which steering corrections happen every 100 milliseconds on QNX.

Say **“Patrol the forest. If you see a deer, alert me and call PiDog.”** Whisper Tiny turns your speech into words on PiCar. Qwen3.5-0.8B, a small language model that also accepts images, looks at a photo from the car. It can request several functions during the same task. A **tool** is a named function the application allows Qwen to request. Python checks the request, runs the function and sends its result back. The USB audio, camera images and inference all stay on the board. [Voice capture](../lab/stage_voice.py) · [Agent and tool definitions](../lab/vision_agent.py) · [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-0.8B)

![A spoken task and a PiCar photo enter the local decision loop. Qwen calls one function, receives its result, and decides again. The QNX controller owns steering and the stop checks.](../production/diagrams/picar-specialized-mission.svg)

### Set up the board once

Use the runtime from chapter 3, the USB microphone from chapter 10 and the physical camera unit from chapter 11. Use the current controller from this checkout for tape turns. Close the streaming preview to release the camera. If the runtime is already installed, copy the rebuilt controller, microphone helper and updated lab files from your workstation. [Controller build](../Makefile) · [Controller](../native/lab.cpp) · [USB microphone helper](../native/usb_mic.c)

**Sources** [Vision agent](../lab/vision_agent.py) · [Audio client](../lab/stage_voice.py) · [Controller launcher](../lab/agent_mission.py) · [PiDog service](../lab/stage_peer.py)

```bat tab=windows
scp -O build\picar-native build\picar-usb-mic picar-qnx:picar-qnx/
scp -O lab\vision_agent.py lab\stage_voice.py lab\agent_mission.py lab\stage_peer.py picar-qnx:picar-qnx/lab/
ssh picar-qnx "chmod u+x picar-qnx/picar-native picar-qnx/picar-usb-mic"
```

```sh tab=linux
scp -O build/picar-native build/picar-usb-mic picar-qnx:picar-qnx/
scp -O lab/vision_agent.py lab/stage_voice.py lab/agent_mission.py lab/stage_peer.py picar-qnx:picar-qnx/lab/
ssh picar-qnx 'chmod u+x picar-qnx/picar-native picar-qnx/picar-usb-mic'
```

Run the remaining commands **on PiCar**. In addition to Qwen's language weights, download its matching **vision projector**. It converts image features into numbers that Qwen can use alongside text. The three files total about 815 MB. NumPy handles audio samples and shrinks frames. The JPEG encoder comes from the camera chapter. [QNX llama.cpp guide](https://qnx.github.io/codelabs/running-llama-cpp-qnx/index.html) · [Whisper weights](https://huggingface.co/ggerganov/whisper.cpp/tree/5359861c739e955e79d9a303bcbc70fb988958b1) · [Qwen weights and projector](https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/tree/6ab461498e2023f6e3c1baea90a8f0fe38ab64d0)

```sh
sudo apk add whisper.cpp=0_git20260729-r0 llama-server=0.0.9006-r1 llama.cpp=0.0.9006-r1 python3-numpy
mkdir -p ~/models/picar-mission
cd ~/models/picar-mission
w=https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1
q=https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/resolve/6ab461498e2023f6e3c1baea90a8f0fe38ab64d0
curl -fL -C - -o ggml-tiny.en.bin "$w/ggml-tiny.en.bin"
curl -fL -C - -o Qwen3.5-0.8B-Q4_K_M.gguf "$q/Qwen3.5-0.8B-Q4_K_M.gguf"
curl -fL -C - -o mmproj-F16.gguf "$q/mmproj-F16.gguf"
sha256sum -c <<'EOF'
921e4cf8686fdd993dcd081a5da5b6c365bfde1162e72b08d75ac75289920b1f  ggml-tiny.en.bin
bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517  Qwen3.5-0.8B-Q4_K_M.gguf
56e4c6cfe73b0c82e3e82bc518d7591997e61d81f723fc41a586f4fa69ea2453  mmproj-F16.gguf
EOF
```

Start Qwen in one terminal and Whisper in a second. Leave both running between commands. Each service listens on the board's own loopback address. The library path on the Qwen command selects its matching math library. The `--jinja` option enables the model's chat template for tool calls. [QNX-packaged server source](https://github.com/ggml-org/llama.cpp/tree/c5a3bc39b1b0fe56954c6adb99e89b25d5e7b9cb/tools/server) · [Whisper server](https://github.com/ggml-org/whisper.cpp/tree/master/examples/server)

```sh
cd ~/models/picar-mission
LD_LIBRARY_PATH=/usr/lib/llama.cpp llama-server -m Qwen3.5-0.8B-Q4_K_M.gguf \
  --mmproj mmproj-F16.gguf --no-mmproj-offload --device none -ngl 0 \
  -c 4096 -np 1 -t 3 -tb 3 --jinja --reasoning off --host 127.0.0.1 --port 8085
```

```sh
cd ~/models/picar-mission
GGML_BACKEND_PATH=/usr/lib/libggml-cpu.so.0 whisper-server -m ggml-tiny.en.bin \
  -t 3 -ac 300 -bo 1 -bs 1 -ng -nf --host 127.0.0.1 --port 8084
```

### Speak a task with the wheels parked

Start in preview. Place a prop in view, press Enter and say **“If you see a deer, report it.”** Use the camera unit you checked in chapter 11. Watch the transcript, the camera label, each requested tool and its result. Move the prop out of view and repeat the same sentence. Compare the two runs. [Agent entry point](../lab/vision_agent.py) · [QNX camera helper](../native/snapshot.c)

```sh
cd ~/picar-qnx
python3 -u -m lab.vision_agent --unit 4
```

Read the **Qwen interpreted** line first. Whisper supplies your words. Qwen identifies the subject, the actions you requested and the condition for each action. For “Let the station know if a deer comes into view,” look for `call_pidog` with `visible` and the subject `deer`. Try “Let me know if the lane is clear of deer” with the same photo. This changes both the recipient and the condition. You can name another visible prop in your own words. The printed interpretation lets you catch a misunderstanding before moving to hardware. [Mission interpreter](../lab/vision_agent.py)

The agent rereads the transcript to check the proposed visual condition and distance, permission for travel, or whether a direct station call should happen immediately. If those readings disagree, Qwen gets one chance to revise the plan. When an action depends on sight, Qwen answers two questions about the same JPEG and the subject from the plan. Disagreement leaves the condition unknown. Qwen then chooses a function, Python checks the call, and the result goes back with its call ID. If you asked for both a report and a station survey, you can see two separate calls and the station acknowledgment in the log. A small model can still misread an instruction or agree twice about the wrong object. [Camera and tool loop](../lab/vision_agent.py)

```python lab/vision_agent.py
messages.append({"role": "tool", "tool_call_id": call_id, "content": result})
```

| Tool | What happens |
| --- | --- |
| `patrol_forest()` | Follow the tape for up to three segments of two seconds each. If the tape disappears, the controller can finish a bounded search. Between segments the car checks for a change in the camera view. Qwen inspects the next checkpoint. |
| `navigate()` | Advance one short tape checkpoint of up to 0.65 seconds and look again. |
| `report_observation()` | Log the subject and the camera finding once when the requested condition holds. The subject can be a deer, a dragon or another recognizable object. |
| `call_pidog()` | Request one head survey at PiDog’s station and wait for its acknowledgment. You can ask directly or make the call conditional, independently of logging a report. |
| `snapshot()`, `wait()`, `finish()` | Look again now, stay parked until the next 30-second observation, or end the task. |

**Try a distance condition.** With the car parked, say “When the dragon is within 20 centimeters straight ahead, ask PiDog to look around.” Check the subject, `near` condition and `within_cm` in the plan. On hardware this requires a centered camera identification and the median of three front ultrasonic readings at or below 20 cm. That echo gives the distance to a reflecting surface. Leave a clear gap around the figure so a different object cannot supply the echo. A saved photo alone cannot establish distance. Each mission supports one visual subject, and travel follows the marked tape. [Condition checks](../lab/vision_agent.py) · [Ultrasonic readings](../lab/agent_mission.py)

**Why two clocks?** The agent takes a picture immediately, after travel, or on request. While watching, it schedules the next picture 30 seconds from the last capture. If a decision crosses that time, it rechecks the view before acting. Meanwhile the native QNX controller wakes on a timer pulse every **100 milliseconds** during a driving segment. A pulse is a short kernel notification. The controller reads the floor and ultrasonic sensors again on each tick and stops on a missing echo, obstacle, cliff reading, ambiguous tape or missed deadline. The wheels stop before the next model request. [Pulse and feedback loop](../native/lab.cpp) · [Tape and sonar decisions](../native/control.cpp)

### Move onto the marked path

Measure the three downward-facing sensors over open air, black tape and bare floor as in chapter 5. Save the floor settings in your own configuration file. With the wheels parked, move the tape from under the center sensor to each outer sensor. The optional `turn_line_contrast` is the minimum difference in sensor counts between the darkest outer sensor and **each** of the other two. With that setting enabled, a clearly darker outer sensor commands a tighter turn. Broad curves give the front wheels room to steer. [Sensor check and floor configuration](../native/control.cpp)

**How does PiCar find the tape after a sharp corner?** When all three sensors read bare floor, PiCar steers toward the last side that saw the tape and drives the two rear wheels in opposite directions. This pivots the front sensor bar across the floor. The front wheels and their grip affect where the chassis actually turns. If the first sweep finds no stripe in 1.5 seconds, the controller sweeps the other way. An outer sensor guides the pivot toward the stripe. When the center sensor finds it, the car stops the motors for one reading and checks again before driving forward. [Wheel control and tape decisions](../native/control.cpp)

The search allows up to 45 control ticks in total. An unfinished search can extend a travel segment by at most 4.7 seconds. A cliff reading, missing echo, close obstacle or ambiguous stripe stops the car. The final line reports the number of turning ticks during recovery (`search_ticks`), confirmed returns to the line (`reacquired`), and the final sensor readings (`last_grayscale`). [QNX timer loop and stop report](../native/lab.cpp)

Try these two sensor replays on the board. The first includes a gap after a right bend. Look for `reacquired=1`. The second supplies bare floor throughout. Look for `stop=tape search exhausted`. Both run with simulated motors. [Replay inputs](../native/sim_io.cpp) · [Native regression checks](../tests/test_native.cpp)

```sh
cd ~/picar-qnx
./picar-native --scenario tape-gap track 0.65 40 0
./picar-native --scenario bare-floor track 0.65 40 0
```

Start the agent with your measured configuration. Press Enter and say **“Navigate one checkpoint, then finish.”** Watch the wheels and check the reported left and right steering ticks. For a longer pass, say **“Patrol the forest and report any deer.”** In a watching exercise, say **“Stay parked and watch for a dragon.”** A budget limits the length of each task, and pressing Ctrl+C ends the session. To add the optional dog service, follow the [two-robot setup](stage-demo.md). [Agent and limits](../lab/vision_agent.py)

```sh
cd ~/picar-qnx
python3 -u -m lab.vision_agent --hardware --hat v4 --config "$HOME/floor.conf"
```

**Checkpoint** In a parked Pi 5 benchmark, direct Qwen vision took about **8.6 seconds** to return a short answer for a 320 × 180 photo. It recognized the wooden deer and missed a Charizard close-up. Planning a tool call takes additional time. Try a recognizable whole-figure view and an empty scene before relying on either alert. [On-board results](compatibility.md)

## 14. Coordinate PiCar and PiDog over ROS 2

> ### Learning outcomes
>
> - Trace a shared mission over the network from PiCar’s arrival to PiDog’s acknowledgment.
> - Stop one participant during the exercise and verify how the other responds.

To watch the physical robots collaborate, open the two-camera dashboard on your laptop. PiCar starts patrolling when it discovers PiDog. Watch for `call_pidog()` on PiCar’s card, then look at PiDog’s camera and inspection result. Each card also accepts a laptop microphone command while both agents stay online. [Dashboard setup](stage-demo.md#start-the-automatic-two-camera-demo) · [Agent objectives and patrol tools](../lab/orchard_patrol.py) · [Dashboard source](../lab/orchard_dashboard.py)

Use **ROS 2 Jazzy with Fast DDS** between devices. It gives the agents a typed topic, discovery, explicit QoS, and tools for inspecting live traffic. Fast DDS carries those topics on the DDSI-RTPS wire protocol. QNX messages and pulses handle local I/O and timing. QNX POSIX Publish Subscribe fits state shared between local processes. Direct DDS fits systems that need DDS interoperability with a smaller application stack.[^1][^2][^3]

Copy the PiCar lab bundle to PiDog as well as PiCar. Deploy the separate [PiDog port](https://github.com/JeffinWithYa/qnx-pidog-port) on the PiDog for its head worker. Install Jazzy on each QNX host. Build the package in each deployed lab bundle, set a common ROS domain, and use a new mission ID for each exercise.

**Sources** [ROS 2 package build file](../ros2/qnx_robot_mission/CMakeLists.txt) · [`fastdds-qnx.xml`](../ros2/fastdds-qnx.xml) · [Colcon `setup.sh` template](https://github.com/colcon/colcon-core/blob/master/colcon_core/shell/template/prefix_chain.sh.em)

```sh
sudo apk --no-cache add ros2-jazzy=20260128-r1 python3-dev python3-numpy-dev
. /opt/ros/jazzy/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=24 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
colcon build --merge-install --base-paths ros2 --cmake-args -DCMAKE_BUILD_TYPE=Release
. install/setup.sh
```

The [Fast DDS profile](../ros2/fastdds-qnx.xml) selects UDPv4 for the participant. The QNX Fast DDS build reported shared memory transport unavailable during bring-up. Start the roles in separate SSH sessions with the same domain and profile. On each board, set `ROS_STATIC_PEERS` to the other board's current IP to give discovery a unicast destination. Use `route -n get PEER_IP` to see whether the selected interface is Wi-Fi (`bcm0`) or Ethernet (`cgem0`). You can also run both roles on one target. These commands select simulated workers.

**Source** [`mission_peer.cpp`](../ros2/qnx_robot_mission/src/mission_peer.cpp)

```sh
# PiDog terminal
ros2 run qnx_robot_mission mission_peer pidog survey01
# PiCar terminal
ros2 run qnx_robot_mission mission_peer picar survey01
```

PiDog publishes readiness. PiCar starts its local mission and publishes stand-off after its worker completes. PiDog starts a head survey and acknowledges completion. The model-backed ROS exercise uses its original text-only workers on port 8081. In a separate SSH session on each board, start the small Qwen2.5 Instruct model below. The example exchanges a blue-marker mission using simulated motion. [Qwen2.5 0.5B model files](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) ? [QNX installation guide](https://qnx.github.io/codelabs/running-llama-cpp-qnx/index.html)

```sh
sudo apk --no-cache add llama.cpp=0.0.9006-r1 llama-server=0.0.9006-r1
curl -fL -O https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf
export LD_LIBRARY_PATH="/usr/lib/llama.cpp${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
llama-server -m qwen2.5-0.5b-instruct-q4_k_m.gguf -ngl 0 --device BLAS -c 1024 -t 2 --host 127.0.0.1 --port 8081
```

**Sources** [`mission_peer.cpp`](../ros2/qnx_robot_mission/src/mission_peer.cpp) · [`lab/pidog_survey.py`](../lab/pidog_survey.py) · [`lab/agent_mission.py`](../lab/agent_mission.py)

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

The topic keeps the latest status with reliable, volatile delivery and sample expiration. Each node also checks role, mission ID, increasing sequence, and a peer lease measured on its steady clock. If that lease expires during work, it cancels the local worker and holds. Remote messages do not supply an actuator value or executable. PiDog's hardware worker takes `--hardware --arm --config PATH` and exercises its head group. PiCar uses the local gates from chapter 13.[^4]

Read the two terminal logs together. PiCar should report `intent=APPROACH_AND_LOOK source=llama-server` and `local stand-off`. PiDog should receive `peer stand-off`, report `intent=LOOK`, and publish `local surveyed`. Seeing `peer surveyed` on PiCar confirms the acknowledgment made the return trip.

**Final exercise** Watch the exchange with `ros2 topic echo`. With a fresh ID, stop the PiDog peer while PiCar's local worker is active and check for `local hold`. The Quick Start lab demonstrates bounded commands and fault handling. A production safety case also requires hazard analysis, the appropriate certified platform, and independent safety mechanisms.[^5]

[^1]: [QNX ROS 2 port](https://github.com/qnx-ports/build-files/blob/main/ports/ros2/ros2-jazzy/README.md)
[^2]: [OMG DDSI-RTPS](https://www.omg.org/spec/DDSI-RTPS/)
[^3]: [QNX POSIX Publish Subscribe](https://github.com/qnx/qnx-posix-publish-subscribe)
[^4]: [ROS 2 QoS policies](https://github.com/ros2/ros2_documentation/blob/rolling/source/ROS-Framework/interfaces/topics/About-Quality-of-Service-Settings.rst)
[^5]: [QNX OS for Safety](https://qnx.software/en/software/products-and-solutions/qnx-os-and-os-for-safety)

## 15. Update PiCar motor duty over the air with Mender

> ### Learning outcomes
>
> - Package one motor setting for a compatible QNX target and trace how the Pi downloads it.
> - Enroll a release public key and show that the Pi accepts a trusted signature and rejects unsigned and differently signed copies of the same update.
> - Use the same drive request before and after installation to check the new setting before committing it.
> - Roll back a pending update and verify both the restored file and the controller’s behavior.

Suppose a deployed PiCar needs a gentler drive setting. Can we change it, check that both controllers honor it, and recover the previous setting if the check fails? An **over-the-air (OTA) update** delivers a change over the network. The new configuration file contains just the digits `50` and a newline. At that setting a request of 64 produces 32% **motor duty**. Duty is the fraction of each power cycle for which the controller applies power. Wheel speed also depends on the battery, load and surface.

Northern.tech contributed the Mender client port to QNX. We used the packaged client on a Raspberry Pi 5 running QNX 8. Our contribution is the PiCar setting, its integration into the Python and C++ controllers, and the tools and acceptance test below. This is an **application configuration update in standalone mode**. The original runtime is deployed in chapter 3. The OTA changes one persistent file and requires no reboot.[^1][^2]

### Follow the update across the network

| Who acts | What happens |
| --- | --- |
| Workstation | The builder puts the setting and its installation instructions in a Mender **Artifact**, a versioned update package. The installer serves that one file on the workstation’s loopback address, reachable locally. |
| Workstation → PiCar | The installer opens an authenticated Secure Shell (SSH) connection, sets up reverse port forwarding and starts `mender-update install` on the Pi. The forwarding gives the Pi a local port through which it can reach the workstation’s file server. |
| PiCar → workstation | The **client on the Pi** requests the Artifact through that tunnel. With the release key enrolled, Mender verifies the signature, device compatibility and file checksums before the installed `single-file` **Update Module** replaces the policy. This module is the program that knows how to apply the payload. |
| PiCar | The module backs up the existing file and replaces it. The new value is available while the update is still pending. The operator tests the application and chooses `commit` or `rollback`. |

### Prepare the QNX target

Keep a workstation terminal at the repository root and a second terminal connected with `ssh picar-qnx` using the alias from chapter 2. Use the current chapter 3 bundle in `~/picar-qnx` on the Pi. Older controllers can keep driving at the original duty even after Mender successfully installs the file. Stop any active drive session before changing its policy. This exercise uses a standalone lab device. A board already enrolled in managed deployments should use its existing update workflow.

**On PiCar**, install the client and check the device type, Update Module and storage. The bench used client `5.2.0`, reported `device_type=qnx-aarch64le` and had both directories on the persistent `/data` filesystem. If your image stores Mender state on volatile storage, follow the QNX setup guide before proceeding. Its instructions also cover enrollment for server-managed deployments.[^3]

```sh
sudo apk update
sudo apk add mender mender-doc
mender-update --version
cat /var/lib/mender/device_type
ls -l /usr/share/mender/modules/v3/single-file
df -P /var/lib/mender /data
```

On a **fresh, full-range car**, give the module a real baseline to back up. An absent file means 100 to our controllers, but the module can only restore a file it actually backed up. A pre-existing policy is part of the car’s current configuration. Read it before proceeding.

```sh
if [ ! -e /data/picar-x/speed-percent ]; then
    sudo mkdir -p /data/picar-x &&
        sudo sh -c 'set -C; umask 022; echo 100 > /data/picar-x/speed-percent'
fi
cat /data/picar-x/speed-percent
```

### Build and inspect the two Artifacts

Install Mender’s `mender-artifact` tool in Ubuntu under Windows Subsystem for Linux (WSL) or on your Linux workstation. The bench used tool version `4.4.2`. Run these commands from the repository root, using the device type you read from your own board in place of the example if it differs. [Workstation tool installation](https://docs.mender.io/downloads/workstation-tools)

**Source** [PiCar Artifact builder](../scripts/build_speed_artifact.py)

```bat tab=windows
wsl python3 scripts/build_speed_artifact.py --device-type qnx-aarch64le --percent 50 --output build/ota/picar-speed-50.mender
wsl python3 scripts/build_speed_artifact.py --device-type qnx-aarch64le --percent 100 --output build/ota/picar-speed-100.mender
wsl mender-artifact read build/ota/picar-speed-50.mender
```

```sh tab=linux
python3 scripts/build_speed_artifact.py --device-type qnx-aarch64le --percent 50 --output build/ota/picar-speed-50.mender
python3 scripts/build_speed_artifact.py --device-type qnx-aarch64le --percent 100 --output build/ota/picar-speed-100.mender
mender-artifact read build/ota/picar-speed-50.mender
```

Find the compatible device type, payload type `single-file`, name `picar-speed-50` and component version `rootfs-image.picar-speed-limit.version: 50`. The `rootfs-image.` prefix is Mender’s default namespace for software versions. The builder includes the destination directory, filename and permissions. Keep these unsigned build outputs. One will be the control in the signature test.[^4]

### Sign the release and enroll the public key

A **release signature** lets PiCar check that an update was signed by someone holding a key it trusts. The **private key** signs a manifest, a list of cryptographic fingerprints of the Artifact’s version, header and data files. Mender checks the signature in `manifest.sig` using the **public key** already on the Pi, then checks the files against the signed fingerprints. SSH authenticates the endpoints and encrypts the network transfer.[^6]

![Release signing on the workstation and verification on the QNX PiCar. Enroll the public key once, deliver each signed Artifact, and verify its manifest and files before the motor policy can be installed.](../production/diagrams/picar-mender-release-signing.svg)

From the repository root, run the lab signing helper with OpenSSL and `mender-artifact` available in Linux or WSL. On first use it creates a P-256 elliptic-curve signing key at `~/.local/share/picar-mender/release-v1.pem` in the Linux home directory. Later runs reuse that key. It produces signed 50 and 100 Artifacts and a third 100 copy signed by a disposable, untrusted key. The helper validates each signed file with its corresponding public key. The third file is therefore a valid release from a *different* signer. Keep the private release key on the signing workstation, outside the repository. Back it up securely if you want to reproduce releases for this Pi.

**Sources** [Lab signing helper](../scripts/sign_speed_artifacts.sh) · [Mender Artifact format and signature](https://github.com/mendersoftware/mender-artifact/blob/master/Documentation/artifact-format-v3.md#manifestsig)

```bat tab=windows
wsl bash scripts/sign_speed_artifacts.sh
```

```sh tab=linux
bash scripts/sign_speed_artifacts.sh
```

Inside the helper, `tool` is the official `mender-artifact` utility. The first line signs an existing Artifact with the private key. The second uses the corresponding public key to verify the signed output on the workstation.

```bash scripts/sign_speed_artifacts.sh
"$tool" sign -k "$private" -o "$base-signed.mender" "$base.mender"
"$tool" validate -k "$scratch/release.pub" "$base-signed.mender"
```

The helper’s last line prints a 64-character SHA-256 fingerprint of the exported **public key file**. Copy that value from the signing workstation. Using the known PiCar SSH host from chapter 2, transfer just the public key and start the enrollment helper. Paste the fingerprint when prompted. This is where the administrator chooses the trusted signer, before any candidate update arrives.

**Source** [QNX release-key enrollment helper](../scripts/provision_release_key.py)

```bat tab=windows
scp -O build/ota/picar-release-public.pem picar-qnx:picar-release-public.pem
set /p "RELEASE_SHA256=Paste the signing workstation public PEM fingerprint: "
ssh picar-qnx "sudo -n python3 - picar-release-public.pem %RELEASE_SHA256%" < scripts\provision_release_key.py
```

```sh tab=linux
scp -O build/ota/picar-release-public.pem picar-qnx:picar-release-public.pem
read -r -p "Paste the signing workstation public PEM fingerprint: " release_sha256
ssh picar-qnx "sudo -n python3 - picar-release-public.pem $release_sha256" < scripts/provision_release_key.py
```

The helper checks the fingerprint before enrollment, installs the public key under `/var/lib/mender`, and sets `ArtifactVerifyKey` in the persistent `/var/lib/mender/mender.conf`. PEM is the text file format used for the key. The helper preserves other settings and stops if a different trust configuration already exists. On this QNX image the directory resides on `/data`. Each standalone invocation of `mender-update` reads the configuration. If the car already has an established signer, use its authorized key or plan a key rotation before this exercise.

### Check what the running application sees

In the **PiCar terminal**, define this function once and run it. Both commands use simulated motor I/O on the actual QNX board and read its real policy file. The wheels stay still. The Python request of 64 matches the later floor test. The C++ command uses 30, its command-line maximum.

**Sources** [Python drive command](../qnx_picar/__main__.py) · [Python motor output](../qnx_picar/motors.py) · [C++ drive command](../native/lab.cpp) · [C++ motor output](../native/control.cpp)

```sh
cd ~/picar-qnx
check_drive() {
    cat /data/picar-x/speed-percent &&
        python3 -m qnx_picar --hat v4 drive --speed 64 --seconds 0.05 &&
        ./picar-native drive 30 0.05
}
check_drive
```

| Policy file | Python left / right at 64 | C++ left / right at 30 |
| --- | --- | --- |
| `100` | +64% / −64% | +30% / −30% |
| `50` | +32% / −32% | +15% / −15% |

The opposite signs account for the motors’ mirrored mounting. The controllers scale each wheel’s request, including intermediate values. In the Python code below, the controller loads the percentage on the first nonzero request of a drive session. An explicit stop clears the cached value, so the next drive picks up an update without a process restart or a file read on every control-loop iteration. A malformed policy blocks a new nonzero command. A missing policy defaults to 100 for older installations. That default matters if a product must enforce a reduced limit even after configuration loss.

```python qnx_picar/motors.py
if self._speed_percent is None:
    self._speed_percent = read_speed_percent()
target = tuple(speed * self._speed_percent / 100 for speed in target)
```

### Install, check and commit the 50% setting

Install the **signed** 50% release as the known starting point. You can do this on the original full-range car or on a car with an earlier unsigned 50% policy. Signing preserves the Artifact name, so `show-provides` alone cannot tell these builds apart. The workstation helper uses the chapter 2 SSH alias, reverse port forwarding and noninteractive `sudo -n` for the client on the Pi. Use an account authorized for that command.

**Source** [Workstation installer and SSH tunnel](../scripts/install_speed_artifact.py)

```bat tab=windows
python scripts\install_speed_artifact.py picar-qnx build/ota/picar-speed-50-signed.mender
```

```sh tab=linux
python3 scripts/install_speed_artifact.py picar-qnx build/ota/picar-speed-50-signed.mender
```

When Mender reports `Installed, but not committed.`, run `check_drive` in the PiCar terminal. Acceptance requires agreement between the file and both controller outputs in the 50 row. A mismatch calls for `sudo mender-update rollback` and another `check_drive` against the baseline. If all three agree, accept the update on PiCar and inspect the client’s record.

```sh
sudo mender-update commit
sudo mender-update show-provides
```

Look for `artifact_name=picar-speed-50` and `rootfs-image.picar-speed-limit.version=50`. Commit records the operator’s acceptance. The file and its effect were already visible before that decision.

### Test which releases the Pi accepts

The next three attempts use the same `picar-speed-100` package contents, compatible device type and SSH tunnel. Only the signature changes. The starting policy is 50. Run the **unsigned** command first and run `check_drive` and `sudo mender-update show-provides` in the PiCar terminal. Repeat that check after the **other signer** command. Both installer commands should exit unsuccessfully. Match the Pi’s signature error with the table below. A connection error would leave the signature test inconclusive.

**Source** [Workstation installer](../scripts/install_speed_artifact.py)

```bat tab=windows
python scripts\install_speed_artifact.py picar-qnx build/ota/picar-speed-100.mender
python scripts\install_speed_artifact.py picar-qnx build/ota/picar-speed-100-other-signer.mender
```

```sh tab=linux
python3 scripts/install_speed_artifact.py picar-qnx build/ota/picar-speed-100.mender
python3 scripts/install_speed_artifact.py picar-qnx build/ota/picar-speed-100-other-signer.mender
```

| 100% candidate | What the actual QNX 5.2.0 client reported | Policy file | Python duty at 64 / C++ duty at 30, magnitudes |
| --- | --- | ---: | ---: |
| Unsigned | `expecting signed artifact, but no signature file found` | 50 | 32% / 15% |
| Signed by the other key | `Wrong manifest signature or wrong key` | 50 | 32% / 15% |
| Signed by the enrolled key (next step) | `Installed, but not committed.` | 100 | 64% / 30% |

The workstation logged an HTTP 200 response in all three cases. That confirms it served the request. The verdict came from the QNX client. Through both rejections and the pending successful install, `show-provides` still named the committed `picar-speed-50`. Reading the file and running the controllers distinguished a rejected update from an installed update awaiting commit.

### Prove rollback

With 50 committed, send the **trusted signed** 100 Artifact from the workstation to complete the comparison. Leave this installation pending.

**Source** [Workstation installer](../scripts/install_speed_artifact.py)

```bat tab=windows
python scripts\install_speed_artifact.py picar-qnx build/ota/picar-speed-100-signed.mender
```

```sh tab=linux
python3 scripts/install_speed_artifact.py picar-qnx build/ota/picar-speed-100-signed.mender
```

In the PiCar terminal, run each line in order. Before rollback you should see the **100** row. After rollback you should see the **50** row and the previously committed Artifact name. Once an update has been committed, returning to a different policy takes another deployment. Keep both Artifacts for that purpose.

```sh
check_drive
sudo mender-update rollback
check_drive
sudo mender-update show-provides
```

The QNX port has a detail worth seeing in the module source. It copies to a temporary file alongside the destination, synchronizes, then renames the temporary file into place and synchronizes again. A reader opening the destination sees the old file or the new one. The module uses a system-wide `sync` on QNX because the QNX utility takes no pathname. This bench exercise tested explicit rollback with power on. Recovery after power loss during each installation step is a separate test.[^5]

### What the physical run established

On the same V4 car, a guarded forward request of 64 produced **32% commanded duty for 1.00 s** with the 50 policy. After the temporary OTA restored full range, the same request produced **64% commanded duty for 0.35 s**. The left floor sensor crossed its cliff threshold and the controller zeroed both outputs. We then rolled the pending update back to 50. The update doubled the commanded duty. A wheel encoder or a timed course with distance markers would be needed to establish a ground-speed ratio. The two runs had different durations, and the forward sonar measured clearance to an object.

### What would change for a fleet?

- **Signing authority and version policy.** The lab signer is a file protected by Linux permissions. For a fleet, restrict access to a signing service or hardware-backed key and plan how devices will trust a replacement key. A valid signature still works on a previously signed release. A minimum accepted version or an explicit downgrade policy is a separate control.
- **Targeting and rollout.** `qnx-aarch64le` matches a broad device type. For several robot models, declare a PiCar-specific compatibility requirement and a version of the controller that understands this policy. In managed mode devices poll a Mender server for assigned deployments. Start with a small group, collect health results, then decide whether to expand.[^7]
- **Recovery scope.** The QNX port used here ships single-file and directory modules. Updating the operating system through two bootable partitions (A/B) would also need image and bootloader integration. The backup demonstrated here restores one application file.

[^1]: [QNX announcement of Northern.tech’s port](https://qnx.software/en/blog/2026/northern-tech-contributes-to-qnx-open-source) · [Mender’s QNX Raspberry Pi 5 integration notes and limitations](https://hub.mender.io/t/raspberry-pi-5-qnx-8-qsti-preview/8279)
[^2]: [Mender standalone deployment](https://docs.mender.io/artifact-creation/standalone-deployment)
[^3]: [QNX Mender client setup on Raspberry Pi 5](https://qnx.github.io/codelabs/mender-installation-and-setup-rpi5/index.html)
[^4]: [Mender Artifact compatibility](https://docs.mender.io/overview/artifact) · [Mender component software versioning](https://docs.mender.io/artifact-creation/software-versioning)
[^5]: [Mender 5.2.0 single-file Update Module source](https://github.com/mendersoftware/mender/blob/5.2.0/support/modules/single-file)
[^6]: [Mender Artifact signing and on-device verification](https://docs.mender.io/artifact-creation/sign-and-verify)
[^7]: [Mender managed deployments and phased rollouts](https://docs.mender.io/overview/deployment)

## 16. Stop PiCar after the agent crashes

> ### Learning outcomes
>
> - Inject a fault into PiCar’s local AI agent during a forward drive.
> - Trace an ultrasonic stop from a QNX timer pulse to zero motor duty.
> - Use the agent’s exit and the sonar sample to establish which happened first.

Give the agent a task to drive straight ahead for up to **30 seconds**. One second after the native controller first applies forward duty, the demo runner kills the agent. Introduce a flat obstacle **after** the runner confirms the exit. PiCar should stop when its front sonar reads **25 cm or less**, even with the agent gone.

### Rehearse the sequence

Build and deploy the current controller and Python files together using chapter 3. On the board, start with simulated motors and a fixed tool choice. The runner starts a real agent process and a separate `picar-native` process. The simulated path starts clear at 85 cm and presents an obstacle at 20 cm about five seconds into the drive. [Build and deploy](#3-build-and-deploy-the-qnx-transport) · [Demo runner](../lab/fault_demo.py) · [Agent](../lab/vision_agent.py)

```sh
cd ~/picar-qnx
python3 -m lab.fault_demo --replay
```

For a control run, keep the simulated path clear. The agent still dies, but PiCar should end the drive at the 30-second limit. Expect `reason=deadline` and an inconclusive obstacle test. This gives you a way to distinguish the two stops without driving the wheels.

```sh
python3 -m lab.fault_demo --replay --scenario clear
```

For a workstation rehearsal, run these commands from the repository root in Linux or WSL. The host controller uses the same obstacle decision with simulated motor and sensor I/O.

```sh
make host-native
python3 -m lab.fault_demo --controller ./build/picar-native-host --replay
```

### Run the drive on PiCar

1. Start the chapter 13 Qwen server on PiCar’s loopback port 8085. The agent takes a text task in this exercise. From the deployed directory, run `python3 -m lab.fault_demo` to try the live model with simulated motors first. [Local model setup](#13-give-the-picar-a-local-llm-mission)
2. Use a level floor and the cliff thresholds you measured for it. Check the front sonar with `./picar-native --hardware sonar` at a clear distance and with a flat board inside 25 cm. Set up a clear, straight path with a reflecting surface ahead and keep the HAT power switch within reach. Stop other motion programs and select the HAT revision fitted to the car. [Sonar exercise](#6-time-an-ultrasonic-echo-with-qnx-gpio)
3. Run the command below. Wait for `event=agent_exit` before sliding the board into the beam from the side, within 25 cm and clear of the wheels. Watch the wheels stop. Remove the board and confirm that the car stays stopped. Ctrl+C ends a trial early.

```sh
python3 -m lab.fault_demo --hardware --arm --hat v4 --config "$HOME/floor.conf"
```

| Evidence in order | What to check |
| --- | --- |
| `event=moving` | The native controller applied forward motor duty. The request is 30% before the board’s speed policy. On the floor, check that the wheels turn. |
| `event=agent_exit` | The runner confirmed that its own agent PID died from `SIGKILL`. The model server has a separate PID and can serve the next trial. |
| `event=stopped reason=obstacle` | The controller issued zero motor duty. Read `range_cm` and the monotonic `sample_ns` from the sonar check that triggered the stop. |
| `result=PASS` | Check that `sample_ns` exceeds the exit line’s `confirmed_ns`. On hardware, also record whether the wheels stopped before reaching the board. |

If Qwen chooses `hold`, the runner leaves the car parked. Once a drive begins, a missing echo, a cliff reading or an expired movement budget can each stop PiCar. An obstacle already in the beam at startup tests the guard before motion. Reposition the board and start a fresh run to test the post-crash case.

**Verified simulator run.** With live Qwen3.5-0.8B (Q8_0) and simulated robot I/O on Linux, the runner confirmed the agent’s exit at `80475663273` ns. The obstacle check began at `84371386971` ns and produced `result=PASS post_fault_obstacle_cm=20`.

### Follow the QNX timer pulse

The agent requests motion once. The controller owns the GPIO readings, motor writes and time budget in a separate address space. In the runner, Python’s `agent.kill()` uses POSIX `kill()` to send `SIGKILL` to that child PID. `agent.wait()` confirms the exit. The controller receives its next wakeup directly from QNX. [QNX process isolation](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/kernel_THREADSANDPRO.html) · [QNX kill()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/k/kill.html)

```cpp native/lab.cpp
sigevent event{};
SIGEV_PULSE_INIT(&event, connection_, -1, _PULSE_CODE_MINAVAIL, 0);
if (timer_create(CLOCK_MONOTONIC, &event, &timer_) == -1) {
    fail("timer_create");
}
```

On QNX the controller arms this timer with `timer_settime()` for a 100 ms interval. Each pulse wakes `MsgReceivePulse()` on the controller’s private channel. The controller samples sonar and floor reflectance, decides whether another drive update is allowed, and calls `car.stop()` when a check trips. The 100 ms interval is the requested sampling period. The distance the car rolls after a stop command also depends on the chassis and floor. [Feedback loop](../native/lab.cpp) · [Obstacle decision and motor stop](../native/control.cpp) · [QNX timer_create()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timer_create.html) · [QNX MsgReceivePulse()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceivepulse.html)
