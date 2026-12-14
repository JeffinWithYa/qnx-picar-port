# PiDog on QNX presenter script

**Build and control PiDog with C++ on QNX** · [Open the local codelab](../../qnx-pidog-port/build/codelab/index.html#overview) · [Recording checklist](codelab-shot-list.md#pidog)

Read the **Say** passages aloud. Use **On screen** for the shot, then run the labeled blocks as you reach them. A linked step opens the matching page in the local codelab. Choose one platform where alternatives appear. Source excerpts, file contents and sample output stay on screen. Only terminal blocks go into a shell.

**Before recording**  Keep a workstation terminal for builds and a separate SSH session for PiDog. Hide passwords, keys and network details. Use the actual readings from each take. Start with simulation, close other programs using the same hardware and keep the power switch within reach for any motion. Record optional recovery and hardware branches separately.

**Terminal guide**  From the workstation, `ssh pidog-qnx` opens a shell on PiDog. `exit` brings you back. A quoted command after an SSH alias runs once on that board. In a fresh PiDog shell for chapters 4–11, use `cd ~/pidog-lab/pidog-qnx` to enter the controller directory. For a fresh Windows build session, follow [chapter 2](#module-2) to load the SDP. The separate filming kit uses a different directory. This script follows the codelab paths.

## Recording order

- [Overview](#module-0)
- [1. Flash QNX, preload Wi-Fi and set up SSH](#module-1)
- [2. Build and deploy your first C++ executable](#module-2)
- [3. Deploy and verify with the simulator](#module-3)
- [4. Read the head touch pads through GPIO](#module-4)
- [5. Time an ultrasonic echo with QNX GPIO](#module-5)
- [6. Read the Robot HAT battery ADC](#module-6)
- [7. Read the SH3001 accelerometer and gyroscope](#module-7)
- [8. Light the eleven chest LEDs over I²C](#module-8)
- [9. Locate a sound through GPIO and SPI](#module-9)
- [10. Follow a servo command from angle to pulse](#module-10)
- [11. Combine touch, range and gait into one task](#module-11)
- [12. Follow audio through QNX services](#module-12)
- [13. Follow camera data through QNX pulses](#module-13)
- [14. Write a QNX resource manager for the SH3001 IMU](#module-14)
- [15. Run a local LLM on PiDog](#module-15)
- [16. Multi-robot collaboration over ROS 2](#module-16)
- [17. Stop PiDog after the agent crashes](#module-17)
- [18. Deploy PiDog + PiCar Patrol](#module-18)

<a id="module-0"></a>

## Overview

[Open overview](../../qnx-pidog-port/build/codelab/index.html#overview) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [How PiDog works on QNX](../../qnx-pidog-port/build/codelab/index.html#overview-step-1)

**On screen**  Start with the front and side photos. Freeze one foot in mid-stride, then show [the controller](../../qnx-pidog-port/native/dog_lab.cpp), [the leg solver](../../qnx-pidog-port/native/dog_motion.cpp) and [the QNX backend](../../qnx-pidog-port/native/dog_qnx.cpp) side by side.

**Say**

> How do I get this foot to land a centimetre farther forward? I can describe the point I want in millimetres. My C++ code has to turn that point into two joint angles, account for how the servos are mounted, and send the right bytes to the Robot HAT.
>
> I’ll run that code against a simulated board first. I can repeat the same sensor readings there, even the one that should stop a walk. Then I’ll switch the board behind that interface and see what the real dog reports.

### [PiDog hardware and servo calibration](../../qnx-pidog-port/build/codelab/index.html#overview-step-2)

**On screen**  Point to the HAT, eight leg joints, three head joints, tail, touch pads, sonar, light strip, sound board and camera. Show a backed-up calibration file with personal paths hidden.

**Say**

> A straight leg on this dog may need a slightly different servo command from a straight leg on yours. Before I reuse the card, I save this dog’s `~/.config/pidog/pidog.conf` from Raspberry Pi OS. If you don’t have that backup, chapter ten shows how to measure the offsets on QNX with the calibration ruler.

### [Prerequisites](../../qnx-pidog-port/build/codelab/index.html#overview-step-3)

**On screen**  Show the workstation and the Raspberry Pi 5 in one shot. Put the prerequisites beside the hardware.

**Say**

> The workstation builds the program. The Pi runs it under QNX. I have Git, OpenSSH, GNU Make, Imager, a QNX Everywhere license, SDP 8 and the Pi 5 image. A host C++17 compiler lets me rehearse locally. On Windows I’ll use WSL for the Linux host exercises.
>
> The controller runs on its own. Later I’ll bring in Python for build helpers, the model and the dashboard, and a second board for the PiCar handoff. I’ll point out when we cross each of those boundaries.

<a id="module-1"></a>

## 1. Flash QNX, preload Wi-Fi and set up SSH

[Open lesson 1](../../qnx-pidog-port/build/codelab/index.html#1-flash-qnx-on-the-raspberry-pi) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Install the QNX tools and unpack the Pi 5 image](../../qnx-pidog-port/build/codelab/index.html#1-flash-qnx-on-the-raspberry-pi-step-1)

**On screen**  Show Software Center after license activation. Highlight QNX SDP 8.0 and the Raspberry Pi 5 Quick Start Target Image. Open the image package README.

**Say**

> The development kit puts a compiler and QNX headers on my computer. The other package supplies the operating system the Pi will boot. If the image came in pieces, I open the folder containing the unpacker, here `images/rpi5`.

**Git Bash on Windows or Bash on Linux · split image only**

```bash
sh ./unpack_rpi5_image.sh
```

**Say**

> `sh` runs the supplied shell script from this directory. It assembles the parts into `rpi5/rpi5.img`. I check the board model and the resulting image before opening Imager.

### [Step 2. Write and verify the microSD card](../../qnx-pidog-port/build/codelab/index.html#1-flash-qnx-on-the-raspberry-pi-step-2)

**On screen**  Capture Imager’s device, OS, custom image, storage, write and verification screens. Use a backed-up card. Hide unrelated drives.

**Say**

> I select Raspberry Pi 5, choose Use custom and open the image I just unpacked. Writing erases the selected drive, so I check its name and capacity before I confirm. I skip OS customisation and wait for verification. For Ethernet I can go to the first boot. For Wi-Fi I reinsert the card.

### [Step 3. Preload Wi-Fi on the microSD card](../../qnx-pidog-port/build/codelab/index.html#preload-wi-fi-on-the-microsd-card)

**On screen**  Show the FAT32 partition with `qnx_sdp.ifs` in view. Use placeholders throughout the recording. Cancel any prompt to format another partition.

**Say**

> I open `wpa_supplicant.conf` beside the boot image. If I need to create it, I save it under that exact name. On Windows I choose All files so there’s no extra `.txt`.

**File contents · WPA2-Personal**

```text
network={
    ssid="YOUR_NETWORK_SSID"
    key_mgmt=WPA-PSK
    psk="YOUR_PASSWORD"
}
```

**Say**

> The network block gives Wi-Fi the exact network name, the WPA pre-shared key method and the password. I keep the quotes and fill in the two values off camera. This file holds the password in plain text, so I keep it out of the recording and the repository.

### [Step 4. Boot PiDog and sign in over SSH as qnxuser](../../qnx-pidog-port/build/codelab/index.html#first-ssh-login)

**On screen**  Eject the card, insert it with power off and boot. Frame only the prompt and command. Choose one connection method.

**Workstation · one new board with a unique hostname**

```sh
ssh -o MACs=hmac-sha2-256 qnxuser@qnxpi.local
```

**Say**

> `ssh` opens a remote shell as `qnxuser`. The name after the at sign identifies the board. The `-o MACs` setting selects the message authentication algorithm for this SSH connection.

**PowerShell · numeric address instead**

```powershell
$boardIP = Read-Host 'PiDog IPv4 address'
ssh -o MACs=hmac-sha2-256 "qnxuser@$boardIP"
```

**Bash · numeric address instead**

```sh
read -rp 'PiDog IPv4 address: ' board_ip
ssh -o MACs=hmac-sha2-256 "qnxuser@$board_ip"
```

**Say**

> If two Pis advertise the same name, I look up PiDog’s lease. `Read-Host` in PowerShell or `read -rp` in Bash prompts me for that IPv4 address and saves it in a variable. The next line inserts it into the SSH destination. I verify the fingerprint for this board before accepting it and sign in off camera. A surprise key change is a reason to stop and check the board.

### [Step 5. Change the initial password and check the connection](../../qnx-pidog-port/build/codelab/index.html#check-qnx-connection)

**On screen**  Keep the remote prompt visible. Cut away for the password change, then highlight the system, user and active interface.

**PiDog · only if the initial password is still in use**

```sh
passwd
```

**Say**

> `passwd` changes the signed-in account’s password. I’ll use the new password for future logins.

**PiDog**

```sh
uname -a
id
```

**Say**

> `uname -a` prints the system identity, including the QNX release and board. `id` shows which account I’m using and the groups it belongs to. We’ll compare those groups with the permissions on the devices.

**PiDog · Wi-Fi**

```sh
ifconfig bcm0
```

**PiDog · Ethernet**

```sh
ifconfig cgem0
```

**Say**

> `ifconfig` shows one interface. I choose `bcm0` for wireless or `cgem0` for wired. I record the IPv4 value beside `inet` and the link address beside `ether`. If I only see IPv6, I check the connection before continuing.

**PiDog**

```sh
exit
```

**Say**

> `exit` ends this SSH session. Watch the prompt change. The configuration I’m about to edit belongs on my computer.

### [Step 6. Save PiDog as pidog-qnx on your workstation](../../qnx-pidog-port/build/codelab/index.html#ssh-alias)

**On screen**  Use the workstation editor. Show an example address. Preserve other host entries.

**PowerShell**

```powershell
$sshDir = Join-Path $HOME '.ssh'
New-Item -ItemType Directory -Force -Path $sshDir | Out-Null
$config = Join-Path $sshDir 'config'
if (-not (Test-Path -LiteralPath $config)) { New-Item -ItemType File -Path $config | Out-Null }
notepad.exe $config
```

**Say**

> `Join-Path` builds the paths to my SSH folder and its config file. `New-Item` makes the directory if needed. The `Test-Path` check keeps an existing file intact. `Out-Null` hides the creation messages, and Notepad opens the file.

**Bash alternative**

```sh
mkdir -p ~/.ssh
chmod 700 ~/.ssh
vi ~/.ssh/config
```

**Say**

> `mkdir -p` creates the directory if it’s missing. `chmod 700` limits access to me. `vi` opens the client configuration.

**File contents · insert above any Host * defaults**

```sshconfig
Host pidog-qnx
    HostName PIDOG_IP
    User qnxuser
    MACs hmac-sha2-256
```

**Say**

> `Host` names the shortcut. I replace `PIDOG_IP` with the address I recorded, set the login account and save the algorithm we just tested. If the shortcut already exists I edit it in place.

**Workstation**

```sh
ssh pidog-qnx "uname -srm"
```

**Say**

> This time I give SSH one remote command. The three letters ask `uname` for the system, release and machine. I expect a line like `QNX 8.0.0 RaspberryPi5` and then my local prompt. Both SSH and the file copy tool can now use this alias.

### [Step 7. Set up SSH keys for Patrol and unattended commands](../../qnx-pidog-port/build/codelab/index.html#ssh-keys)

**On screen**  Optional for the first build. Required for unattended Patrol commands. Hide private keys, passphrases and account identifiers.

**Workstation · test first**

```sh
ssh -o BatchMode=yes pidog-qnx "pidin info"
```

**Say**

> Batch mode disables interactive prompts. If `pidin info` returns processor and memory information, the login already works unattended and I can skip the key setup.

**Workstation · only if a key is needed**

```sh
ssh-keygen -t ed25519
```

**Say**

> `ssh-keygen` creates an Ed25519 key pair. I choose a passphrase and preserve any existing key. The private half stays here. I’ll send only the public file.

**PowerShell · install once**

```powershell
Get-Content -LiteralPath "$HOME\.ssh\id_ed25519.pub" -ErrorAction Stop | ssh -T pidog-qnx "umask 077; mkdir -p .ssh && chmod 700 .ssh && tr -d '\r' >> .ssh/authorized_keys && chmod 600 .ssh/authorized_keys"
```

**Bash alternative · install once**

```sh
ssh -T pidog-qnx 'umask 077; mkdir -p .ssh && chmod 700 .ssh && cat >> .ssh/authorized_keys && chmod 600 .ssh/authorized_keys' < ~/.ssh/id_ed25519.pub
```

**Say**

> PowerShell reads the public key with `Get-Content` and pipes it to SSH. Bash redirects the file into the same connection. `-T` keeps this a stream of data. On the Pi, `umask 077` restricts new files. I create the SSH directory and make it private.
>
> `tr` strips Windows carriage returns, while the Bash version uses `cat` to pass the key through. The double arrow appends it to the authorized list, preserving the other keys. `chmod 600` leaves read and write access with the owner. I use `ssh-add` to load a protected key into my running agent, repeat the batch test and set up each robot separately.

### [Step 8. Locate the QNX boot image in memory](../../qnx-pidog-port/build/codelab/index.html#1-flash-qnx-on-the-raspberry-pi-step-8)

**On screen**  Trace the boot diagram from firmware to startup, system page and `procnto`. Highlight the image and writable storage in the result.

**Workstation → PiDog**

```sh
ssh pidog-qnx "pidin syspage=asinfo | grep imagefs; ls /proc/boot; df"
```

**Say**

> The Pi firmware reads the boot partition. Startup describes this board’s memory and timers in the system page. The microkernel and process manager in `procnto` can then run the services we’ll talk to.
>
> `pidin syspage=asinfo` lists address ranges. The pipe feeds them to `grep` so we see the image filesystem. `ls` lists its boot files. `df` shows the mounted filesystems. On this bench the home directory lives on writable storage under `/data`. That’s where I can deploy a new build without reflashing the card.

### [Step 9. Check for duplicate Wi-Fi addresses on two robots](../../qnx-pidog-port/build/codelab/index.html#1-flash-qnx-on-the-raspberry-pi-step-9)

**On screen**  Two Wi-Fi robots only. Record masked interface results. Treat the repair and rollback as separate optional inserts.

**Workstation · compare both boards**

```sh
ssh picar-qnx "ifconfig bcm0"
ssh pidog-qnx "ifconfig bcm0"
```

**Say**

> I ask each robot for its wireless interface. I compare the two `ether` values. These are hardware addresses, separate from SSH’s message authentication setting. If the addresses differ, I’m done. I only use the repair steps for a confirmed duplicate.

**On screen**  Repair only. Use one board at a time over Ethernet, update its alias to the wired address and verify the login. Reserve a unique, unused locally administered unicast address on the LAN.

**Workstation → interactive PiDog shell**

```sh
ssh pidog-qnx
```

**PiDog · inspect and back up**

```sh
wifi_cfg='/etc/wifi/firmware/brcmfmac43455-sdio.raspberrypi,5-model-b.txt'
grep '^macaddr=' "$wifi_cfg"
test -f "$HOME/wifi-nvram.original" || cp "$wifi_cfg" "$HOME/wifi-nvram.original"
```

**Say**

> I open the wired session and put the firmware filename in `wifi_cfg`. `grep` finds the line beginning with `macaddr=`. The file test checks for an existing backup. Only if it’s missing does `cp` save the original. I stop if the backup fails.

**PiDog · confirmed duplicate only**

```sh
sudo vim "$wifi_cfg"
```

**Say**

> `sudo` opens Vim with permission to edit this file. I change only the address line, save and quit.

**PiDog · idle board only**

```sh
sudo shutdown -S reboot
```

**Say**

> This requests a reboot and closes SSH. I wait for the board to come back.

**Workstation · use wired access for this check**

```sh
ssh pidog-qnx "ifconfig bcm0"
```

**Say**

> I check the new wireless address and lease through the wired connection. I update the alias to use Wi-Fi, disconnect Ethernet and repeat the two-board comparison.

**Workstation · rollback only, after reconnecting over Ethernet**

```sh
ssh -t pidog-qnx "sudo cp ~/wifi-nvram.original /etc/wifi/firmware/brcmfmac43455-sdio.raspberrypi,5-model-b.txt && sudo shutdown -S reboot"
```

**Say**

> If I need to undo that edit, `-t` gives the remote session a terminal for `sudo`. The copy restores the saved file. The double ampersand allows the reboot only after a successful restore. I recheck the lease before switching the shortcut back.

<a id="module-2"></a>

## 2. Build and deploy your first C++ executable

[Open lesson 2](../../qnx-pidog-port/build/codelab/index.html#2-connect-and-deploy-a-first-c-executable) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Open the PiDog source on your workstation](../../qnx-pidog-port/build/codelab/index.html#2-connect-and-deploy-a-first-c-executable-step-1)

**On screen**  Label the prompt **Workstation**. Open [hello_qnx.cpp](../../qnx-pidog-port/lab/hello_qnx.cpp) beside the terminal. If the checkout already exists, use it.

**Workstation · fresh clone only**

```sh
git clone https://github.com/JeffinWithYa/qnx-pidog-port.git
cd qnx-pidog-port
```

**Say**

> `git clone` downloads the repository and its history. `cd` moves me into the project. If I already downloaded the source, I open the folder containing `lab` and the Makefile. That’s the working directory for every relative path in this build.

### [Step 2. Build the Arm executable and copy it to PiDog](../../qnx-pidog-port/build/codelab/index.html#2-connect-and-deploy-a-first-c-executable-step-2)

**On screen**  Keep the prompt in frame. Pause after the shell switch, then after the compiler. Show the new file before copying it.

**Say**

> If my Windows prompt starts with `PS`, I type `cmd.exe` on its own and wait until the `PS` disappears. Now I’m in Command Prompt in the same folder. This matters because `call` is a Command Prompt instruction. If that first line fails, the compiler may never become available, and there’ll be no new file to transfer.

**Windows · Command Prompt**

```bat
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
q++ -Vgcc_ntoaarch64le -std=c++17 lab/hello_qnx.cpp -o hello-pidog
```

**Linux · Bash alternative**

```sh
source ~/qnx800/qnxsdp-env.sh
q++ -Vgcc_ntoaarch64le -std=c++17 lab/hello_qnx.cpp -o hello-pidog
```

**Say**

> On Windows, `%USERPROFILE%` expands to my home folder. `call` runs the QNX setup batch file and returns to this prompt with the compiler and target paths set. On Linux, `source` loads the shell script into this terminal. I keep the configured shell open for the next build.
>
> `q++` drives the C++ compiler and linker. I’m cross-compiling because I’m building here for a different system. `-Vgcc_ntoaarch64le` selects GCC for QNX on 64-bit Arm. The final `le` means little-endian, with the least significant byte first. The target also determines the headers, libraries and binary interface. A Linux program built for the same processor can expect a different loader.
>
> `-std=c++17` selects the C++ language version. The next argument names the source file. `-o hello-pidog` names the executable that should appear here. If the build fails, I fix the first error before going further.

**Workstation · after a successful build**

```sh
ssh pidog-qnx "mkdir -p pidog-lab"
scp -O hello-pidog pidog-qnx:pidog-lab/
```

**Say**

> The SSH command asks the Pi to create `pidog-lab` under my home directory. `-p` also lets an existing directory work. `scp` copies one file over SSH. Capital O selects the original SCP transfer protocol. The colon after the alias marks the remote destination, and the trailing slash names a directory.

### [Step 3. Run the executable and verify the QNX target](../../qnx-pidog-port/build/codelab/index.html#2-connect-and-deploy-a-first-c-executable-step-3)

**On screen**  Highlight the quoted part before pressing Enter. Cut from the result to the C++ call and back to the group list.

**Workstation → PiDog**

```sh
ssh pidog-qnx "cd ~/pidog-lab && chmod u+x hello-pidog && ./hello-pidog && id"
```

**Say**

> Everything inside the quotes runs on PiDog. `cd` enters the directory we just filled. `chmod u+x` gives the file’s owner permission to execute it. `./` tells the shell to start the file in this directory. Each `&&` requires the previous command to succeed. That makes `id` the last check after the program exits successfully.

**Source · highlight the return value** · [lab/hello_qnx.cpp](../../qnx-pidog-port/lab/hello_qnx.cpp)

```cpp
utsname target{};
if (uname(&target) == -1) {
    std::cerr << "uname failed\n";
    return 1;
}
```

**Say**

> I pass `uname` the address of an empty structure. The running kernel supplies the system name, release and machine. On failure the program writes an error and returns one. On this Pi the successful output was `QNX 8.0.0 RaspberryPi5`. That’s the Pi reporting its identity through the C++ program we compiled here.
>
> I record the groups from `id`, especially `gpio`, `i2c`, `spi` and `sensor`. If execution fails, I check the target for a format error or the execute bit for a permission error. An IDE can use `qconn` for debugging. This demonstration used SSH to start the program.

<a id="module-3"></a>

## 3. Deploy and verify with the simulator

[Open lesson 3](../../qnx-pidog-port/build/codelab/index.html#3-build-and-deploy-the-pidog-port) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Build and copy the C++ controller](../../qnx-pidog-port/build/codelab/index.html#3-build-and-deploy-the-pidog-port-step-1)

**On screen**  In the workstation’s SDP shell show [the Makefile](../../qnx-pidog-port/Makefile) and the `native` target. If you are in SSH, return with `exit`.

**Windows Command Prompt or Linux Bash · repository root**

```bat
make native
ssh pidog-qnx "mkdir -p pidog-lab/pidog-qnx"
scp -O build/pidog-native pidog-qnx:pidog-lab/pidog-qnx/
```

**Say**

> `make native` follows the dependencies for one executable. `qcc` compiles the C transport. `q++` compiles the controller, device logic, simulation, motion and QNX backend, then links the transport into the program. We’ll use that same file to read a sensor, light the chest and plan a step.
>
> I use SSH to make both levels of the destination path if needed. Then `scp -O` copies `build/pidog-native` into that directory. That’s the whole controller deployment. We’ll add model integration files in chapter 15.

### [Step 2. Compare the simulated and live battery readings](../../qnx-pidog-port/build/codelab/index.html#3-build-and-deploy-the-pidog-port-step-2)

**On screen**  Connect with `ssh pidog-qnx`. Keep the dog stationary. In [main](../../qnx-pidog-port/native/dog_lab.cpp), point to the branch choosing the board.

**PiDog**

```sh
cd ~/pidog-lab/pidog-qnx
chmod u+x pidog-native
./pidog-native battery
./pidog-native --hardware battery
./pidog-native --hardware doctor
```

**Say**

> I change into the deployment directory and give myself execute permission. The first `battery` call goes through a simulated `Board`. Its fixed count gives 7.736 volts. Adding `--hardware` selects the QNX implementation, so the next reading comes from this battery. I save both values.
>
> `doctor` probes the HAT, battery, IMU identity, light board and touch inputs while the servos stay idle. On the bench I saw HAT address `0x15` and IMU ID `0x61`. One is a bus address and the other is a value returned by a chip.

### [Step 3. Match each device to its QNX resource manager](../../qnx-pidog-port/build/codelab/index.html#3-build-and-deploy-the-pidog-port-step-3)

**On screen**  Follow the program execution diagram from the ELF file to a running thread. Match each directory entry to the process listing.

**PiDog**

```sh
id
ls -l /dev/i2c1 /dev/gpio/msg /dev/io-spi/spi0/dev0 /dev/sensor
sudo pidin ar | grep -E 'i2c|rpi_gpio|spi|io-snd|sensor'
```

**Say**

> `procnto` loads the executable and starts a thread. When that thread opens a device, the pathname takes it to a resource manager, a separate process serving requests. Here’s how I find the two ends.
>
> `id` gives me the client’s groups. `ls -l` shows access bits and owners for the I²C bus, the GPIO message interface, SPI controller zero with chip select zero, and the sensor path. `sudo pidin ar` shows processes and arguments. `grep -E` keeps the lines matching our list of bus, audio and sensor services.

### [Step 4. Trace a battery request through the I²C manager](../../qnx-pidog-port/build/codelab/index.html#3-build-and-deploy-the-pidog-port-step-4)

**On screen**  Follow one line into the [C transport](../../qnx-pidog-port/native/transport.c). Pause at the two processes in the I²C diagram.

**Source · bus setup** · [native/dog_qnx.cpp](../../qnx-pidog-port/native/dog_qnx.cpp)

```cpp
bound_transfer();
check(pidog_i2c_speed(fd, 100'000), "DCMD_I2C_SET_BUS_SPEED");
```

**Say**

> `open` on `/dev/i2c1` returns a file descriptor. I can use that number for device-control messages. Here I bound the wait and request a bus speed of 100,000 hertz. The manager receives the request, performs the operation and replies. The HAT sees the bus bytes. The messages between processes stay inside QNX.

### [Step 5. Diagnose a slow or failed device request](../../qnx-pidog-port/build/codelab/index.html#3-build-and-deploy-the-pidog-port-step-5)

**On screen**  Freeze the diagnostic table. Reveal the observed symptom before showing the next check.

**Say**

> In SEND the client is waiting for a server thread to take the message. In REPLY the server has it and the client is waiting for the result. A ready server can take us straight to REPLY. `TimerTimeout` asks QNX to interrupt a send or reply wait after 20 milliseconds. The server may still have work to finish, so that number alone can’t tell me when a servo will respond.
>
> If the node is missing, I check the image and the process list. For access denied, I compare the group list with the file permissions. If it opens but the transfer fails, I check power, address and the returned status. A wrong chip ID sends me back to the register map. I can set `PIDOG_I2C`, `PIDOG_GPIO` or `PIDOG_SPI` for a different device path.

### [Step 6. Try the simulator on the workstation](../../qnx-pidog-port/build/codelab/index.html#3-build-and-deploy-the-pidog-port-step-6)

**On screen**  Optional workstation take. Keep the PiDog session available for the next lesson.

**WSL on Windows or Linux Bash · repository root**

```bash
make host-native test-native
./build/pidog-native-host battery
```

**Say**

> `host-native` builds the local version with the host C++ compiler. `test-native` builds and runs the native tests. Now I run the host executable’s battery command and compare it with the same fixed input on the Pi. For workstation rehearsals I use this binary without `--hardware`.

<a id="module-4"></a>

## 4. Read the head touch pads through GPIO

[Open lesson 4](../../qnx-pidog-port/build/codelab/index.html#4-read-the-head-touch-pads-through-gpio) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Locate the touch pads and run the simulated probe](../../qnx-pidog-port/build/codelab/index.html#4-read-the-head-touch-pads-through-gpio-step-1)

**On screen**  Frame both pads from above. On PiDog start in `~/pidog-lab/pidog-qnx`. Keep this directory for the peripheral probes.

**PiDog · simulation**

```sh
cd ~/pidog-lab/pidog-qnx
./pidog-native touch
```

**Say**

> `touch` reads two logical inputs from a scripted sequence. Before I put my hand on the dog, look at which column changes.

**Expected output**

```text
rear=0 front=0
rear=1 front=0
rear=0 front=1
rear=0 front=0
```

**Say**

> The first sample is idle. Then the rear pad is active, then the front, then neither. I can check the column labels before trying the real pins.

### [Step 2. Check the rear pad on PiDog](../../qnx-pidog-port/build/codelab/index.html#4-read-the-head-touch-pads-through-gpio-step-2)

**On screen**  Hold the rear pad when starting, then release it while the four samples print. Keep fingertips and terminal in sync.

**PiDog · live input**

```sh
./pidog-native --hardware touch
```

**Say**

> `--hardware` switches to the GPIO service. I get four samples a quarter second apart. Watch for rear to change from one to zero when I lift my finger.

### [Step 3. Trace a pressed pad through the QNX GPIO server](../../qnx-pidog-port/build/codelab/index.html#4-read-the-head-touch-pads-through-gpio-step-3)

**On screen**  Highlight the pull-ups and the two exclamation marks. Follow `gpio()` into the message exchange.

**Source · read both pins** · [native/dog_qnx.cpp](../../qnx-pidog-port/native/dog_qnx.cpp)

```cpp
if (!used_[rear]) input(rear, 2); // BCM pull-up, both pads active low
if (!used_[front]) input(front, 2);
return {!gpio(read_level, rear), !gpio(read_level, front)};
```

**Say**

> These are BCM pins 27 and 22. With the pull-ups enabled an idle line is high. A touched pad pulls it low. The C++ negation turns a raw zero into a true pressed state. The helper puts the operation, pin and value in a message. `MsgSend` waits for the server at `/dev/gpio/msg` to reply with the level.

### [Step 4. Compare a tap with a slide](../../qnx-pidog-port/build/codelab/index.html#4-read-the-head-touch-pads-through-gpio-step-4)

**On screen**  Repeat the slow command once with a long press and once with a quick tap. Slide rear to front during the faster run.

**PiDog · live gestures**

```sh
./pidog-native --hardware touch --gestures
```

**Say**

> A short tap can fit between two samples. `--gestures` takes 80 readings 50 milliseconds apart. Rear is labeled L and front is R. When the second pad appears within half a second, I look for LS going forward or RS coming back. I compare that event with the two input columns.

<a id="module-5"></a>

## 5. Time an ultrasonic echo with QNX GPIO

[Open lesson 5](../../qnx-pidog-port/build/codelab/index.html#5-time-an-ultrasonic-echo-with-qnx-gpio) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Identify the transducers and run the sonar simulation](../../qnx-pidog-port/build/codelab/index.html#5-time-an-ultrasonic-echo-with-qnx-gpio-step-1)

**On screen**  Frame the two transducers and mark the front face as the ruler’s zero point.

**PiDog · simulation**

```sh
cd ~/pidog-lab/pidog-qnx
./pidog-native sonar
```

**Say**

> `sonar` runs the range probe against a fixed 42 centimetres. The real module uses GPIO 4 for the trigger and GPIO 17 for the echo.

### [Step 2. Measure the distance to a flat card](../../qnx-pidog-port/build/codelab/index.html#5-time-an-ultrasonic-echo-with-qnx-gpio-step-2)

**On screen**  Put a flat card 30 cm from the transducers. Film the card and the measured distance together.

**PiDog · live ranging**

```sh
./pidog-native --hardware sonar
```

**Say**

> The hardware option sends a real pulse and waits for the echo. I compare what the terminal reports with the ruler and save the difference.

### [Step 3. Convert echo time to centimeters](../../qnx-pidog-port/build/codelab/index.html#5-time-an-ultrasonic-echo-with-qnx-gpio-step-3)

**On screen**  Draw the trigger and the two edges of the echo. Pause at the empty return before showing the conversion.

**Source · time the echo** · [native/dog_qnx.cpp](../../qnx-pidog-port/native/dog_qnx.cpp)

```cpp
const auto rise = wait_echo(true);
const auto fall = rise ? wait_echo(false) : std::nullopt;
next_ping_ = Clock::now() + 60ms;
if (!rise || !fall) return std::nullopt;
return std::chrono::duration<double>(*fall - *rise).count() * 17'150;
```

**Say**

> The controller waits for idle, holds the trigger high for at least ten microseconds, then drops it. Each edge gets a 17 millisecond deadline. The clock is monotonic, so a change to wall time can’t change the subtraction. We leave 60 milliseconds before another ping.
>
> Sound travels about 34,300 centimetres per second. It goes out and comes back, so I multiply elapsed seconds by half that speed. Two milliseconds gives 34.3 centimetres. These timestamps include GPIO service delays. A missing edge gives an empty `std::optional`, which will matter when we decide whether to walk.

### [Step 4. Compare repeated readings and check for missing echoes](../../qnx-pidog-port/build/codelab/index.html#5-time-an-ultrasonic-echo-with-qnx-gpio-step-4)

**On screen**  Save five readings each at 30 and 60 cm, then a take facing open space. Keep any failure message in the shot.

**Say**

> I repeat the live command at each mark. A missing edge prints `no echo`. A transport failure identifies the failed request and ends the command. I can also run `./pidog-native sonar --i2c` to simulate the optional ranger at `0x57`. That version does its own timing inside the module.

<a id="module-6"></a>

## 6. Read the Robot HAT battery ADC

[Open lesson 6](../../qnx-pidog-port/build/codelab/index.html#6-read-the-robot-hat-battery-adc) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Trace the battery voltage to input A4](../../qnx-pidog-port/build/codelab/index.html#6-read-the-robot-hat-battery-adc-step-1)

**On screen**  Point to the belly plate on the assembled dog, then trace the diagram from battery to divider to A4.

**Say**

> How does PiDog figure out its battery voltage? The Robot HAT measures a voltage at a pin called A4. A chip on the board turns that voltage into a number. That’s what an analog-to-digital converter, or ADC, does. Let’s see how the program turns that number back into volts.

### [Step 2. Check the conversion with a simulated reading](../../qnx-pidog-port/build/codelab/index.html#6-read-the-robot-hat-battery-adc-step-2)

**On screen**  Keep all four lines visible. Highlight `high` and `low` together, then follow the calculation one line at a time. Return to the battery diagram for the final multiplication.

**PiDog · simulation**

```sh
cd ~/pidog-lab/pidog-qnx
./pidog-native battery
```

**Say**

> I’ll start with [the simulator](../../qnx-pidog-port/native/dog_sim.cpp) so we can work through the same numbers every time.

**Expected output**

```text
high=0x0c low=0x80
adc=12*256+128=3200
pin=3200/4095*3.3=2.5788 V
battery=3*2.5788=7.736 V
```

**Say**

> The first line shows two pieces of one reading. The ADC uses 12 bits, and a byte holds only eight, so the HAT sends the reading in two bytes. The high byte comes first, then the low byte. They’re printed in hexadecimal. In decimal, that’s 12 and 128.
>
> Why do we multiply the 12 by 256? The low byte can count from zero to 255. When we reach 256, it rolls back to zero and the high byte goes up by one.
>
> So the high byte tells us how many full groups of 256 we have. The low byte tells us how many extra counts are left. We have 12 groups of 256, which gives us 3,072. Add the remaining 128 and we get 3,200.
>
> Now, where does 4,095 come from? With 12 bits, the ADC has 4,096 possible readings. We start at zero, so the highest reading is 4,095. Dividing 3,200 by 4,095 tells us we’re about 78 percent of the way up that scale.
>
> The top of the scale represents 3.3 volts. So we take that fraction of 3.3 volts and get about 2.58 volts at A4.
>
> But the battery voltage is higher than A4 can measure directly. The HAT uses a circuit called a voltage divider to bring it down to one third. To get back to the full battery voltage, we multiply by three. That gives us about 7.74 volts.

### [Step 3. Measure the battery with the servos idle](../../qnx-pidog-port/build/codelab/index.html#6-read-the-robot-hat-battery-adc-step-3)

**On screen**  Stop other HAT users. Capture the live count with the dog resting. Use the following reading only as a labeled comparison.

**PiDog · live input**

```sh
./pidog-native --hardware battery
```

**Say**

> `--hardware` reads the two bytes from the HAT. I keep the same conversion and change only the source of the data.

**Bench example**

```text
high=0x0d low=0x83
adc=13*256+131=3459
pin=3459/4095*3.3=2.7875 V
battery=3*2.7875=8.362 V
```

**Say**

> Here 3,459 counts worked out to about 8.36 volts. I’ll read out the value from this take. I compare resting readings because servo current changes the voltage under load.

### [Step 4. Trace the two battery bytes through QNX](../../qnx-pidog-port/build/codelab/index.html#6-read-the-robot-hat-battery-adc-step-4)

**On screen**  Point to the HAT address, the A4 command and the two one-byte reads in order.

**Source · high byte first** · [native/dog_qnx.cpp](../../qnx-pidog-port/native/dog_qnx.cpp)

```cpp
std::uint8_t high, low;
bound_transfer();
check(pidog_i2c_recv(fd, address, &high, 1), "battery high byte");
bound_transfer();
check(pidog_i2c_recv(fd, address, &low, 1), "battery low byte");
return (high << 8) | low;
```

**Say**

> The backend looks for a HAT between `0x14` and `0x16`. On this bench it answered at `0x15`. Command `0x13` selects A4. The program sets a timeout and checks each read.
>
> Look at the return line. Shifting the high byte left by eight bits does the same thing as multiplying by 256. That leaves eight zeros on the right. The vertical bar fills those positions with the low byte. Since the two parts don’t overlap, we get the same result as adding them.
>
> Swapping the simulated bytes gives 32,780. That fails the 12-bit check. There’s another way to get a wrong answer even if every call succeeds. A second program could select a different channel between my requests. That’s why I give one program control of the HAT.

<a id="module-7"></a>

## 7. Read the SH3001 accelerometer and gyroscope

[Open lesson 7](../../qnx-pidog-port/build/codelab/index.html#7-read-the-sh3001-accelerometer-and-gyroscope) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Locate the IMU and read a simulated sample](../../qnx-pidog-port/build/codelab/index.html#7-read-the-sh3001-accelerometer-and-gyroscope-step-1)

**On screen**  Support the body with the servos idle. Put the accelerometer and gyro columns in different colors.

**PiDog · simulation**

```sh
cd ~/pidog-lab/pidog-qnx
./pidog-native imu
```

**Say**

> `imu` asks for the SH3001 identity and six readings. The accelerometer responds to gravity and motion. The gyro measures how fast I’m turning the body.

**Expected output**

```text
chip_id=0x61
accel=-16384,0,0 gyro=0,0,0
```

**Say**

> The first three numbers are acceleration counts. The last three are angular-rate counts. A stationary simulated dog still has that large negative first value because it senses gravity.

### [Step 2. Verify the chip ID on the I²C bus](../../qnx-pidog-port/build/codelab/index.html#7-read-the-sh3001-accelerometer-and-gyroscope-step-2)

**On screen**  Keep PiDog still. Compare the native probe and the QNX utility on the same screen.

**PiDog · live input**

```sh
./pidog-native --hardware imu
isendrecv -n /dev/i2c1 -a 0x36 -l 1 0x0f
```

**Say**

> The first command reads the real chip. For an independent check, `isendrecv` uses the node after `-n`, talks to device `0x36` after `-a`, selects identity register `0x0f` and asks for one byte with `-l 1`. I expect `61h`, the same value as `0x61`. I check that before interpreting the measurements.

### [Step 3. Decode a signed axis reading from two bytes](../../qnx-pidog-port/build/codelab/index.html#7-read-the-sh3001-accelerometer-and-gyroscope-step-3)

**On screen**  Show register zero and the first two simulated bytes. Only demonstrate initialization after stopping other IMU users.

**Say**

> The usual probe keeps the sensor’s current settings. After a cold boot, `./pidog-native --hardware imu --init` configures both sample rates at 500 hertz and selects the plus or minus 2 g acceleration range. The transport combines register selection and reading into a single request. Starting at register zero, we take twelve bytes.

**Source · signed axis decoder** · [native/dog_devices.cpp](../../qnx-pidog-port/native/dog_devices.cpp)

```cpp
int word = packet.at(2 * axis) | (packet.at(2 * axis + 1) << 8);
return word >= 0x8000 ? word - 0x10000 : word;
```

**Say**

> This time the low byte comes first. The pair `00 c0` becomes `0xc000`, or 49,152. The sign bit is set, so subtracting 65,536 gives minus 16,384. I need the configured range before I can turn raw counts into physical units.

### [Step 4. Compare the readings as you tilt and turn PiDog](../../qnx-pidog-port/build/codelab/index.html#7-read-the-sh3001-accelerometer-and-gyroscope-step-4)

**On screen**  Take one sample level, one held at an angle and one during the turn. Keep the same axis order on screen.

**Say**

> I repeat `./pidog-native --hardware imu` at each pose. When I hold the tilt, gravity projects onto different axes. To see a gyro change I have to catch the rotation while it’s happening. We’ll give a second process access to these readings in chapter 14.

<a id="module-8"></a>

## 8. Light the eleven chest LEDs over I²C

[Open lesson 8](../../qnx-pidog-port/build/codelab/index.html#8-light-the-eleven-chest-leds-over-i²c) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Preview a cyan frame for all eleven LEDs](../../qnx-pidog-port/build/codelab/index.html#8-light-the-eleven-chest-leds-over-i²c-step-1)

**On screen**  Frame the eleven LEDs head-on. Start with the terminal preview while the LEDs are off.

**PiDog · preview**

```sh
cd ~/pidog-lab/pidog-qnx
./pidog-native lights
```

**Say**

> `lights` builds three blocks of bytes in memory. The same function will build the blocks we send to the real board at `0x74`.

**Expected output**

```text
address=0x74 page=0x00
wire=20 00 00 00 00 00 00 00 00 00 00 00 00 00
wire=30 00 00 60 60 60 60 60 60 60 60 60 60 60
wire=40 00 00 60 60 60 60 60 60 60 60 60 60 60
Preview only. To light the chest, run ./pidog-native --hardware lights cyan
```

**Say**

> Each row starts with a register, followed by two unused slots and eleven brightness values. The first row is red, the second green and the third blue. With green and blue equal, I expect cyan.

### [Step 2. Predict which bytes change for magenta](../../qnx-pidog-port/build/codelab/index.html#8-light-the-eleven-chest-leds-over-i²c-step-2)

**On screen**  Point at each element of the initializer. Ask which row will change before showing magenta.

**Source · RGB order** · [native/dog_lab.cpp](../../qnx-pidog-port/native/dog_lab.cpp)

```cpp
constexpr dog::Color cyan{0, 96, 96};
```

**Say**

> The C++ initializer uses decimal 96. The printout uses hexadecimal, so that brightness appears as `60`. For magenta I move the brightness from green to red and leave blue alone.

### [Step 3. Run both colors on the chest LEDs](../../qnx-pidog-port/build/codelab/index.html#8-light-the-eleven-chest-leds-over-i²c-step-3)

**On screen**  Lock exposure. Run one color at a time and hold the close-up until the LEDs go dark.

**PiDog · live LEDs**

```sh
cd ~/pidog-lab/pidog-qnx
./pidog-native --hardware lights magenta
```

```sh
./pidog-native --hardware lights cyan
```

**Say**

> First I hold magenta steady for eight seconds so we can count all eleven lights. Now I’ll switch to cyan. It starts lit and fades down and back up four times. Both commands switch the lights off when they finish.

### [Step 4. Follow an animation from the renderer to the I²C bus](../../qnx-pidog-port/build/codelab/index.html#8-light-the-eleven-chest-leds-over-i²c-step-4)

**On screen**  Compare the C++ packet with one preview row. Point to index 13.

**Source · build one color plane** · [native/dog_devices.cpp](../../qnx-pidog-port/native/dog_devices.cpp)

```cpp
Plane packet{};
packet[0] = 0x20 + 0x10 * plane;
// Two empty matrix columns precede the eleven brightness values.
std::fill(packet.begin() + 3, packet.end(), color.at(plane));
return packet;
```

**Say**

> Index zero selects the color register. The two unused positions stay zero. `std::fill` starts at index three, so the eleventh LED lands at thirteen. The cyan loop uses a cosine to change brightness every 50 milliseconds. After eight seconds the program clears all three planes.
>
> I can check my prediction with `./pidog-native lights magenta`. Leaving out the hardware flag lets me inspect the red and blue rows without another light show.

<a id="module-9"></a>

## 9. Locate a sound through GPIO and SPI

[Open lesson 9](../../qnx-pidog-port/build/codelab/index.html#9-locate-a-sound-through-gpio-and-spi) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Locate the sound module and check the simulated bearing](../../qnx-pidog-port/build/codelab/index.html#9-locate-a-sound-through-gpio-and-spi-step-1)

**On screen**  Show the location diagram for the three microphones under the Pi. Mark forward as zero and right as 90°.

**PiDog · simulation**

```sh
cd ~/pidog-lab/pidog-qnx
./pidog-native ears
```

**Say**

> `ears` decodes a simulated direction packet. I expect a raw angle of 150 degrees and a direction ten degrees from straight ahead. We’re reading a bearing here. We’ll record audio separately in chapter 12.

### [Step 2. Capture a sound event on PiDog](../../qnx-pidog-port/build/codelab/index.html#9-locate-a-sound-through-gpio-and-spi-step-2)

**On screen**  Keep the dog stationary and the clap audible. Start the command before clapping beside the dog.

**PiDog · live input**

```sh
./pidog-native --hardware ears
```

**Say**

> The hardware probe listens for two seconds. A low level on GPIO 6 tells us the board has a result. The program then exchanges six bytes over SPI on controller zero, chip select zero, and prepares for another event.

### [Step 3. Convert the SPI packet to a bearing](../../qnx-pidog-port/build/codelab/index.html#9-locate-a-sound-through-gpio-and-spi-step-3)

**On screen**  Show `00 00 00 00 96 00` and highlight the final pair. Compare the GPIO ready line with the SPI data path.

**Source · module angle to body bearing** · [native/dog_lab.cpp](../../qnx-pidog-port/native/dog_lab.cpp)

```cpp
const int raw = (*packet)[4] | ((*packet)[5] << 8);
if (raw >= 360) throw std::runtime_error("invalid SPI bearing");
std::cout << "raw=" << raw << " bearing=" << (520 - raw) % 360 << " degrees\n";
```

**Say**

> The SPI link sends the most significant bit of each byte first. The angle itself puts its low byte first. I combine bytes four and five, reject values at or above 360 and apply the mounting correction. With 150, I get 520 minus 150, or 370. The remainder after dividing by 360 is ten.

### [Step 4. Compare sounds on PiDog’s left and right](../../qnx-pidog-port/build/codelab/index.html#9-locate-a-sound-through-gpio-and-spi-step-4)

**On screen**  Repeat the hardware command with the same sound on each side. Put the two bearings over the matching shots.

**Say**

> I compare the spread across takes. If I keep seeing `no sound event`, I check whether the ready line changed before touching the angle calculation. Later the agent will describe these directions in words.

<a id="module-10"></a>

## 10. Follow a servo command from angle to pulse

[Open lesson 10](../../qnx-pidog-port/build/codelab/index.html#10-follow-a-servo-command-from-angle-to-pulse) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Preview the tail servo signal at zero degrees](../../qnx-pidog-port/build/codelab/index.html#10-follow-a-servo-command-from-angle-to-pulse-step-1)

**On screen**  Set the browser slider to 0°. Hold the preview next to a still of the tail. Keep the hardware idle.

**Say**

> The tail is on channel P9. I want to predict the three bytes for its centre position. C++ computes the width. Once programmed, the timer on the HAT repeats the pulse 50 times a second.

### [Step 2. Compare the preview with the C++ output](../../qnx-pidog-port/build/codelab/index.html#10-follow-a-servo-command-from-angle-to-pulse-step-2)

**On screen**  Compare the slider at −45°, 0° and +45° with the terminal rows.

**PiDog · preview only**

```sh
cd ~/pidog-lab/pidog-qnx &&
./pidog-native pwm
```

**Say**

> I enter the folder where we installed the controller. The double ampersand runs the preview only if the directory change succeeds. The dot and slash tell the shell to look for `pidog-native` in this folder. `pwm` prints the timer settings and three example packets without driving a servo. I’m looking for the same channel byte in every row.

**Expected output**

```text
timer_period=0x0fff prescaler=0x015f
angle=-45 ticks=204 wire=29 00 cc
angle=0 ticks=307 wire=29 01 33
angle=45 ticks=409 wire=29 01 99
```

**Say**

> The first byte stays at `29` while the width changes. At centre I read 307 ticks and the bytes `01 33`.

### [Step 3. Compute the pulse width and timer ticks](../../qnx-pidog-port/build/codelab/index.html#10-follow-a-servo-command-from-angle-to-pulse-step-3)

**On screen**  Freeze the conversion and work through the centre value. Point out the integer conversion.

**Source · angle to ticks** · [native/dog_motion.cpp](../../qnx-pidog-port/native/dog_motion.cpp)

```cpp
const double pulse_us = 500.0 + (angle + 90) * 2000.0 / 180;
return static_cast<int>(pulse_us * period / 20000.0);
```

**Say**

> The function first limits the angle to plus or minus 90 degrees. Zero gives a 1,500 microsecond pulse in a 20,000 microsecond period. Multiplying that fraction by 4,095 and dropping the fractional part gives 307. At 45 degrees, 2,000 microseconds gives 409 ticks.
>
> I add nine to register base `0x20` to get `0x29`. The HAT wants the high byte first, so the complete centre packet is `29 01 33`. Changing the timer prescaler would also affect P8, P10 and P11.

### [Step 4. Map the twelve servos to PWM channels](../../qnx-pidog-port/build/codelab/index.html#10-follow-a-servo-command-from-angle-to-pulse-step-4)

**On screen**  Point out each hip and knee pair, then the three head axes and the tail using the codelab’s channel table.

**Say**

> In gait order the leg pairs use P2 and P3, P7 and P8, P0 and P1, then P10 and P11. Yaw, roll and pitch use P4, P6 and P5. Pitch includes a 45 degree offset. The tail uses P9. If I sent the same calibrated width to yaw, the register would change to `0x24`.

### [Step 5. See how an offset changes a servo command](../../qnx-pidog-port/build/codelab/index.html#10-follow-a-servo-command-from-angle-to-pulse-step-5)

**On screen**  Highlight `target + offsets_[i]`. Leave the setup notes closed for the PWM walkthrough.

**Say**

> Suppose a servo arm sits two degrees off center and needs a correction of plus two. For a target of thirty degrees, we send thirty-two. With zero correction, we send thirty.

**Source · apply an offset** · [native/dog_motion.cpp](../../qnx-pidog-port/native/dog_motion.cpp)

```cpp
const double target = angles[i - first];
dwell = std::max(dwell, std::abs(target - previous_[i]) / dps);
write_word(board_, address_, 0x20 + channels[i], pulse_ticks(target + offsets_[i]));
previous_[i] = target;
```

**Say**

> The simulator uses zero offsets. For a calibrated move, I add each joint’s offset to its target before converting to ticks. The biggest angle change divided by the commanded speed sets a minimum wait for the group. Once that time has passed, the program can advance. We’d need position feedback to know where the joint actually came to rest.

**On screen**  If the dog’s tail is aligned, skip the setup notes and go straight to the wag in step 6. Open the notes to prepare for a physical C++ walk or to check uncertain alignment.

**Say**

> Our Python demos use the saved corrections when available and zero otherwise. If the dog already lines up correctly with the defaults, I can run the sit-and-wag demo as before. The C++ walks in chapters eleven and seventeen require all twelve offsets on file.

**PiDog · optional check before walking**

```sh
cd ~/pidog-lab/pidog-qnx &&
./pidog-native calibration
```

**Say**

> I enter the controller folder. The double ampersand runs the check only if that worked. The controller reads `~/.config/pidog/pidog.conf` without moving the dog. I compare the eight leg, three head and one tail offsets with this dog’s measurements.

**Workstation · only to restore a missing file from this dog’s backup**

```sh
ssh pidog-qnx "mkdir -p .config/pidog"
scp -O pidog.conf pidog-qnx:.config/pidog/
```

**Say**

> I use this block only if I have the backup. In PowerShell, `Test-Path .\pidog.conf` checks the current folder. The SSH command creates the destination folder on the Pi. `scp -O` sends my backup there using the original SCP protocol. It can replace an existing file.

**On screen**  If you have no backup and need to measure offsets, show the kit’s ruler and [alignment photos](https://docs.sunfounder.com/projects/pidog/en/latest/python/py_0_calibrate.html). Stop other HAT programs. Keep the joints clear and the switch within reach.

**Say**

> The optional utility from chapter fifteen, step one can move the servos at startup. In the PiDog bundle I run `TERM=xterm-256color PYTHONPATH="$PWD" python3 examples/0_calibration.py`. `TERM` sets up the menu and `PYTHONPATH` loads the port from this folder. After aligning the joints, I press Space and Y to save on the Pi, then Ctrl+C to exit. Now I can repeat the offset check.

### [Step 6. Wag PiDog’s tail three times](../../qnx-pidog-port/build/codelab/index.html#10-follow-a-servo-command-from-angle-to-pulse-step-6)

**On screen**  Frame the tail beside the terminal. Start with the simulated run so viewers can see that the tail stays still.

**PiDog · simulation**

```sh
cd ~/pidog-lab/pidog-qnx &&
./pidog-native wag
```

**Say**

> I enter the controller folder and the double ampersand runs `wag` only if I got there. The simulated HAT receives the whole sequence. Look for P9, the tail channel, and three wags. The controller uses the saved tail correction if there is one. On this run, a zero offset puts center at 307 ticks.

**On screen**  If you get a usage message, refresh the controller from [chapter 3, step 1](../../qnx-pidog-port/build/codelab/index.html#3-build-and-deploy-the-pidog-port-step-1). Before the physical take, stop other HAT programs. Rest PiDog on a level surface with the tail aligned and clear. Keep the power switch accessible.

**PiDog · physical tail movement**

```sh
cd ~/pidog-lab/pidog-qnx &&
./pidog-native --hardware wag
```

**Say**

> I add `--hardware` to send the same sequence to the real HAT. Watch the tail. One, two, three, and back to center. Every 300 milliseconds we switch between minus thirty and plus thirty degrees. Only P9 gets new pulse widths. The terminal reports what we sent. The camera shows what moved.

<a id="module-11"></a>

## 11. Combine touch, range and gait into one task

[Open lesson 11](../../qnx-pidog-port/build/codelab/index.html#11-combine-touch-range-and-gait-into-one-task) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Run the clear and blocked simulations](../../qnx-pidog-port/build/codelab/index.html#11-combine-touch-range-and-gait-into-one-task-step-1)

**On screen**  Place the two simulation traces side by side. Cover the second distance until the first forward cycle completes.

**PiDog · two simulations**

```sh
cd ~/pidog-lab/pidog-qnx
./pidog-native capstone
./pidog-native capstone --blocked
```

**Say**

> `capstone` runs the touch-to-walk sequence on a simulated board. `--blocked` changes the second range sample. The controller first needs a release and a fresh touch within 20 seconds. That keeps a pad held at startup from triggering the routine.
>
> On the clear run, the dog does five push-ups, sees 42 centimetres twice, completes two forward cycles, looks around and settles. In the second run, the first cycle still completes. Watch what happens when the next sample is twelve.

### [Step 2. Identify the check before each gait cycle](../../qnx-pidog-port/build/codelab/index.html#11-combine-touch-range-and-gait-into-one-task-step-2)

**On screen**  Trace the last clearance result before each forward action. Pause on the return statement.

**Source · guard before each cycle** · [native/dog_lab.cpp](../../qnx-pidog-port/native/dog_lab.cpp)

```cpp
if (!cm || !std::isfinite(*cm) || *cm < 30.0) {
    std::cout << "hold: ";
    if (cm) std::cout << *cm << " cm\n";
    else std::cout << "no echo\n";
    motion.settle();
    std::cout << "completed=settle" << std::endl;
    return;
}
```

**Say**

> An empty reading, a non-finite number or anything under 30 centimetres takes this branch. I see the hold reason, the dog settles, and the function returns before the next cycle. This check happens once per cycle. An obstacle appearing during a cycle can go unseen until that cycle ends.

### [Step 3. Solve the leg geometry and inspect one cycle](../../qnx-pidog-port/build/codelab/index.html#11-combine-touch-range-and-gait-into-one-task-step-3)

**On screen**  Open the CSV output full width. Freeze the first two numeric columns at frames 0, 5 and 48. Sketch a triangle from hip to knee to foot.

**PiDog · in-memory gait preview**

```sh
./pidog-native gait
```

**Say**

> `gait` prints 49 rows of joint targets without touching the devices. On my workstation, `./build/pidog-native-host gait` prints the same calculation. There are eight phases of six frames, then a closing frame. Front left swings first, then rear right, front right and rear left, with a support phase after each swing.
>
> At frame zero the front left foot is 15 millimetres along one axis and 80 down. `hypot` gives a reach of about 81.4 millimetres. With links of 42 and 76 millimetres, the allowable radius is 34 through 118. The solver rejects points outside that interval before any pulse is sent.

**Source · inverse kinematics** · [native/dog_motion.cpp](../../qnx-pidog-port/native/dog_motion.cpp)

```cpp
const double hip_cos = (thigh * thigh + r * r - shin * shin) / (2 * thigh * r);
const double knee_cos = (thigh * thigh + shin * shin - r * r) / (2 * thigh * shin);
const double hip = std::atan2(y, z) + std::acos(std::clamp(hip_cos, -1.0, 1.0));
const double knee = std::acos(std::clamp(knee_cos, -1.0, 1.0));
return {hip * degrees, knee * degrees - 90.0};
```

**Say**

> We know the three sides, so the law of cosines gives the angles. `clamp` keeps rounding errors inside the domain of `acos`. `atan2` accounts for the direction to the foot. I convert radians to degrees and subtract 90 degrees to express the knee relative to servo zero. The right legs reverse the signs for their mirrored mounting.
>
> I get `78.150915,-8.240415` for the first pair. At frame five, at the top of the 20 millimetre lift, it’s `11.835432,2.558698`. At frame 48 that first pair is back at the start.

**On screen**  Optional host experiment. Keep edits in the rehearsal copy. Restore the original before any live trial.

**Say**

> I change `lift` from 20 to 15 in `forward_gait()`. `make host-native` rebuilds the workstation program. I run the host gait preview again and compare those three rows. The raised foot changes at frame five. I restore 20 and use `make test-native` to run the reference angles, packet and injected I²C failure checks.

### [Step 4. Run the task on a clear floor](../../qnx-pidog-port/build/codelab/index.html#11-combine-touch-range-and-gait-into-one-task-step-4)

**PiDog · check offsets without motion**

```sh
cd ~/pidog-lab/pidog-qnx &&
./pidog-native calibration
```

**Say**

> Before PiDog walks, I check all twelve servo offsets. If I see “cannot read calibration,” I go back to chapter ten, restore or measure this dog’s offsets, and repeat the check. The simulation can run without that file, but the physical walk needs it.

**On screen**  Live take only after chapter 10. Stop other HAT users. Check the battery and alignment. Choose a level, clear floor, keep the entire path clear and stay within reach of the power switch. Frame all four feet and the hand in one uncut shot.

**PiDog · five push-ups without walking**

```sh
cd ~/pidog-lab/pidog-qnx &&
./pidog-native --hardware capstone --push-up-only
```

**Say**

> I’ll start with five push-ups. At the prompt I leave both pads clear, tap one and move my hand away. Watch PiDog’s chest from the side. That first lift gets him ready. Each time he dips down and pushes back up, the counter goes up by one. Each rep takes about two seconds. After the fifth, he lies down.

**On screen**  Stop here if PiDog strains, loses power or fails to settle. Save the last stage shown. Check the power supply and alignment before any further motion.

**PiDog · physical movement**

```sh
cd ~/pidog-lab/pidog-qnx &&
./pidog-native --hardware capstone
```

**Say**

> Now I’ll try the full task. I have twenty seconds to tap the head again. This time PiDog stands after the fifth push-up and checks the distance ahead before each walking cycle. If the sonar reads less than thirty centimetres or gets no echo, he settles right where he is. Watch for “hold” in the terminal.

### [Step 5. Test the 30 cm threshold in the simulator](../../qnx-pidog-port/build/codelab/index.html#11-combine-touch-range-and-gait-into-one-task-step-5)

**On screen**  Return to the host simulator. Highlight `second_blocked` in [dog_sim.cpp](../../qnx-pidog-port/native/dog_sim.cpp). Use a code diff instead of putting an obstacle in front of a moving robot.

**Say**

> What happens exactly at 30 centimetres? I change the simulated second return from `12.0` to `30.0`. I rebuild with `make host-native` and run `./build/pidog-native-host capstone --blocked`. The comparison is strictly less than 30, so both cycles pass. I restore twelve, rebuild and repeat to see the hold again.
>
> That proves a boundary in the code. Measuring actual stopping distance requires a separate experiment. In chapter 17 we’ll check the sensors before each frame.

<a id="module-12"></a>

## 12. Follow audio through QNX services

[Open lesson 12](../../qnx-pidog-port/build/codelab/index.html#12-follow-audio-through-qnx-services) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Build the chime program and copy it to PiDog](../../qnx-pidog-port/build/codelab/index.html#12-follow-audio-through-qnx-services-step-1)

**On screen**  Frame [the chime source](../../qnx-pidog-port/lab/pidog_chime.cpp) in the workstation’s SDP shell. Leave the PiDog terminal in a second tab.

**Windows · Command Prompt**

```bat
if not exist build mkdir build
q++ -Vgcc_ntoaarch64le -std=c++17 lab/pidog_chime.cpp -o build/pidog-chime
scp build/pidog-chime pidog-qnx:pidog-lab/
```

**Linux · Bash alternative**

```sh
mkdir -p build
q++ -Vgcc_ntoaarch64le -std=c++17 lab/pidog_chime.cpp -o build/pidog-chime
scp build/pidog-chime pidog-qnx:pidog-lab/
```

**Say**

> I can test signal generation even with no speaker attached. The first line makes the output folder if needed. `q++` builds the C++17 tone generator for the same Arm QNX target as our first program. `-o` puts it under `build` and `scp` copies it into the lab directory on PiDog.

### [Step 2. Generate a calibration tone and check its file size](../../qnx-pidog-port/build/codelab/index.html#12-follow-audio-through-qnx-services-step-2)

**On screen**  Connect with `ssh pidog-qnx`. Show the byte count, then step through one sample.

**PiDog**

```sh
cd ~/pidog-lab
chmod u+x pidog-chime
./pidog-chime cue.wav
wc -c cue.wav
```

**Say**

> I enter the lab directory, make the chime executable and pass it the filename `cue.wav`. It writes a short tone. `wc -c` counts the bytes so I can check the file before trying a speaker.

**Source · generate one sample** · [lab/pidog_chime.cpp](../../qnx-pidog-port/lab/pidog_chime.cpp)

```cpp
const double envelope = std::sin(pi * i / (frames - 1));
const double wave = std::sin(2 * pi * 660 * i / rate);
const auto pcm = static_cast<std::int16_t>(6000 * envelope * wave);
little_endian(out, static_cast<std::uint16_t>(pcm), 2);
```

**Say**

> The index advances a 660 hertz sine wave. A second sine shapes the envelope so the note fades in and out. I scale the result and write signed 16-bit samples in little-endian order. At 16,000 samples per second, a fifth of a second gives 3,200 mono samples. Two bytes each plus the 44-byte header gives 6,444 bytes.

### [Step 3. List the audio routes and play the tone](../../qnx-pidog-port/build/codelab/index.html#12-follow-audio-through-qnx-services-step-3)

**On screen**  Capture both hardware lists, even if empty. Label any playback recorded on the workstation.

**PiDog · inventory**

```sh
aplay -l
arecord -l
sudo pidin ar | grep -E 'io-snd|mm-renderer'
```

**Say**

> `aplay -l` lists playback hardware and `arecord -l` lists capture hardware. The process list filtered through `grep` checks for the sound service and media renderer. On the bench the service was running with both hardware lists empty.
>
> If there’s no route, I use `scp pidog-qnx:pidog-lab/cue.wav .` on the workstation. The dot saves the remote file here. With a listed output on the Pi, `mmrplay "$PWD/cue.wav"` hands the absolute path to the renderer. On a configured USB route, `mmrplay -a "alsa:USB" "$PWD/cue.wav"` selects that output.

### [Step 4. Record quiet and speech on the same microphone](../../qnx-pidog-port/build/codelab/index.html#12-follow-audio-through-qnx-services-step-4)

**On screen**  Only with a listed capture device. Run the first two lines separately. Run the third only with playback available. Use the same microphone, placement and gain.

**PiDog · optional recording**

```sh
arecord -d 3 -t wav -f S16_LE -r 16000 -c 1 quiet.wav
arecord -d 3 -t wav -f S16_LE -r 16000 -c 1 voice.wav
mmrplay "$PWD/voice.wav"
```

**Say**

> `arecord -L` lists PCM names. I can add `-D PCM_NAME` to both commands with the same actual device. I choose a rate the device supports. Here `-d 3` records three seconds, `-t wav` selects a WAV file and `-f S16_LE` requests signed 16-bit little-endian samples. `-r 16000` sets the sample rate and `-c 1` requests mono.
>
> I stay quiet for the first file, speak for the second, then use `mmrplay` on the voice file to check intelligibility.

### [Step 5. Compare the sample peaks](../../qnx-pidog-port/build/codelab/index.html#12-follow-audio-through-qnx-services-step-5)

**On screen**  Compare the two files only if recorded. Use the generated tone as the reference on any board.

**PiDog · recorded files**

```sh
./pidog-chime --peak quiet.wav
./pidog-chime --peak voice.wav
```

**Say**

> The first `--peak` call finds the largest sample magnitude in the quiet recording. The second does the same for speech. I compare both with `./pidog-chime --peak cue.wav`, which measures our known source. The workstation build gave a peak of 5,999 for that tone.

**Source · signed magnitude** · [lab/pidog_chime.cpp](../../qnx-pidog-port/lab/pidog_chime.cpp)

```cpp
const int word = read_le(in, 2);
const int sample = word >= 0x8000 ? word - 0x10000 : word;
maximum = std::max(maximum, std::abs(sample));
```

**Say**

> The program locates the WAV data, reads two bytes per sample and handles the sign just as we did with the IMU. It keeps the largest absolute value. Repeated peaks at 32,767 or 32,768 suggest clipping. I also listen to the result because a peak alone can’t tell me whether I recorded speech.

<a id="module-13"></a>

## 13. Follow camera data through QNX pulses

[Open lesson 13](../../qnx-pidog-port/build/codelab/index.html#13-follow-camera-data-through-qnx-pulses) · [Lesson source](../../qnx-pidog-port/docs/codelab.md) · [Recording order](#recording-order)

### [Step 1. Identify the available camera units](../../qnx-pidog-port/build/codelab/index.html#13-follow-camera-data-through-qnx-pulses-step-1)

**On screen**  Show each command separately. Exit the interactive example before selecting unit 1, then exit after a viewfinder event.

**PiDog · camera inventory**

```sh
ls /dev/sensor
camera_example2_events
camera_example2_events -u 1
```

**Say**

> `ls` shows the sensor directory. `camera_example2_events` lists the units before asking which to open. I check that mapping first. On this image, `-u 1` selects a generated pattern and unit two is playback. A frame event from unit one tells me the camera service is working. I still need to test a lens.

### [Step 2. Build the snapshot client and transfer it to PiDog](../../qnx-pidog-port/build/codelab/index.html#13-follow-camera-data-through-qnx-pulses-step-2)

**On screen**  Use the SDP shell with Sensor Framework and Camera API development packages. If they’re missing, use the OS event sample and walk through the code without claiming a capture.

**Windows Command Prompt or Linux Bash · repository root**

```bat
make camera
scp build/pidog-snapshot pidog-qnx:pidog-lab/
ssh pidog-qnx
```

**Say**

> `make camera` builds the snapshot client using the QNX Camera API’s C interface. C++ programs can call that interface too. `scp` transfers the executable, then `ssh` opens the Pi shell where I’ll use it.

### [Step 3. Capture and check a test pattern](../../qnx-pidog-port/build/codelab/index.html#13-follow-camera-data-through-qnx-pulses-step-3)

**On screen**  Confirm the generated source is unit 1. Keep the terminal away from raw binary pixel data.

**PiDog · generated pattern**

```sh
cd ~/pidog-lab
chmod u+x pidog-snapshot
./pidog-snapshot 1 pattern.ppm
head -n 3 pattern.ppm
wc -c pattern.ppm
```

**Say**

> I change to the lab directory and set the execute bit. The first argument to `pidog-snapshot` selects the unit, the second names the output. `head -n 3` prints only the PPM header. `wc -c` counts the entire file.
>
> For this pattern I see P6, a width of 1,280, a height of 720 and a maximum value of 255. Three bytes per pixel plus a 16-byte header gives 2,764,816 bytes. I’ll check the actual picture too.

### [Step 4. Find the pulse that signals a new frame](../../qnx-pidog-port/build/codelab/index.html#13-follow-camera-data-through-qnx-pulses-step-4)

**On screen**  Draw a short arrow labeled pulse to the client and a separate rectangle for the pixels.

**Source · register for notification** · [native/snapshot.c](../../qnx-pidog-port/native/snapshot.c)

```c
struct sigevent event;
camera_eventkey_t key;
SIGEV_PULSE_INIT(&event, connection, -1, _PULSE_CODE_MINAVAIL, 0);
int result = camera_enable_viewfinder_event(camera, CAMERA_EVENTMODE_READONLY, &key, &event);
```

**Say**

> `ChannelCreate` makes the receive channel and `ConnectAttach` supplies the destination. The event registers a pulse for a viewfinder update. That small notification tells me when to ask for a frame. The pixels stay in a separate buffer. A five-second monotonic receive timeout bounds the wait if the producer stops.

### [Step 5. Trace each borrowed buffer back to the camera](../../qnx-pidog-port/build/codelab/index.html#13-follow-camera-data-through-qnx-pulses-step-5)

**On screen**  Follow each successful borrow down to the return call, including the skipped frames and write failure path.

**Source · buffer lifetime** · [native/snapshot.c](../../qnx-pidog-port/native/snapshot.c)

```c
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

**Say**

> For NV12 I return the first twelve frames while exposure settles. Then I save a frame. The conversion advances by the source stride, takes three color bytes per RGB8888 pixel or combines NV12 luminance with shared color samples. Either path produces a P6 image.
>
> Even if saving fails, I return the borrowed buffer. Otherwise we could drain the producer’s pool. At shutdown the client stops the viewfinder, disables the event and releases its messaging resources.

### [Step 6. Inspect the image and try the physical camera](../../qnx-pidog-port/build/codelab/index.html#13-follow-camera-data-through-qnx-pulses-step-6)

**On screen**  Label the downloaded pattern clearly. Only after confirming [the camera installation](../../qnx-pidog-port/README.md) and unit mapping, capture two physical frames with different filenames.

**Say**

> On my workstation, `scp pidog-qnx:pidog-lab/pattern.ppm .` brings the pattern into this directory for inspection. On this build the OV5647 plugin registers the physical camera as unit four. I check the actual mapping before I use it.
>
> On that configured Pi, `./pidog-snapshot 4 covered.ppm` saves one frame with the lens covered. I uncover it and use `./pidog-snapshot 4 open.ppm` for the second. I copy those files back the same way. On the bench they were 1,536 by 864 and 3,981,328 bytes each. The change in the scene is what ties the frames to this lens.

<a id="module-14"></a>

## 14. Write a QNX resource manager for the SH3001 IMU

[Open lesson 14](../../qnx-pidog-port/build/codelab/index.html#14-write-a-qnx-resource-manager-for-the-sh3001-imu) · [Lesson source](../../qnx-pidog-port/docs/codelab-driver.md) · [Recording order](#recording-order)

### [Step 1. Identify the three processes in a sample request](../../qnx-pidog-port/build/codelab/index.html#14-write-a-qnx-resource-manager-for-the-sh3001-imu-step-1)

**On screen**  Draw three boxes for [the client](../../qnx-pidog-port/lab/driver/imu_client.cpp), [the service](../../qnx-pidog-port/lab/driver/imu_service.cpp) and the BSP I²C manager. Trace a request down and a reply back up.

**Say**

> In chapter 7 the program knew the chip registers. Now I want another program to be able to open `/dev/pidog-imu` and ask for a sample. The client sends `get_sample` with `devctl` and waits. Our C++ service understands the chip. It becomes a client of the I²C manager on `/dev/i2c1`, which owns the bus.
>
> I can swap in a simulated register reader and still exercise the QNX pathname, dispatch and reply between two real processes.

### [Step 2. Implement and test the signed axis decoder](../../qnx-pidog-port/build/codelab/index.html#14-write-a-qnx-resource-manager-for-the-sh3001-imu-step-2)

**On screen**  Open [the starter](../../qnx-pidog-port/lab/driver/starter/decode.hpp) beside [the tests](../../qnx-pidog-port/lab/driver/test_sensor.cpp). Record the initial failure and the pass as separate takes.

**WSL or Linux Bash · repository root**

```bash
make test-imu STARTER=1
```

**Say**

> `make test-imu` compiles and runs the host tests. `STARTER=1` selects the unfinished decoder. With the original starter, the pair `00 80` fails because it should decode to minus 32,768.
>
> I implement `signed_le16` by keeping the first byte low, shifting the next left eight bits and combining them. If the sign bit is set I subtract 65,536. Try `01 00`, `ff 7f` and `00 ff`. I get one, 32,767 and minus 256.
>
> I run the same test again. The pass line checks identity, signed axes, bus errors and rejection of a different chip. A failed operation has to leave the output untouched. Now I compare my work with [the reference decoder](../../qnx-pidog-port/lab/driver/decode.hpp).

### [Step 3. Trace one sample from the chip to the client](../../qnx-pidog-port/build/codelab/index.html#14-write-a-qnx-resource-manager-for-the-sh3001-imu-step-3)

**On screen**  Follow the first error return before moving into the axis loop. Open [the protocol header](../../qnx-pidog-port/lab/driver/protocol.hpp) beside it.

**Source · identity and data** · [lab/driver/sh3001.hpp](../../qnx-pidog-port/lab/driver/sh3001.hpp)

```cpp
std::uint8_t id{};
int status = read_register(0x0f, &id, 1);
if (status != 0) return status;
if (id != 0x61) return ENODEV;

std::array<std::uint8_t, 12> bytes{};
status = read_register(0x00, bytes.data(), bytes.size());
if (status != 0) return status;
```

**Say**

> First I read identity register `0x0f`. A bus error returns directly. A successful read of the wrong ID returns `ENODEV`. Only `0x61` gets me to the twelve bytes at register zero. Each register select and read is a combined bus request. Identity and sample are still two separate requests.

**Source · decode six axes** · [lab/driver/sh3001.hpp](../../qnx-pidog-port/lab/driver/sh3001.hpp)

```cpp
result.chip_id = id;
for (unsigned axis = 0; axis < 3; ++axis) {
    result.accel[axis] = signed_le16(&bytes[2 * axis]);
    result.gyro[axis] = signed_le16(&bytes[6 + 2 * axis]);
}
```

**Say**

> The first six bytes are acceleration and the next six are gyro. I decode three pairs in each half. The client gets a 14-byte structure on this target. `__DIOF` describes a reply flowing to the client and encodes its size, so both programs have to agree on the layout. The values are still raw counts.

### [Step 4. Find where the QNX handler accepts or rejects a request](../../qnx-pidog-port/build/codelab/index.html#14-write-a-qnx-resource-manager-for-the-sh3001-imu-step-4)

**On screen**  Highlight the function table and the device attributes, then step into the handler.

**Source · register the handler** · [lab/driver/imu_service.cpp](../../qnx-pidog-port/lab/driver/imu_service.cpp)

```cpp
iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect, _RESMGR_IO_NFUNCS, &io);
io.devctl = sample_devctl;
iofunc_attr_init(&device.attr, S_IFCHR | 0444, nullptr, nullptr);
```

**Say**

> I install standard open and file operations, replace the device control handler and describe a read-only character device. `resmgr_attach` associates that table with the pathname. One dispatch thread waits for messages and routes them. A slow bus request can keep the next client waiting.

**Source · reject a bad request early** · [lab/driver/imu_service.cpp](../../qnx-pidog-port/lab/driver/imu_service.cpp)

```cpp
const int standard = iofunc_devctl_default(ctp, msg, ocb);
if (standard != _RESMGR_DEFAULT) return standard;
if (msg->i.dcmd != get_sample) return ENOTTY;
if (!(ocb->ioflag & _IO_FLAG_RD)) return EBADF;
```

**Say**

> The default handler gets first refusal. A command we don’t recognize returns `ENOTTY`. An open without read access gives `EBADF`. I check both the advertised size and the reply capacity the kernel reports before reading the sensor. On success I put the header and sample into the reply and use `_RESMGR_PTR` to identify the bytes to return.

### [Step 5. Build the driver and test the fixture over QNX IPC](../../qnx-pidog-port/build/codelab/index.html#14-write-a-qnx-resource-manager-for-the-sh3001-imu-step-5)

**On screen**  Use the completed starter. Label the workstation, PiDog A for the service, and PiDog B for the client. Keep both PiDog sessions visible.

**Windows Command Prompt or Linux Bash · SDP loaded**

```bat
make imu-driver STARTER=1
ssh pidog-qnx "mkdir -p pidog-lab/imu-driver"
scp build/imu-driver/starter/imu-service build/imu-driver/starter/imu-client pidog-qnx:pidog-lab/imu-driver/
```

**Say**

> `make imu-driver STARTER=1` cross-compiles the transport with `qcc` and the service and client with `q++`. Without that variable the reference build goes one directory higher, so the copy paths would change too. SSH creates the driver folder on the Pi. One `scp` command sends both executables there.

**PiDog A · foreground service**

```sh
cd "$HOME/pidog-lab/imu-driver"
chmod +x imu-service imu-client
sudo ./imu-service --fixture
```

**Say**

> I enter that directory and make both programs executable. On this development image, `sudo` lets the service register its pathname. `--fixture` supplies known bytes. Once I see the serving message I leave this window running.

**PiDog B · one line at a time**

```sh
cd "$HOME/pidog-lab/imu-driver"
ls -l /dev/pidog-imu
./imu-client
./imu-client --short
./imu-client
```

**Say**

> I enter the same folder and check the published node’s permissions with `ls -l`. The first client should return chip 61 hex, acceleration counts of minus 32,768, 32,767 and minus one, and gyro counts of one, minus 256 and zero.
>
> `--short` leaves only thirteen bytes for a fourteen-byte sample. I expect a message-size error. The last invocation requests a full reply again. If it succeeds we’ve shown that one bad request left the service available.
>
> I stop the service with Ctrl+C in A and run `./imu-client` again in B. Now `open` fails before we can even send the request.

### [Step 6. Read the live IMU on PiDog](../../qnx-pidog-port/build/codelab/index.html#14-write-a-qnx-resource-manager-for-the-sh3001-imu-step-6)

**On screen**  Live branch only. Stop other IMU users and support the dog with servos idle. For fixture-only recordings jump to the three trace questions.

**PiDog A · cold boot initialization and live service**

```sh
cd "$HOME/pidog-lab/pidog-qnx"
./pidog-native --hardware imu --init
cd "$HOME/pidog-lab/imu-driver"
sudo ./imu-service --hardware
```

**Say**

> I return to the controller folder. After a cold boot, `imu --init` sets up the physical sensor and exits after one reading. I change back to the driver directory and start the service with `--hardware`. This time it opens the I²C bus and reads the registers.
>
> I run `./imu-client` in B at rest, while turning and at the new angle. The ID stays the same as the counts change. Then I stop the service in A with Ctrl+C.

**Bench example · live values vary**

```text
chip=0x61 accel_counts=(-3018, -114, 128) gyro_counts=(-41, -198, 19)
```

**Say**

> If registration fails, I check the service’s permission to attach a pathname. If the bus won’t open, I check its path and access. For an identity error I repeat `isendrecv -n /dev/i2c1 -a 0x36 -l 1 0x0f` to read the ID independently. Flat values send me back to initialization and range settings.

### [Step 7. Diagnose three failed sample requests](../../qnx-pidog-port/build/codelab/index.html#14-write-a-qnx-resource-manager-for-the-sh3001-imu-step-7)

**On screen**  Open the three interactive traces one at a time. Ask for a register-read count before revealing each answer.

**Say**

> Thirteen bytes of capacity? Zero reads. The handler returns `EMSGSIZE`. The ID reads `0x60`? One read, then `ENODEV`. The ID matches but the sample transfer fails? Two attempts, and `EIO` reaches the client without a partial sample.
>
> The host tests cover the decoder and the failed reads. The two-terminal test exercises QNX message passing and the reply-size check. Only the live service opens `/dev/i2c1` and calls `pidog_i2c_read_register` for real data.

<a id="module-15"></a>

## 15. Run a local LLM on PiDog

[Open lesson 15](../../qnx-pidog-port/build/codelab/index.html#15-run-a-local-llm-on-pidog) · [Lesson source](../../qnx-pidog-port/docs/codelab-missions.md) · [Recording order](#recording-order)

### [Step 1. Copy the PiDog agent to the board](../../qnx-pidog-port/build/codelab/index.html#15-run-a-local-llm-on-pidog-step-1)

**On screen**  Show the task, then the workstation SDP shell at the repository root. If the mission bundle is already on the dog, go to step 2.

**Say**

> “Sit down and wag your tail three times.” That’s our whole task. I want to see how PiDog gets two actions out of that one sentence.

**Windows · Command Prompt**

```bat
make all && ^
python scripts\prepare.py --native build/libpidog-qnx.so --controller build/pidog-native --output build/mission-kit --archive build/pidog-qnx.tar && ^
scp -O build/pidog-qnx.tar pidog-qnx:pidog-lab/
```

**Linux · Bash alternative**

```sh
make all &&
python3 scripts/prepare.py --native build/libpidog-qnx.so --controller build/pidog-native --output build/mission-kit --archive build/pidog-qnx.tar &&
scp -O build/pidog-qnx.tar pidog-qnx:pidog-lab/
```

**Say**

> Chapter three gave us the controller. `make all` builds that controller and the shared library. Python 3.11 or newer runs `prepare.py`. The `--native` and `--controller` options include those two files alongside our agent and the pinned PiDog action library.
>
> `--output` names a fresh folder. `--archive` packs it into a tar file. `scp -O` copies that file to the lab directory on PiDog using the original SCP protocol. The double ampersands only let each command run if the previous one succeeded. In Command Prompt, the caret continues the command on the next line.

**On screen**  Use `ssh pidog-qnx` to open the first terminal on PiDog.

**PiDog · first terminal**

```sh
cd ~/pidog-lab
tar -xf pidog-qnx.tar
```

**Say**

> I enter the lab directory. `tar -xf` unpacks the archive into the PiDog folder. Now the agent can use the kit’s actions. If you came here just for the calibration utility, you can return to Servo PWM, step five.

### [Step 2. Install llama.cpp and download Qwen on PiDog](../../qnx-pidog-port/build/codelab/index.html#15-run-a-local-llm-on-pidog-step-2)

**On screen**  Show the Qwen model file and QNX packages. For a prepared board, skip the download and show the existing file.

**Say**

> We chose Qwen3.5 0.8B because it can request tools and fits on our eight-gigabyte Pi 5. The quantized weights take about 533 megabytes on disk. With the model loaded, we still had about 5.7 gigabytes free on the board.

**PiDog · first terminal**

```sh
sudo apk --no-cache add llama.cpp=0.0.9006-r1 llama-server=0.0.9006-r1
mkdir -p ~/models/pidog-agent
cd ~/models/pidog-agent
q=https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/resolve/6ab461498e2023f6e3c1baea90a8f0fe38ab64d0
curl -fL -C - -o Qwen3.5-0.8B-Q4_K_M.gguf "$q/Qwen3.5-0.8B-Q4_K_M.gguf"
sha256sum -c <<'EOF'
bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517  Qwen3.5-0.8B-Q4_K_M.gguf
EOF
```

**Say**

> Qwen is the model. The QNX port of llama.cpp runs it on the Pi’s CPU. `sudo apk --no-cache add` installs the tested versions of llama.cpp and its HTTP server without keeping a package cache.
>
> `mkdir -p` creates the model directory if needed. I enter it and save the download address in `q`. `curl` follows redirects with `-L`, fails on HTTP errors with `-f`, resumes a partial download with `-C -` and uses `-o` to name the file.
>
> The lines between the EOF markers give `sha256sum -c` the expected checksum and filename. I wait for OK before loading the model.

### [Step 3. Start the model server](../../qnx-pidog-port/build/codelab/index.html#15-run-a-local-llm-on-pidog-step-3)

**On screen**  Start the server on PiDog. Leave this session open.

**PiDog · first terminal**

```sh
cd ~/models/pidog-agent
LD_LIBRARY_PATH=/usr/lib/llama.cpp llama-server -m Qwen3.5-0.8B-Q4_K_M.gguf \
  --device none -ngl 0 -c 4096 -np 1 -t 3 -tb 3 --jinja --reasoning off \
  -ub 128 --checkpoint-every-n-tokens 128 --host 127.0.0.1 --port 8085
```

**Say**

> I enter the model directory and set `LD_LIBRARY_PATH` so the server finds its QNX libraries. `-m` names the model. `--device none` and `-ngl 0` keep the work on the CPU. `-t` and `-tb` give generation and prompt processing three threads each.
>
> `-c 4096` sets the context size in tokens and `-np 1` gives us one request slot. `--jinja` enables Qwen’s tool template and `--reasoning off` asks for a direct response. The two 128 settings control prompt batches and how often the server saves its state.
>
> `--host 127.0.0.1` keeps the server local to PiDog. The agent connects on port 8085.

### [Step 4. Ask PiDog to sit and wag its tail in simulation](../../qnx-pidog-port/build/codelab/index.html#15-run-a-local-llm-on-pidog-step-4)

**On screen**  Open another `ssh pidog-qnx` session. Keep the task and the simulated Robot HAT label visible. Label any cut through startup.

**PiDog · second terminal**

```sh
cd ~/pidog-lab/pidog-qnx
curl -fsS http://127.0.0.1:8085/health
```

**Say**

> I enter the unpacked bundle and use `curl` to check the server. `-f` flags HTTP failures. `-sS` hides the progress meter and still shows errors. I wait for an OK status.

**PiDog · second terminal, simulated Robot HAT**

```sh
python3 -u lab/missions/dog_agent.py --task 'Sit down and wag your tail three times.'
```

**Say**

> `python3 -u` prints the log as it happens. `--task` gives the agent one sentence to act on before it exits. We’re using the real model and simulated servos. It took about a minute to prepare the tool descriptions on our Pi.

### [Step 5. Check the two actions in the log](../../qnx-pidog-port/build/codelab/index.html#15-run-a-local-llm-on-pidog-step-5)

**On screen**  Show the tool diagram beside your own run. Highlight each request and the following result together.

**Example output · QNX Pi with simulated Robot HAT**

```text
PiDog is ready (simulated Robot HAT).
Task: Sit down and wag your tail three times.
Qwen called set_posture(posture="sit") (12.17s)
Tool result: Now sitting.
Qwen called wag_tail(times=3) (9.20s)
Tool result: Wagged the tail 3 times. PiDog is sitting.
Qwen called finish(reply="I sat down and wagged the tail three times.") (9.30s)
PiDog: I sat down and wagged the tail three times.
```

**Say**

> `dog_agent.py` sends our sentence and thirteen tool descriptions to `/v1/chat/completions`. A tool is a function Qwen can ask the agent to run. It picks one at a time. Python checks the arguments, runs the action and gives the result back to Qwen.
>
> First, `set_posture` asks for a sit. The result says “Now sitting.” Then `wag_tail` asks for three wags. Three is within the allowed range of one to six. The next result confirms all three. Finally, `finish` supplies the final reply. Those two tool results are how I check what happened.

### [Step 6. Run the same request on real hardware (optional)](../../qnx-pidog-port/build/codelab/index.html#15-run-a-local-llm-on-pidog-step-6)

**On screen**  Check the simulated results. Use a dog with verified alignment. If the previous offsets are missing or you’re unsure of the alignment, check [chapter 10, step 5](../../qnx-pidog-port/build/codelab/index.html#10-follow-a-servo-command-from-angle-to-pulse-step-5) first. Stop other HAT programs, leave room to sit and lie down on a level surface and keep the switch within reach.

**Say**

> Now the dog will move. The Python agent uses this dog’s saved offsets if available. If we’ve verified the default alignment, there’s nothing to copy. I leave the model server running and enter the bundle in the second terminal. The double ampersand starts the agent only if I’m in the right folder.

**PiDog · optional physical take in the second terminal**

```sh
cd ~/pidog-lab/pidog-qnx &&
python3 -u lab/missions/dog_agent.py --hardware --max-steps 0 --task 'Sit down and wag your tail three times.'
```

**Say**

> I repeat the same sentence with `--hardware` to move the real dog. `--max-steps 0` blocks walking and turning. The legs, head and tail can still move. I look for “PiDog is ready (hardware).” Then I watch the dog sit, count the wags and compare them with the tool results. The agent asks PiDog to lie down as it exits.

**On screen**  Close the model server after the last take.

**Say**

> I press Ctrl+C in the first terminal to stop the model server. In the next lesson, two C++ programs handle the orchard patrol on their own.

<a id="module-16"></a>

## 16. Multi-robot collaboration over ROS 2

[Open lesson 16](../../qnx-pidog-port/build/codelab/index.html#16-multi-robot-collaboration-over-ros-2) · [Lesson source](../../qnx-pidog-port/docs/codelab-missions.md) · [Recording order](#recording-order)

### [Step 1. Replay the orchard patrol](../../qnx-pidog-port/build/codelab/index.html#16-multi-robot-collaboration-over-ros-2-step-1)

**On screen**  Show **Orchard patrol** with **Deer in view** and **Seated echo** at 135 cm. Enable **Howl audio** for this take, click **Play** and let the replay finish. Keep the three readings in frame.

**Say**

> Watch the car as it rounds the orchard. Twenty seconds into the patrol, PiCar asks PiDog to investigate. That’s the same timing we used in the demo. PiCar sends the request even if its own camera hasn’t spotted the wooden reindeer.
>
> Now watch the dog. It checks for the reindeer, measures the distance while seated and works out how far to walk. It sits again, howls once and reports back. Let’s change the range and replay it. Then I’ll choose **No echo**. What does the dog do when it can’t measure the distance?

**On screen**  Show **No echo**, then restore **Deer in view** and 135 cm. Bring up the [C++ simulator](../../qnx-pidog-port/lab/missions/ros2/qnx_robot_mission/src/patrol_sim.cpp) beside the replay.

**Say**

> The browser runs this animation locally. Next we’ll run two C++ programs on one QNX board. They’ll exchange real ROS 2 messages while we simulate the cameras, sonar and movement.
>
> PiCar is the client. It calls the service `/qnx_robot_training/sim/inspect_orchard` once. PiDog is the server. The request means “investigate now.” It contains no distance. PiDog takes its own reading and replies with a success flag and a message.

### [Step 2. Build the simulation on QNX](../../qnx-pidog-port/build/codelab/index.html#16-multi-robot-collaboration-over-ros-2-step-2)

**On screen**  Open PowerShell or Bash at the root of `qnx-pidog-port`. Show the [package build file](../../qnx-pidog-port/lab/missions/ros2/qnx_robot_mission/CMakeLists.txt) and the [Fast DDS profile](../../qnx-pidog-port/lab/missions/ros2/fastdds-qnx.xml). Label this window **A**.

**Workstation · copy the package to PiDog**

```sh
ssh pidog-qnx "mkdir -p orchard-lab"
scp -O -r lab/missions/ros2 pidog-qnx:orchard-lab/
ssh pidog-qnx
```

**Say**

> The first SSH command makes an `orchard-lab` folder in my home directory on PiDog. The `-p` option lets me reuse that folder. With `scp`, capital O selects the original SCP protocol and `-r` copies the whole `lab/missions/ros2` directory. The final `ssh` opens a shell on the board. That’s where I’ll build the simulator.

**PiDog A · build both roles**

```sh
cd ~/orchard-lab
sudo apk --no-cache add ros2-jazzy=20260128-r1 python3-dev python3-numpy-dev
. /opt/ros/jazzy/setup.sh
colcon build --merge-install --base-paths ros2 --cmake-args -DCMAKE_BUILD_TYPE=Release
```

**Say**

> I enter the lab folder. If the packages are already installed, I skip the `sudo apk` line. Otherwise it installs the version of ROS 2 Jazzy we use here, plus the Python and NumPy development packages. `--no-cache` avoids keeping a local package cache.
>
> The leading dot loads the ROS environment into this shell. `colcon build` looks under `ros2` for packages. `--merge-install` gives them one install directory, and the CMake option selects a Release build. I wait for `1 package finished` and keep terminal A open.

### [Step 3. Start PiDog’s inspection service](../../qnx-pidog-port/build/codelab/index.html#16-multi-robot-collaboration-over-ros-2-step-3)

**On screen**  Keep **A** on PiDog. Label it **PiDog server**. Pause after `ros2 interface show` to highlight the empty space above the divider.

**PiDog A · simulated PiDog**

```sh
cd ~/orchard-lab
. /opt/ros/jazzy/setup.sh
. install/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=31
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
ros2 interface show std_srvs/srv/Trigger
ros2 run qnx_robot_mission patrol_sim pidog
```

**Say**

> I enter the lab and load Jazzy, then the package we just built. Each terminal needs its own setup. The first export selects Fast DDS and puts both programs in ROS domain 31. If another team is using 31, we’ll pick a different number and use it in both shells.
>
> `SUBNET` lets the nodes discover each other on the local network. The next export uses the current directory, `$PWD`, to point Fast DDS at the UDPv4 settings for QNX.
>
> `ros2 interface show` prints the definition of `Trigger`. Above the three dashes, the request is empty. Below them are `bool success` and `string message`. Those come back to the car. `ros2 run` starts `patrol_sim` from the `qnx_robot_mission` package. The `pidog` argument makes this node the server. I leave it waiting.

### [Step 4. Send one request from PiCar](../../qnx-pidog-port/build/codelab/index.html#16-multi-robot-collaboration-over-ros-2-step-4)

**On screen**  Open **B** on the workstation and run `ssh pidog-qnx` to sign in to the same board. Put **A · PiDog** and **B · PiCar** side by side. Start recording before the last command.

**PiDog B · simulated PiCar**

```sh
cd ~/orchard-lab
. /opt/ros/jazzy/setup.sh
. install/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=31
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
ros2 run qnx_robot_mission patrol_sim picar
```

**Say**

> I enter the same folder and load both setup scripts in B. The exports match A’s middleware, domain, discovery range and UDP profile. This time I give `patrol_sim` the `picar` role. It follows the route at four times normal speed. After about five seconds on screen, look for `t=20s call_pidog()`.
>
> Over in A, `camera=REINDEER` confirms the target. The seated sonar reading is 135 centimeters. How much room should we leave between PiDog and the deer?

**Source · [PiDog’s travel calculation](../../qnx-pidog-port/lab/missions/ros2/qnx_robot_mission/src/patrol_sim.cpp)**

```cpp
constexpr int gap_cm = 10;
constexpr int gait_cm = 10;
const int travel_cm = range_cm - gap_cm;
```

**Say**

> We want a ten-centimeter gap. Subtract ten from 135 and we get 125 centimeters of travel. Each full gait cycle covers ten centimeters in this simulation. That gives us twelve full cycles and a final five-centimeter move. The remaining gap is an estimate from those strides. We only took one reading.
>
> Watch for `sit` and `howl=1` in A. The terminal logs the howl. You heard it in the browser replay. Now look for `SUCCESS` in B. That’s how we know PiCar received PiDog’s reply.
>
> In the C++ code, `async_send_request()` sends the signal. On PiDog, `inspect()` handles the request. While that runs, PiCar uses `spin_until_future_complete()` to wait for the result. Our client ends here after one inspection. In the live demo PiCar can keep patrolling.

### [Step 5. Change the range and test a failed inspection](../../qnx-pidog-port/build/codelab/index.html#16-multi-robot-collaboration-over-ros-2-step-5)

**On screen**  Leave B open. In A press Ctrl+C to stop the server, then restart with the shorter range. Ask the viewer to predict the distance.

**A · change the seated reading**

```sh
ros2 run qnx_robot_mission patrol_sim pidog --range-cm 85
```

**Say**

> `--range-cm 85` gives the dog an 85-centimeter echo. We still want ten centimeters of clearance, so I expect 75 centimeters of travel.

**B · run the same patrol**

```sh
ros2 run qnx_robot_mission patrol_sim picar
```

**Say**

> The client exits after receiving its reply. I start it again to send one new request. Look for seven full cycles, five more centimeters and one howl. Now I’ll stop the server in A with Ctrl+C and take away the echo.

**A · simulate a missing echo**

```sh
ros2 run qnx_robot_mission patrol_sim pidog --no-echo
```

**On screen**  Repeat the PiCar command in B. Highlight `HOLD: no sonar echo` and the absence of gait and howl events.

**Say**

> With `--no-echo`, the camera still sees the deer. The dog can’t calculate a distance, so it stays seated and skips the howl. PiCar reports the hold and exits with a nonzero status. We can also restart A with `--no-deer` to see the check that happens before ranging.
>
> Try a seated reading of twelve centimeters. That’s within two centimeters of our target gap, so the dog can howl right where it is. The simulator accepts ranges from ten through 300 centimeters.

### [Step 6. Run the same mission across two boards](../../qnx-pidog-port/build/codelab/index.html#16-multi-robot-collaboration-over-ros-2-step-6)

**On screen**  Press Ctrl+C in A to end the one-board run. For the optional two-board take, repeat step 2 for PiCar, replacing `pidog-qnx` with `picar-qnx`. Label one SSH session **PiDog** and the other **PiCar**.

**Both boards · run in each SSH session**

```sh
cd ~/orchard-lab
. /opt/ros/jazzy/setup.sh
. install/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=31
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
```

**Say**

> Each board now has the same package in its own lab folder. I load Jazzy and that board’s installation in both shells. We keep the same Fast DDS middleware, domain and subnet discovery. Each profile path points to the file on that board. We’re still simulating the sensors and motion.

**On screen**  Replace both example addresses with the other board’s address. Start the dog first.

**PiDog · point to PiCar**

```sh
export ROS_STATIC_PEERS=192.168.2.35
ros2 run qnx_robot_mission patrol_sim pidog
```

**Say**

> On PiDog, `ROS_STATIC_PEERS` tells discovery where to look for PiCar. I launch the dog role with its default 135-centimeter reading and wait for the service to be ready.

**PiCar · point to PiDog**

```sh
export ROS_STATIC_PEERS=192.168.2.40
ros2 run qnx_robot_mission patrol_sim picar
```

**Say**

> On PiCar, I set the peer to PiDog’s address and start the patrol. The request now crosses the network. I expect the same 125-centimeter walk, one howl and a success reply back on the car.
>
> If the service is unavailable, I check the addresses, the domain number and whether the dog’s server is running. If the car sent a request but the reply timed out, the outcome is unknown. PiCar won’t automatically send another request that could repeat the walk. I finish by pressing Ctrl+C on PiDog.

### [Step 7. Connect both robots to the live dashboard](../../qnx-pidog-port/build/codelab/index.html#16-multi-robot-collaboration-over-ros-2-step-7)

**On screen**  Stop both simulation roles. In `qnx-picar-port` on the workstation, launch the dashboard once or reuse the open tab. Keep the hardware paused. Record only the setup for this pair of boards.

**Workstation · Windows**

```bat
python -m lab.orchard_dashboard --picar picar-qnx --pidog pidog-qnx --port 8767
```

**Workstation · Linux**

```sh
python3 -m lab.orchard_dashboard --picar picar-qnx --pidog pidog-qnx --port 8767
```

**Say**

> From here on, the dashboard controls two real robots. Python’s `-m` runs the shared dashboard. The two aliases tell SSH where to find each board. I open [port 8767](http://127.0.0.1:8767/) and keep this terminal open for the camera feeds and controls. The robots exchange their own messages over ROS 2.
>
> I pause both robots and check that they’ve stopped. In each SSH session, `pidin ar | grep '[l]ab.orchard_node'` shows me the arguments of a running agent. I only want one per board. I’ll stop any conflicting launch before I continue.

**On screen**  Original demo boards only. In `ssh pidog-qnx`, check `curl -fsS http://127.0.0.1:8087/health`. Skip startup if the server reports ready, and allow time for a loading server. Keep PiDog’s original launcher off.

**Original demo · PiDog vision if stopped**

```sh
cd ~/models/pidog-agent
LD_LIBRARY_PATH=/usr/lib/llama.cpp llama-server -m Qwen3.5-0.8B-Q4_K_M.gguf \
  --mmproj orchard-mmproj-F16.gguf --no-mmproj-offload --device none -ngl 0 \
  -c 2048 -np 1 -t 3 --jinja --reasoning off --image-min-tokens 80 --image-max-tokens 128 \
  --host 127.0.0.1 --port 8087
```

**Say**

> The health request checks the vision server on PiDog. If it’s off, I enter the model folder and point the loader at the QNX llama.cpp libraries. I select Qwen3.5 0.8B and its vision projector. The offload settings keep inference on the CPU. I give it one slot, three threads and a 2,048-token context. The chat template and image limits match the demo. The server listens on PiDog’s own loopback address at port 8087.

**Original demo · PiDog in a second SSH window**

```sh
cd ~/orchard-stage/replay-controls-r1
export COLCON_CURRENT_PREFIX=/opt/ros/jazzy
. /opt/ros/jazzy/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=29 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export ROS_STATIC_PEERS=192.168.2.35
export FASTRTPS_DEFAULT_PROFILES_FILE="$HOME/orchard-stage/fastdds-qnx.xml"
python3 -u -m lab.orchard_node pidog --start-paused --inspect-on-handoff-once \
  --qwen-port 8087 --pidog-root "$PWD/pidog-qnx" --camera "$HOME/pidog-camera-check/picar-snapshot" --unit 4
```

**Say**

> The original launcher logs tilt without stopping the walk. I’m leaving that launcher alone and starting PiDog here with the normal tilt checks. I load Jazzy from its install prefix, select Fast DDS on the demo’s domain 29 and set PiCar’s IP as the peer. The XML file selects the UDP transport.
>
> The last command starts the PiDog agent with immediate log output. I give it the model port, the dog’s code folder and the live camera helper. It starts paused and can accept one inspection per arm. On the original PiCar, I check its settings and use **Connect to PiCar** to start missing services. I leave **Connect to PiDog** alone.

**On screen**  Alternative for course installations only. Use the camera bundles and Qwen vision servers on PiDog port 8087 and PiCar port 8085. Open one fresh SSH terminal per robot. Check the actual peer IPs, HAT version, camera units and measured floor settings.

**Course setup · PiDog**

```sh
cd ~/picar-qnx
. /opt/ros/jazzy/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=24 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export ROS_STATIC_PEERS=192.168.2.35
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
python3 -u -m lab.orchard_node pidog --start-paused --inspect-on-handoff-once \
  --qwen-port 8087 --pidog-root "$HOME/pidog-lab/pidog-qnx" --camera "$HOME/pidog-lab/pidog-snapshot" --unit 4
```

**Course setup · PiCar**

```sh
cd ~/picar-qnx
. /opt/ros/jazzy/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=24 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export ROS_STATIC_PEERS=192.168.2.40
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
python3 -u -m lab.orchard_node picar --start-paused --trajectory-patrol \
  --qwen-port 8085 --hat v4 --config "$HOME/floor.conf" --controller ./picar-native --camera ./picar-snapshot --unit 4
```

**Say**

> In this setup both agents run from the PiCar package. I load ROS in each shell, choose domain 24 for this pair and point each board to the other. Both use the UDP profile from the package.
>
> On PiDog, the one-shot option lets the car arm a single inspection. On PiCar, the trajectory option lets the model choose turns during patrol. I point the car at its native controller and measured floor configuration. Unit four is the physical camera on these boards. A test pattern won’t work for this mission.

**On screen**  Show both cards in **Agent** mode, **Paused**, with **Live camera**. Verify that the two pictures are current.

**Say**

> The pictures tell me the dashboard can see both robots. I’ll look for the incoming request on PiDog to verify the ROS connection.

### [Step 8. Run the patrol on real hardware](../../qnx-pidog-port/build/codelab/index.html#16-multi-robot-collaboration-over-ros-2-step-8)

**On screen**  Show separate, clear routes on level floor, the stationary reindeer facing the seated camera and the stop control. Assign one person per robot with access to its power switch. Check alignment and the floor settings first.

**Say**

> This take moves the robots. If either strays from its lane, we’ll press **Pause both robots**. If it doesn’t stop, we’ll switch it off. PiCar can keep driving after the dog finishes.

**On screen**  Use **Detect deer** while parked. Wait for the result. Keep this tab unmuted. In **Reindeer demo**, click **Start full demo** once. Capture both activity logs and the physical robots.

**Say**

> First the car asks the dog to accept one inspection. About twenty seconds into its patrol PiCar sends the request even if its camera missed the deer. There’s `call_pidog()`. I’ll check the other card for the received inspection.
>
> PiDog checks its own view and seated range. At 135 centimeters, I’d expect `travel_forward` to request 125. I’ll compare the actual numbers. We have one starting reading, so the final gap is an estimate. Watch the dog sit and perform the howl. The sound comes from this tab. I look for the result on PiCar too.

**On screen**  At completion or a hold, click **Pause both robots** immediately. Verify both cards and both robots before resetting. Leave the stop control visible throughout.

**Say**

> If either robot reports a hold, we’ll read the reason before another attempt. A timeout leaves the outcome unknown. For a separate take, **Send ROS handoff** skips the car’s patrol. It can still make the dog walk and howl, so the same clear lane and stop procedure apply.
>
> Once both are parked, I stop the agents I started in their SSH sessions, then the workstation dashboard. Closing the tab or ending the tunnels doesn’t stop the robots. Services launched by **Connect** keep running.

<a id="module-17"></a>

## 17. Stop PiDog after the agent crashes

[Open lesson 17](../../qnx-pidog-port/build/codelab/index.html#17-stop-pidog-after-the-agent-crashes) · [Lesson source](../../qnx-pidog-port/docs/codelab-missions.md) · [Recording order](#recording-order)

### [Step 1. Replay a walk with simulated servos and sonar](../../qnx-pidog-port/build/codelab/index.html#17-stop-pidog-after-the-agent-crashes-step-1)

**On screen**  Use [the native guard](../../qnx-pidog-port/native/dog_lab.cpp) and [the demo runner](../../qnx-pidog-port/lab/missions/fault_demo.py) side by side. Keep all robot I/O simulated through step 2. Run each scenario independently, including after an expected nonzero exit.

**PiDog · simulated faults**

```sh
cd ~/pidog-lab/pidog-qnx
./pidog-native guarded-forward --scenario blocked
./pidog-native guarded-forward --scenario tilt
./pidog-native guarded-forward --scenario imu-failure
```

**Say**

> I enter the controller directory. `guarded-forward` runs the C++ walking controller directly. The three `--scenario` values supply an obstacle, excessive tilt and an unavailable IMU. I expect zero forward frames in all three. The obstacle is a normal stop. The other two return errors.

**Source · check the sample before committing a frame** · [native/dog_lab.cpp](../../qnx-pidog-port/native/dog_lab.cpp)

```cpp
const auto result = dog::check_tilt(board.imu_sample(), bias);
if (result == dog::MotionResult::tilted) { reason = "tilt"; break; }
if (result == dog::MotionResult::imu_unavailable) { reason = "imu_unavailable"; break; }
if (monotonic_ns() - sample_ns > 250'000'000) { reason = "stale_range"; break; }
```

**Say**

> Even with 42 centimetres ahead, the IMU can stop the next frame. The guard also rejects range data older than 250 milliseconds. Here the obstacle condition includes exactly 30 centimetres. In chapter 11 exactly 30 passed the per-cycle check.

**PiDog · replay the agent’s request**

```sh
python3 -m lab.missions.fault_demo --replay
```

**Say**

> `python3 -m` starts the supervisor in the mission package. `--replay` supplies the recorded decision. The agent and the C++ controller have different process IDs. The controller owns the simulated sensors and servos. One second after the first completed forward frame the supervisor ends the agent. About five seconds into the walk the simulated distance changes from 42 to twelve centimetres.

**PiDog · control trial**

```sh
python3 -m lab.missions.fault_demo --replay --scenario clear
```

**Say**

> `--scenario clear` removes that obstacle. The controller should reach its time limit. It saves the final half-second of the 30-second budget for a frame already in progress. Settling can take longer. The obstacle experiment should say inconclusive. Replacing `clear` with `no-echo` tests an absent reading before the first forward frame.

**Linux or WSL alternative · repository root**

```sh
make host-native
python3 -m lab.missions.fault_demo --controller ./build/pidog-native-host --replay
```

**Say**

> `make host-native` builds the local C++ executable. `--controller` tells the same replay supervisor to start that file on my workstation. I can rehearse the event order here before I use a live model.

### [Step 2. Try the live model with simulated servos](../../qnx-pidog-port/build/codelab/index.html#17-stop-pidog-after-the-agent-crashes-step-2)

**On screen**  Run the chapter 15 server on 8085. In a second PiDog shell open `~/pidog-lab/pidog-qnx`. Keep both agent and controller identifiers visible.

**PiDog · live model with simulated servos**

```sh
cd ~/pidog-lab/pidog-qnx
python3 -m lab.missions.fault_demo
```

**Say**

> I run `python3 -m lab.missions.fault_demo`. Leaving out `--replay` lets Qwen choose the tool. The sensors and servos are still simulated. If the choice is hold, there is no walking trial to score. I keep that outcome and repeat separately if needed.

### [Step 3. Check the physical setup and sonar threshold](../../qnx-pidog-port/build/codelab/index.html#17-stop-pidog-after-the-agent-crashes-step-3)

**On screen**  Physical setup only after the simulated trials. Use a level, open floor with a reflecting surface ahead. Stop competing hardware programs. Keep hands clear of the legs and stay at the power switch. Do not proceed with uncertain calibration or unreliable readings.

**Say**

> `./pidog-native calibration` shows the offsets I checked in chapter 10. The guard starts in a lying pose and centres the head. It uses the saved `imu_acc_offset` or takes ten stationary readings for its baseline, so the dog has to be level and still.
>
> Before walking I use `./pidog-native --hardware sonar` twice with a flat board at head height. I check a distance beyond 30 centimetres and another inside it. I remove the board and check the clear path before the trial.

### [Step 4. Introduce the obstacle after the agent exits](../../qnx-pidog-port/build/codelab/index.html#17-stop-pidog-after-the-agent-crashes-step-4)

**On screen**  Optional live trial. Keep the full path and timestamped terminal in view. Have a second person handle the board from the side if needed. End early with Ctrl+C or use the power switch if necessary.

**PiDog · physical trial, live model**

```sh
python3 -m lab.missions.fault_demo --hardware --arm
```

**Say**

> `--hardware` selects the real controller and `--arm` authorizes the physical trial. The agent can request up to 30 seconds of walking. I wait for the actual `event=agent_exit` line before sliding the board into the front beam from the side, within 30 centimetres and clear of the legs. If the dog never starts, I don’t introduce the obstacle.
>
> I watch whether the dog stops short and settles. Once it’s still I remove the board and check that it stays put.

### [Step 5. Check that the decisive reading followed the crash](../../qnx-pidog-port/build/codelab/index.html#17-stop-pidog-after-the-agent-crashes-step-5)

**On screen**  Freeze one continuous log from the same trial. Highlight the two nanosecond fields and the measured distance. Record the observed resting pose separately.

**Say**

> First, `event=moving` means a forward frame and its wait completed. Next, `event=agent_exit` records the agent’s PID and the time its exit was confirmed. The model server has its own PID. Then I look for `event=stopped reason=obstacle` and a positive reading no greater than 30 centimetres.
>
> The decisive comparison is `sample_ns` greater than `confirmed_ns`. The timestamp marks the start of the read. A reading that began before the exit wouldn’t prove this point, even if we printed it later. I check the controller succeeded and the runner reported PASS. I also record whether the dog physically stopped before the board. A deadline, initial blockage or missing echo answers a different question.

### [Step 6. Trace one gait frame through QNX](../../qnx-pidog-port/build/codelab/index.html#17-stop-pidog-after-the-agent-crashes-step-6)

**On screen**  Trace one pass from the supervisor’s child process to GPIO, IMU, eight PWM writes and the settling call.

**Say**

> The supervisor’s `agent.kill()` sends SIGKILL to its own agent child. `agent.wait()` confirms the exit. The C++ process still has its own address space and connections. It triggers GPIO 4 and reads GPIO 17 through `MsgSend`.

**Source · bound one message exchange** · [native/dog_qnx.cpp](../../qnx-pidog-port/native/dog_qnx.cpp)

```cpp
void bound_transfer()
{
    const std::uint64_t wait_ns = 20'000'000;
    if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY,
                     nullptr, &wait_ns, nullptr) == -1) check(errno, "TimerTimeout");
}
```

**Say**

> `TimerTimeout` requests a 20 millisecond bound on the next send or reply wait. That covers an individual exchange. A whole leg frame takes several operations.

**Source · orientation check** · [native/dog_motion.cpp](../../qnx-pidog-port/native/dog_motion.cpp)

```cpp
const double pitch = std::atan2(y, std::hypot(x, z)) * degrees;
const double roll = std::atan2(z, std::hypot(x, y)) * degrees;
```

**Say**

> The controller calculates pitch and roll from the calibrated axes. It needs the X axis pointing down, valid acceleration and both angles within 25 degrees. With a fresh echo and time left, it issues eight leg widths for one frame and waits. There’s no queue of future steps. It can detect a frame overrun after the write, but it can’t take those bytes back. It calls `settle` before reporting the stop.

<a id="module-18"></a>

## 18. Deploy PiDog + PiCar Patrol

[Open lesson 18](../../qnx-pidog-port/build/codelab/index.html#18-deploy-pidog--picar-patrol) · [Lesson source](../../qnx-pidog-port/docs/codelab-missions.md) · [Recording order](#recording-order)

### [Step 1. Launch the shared web app on your workstation](../../qnx-pidog-port/build/codelab/index.html#18-deploy-pidog--picar-patrol-step-1)

**On screen**  Switch the workstation to the [PiCar checkout](../README.md), which owns [the shared dashboard](../lab/orchard_dashboard.py). Verify unattended SSH to each board. Reuse an existing dashboard if available.

**Windows · Command Prompt in qnx-picar-port**

```bat
python -m lab.orchard_dashboard --picar picar-qnx --pidog pidog-qnx --port 8767
```

**Linux · Bash alternative in qnx-picar-port**

```sh
python3 -m lab.orchard_dashboard --picar picar-qnx --pidog pidog-qnx --port 8767
```

**Say**

> Python runs the shared dashboard module. `--picar` and `--pidog` name the SSH destinations and `--port` chooses 8767 for the browser, leaving 8765 available for the codelab. I open [the local dashboard](http://127.0.0.1:8767/). It forwards the PiDog agent’s local port 8766 through SSH.
>
> I check both cards. If either robot is active, I choose **Pause both robots** and verify that motion stops. With an existing live camera I can go straight to the final check. On the original demo boards I use the paused PiDog command from chapter 16, step 7, so the tilt stops stay enabled.

### [Step 2. Copy the shared code to a fresh PiDog installation](../../qnx-pidog-port/build/codelab/index.html#18-deploy-pidog--picar-patrol-step-2)

**On screen**  Fresh installation only. Use a second workstation terminal in `qnx-picar-port`. Skip if `~/picar-qnx` is already on the dog.

**Windows · Command Prompt**

```bat
python scripts/bundle.py --output build/orchard-pidog --archive build/orchard-pidog.tar
scp build/orchard-pidog.tar pidog-qnx:
ssh pidog-qnx "tar -xf orchard-pidog.tar"
```

**Linux · Bash alternative**

```sh
python3 scripts/bundle.py --output build/orchard-pidog --archive build/orchard-pidog.tar
scp build/orchard-pidog.tar pidog-qnx:
ssh pidog-qnx "tar -xf orchard-pidog.tar"
```

**Say**

> The [bundle script](../scripts/bundle.py) collects the shared board code in the output directory and writes the named tar archive. `scp` copies it to PiDog’s home. The remote `tar -xf` extracts it there. I now have the shared code under `picar-qnx` alongside the dog’s existing mission bundle.

### [Step 3. Start the PiDog agent paused](../../qnx-pidog-port/build/codelab/index.html#18-deploy-pidog--picar-patrol-step-3)

**On screen**  Open `ssh pidog-qnx`. Stop other camera and motion programs. Check Jazzy, NumPy, `libturbojpeg.so.0` and the chapter 13 snapshot helper. Leave this session open.

**PiDog · paused camera agent**

```sh
cd ~/picar-qnx
. /opt/ros/jazzy/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=24 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
python3 -u -m lab.orchard_node pidog --start-paused --qwen-port 8087 \
  --pidog-root "$HOME/pidog-lab/pidog-qnx" --camera "$HOME/pidog-lab/pidog-snapshot" --unit 1
```

**Say**

> I enter the shared code folder and load Jazzy into this shell. The exports choose Fast DDS, domain 24, subnet discovery and the local UDP profile. For two boards I also set `ROS_STATIC_PEERS` to PiCar’s address and check that the domains match.
>
> `python3 -u -m` runs [the board agent](../lab/orchard_node.py) with immediate log output. I select the PiDog role and `--start-paused`. `--pidog-root` locates the dog’s code. `--camera` names the snapshot program. `--unit 1` selects the generated pattern. Only on the configured OV5647 installation do I use `--unit 4` for a live lens.
>
> The vision service would use port 8087. I can check the paused camera without loading a model.

### [Step 4. Verify the camera feed and close the session](../../qnx-pidog-port/build/codelab/index.html#18-deploy-pidog--picar-patrol-step-4)

**On screen**  Show **Paused** and **Live camera** on the same card. Identify the pattern or physical image. Leave the motion and demo buttons untouched.

**Say**

> If the card says disconnected, I run `ssh -o BatchMode=yes pidog-qnx pidin info` on the workstation. That checks whether the dashboard can reach PiDog without asking for a password. Then I inspect the agent terminal.

**On screen**  Optional vision insert only. Use a separate PiDog shell with the chapter 15 Qwen3.5 weights. Skip this block for a camera-only take.

**PiDog · optional vision server**

```sh
cd ~/models/pidog-agent
q=https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/resolve/6ab461498e2023f6e3c1baea90a8f0fe38ab64d0
curl -fL -C - -o orchard-mmproj-F16.gguf "$q/mmproj-F16.gguf"
echo "56e4c6cfe73b0c82e3e82bc518d7591997e61d81f723fc41a586f4fa69ea2453  orchard-mmproj-F16.gguf" | sha256sum -c - &&
LD_LIBRARY_PATH=/usr/lib/llama.cpp llama-server -m Qwen3.5-0.8B-Q4_K_M.gguf \
  --mmproj orchard-mmproj-F16.gguf --no-mmproj-offload --device none -ngl 0 \
  -c 2048 -np 1 -t 3 --jinja --reasoning off --image-min-tokens 80 --image-max-tokens 128 \
  --host 127.0.0.1 --port 8087
```

**Say**

> I enter the model directory and reuse the same pinned revision. `curl` follows redirects, resumes an interrupted transfer and saves the matching vision projector under a separate name. `echo` sends the expected digest and filename to `sha256sum -c -`. The double ampersand starts the server only if verification succeeds.
>
> The library path and `-m` select the runtime and model. `--mmproj` adds the projector. The offload and device options keep inference on the CPU. The server gets a 2,048-token context, one slot and three threads. It uses the chat template, requests direct answers and limits the image representation to between 80 and 128 tokens. Loopback port 8087 keeps vision separate from the typed agent on 8085.

**On screen**  Close on the paused card. Stop only the sessions started for this recording.

**Say**

> I press Ctrl+C in the dashboard terminal to close its tunnels. I stop the manually launched agent separately in its SSH session and close any optional server I started. Services launched by **Connect** keep running on the board. The final shot shows where the camera feed came from and that PiDog stayed paused.
