#!/usr/bin/env bash
# Prepare the PiCar bench releases and one same-payload, wrong-signer test case.
set -euo pipefail
umask 077

artifacts=build/ota
tool=${MENDER_ARTIFACT:-mender-artifact}
for percent in 50 100; do
    test -r "$artifacts/picar-speed-$percent.mender" || {
        echo "Build the unsigned $percent Artifact first." >&2
        exit 1
    }
done

# Use the Linux home filesystem, including when running under WSL.
keys="$HOME/.local/share/picar-mender"
mkdir -p -m 700 "$keys"
private="$keys/release-v1.pem"
scratch=$(mktemp -d "$keys/.sign-XXXXXXXX")
trap 'rm -f -- "$scratch/new.pem" "$scratch/other.pem" "$scratch/other.pub" "$scratch/release.pub"; rmdir -- "$scratch"' EXIT
if [[ ! -e "$private" ]]; then
    openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$scratch/new.pem"
    # A concurrent signer must never replace an established release identity.
    ln "$scratch/new.pem" "$private" || test -f "$private"
fi
openssl pkey -in "$private" -pubout -out "$scratch/release.pub"
cp "$scratch/release.pub" "$artifacts/picar-release-public.pem"

for percent in 50 100; do
    base="$artifacts/picar-speed-$percent"
    "$tool" sign -k "$private" -o "$base-signed.mender" "$base.mender"
    "$tool" validate -k "$scratch/release.pub" "$base-signed.mender"
done

# The alternate signer is disposable. Validate against its own public key to
# distinguish a well-formed signature from an unreadable or damaged package.
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$scratch/other.pem"
openssl pkey -in "$scratch/other.pem" -pubout -out "$scratch/other.pub"
other="$artifacts/picar-speed-100-other-signer.mender"
"$tool" sign -k "$scratch/other.pem" -o "$other" "$artifacts/picar-speed-100.mender"
"$tool" validate -k "$scratch/other.pub" "$other"
sha256sum "$artifacts/picar-release-public.pem"
