# PiCar codelab video production

This folder is the shoot plan for the PiCar QNX codelab in `docs/codelab.md`.
The learner document stays as it is. Record one short chapter per codelab
section, then cut a two-minute cold open from the best robot shots.

The car used for this shoot is `qnxuser` at `192.168.2.35`. Copy
`ssh-config.example` into `%USERPROFILE%\.ssh\config` before the scripts
will connect. Deploy the bundle once, from the repo root, before chapter 3:

```bat
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
qcc -V
make PYTHON=python
python scripts\bundle.py --native build/libpicar-qnx.so --archive build/picar-qnx.tar
scp build/picar-qnx.tar picar-qnx:picar-lab/
ssh picar-qnx "cd \"$HOME/picar-lab\" && tar -xf picar-qnx.tar"
```

## How to film one chapter

1. Read that section in `rundown.md`. Set the car up before you roll.
2. Record the screen while you point at the cited lines, then run the
   matching `scripts\picar.ps1` command in a visible terminal.
3. Cut to the robot. Keep the command output in frame when the checkpoint
   is a number, such as voltage or distance.
4. Say the checkpoint sentence from the codelab in your own words.
5. Drop stills and clips into `production/media/` using the names in
   `media.md`. That directory is for shoot assets only.

Motion commands refuse to run until you pass `-Hardware`. Wheels stay
lifted until the chapter 12 floor shot. Keep a hand on the HAT power
switch during every motor command.

## Chapter map

| Video | Codelab | What the viewer sees move |
| --- | --- | --- |
| 01 | Flash and boot | Welcome screen, then an address |
| 02 | First script | Terminal only |
| 03 | Transport and doctor | Battery and sensor numbers, no motion |
| 04 | Battery ADC | Same diagnostic, with the divider math |
| 05 | Reflectance | Car still, strip sliding under the sensors |
| 06 | Ultrasonic | Hand or box moving in front of the transducers |
| 07 | Servos | Steering, then camera pan and tilt |
| 08 | Motors | Rear wheels off the ground |
| 09 | Driving decision | Simulator output, then a prediction on the real car |
| 10 | Audio | Tone file, then play and record if a device exists |
| 11 | Camera | Viewfinder text, a saved frame, the browser stream |
| 12 | Complete drive | Short line follow, then a stop in front of an obstacle |

Chapters 10 and 11 stay in the series even when the bench hardware only
gets partway. Say what the Quick Start image actually enumerated, which
is already written into those sections.
