# PiCar shoot rundown

Run these from `qnx-picar-port` after `production\ssh-config.example` is
installed. Commands that move hardware need `-Hardware`.

## 01 Flash and boot

Say: the image is the operating system, and the boot partition is the
only part Windows can edit before first boot.

Show: Raspberry Pi Imager on the custom QNX image, the FAT files
`wpa_supplicant.conf` and `network`, then the QNX welcome screen with
an address in the corner.

No remote command. The address on screen is the checkpoint.

## 02 First script

Say: the script only identifies the machine. Compare it with the same
file on Windows.

```powershell
.\production\scripts\picar.ps1 hello
```

Show `hello_qnx.py` lines that print the OS, CPU, Python, home, and
`rpi_gpio`. Checkpoint: the Pi prints QNX 8 and `found`.

## 03 Devices and doctor

Say: an app opens `/dev/i2c1` or `/dev/gpio` and a server process does
the work.

```powershell
.\production\scripts\picar.ps1 devices
.\production\scripts\picar.ps1 doctor
```

Show `native/transport.c` where `devctl` sends `DCMD_I2C_SEND`.
Checkpoint: `doctor` prints a HAT address, a battery voltage, three
grayscale counts, and a distance, with no servo motion.

## 04 Battery math

Re-run doctor and leave the voltage on screen.

```powershell
.\production\scripts\picar.ps1 doctor
```

Say: A4 is command byte `13 00 00`, the HAT returns the high byte first,
and the displayed volts are `counts × 3.3 × 3 / 4095`. Do the 3200-count
example (about 7.736 V) on a notepad, then point at the live voltage.

## 05 Reflectance

Car stays parked. Slide paper or tape under the sensors while this runs.

```powershell
.\production\scripts\picar.ps1 sensors
```

Show `get_grayscale_data` and `get_line_status` in `qnx_picar/car.py`.
Say: dark is below the line threshold, and a much lower reading is the
cliff check. Do not enable driving in this chapter.

## 06 Ultrasonic

Hold a flat object at two marked distances, then pull it away.

```powershell
.\production\scripts\picar.ps1 sensors
```

Show the two `while` loops in `measure_echo`. Say: the high time is the
round trip, about 34 cm for a 2 ms echo, and a missed echo is `-1.0`.

## 07 Steering, pan, tilt

Linkages free, car held still.

```powershell
.\production\scripts\picar.ps1 pwm
.\production\scripts\picar.ps1 servo steering 0 -Hardware
.\production\scripts\picar.ps1 servo pan 15 -Hardware
.\production\scripts\picar.ps1 servo tilt -10 -Hardware
.\production\scripts\picar.ps1 servo pan 0 -Hardware
.\production\scripts\picar.ps1 servo tilt 0 -Hardware
```

Show `servo_ticks` and the pin table. Say: 0 degrees is a 1500 μs pulse,
307 of 4095 ticks, and the API angle is not the same number as the
calibrated shaft angle.

## 08 Motors

Rear wheels off the ground. Read the HAT revision before choosing `v4`
or `v5`. The script defaults to `v5`.

```powershell
.\production\scripts\picar.ps1 drive -Hardware -Hat v5
.\production\scripts\picar.ps1 stop -Hat v5
```

Show `_write` in `qnx_picar/motors.py`. Say which revision is on this
car and which GPIO or PWM pair that selects. Confirm each wheel's
direction before chapter 12.

## 09 Decision, still simulated

```powershell
.\production\scripts\picar.ps1 follow-sim
```

Show `line_angle`. Walk through a dark left sensor (−20), a dark center
(0), and a missing echo (`None`, so stop). No wheels on the floor yet.

## 10 Audio

```powershell
.\production\scripts\picar.ps1 audio
.\production\scripts\picar.ps1 tone
```

Say: the WAV can be valid while `mmrplay` still has no playback graph.
If `aplay -l` lists a device, play it in a second take:

```sh
ssh picar-qnx "cd \"$HOME/picar-lab/picar-qnx\" && python3 -m qnx_picar --hardware play ./lab-tone.wav"
```

## 11 Camera

```powershell
.\production\scripts\picar.ps1 snapshot
```

Then, in this terminal, leave the stream running:

```powershell
.\production\scripts\picar.ps1 stream
```

In a second terminal:

```sh
ssh -N -L 8080:127.0.0.1:8080 picar-qnx
```

Open `http://127.0.0.1:8080/`. Say: unit 1 on the bench is the color-bar
source, and the OV5647 at I2C `0x36` still needs a sensor driver before
those bars become the module's pixels.

## 12 Floor drive

Tape a dark line. Place an obstacle. Wheels down only for this chapter.

First take, car centered. Second take, car shifted right. Third take,
obstacle inside 25 cm, and say that the motors must not start.

```powershell
.\production\scripts\picar.ps1 follow -Hardware -Hat v5
```

Show the four-row table in section 12 while the car moves: echo, ADC,
`line_angle`, then `Motors.command`. End on the stop.
