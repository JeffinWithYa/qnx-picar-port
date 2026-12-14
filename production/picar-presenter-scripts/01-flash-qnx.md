# 1. Flash QNX, preload Wi-Fi and set up SSH

> **Learning outcomes**
>
> - Preload Wi-Fi and boot the Raspberry Pi 5 from a QNX microSD card.
> - Sign in as `qnxuser` from the workstation and save the SSH name `picar-qnx`.
> - Locate the boot image in the memory map that startup gives QNX.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Show the Software Center packages, Imager selections and `wpa_supplicant.conf` with placeholders. Record the first SSH login from the workstation, the interface address and the alias test. Keep password entry off camera. Show the remote boot checks beside the diagram. [Lesson 1](../../docs/codelab.md#1-flash-qnx-preload-wi-fi-and-set-up-ssh)

**Say**

> Before I can run my own program on the car, I need two downloads. The QNX Software Development Platform, or SDP, goes on my workstation. It gives me the tools to build a program for the Pi. The Quick Start Target Image is a prepared copy of QNX and its files for that board. I get both through QNX Software Center and unpack the image using the instructions in the codelab.
>
> In Raspberry Pi Imager I choose the Pi 5 and the custom QNX image, then double-check the card because the write erases it. I skip OS customization. After verification I reinsert the card and edit `wpa_supplicant.conf` on the boot partition. I save it, eject the card, insert it with PiCar powered off and switch on.
>
> With just this board on the network, I run `ssh -o MACs=hmac-sha2-256 qnxuser@qnxpi.local` from my workstation. With both robots, I use PiCar’s address from the router instead. I verify the host fingerprint and sign in. On a fresh image I change the initial password with `passwd`.
>
> In that SSH session, `uname -a` and `id` confirm the system and account. I record the `inet` address from `ifconfig bcm0` for Wi-Fi or `ifconfig cgem0` for Ethernet. I type `exit`, save the address under `picar-qnx` on the workstation and test it with `ssh picar-qnx "uname -srm"`. I also check key access before using the web app.
>
> Let’s trace how the Pi booted. The firmware, the board’s built-in startup software, reads a section of the card that uses the FAT filesystem. FAT stands for File Allocation Table, the format the Pi’s firmware knows how to read. Once QNX is running, you see that section at `/boot`. The QNX startup code gets the hardware ready for `procnto`. That program contains the microkernel and the process manager, which keeps track of running programs.
>
> How does the kernel know where memory lives on this board? The startup code fills in a system page with that information and the timer configuration, then hands control to `procnto`. I’ll run the boot checks over SSH using `picar-qnx` and start with `pidin syspage=asinfo | grep imagefs`. The numbers beside `imagefs` are addresses in memory. Now `ls /proc/boot` shows the files from the image occupying that memory. The boot script can use those files to start services. [QNX startup tasks](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.building/topic/startup/startup_tasks.html)
>
> Now I run `df` to see how QNX has organized the storage. The image filesystem, or IFS, loads into memory early and appears at `/` as `ifs`. It’s read-only, and its boot files are visible under `/proc/boot`. The Quick Start image also has separate QNX6 filesystems for `/usr` and `/data`. The home folder I can write to is under `/data`. To try a new version of the car program, I can just copy it into that folder.
>
> Linux on a Pi also starts with firmware and can load an early filesystem into memory. On this QNX image, the startup settings and board support package, the board-specific setup and drivers, determine which device managers start. That’s why I can see QNX boot successfully and still need to check which devices are available.
>
> When both robots join Wi-Fi, I compare the `ifconfig bcm0` output from each SSH session. The Internet Protocol address, or IP address, is where I send traffic to reach the Pi. The Media Access Control address, or MAC address, is how the access point identifies its Wi-Fi adapter on the local link. Some Quick Start images gave two Pi 5 boards the same Wi-Fi MAC address. If the `ether` values match in `ifconfig bcm0`, I follow the lesson’s per-board fix and test both boards while they’re connected together.

[QNX Quick Start filesystem layout](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/qnxos_on_rpi.html) · [QNX Quick Start release notes](https://qnx.com/developers/docs/qnxeverywhere/rel_notes.html)
