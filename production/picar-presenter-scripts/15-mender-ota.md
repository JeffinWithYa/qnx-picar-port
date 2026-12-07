# 15. Update PiCar motor duty over the air with Mender

> **Learning outcomes**
>
> - Trace who starts the update, who downloads it and which file changes.
> - Use the Pi’s signature verdicts to identify which signer it trusts.
> - Decide whether to commit using a repeatable controller check.
> - Demonstrate rollback and interpret the two hardware runs.

[All PiCar presenter scripts](../picar-presenter-script.md) · [Chapter 15 and terminal commands](../../docs/codelab.md#15-update-picar-motor-duty-over-the-air-with-mender)

### Open on the car

**Show** the parked PiCar beside its QNX terminal. Keep the same Python request, `64`, visible throughout the comparison.

**Say** “I want this car to respond more gently the next time it drives. The car already has the code that reads a motor setting. What I’m delivering today is the setting itself. At full range, a request of 64 gives each rear motor 64 percent duty. Duty means how much of each electrical cycle the motor gets power. I want that same request to give it 32 percent. I can check the arithmetic with the wheels stationary before I try it on the floor.”

### Follow the package from workstation to Pi

**Show** `mender-artifact read` on the workstation beside `cat /var/lib/mender/device_type` on the Pi. Point to the matching type, the `single-file` payload, the component version and the signature field. [Artifact builder](../../scripts/build_speed_artifact.py) · [Mender software versioning](https://docs.mender.io/artifact-creation/software-versioning)

**Say** “Mender calls this package an Artifact. Open it and there’s a number, a destination, a filename and permissions. The package also says which device type it fits. My Pi reports `qnx-aarch64le`, so that’s what I built it for. Another QNX machine can report the same thing. If I shipped this to customers I’d make compatibility more specific to the car and the controller version that understands this setting.”

**Show** the installer’s SSH command. Trace from the workstation to `mender-update install` on the Pi, then back to the workstation’s HTTP request log. [Workstation installer](../../scripts/install_speed_artifact.py) · [Standalone deployments](https://docs.mender.io/artifact-creation/standalone-deployment)

**Say** “Watch the two terminals. I start the operation from my laptop over Secure Shell, or SSH. The QNX machine then asks my laptop for the file. The address it requests starts with 127.0.0.1, which normally means ‘this machine.’ SSH forwards that particular port on the Pi back to the file server on my laptop. The download runs through the encrypted connection. That’s how this standalone update works. A fleet would usually have devices check in with a Mender server for their assigned releases.”

### Trace the two keys

**Show** the signing diagram. Trace the public key’s enrollment route with your cursor, then trace the signed release’s delivery route. Show the fingerprint printed by the signing helper beside the value confirmed by the Pi. Keep the private key contents off screen. [Release-signing diagram](../diagrams/picar-mender-release-signing.svg) · [Signing helper](../../scripts/sign_speed_artifacts.sh) · [Enrollment helper](../../scripts/provision_release_key.py)

**Say** “Suppose someone gives me a perfectly readable update for the right robot. How does the robot know who approved it? I start with a pair of keys. I keep the private key on the signing workstation. I give the Pi its public counterpart once, over the SSH connection I already trust. I compare the SHA-256 fingerprint printed on the workstation with what the Pi received. That fingerprint is a short way of comparing the exact bytes of the public key file. I’m deciding which signer the car will trust for future releases.”

**Say** “Follow the other arrow. Mender puts fingerprints of the update’s files in a list called a manifest. My private key signs that list. On the Pi, the ordinary Mender client uses the enrolled public key to check the signature, then checks the files against the list. A copy arriving over a working SSH connection can still fail that check.”

### Pause while the update is pending

**Show** the installed module’s `safe_copy`, `ArtifactInstall` and `ArtifactRollback` branches. Then show `Installed, but not committed.` and the two simulated drive commands running on the QNX board. [Mender 5.2.0 module](https://github.com/mendersoftware/mender/blob/5.2.0/support/modules/single-file) · [Python motor output](../../qnx_picar/motors.py) · [C++ motor output](../../native/control.cpp)

**Say** “The QNX port of Mender supplies the program that installs one file. It saves the current file, writes the replacement under a temporary name, and renames it into place. A controller opening that path can see a complete old value or a complete new one. Look at the QNX branch in the source. Its sync utility flushes pending filesystem writes system-wide and takes no file argument. On this image Mender’s state and our policy both live on the persistent data partition.”

**Say** “Here’s why I pause before I commit. A successful install tells me Mender replaced the file. An older PiCar program could ignore that file completely. On the actual QNX board I’ll run the controllers using their simulated motor interface. The file says 50, Python turns 64 into 32, and C++ turns 30 into 15. That checks the installed value and both programs that consume it. Both controllers read the setting when a new drive begins. We stop before updating, so we also keep filesystem reads out of the running control loop. Now I’ll commit and show the version Mender recorded.”

### Show rollback on camera

**Show** the three 100% candidates over the same tunnel. For each one, keep the client verdict, policy file and controller output in the same shot. [Signature acceptance table](../../docs/codelab.md#test-which-releases-the-pi-accepts)

**Say** “First I send the unsigned copy. The workstation logs a successful request, but the Pi reports a missing signature. The file is still 50. Now I send the copy signed with my second test key. That signature checked out on the workstation with its own public key. The Pi says it has the wrong signature or key, and drive request 64 still gives 32. Finally I send the same update signed with the enrolled key. This time Mender reports an install pending, the file reads 100, and request 64 gives 64. All three transfers worked. Only the third one changed how the controller responded.”

**Show** the 50% committed record. Temporarily install the 100 Artifact. Keep its pending message visible, run the same checks, roll it back, then repeat the checks. Show the restored pair of outputs beside `show-provides`. [Chapter 15 rollback sequence](../../docs/codelab.md#prove-rollback)

**Say** “I’ve temporarily restored full range and the request of 64 is giving me 64 again. This install is still pending. Rollback puts back the file the installer saved. Now 64 gives me 32 and the recorded release is still `picar-speed-50`. If I had already committed full range, the way back would be another deployment of the half-range Artifact. That distinction matters when deciding how long to keep an update under observation.”

### Read the hardware results

**Show** the recorded results table from the bench notes or label a new take with its own readings. For the two recorded runs, label the columns **requested duty**, **applied duty**, **elapsed time** and **stop reason**. [Bench notes](../../docs/mender-speed-demo.md)

**Say** “On the floor, the half-range car ran the one-second command at 32 percent duty. With full range restored, the same request gave 64 percent duty. At about a third of a second, the left floor sensor read 446. Its cliff threshold was 500, so the controller zeroed both motors. That stop was the expected response to the sensor. It also ends the speed comparison early. I can show that we doubled the drive command reaching the motors. To put a number on wheel speed I’d measure wheel rotations or time the car between distance marks under the same conditions.”

### Close on the release decision

**Say** “We’ve seen where the release decision is made. The Pi rejected two candidates, accepted the trusted one and let me check the application before committing. I also rolled it back, then installed and committed a signed half-range release. A signature can still be valid on an old release, so a fleet would need its own downgrade policy. I’d also test key rotation and power interruption before expanding to more cars. Boot recovery is another test again if the update replaces the operating system.”

[Northern.tech’s QNX contribution](https://qnx.software/en/blog/2026/northern-tech-contributes-to-qnx-open-source) · [QNX setup guide](https://qnx.github.io/codelabs/mender-installation-and-setup-rpi5/index.html) · [QNX port coverage](https://hub.mender.io/t/raspberry-pi-5-qnx-8-qsti-preview/8279) · [Mender signing and verification](https://docs.mender.io/artifact-creation/sign-and-verify)
