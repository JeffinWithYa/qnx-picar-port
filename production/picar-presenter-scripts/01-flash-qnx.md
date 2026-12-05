# 1. Flash QNX on the Raspberry Pi

> **Learning outcomes**
>
> - Boot the Raspberry Pi 5 from a QNX microSD card.
> - Confirm QNX is running and find the Pi’s network address.
> - Locate the boot image in the memory map that startup gives QNX.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Show the two QNX Software Center packages, the extracted image, the Imager selections and the QNX console. Put `df`, `ls /proc/boot`, `uname -a` and `ifconfig` next to the boot diagram. If you demonstrate the two-board Wi-Fi exercise, prepare both consoles and substitute example addresses in the recording. [Lesson 1](../../docs/codelab.md#1-flash-qnx-on-the-raspberry-pi)

**Say**

> Before I can run my own program on the car, I need two downloads. The QNX Software Development Platform, or SDP, goes on my workstation. It gives me the tools to build a program for the Pi. The Quick Start Target Image is a prepared copy of QNX and its files for that board. I get both through QNX Software Center and unpack the image using the instructions in the codelab.
>
> Writing that image to the memory card is called flashing. In Raspberry Pi Imager I choose the Pi 5, choose the custom image and double-check the card because the write erases it. I skip the Raspberry Pi OS customization prompt, insert the card with the Pi powered off and use wired Ethernet for the first boot. For Wi-Fi, the lesson shows the image’s own settings file, `wpa_supplicant.conf`.
>
> Look at what happens when I turn the Pi on. The firmware, the board’s built-in startup software, reads a section of the card that uses the FAT filesystem. FAT stands for File Allocation Table, the format the Pi’s firmware knows how to read. Once QNX is running, you see that section at `/boot`. The QNX startup code gets the hardware ready for `procnto`. That program contains the microkernel and the process manager, which keeps track of running programs.
>
> How does the kernel know where memory lives on this board? The startup code fills in a system page with that information and the timer configuration, then hands control to `procnto`. I’ll run `pidin syspage=asinfo | grep imagefs`. The numbers beside `imagefs` are addresses in memory. Now `ls /proc/boot` shows the files from the image occupying that memory. The boot script can use those files to start services. [QNX startup tasks](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.building/topic/startup/startup_tasks.html)
>
> Now I run `df` to see how QNX has organized the storage. The image filesystem, or IFS, loads into memory early and appears at `/` as `ifs`. It’s read-only, and its boot files are visible under `/proc/boot`. The Quick Start image also has separate QNX6 filesystems for `/usr` and `/data`. The home folder I can write to is under `/data`. To try a new version of the car program, I can just copy it into that folder.
>
> Linux on a Pi also starts with firmware and can load an early filesystem into memory. On this QNX image, the startup settings and board support package, the board-specific setup and drivers, determine which device managers start. That’s why I can see QNX boot successfully and still need to check which devices are available.
>
> Finally I run `uname -a` to confirm which system started and `ifconfig` to find the address I can use on the network. When both robots join Wi-Fi, check two different addresses. The Internet Protocol address, or IP address, is where I send traffic to reach the Pi. The Media Access Control address, or MAC address, is how the access point identifies its Wi-Fi adapter on the local link. Some Quick Start images gave two Pi 5 boards the same Wi-Fi MAC address. If the `ether` values match in `ifconfig bcm0`, I follow the lesson’s per-board fix and test both boards while they’re connected together.

[QNX Quick Start filesystem layout](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/qnxos_on_rpi.html) · [QNX Quick Start release notes](https://qnx.com/developers/docs/qnxeverywhere/rel_notes.html)
