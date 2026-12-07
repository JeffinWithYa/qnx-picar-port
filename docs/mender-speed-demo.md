# Replay the PiCar speed update

The QNX client fetches a Mender artifact from your workstation and replaces one file on the car, `/data/picar-x/speed-percent`. It contains a whole number from 0 to 100. At 50, both controllers send half their previous motor duty for the same command. Duty is the fraction of each power cycle for which a motor is switched on. The exact speed on the floor also depends on the surface, battery and load.

Finish the current drive and stop the controller before installing or rolling back an update. The Python and C++ controllers read the file at the start of each motion session. This keeps filesystem access out of the repeated driving commands and preserves the wheel-speed difference needed to steer.

## Verify from Windows PowerShell

Run these commands from the `qnx-picar-port` repository on the workstation. The PiCar already has the updated runtime in `~/picar-qnx`. The two built artifacts are in `build/ota`. The installer serves just the selected file over an SSH tunnel and runs the QNX client's standalone install command. The client leaves the update pending so you can test it before committing. [Workstation installer](../scripts/install_speed_artifact.py) · [Native drive command](../native/lab.cpp) · [Python drive command](../qnx_picar/__main__.py)

The bench car starts this replay with the 50% artifact committed. Install the 100% artifact first to establish the original range. These checks use the simulated motor interface on the **actual QNX board** and can exercise the maximum commands with the car stationary.

```powershell
$car = 'qnxuser@192.168.2.35'
$mac = 'MACs=hmac-sha2-256'
python scripts/install_speed_artifact.py $car build/ota/picar-speed-100.mender -o $mac
ssh -o $mac $car 'cd ~/picar-qnx && ./picar-native drive 30 0.05'
ssh -o $mac $car 'sudo -n mender-update commit'
```

Send the half-speed artifact. Check the file, compare the same native command, then try the Python maximum. Commit after checking the results.

```powershell
python scripts/install_speed_artifact.py $car build/ota/picar-speed-50.mender -o $mac
ssh -o $mac $car 'cat /data/picar-x/speed-percent'
ssh -o $mac $car 'cd ~/picar-qnx && ./picar-native drive 30 0.05'
ssh -o $mac $car 'cd ~/picar-qnx && python3 -m qnx_picar --hat v4 drive --speed 100 --seconds 0.05'
ssh -o $mac $car 'sudo -n mender-update commit && sudo -n mender-update show-provides'
```

| What to check | At 100 | At 50 |
| --- | ---: | ---: |
| Native command of 30, left / right motor duty | +30% / −30% | +15% / −15% |
| Python command of 100, left / right motor duty | +100% / −100% | +50% / −50% |
| Committed Mender artifact | `picar-speed-100` | `picar-speed-50` |

The opposite signs account for the two motors facing opposite directions on the car. To undo a **pending** install, run `ssh -o $mac $car 'sudo -n mender-update rollback'`. To restore the original range **after a commit**, install and verify the 100% artifact again.

## Hardware observations

The initial 50-millisecond pulse at a native request of 30 produced 15% commanded motor duty and a stop. Travel at that duration was hard to see. We then used the same Python forward request of 64 on the V4 PiCar under both policies. A board-local timer limited the requested run to one second. The test also monitored forward clearance and all three floor sensors.

| Policy | Requested duty | Applied duty magnitude | Elapsed time | Stop reason | Median sonar clearance, before → after |
| --- | ---: | ---: | ---: | --- | --- |
| 50, committed | 64% | 32% | 1.002 s | Timer expired | 69.7 → 66.3 cm |
| 100, pending | 64% | 64% | 0.350 s | Left floor sensor read 446 against a threshold of 500 | 66.3 → 53.1 cm |

Both tests ended with zero commanded duty on both wheels. Mender rolled the pending 100 update back to 50, confirmed by reading the policy file and `show-provides`. The sonar readings measure distance to the reflecting object. The unequal durations and absence of wheel-speed measurements preclude a claim about the ratio of ground speeds. [Codelab walkthrough](codelab.md#15-update-picar-motor-duty-over-the-air-with-mender)

## Rebuild the artifacts

Use the device type recorded by the target in `/var/lib/mender/device_type`. This PiCar reports `qnx-aarch64le`. Run the following from the repository in Linux or WSL with `mender-artifact` on the path. The builder also accepts `--mender-artifact PATH`. [Artifact builder](../scripts/build_speed_artifact.py)

```sh
python3 scripts/build_speed_artifact.py --device-type qnx-aarch64le --percent 50 --output build/ota/picar-speed-50.mender
python3 scripts/build_speed_artifact.py --device-type qnx-aarch64le --percent 100 --output build/ota/picar-speed-100.mender
```

On a fresh car, deploy the updated runtime and install the QNX `mender` package first. When the car still uses its original full range, seed `/data/picar-x/speed-percent` with `100` before the first OTA install. Mender's single-file module backs up an existing file for rollback. This bench uses unsigned artifacts over authenticated SSH. [QNX installation guide](https://qnx.github.io/codelabs/mender-installation-and-setup-rpi5/index.html) · [Mender single-file module](https://github.com/mendersoftware/mender/blob/master/support/modules/single-file)
