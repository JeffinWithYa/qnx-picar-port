# Run a PiCar codelab step on the QNX board from this PC.
# Requires an SSH config host named picar-qnx. See ../ssh-config.example.
#
#   .\picar.ps1 hello
#   .\picar.ps1 doctor
#   .\picar.ps1 servo pan 15 -Hardware
#   .\picar.ps1 drive -Hardware -Hat v5
#   .\picar.ps1 follow -Hardware -Hat v5

param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet(
        "hello", "devices", "doctor", "sensors", "pwm",
        "servo", "drive", "stop", "follow-sim", "follow",
        "tone", "audio", "snapshot", "stream"
    )]
    [string]$Action,

    [Parameter(Position = 1)]
    [string]$Name,

    [Parameter(Position = 2)]
    [string]$Value,

    [string]$Target = $(if ($env:PICAR_SSH) { $env:PICAR_SSH } else { "picar-qnx" }),
    [ValidateSet("v4", "v5")]
    [string]$Hat = "v5",
    [switch]$Hardware
)

$ErrorActionPreference = "Stop"
$Lab = 'cd "$HOME/picar-lab/picar-qnx"'

function Invoke-Picar([string]$Remote) {
    Write-Host "ssh $Target -- $Remote"
    & ssh -o BatchMode=yes -o ConnectTimeout=8 $Target $Remote
    if ($LASTEXITCODE -ne 0) {
        throw "ssh exited $LASTEXITCODE"
    }
}

function Require-Hardware([string]$Warning) {
    if (-not $Hardware) {
        throw "This moves the car. Re-run with -Hardware after the wheels and linkages are clear. $Warning"
    }
    Write-Host $Warning
}

switch ($Action) {
    "hello" {
        Invoke-Picar 'cd "$HOME/picar-lab" && python3 hello_qnx.py'
    }
    "devices" {
        Invoke-Picar 'ls -ld /dev/gpio /dev/i2c1; pidin -F "%a %n" | grep -E "rpi_gpio|i2c|io-snd|sensor"'
    }
    "doctor" {
        Invoke-Picar "$Lab && python3 -m qnx_picar --hardware doctor"
    }
    "sensors" {
        Invoke-Picar "$Lab && python3 -m qnx_picar --hardware sensors --samples 15"
    }
    "pwm" {
        Invoke-Picar "$Lab && python3 -m qnx_picar pwm-preview steering 0"
    }
    "servo" {
        Require-Hardware "Linkages must be free. Steering stays near center. Pan and tilt stay well inside their stops."
        if ($Name -notin @("steering", "pan", "tilt")) {
            throw "Use: .\picar.ps1 servo steering 0 -Hardware"
        }
        Invoke-Picar "$Lab && python3 -m qnx_picar --hardware servo $Name $Value"
    }
    "drive" {
        Require-Hardware "Lift the rear wheels for the first pulse. Speed 20 for 0.4 seconds."
        Invoke-Picar "$Lab && python3 -m qnx_picar --hardware --hat $Hat drive --speed 20 --seconds 0.4"
    }
    "stop" {
        Invoke-Picar "$Lab && python3 -m qnx_picar --hardware --hat $Hat stop"
    }
    "follow-sim" {
        Invoke-Picar "$Lab && python3 -m qnx_picar --hat $Hat follow-line --seconds 0.4"
    }
    "follow" {
        Require-Hardware "Floor must be clear, with tape and any obstacle already placed. Speed 20 for 2 seconds, stop inside 25 cm."
        Invoke-Picar "$Lab && python3 -m qnx_picar --hardware --hat $Hat follow-line --speed 20 --seconds 2 --stop-cm 25"
    }
    "tone" {
        Invoke-Picar @'
cd "$HOME/picar-lab/picar-qnx" && python3 -c 'from qnx_picar.media import tone; tone("lab-tone.wav")' && python3 -c 'import wave; w=wave.open("lab-tone.wav","rb"); print(w.getparams()); w.close()'
'@
    }
    "audio" {
        Invoke-Picar 'pidin -F "%a %n" | grep -E "io-snd|mm-renderer"; aplay -l; arecord -l'
    }
    "snapshot" {
        Invoke-Picar "$Lab && python3 -m qnx_picar --hardware snapshot frame.ppm --unit 1 && ls -l frame.ppm"
    }
    "stream" {
        Write-Host "On this PC, in a second terminal: ssh -N -L 8080:127.0.0.1:8080 $Target"
        Write-Host "Then open http://127.0.0.1:8080/"
        Invoke-Picar "$Lab && python3 -m qnx_picar --hardware stream --unit 1"
    }
}
