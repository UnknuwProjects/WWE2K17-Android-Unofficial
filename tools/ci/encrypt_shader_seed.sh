#!/usr/bin/env bash
# Encrypt the preconverted shader seed so the GitHub Actions runner
# can decrypt it again (WWE 2K17 Android port, round 34: the seed is
# encrypted like the XEX files, under its own secret).
#
#   SHADER_SEED_KEY_FILE=/path/to/passphrase.txt ./tools/ci/encrypt_shader_seed.sh
#   (or run it with no variable and type the passphrase once when asked)
#
# Input (local copy only, never committed):
#   out/shader_seed.bin  the validated seed from tools/make_shader_seed.ps1
#                         (magic W2KS, full record walk already done by
#                         that script — this script only accepts its
#                         output, never a raw cache file, so the seed it
#                         encrypts is known good; its size is unknown
#                         until the first one is made)
# Output (committed to the repo):
#   ci/shader_seed.bin.enc
#
# The passphrase is a fresh random 64-hex value made for this seed
# (the same way the XEX_KEY passphrase was made — a random value, used
# once, never stored; make one with `openssl rand -hex 32` when the
# seed exists, and type it at the prompt below). It is NOT the XEX_KEY
# passphrase: the seed gets its own secret, SHADER_SEED_KEY, so a
# regenerated seed can be re-encrypted without touching the XEX files,
# and a lost seed passphrase costs only a new seed file instead of a
# new XEX encryption. Whoever runs this script either points
# SHADER_SEED_KEY_FILE at a file holding the passphrase, or types it
# once when asked (read without echo, kept only in a temporary file
# that is deleted when the script ends). It is never printed, never
# written to the shell history, and never sent anywhere. The same
# passphrase must then be set as the SHADER_SEED_KEY secret in the
# repo Settings, or the workflow's Decrypt shader seed step cannot
# read the file. If the secret is lost, the seed must be encrypted
# again with a new passphrase.
# There is no safe way to hand this passphrase to anyone else: it is not
# a website login or API key, so no secure vault flow fits it, and
# typing it into a chat would leave it in the transcript.
#
# Cipher (identical to the workflow's decrypt step, so the round trip
# below proves the runner can read what this script writes):
#   openssl enc -aes-256-cbc -md sha256 -pbkdf2 -iter 200000
#
# The script verifies itself: it checks the seed's magic (W2KS) before
# encrypting, then decrypts the encrypted file back to a temporary
# folder and compares its SHA-256 with the source (the seed has no
# fixed size or recorded hash — its size is unknown until the first
# one is made — so the round trip is the check). The temporary copy
# is deleted afterwards. It refuses to run when the source file is
# missing or is not a seed file, and it refuses to overwrite an
# encrypted file that already exists — delete the old .enc first if
# a regenerated seed is meant to replace it, and set the matching
# secret again if the passphrase changed.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

SEED_SRC="out/shader_seed.bin"
SEED_ENC="ci/shader_seed.bin.enc"

die() { echo "error: $*" >&2; exit 1; }

# Passphrase source, in order: a file SHADER_SEED_KEY_FILE points at,
# or one interactive prompt (typed once, no echo). Either way the value
# is only ever read by openssl from a file, and a prompted value lives
# in a temporary file that is deleted when this script ends.
PROMPTED_KEY=0
TMP=""
cleanup() {
    [ -n "$TMP" ] && rm -rf "$TMP"
    if [ "$PROMPTED_KEY" = 1 ] && [ -n "${KEY_FILE:-}" ]; then rm -f "$KEY_FILE"; fi
}
trap cleanup EXIT

KEY_FILE="${SHADER_SEED_KEY_FILE:-}"
if [ -n "$KEY_FILE" ]; then
    [ -f "$KEY_FILE" ] || die "SHADER_SEED_KEY_FILE does not exist: $KEY_FILE"
    [ -s "$KEY_FILE" ] || die "SHADER_SEED_KEY_FILE is empty: $KEY_FILE"
else
    KEY_FILE="$(mktemp)"
    chmod 600 "$KEY_FILE"
    PROMPTED_KEY=1
    printf 'SHADER_SEED_KEY passphrase (fresh random 64-hex value, NOT the XEX_KEY passphrase): ' >&2
    IFS= read -r -s passphrase < /dev/tty || die "could not read the passphrase"
    printf '\n' >&2
    [ -n "$passphrase" ] || die "empty passphrase"
    printf '%s' "$passphrase" > "$KEY_FILE"
    unset passphrase
fi

[ -f "$SEED_SRC" ] || die "missing source: $SEED_SRC (make the seed on the PC first: boot wwe2k17_native.exe once from an empty cache, then run tools/make_shader_seed.ps1)"
seed_size="$(stat -c %s "$SEED_SRC")"
[ "$seed_size" -gt 8 ] || die "$SEED_SRC is $seed_size bytes (not a shader seed)"
magic="$(od -An -tx1 -N 4 "$SEED_SRC" | tr -d ' \n')"
[ "$magic" = "574b3253" ] || die "$SEED_SRC does not start with magic W2KS (got $magic): it is not a shader seed — remake it with tools/make_shader_seed.ps1"

[ ! -e "$SEED_ENC" ] || die "$SEED_ENC already exists — remove it first if you mean to re-encrypt (a regenerated seed replaces it; set the SHADER_SEED_KEY secret again if the passphrase changed)"

mkdir -p ci
openssl enc -aes-256-cbc -md sha256 -pbkdf2 -iter 200000 \
    -in "$SEED_SRC" -out "$SEED_ENC" -pass "file:$KEY_FILE"

# Round trip: prove the encrypted file decrypts back to the source
# with the same cipher and passphrase the workflow uses.
TMP="$(mktemp -d)"
openssl enc -d -aes-256-cbc -md sha256 -pbkdf2 -iter 200000 \
    -in "$SEED_ENC" -out "$TMP/shader_seed.bin" -pass "file:$KEY_FILE"

rt_size="$(stat -c %s "$TMP/shader_seed.bin")"
[ "$rt_size" = "$seed_size" ] || die "round trip failed: decrypted $SEED_ENC is $rt_size bytes, expected $seed_size"
src_sha="$(sha256sum "$SEED_SRC" | cut -d' ' -f1)"
rt_sha="$(sha256sum "$TMP/shader_seed.bin" | cut -d' ' -f1)"
[ "$rt_sha" = "$src_sha" ] || die "round trip failed: decrypted $SEED_ENC SHA-256 mismatch"

echo "wrote $SEED_ENC ($(stat -c %s "$SEED_ENC") bytes) from $SEED_SRC ($seed_size bytes, SHA-256 $src_sha)"
echo "round trip OK: the file decrypts back to the validated seed"
echo "next: commit this file, then set the SHADER_SEED_KEY secret in the repo Settings"
echo "      (same passphrase as above — a fresh value, NOT the XEX_KEY passphrase)"
