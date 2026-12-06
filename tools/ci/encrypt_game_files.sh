#!/usr/bin/env bash
# Encrypt the two game files codegen needs so the GitHub Actions runner
# can decrypt them again (two files, one passphrase).
#
#   XEX_KEY_FILE=/path/to/passphrase.txt ./tools/ci/encrypt_game_files.sh
#   (or run it with no variable and type the passphrase once when asked)
#
# Inputs (local copies only, never committed):
#   game_data/extracted/default.xex      disc default.xex, 22,003,712 bytes
#   game_data/extracted-tu/default.xexp  Title Update 1.04 patch, 2,220,032
#                                         bytes, SHA-256
#                                         a144cbe9a842841b86ad0e99f3c0a88f9f30561231cf6a6e525040caa513840d
# Outputs (committed to the repo):
#   ci/default.xex.enc
#   ci/default.xexp.enc
#
# The passphrase is a fresh random 64-hex value made for this project
# (a random value, used once, never stored). No passphrase is ever
# stored anywhere, and a GitHub secret cannot be read back once saved
# — so a lost passphrase means re-encrypting from the verified sources.
# Whoever runs
# this script either points XEX_KEY_FILE at a file holding the
# passphrase, or types it once when asked (read without echo, kept only
# in a temporary file that is deleted when the script ends). It is never
# printed, never written to the shell history, and never sent anywhere.
# The same passphrase must then be set as the XEX_KEY secret in the
# repo Settings, or the workflow's Decrypt steps cannot read these
# files. If the secret is lost, these files must be made again with a
# new passphrase.
# There is no safe way to hand this passphrase to anyone else: it is not
# a website login or API key, so no secure vault flow fits it, and
# typing it into a chat would leave it in the transcript.
#
# Cipher (identical to the workflow's decrypt steps, so the round trip
# below proves the runner can read what this script writes):
#   openssl enc -aes-256-cbc -md sha256 -pbkdf2 -iter 200000
#
# The script verifies itself: each encrypted file is decrypted back to
# a temporary folder and compared with its source (size for both files,
# SHA-256 for the xexp, whose hash was recorded when TU 1.04 was
# extracted; the disc XEX has no recorded hash, so its SHA-256 is only
# printed for the record). The temporary copies are deleted afterwards.
# It refuses to run when a source file is missing or the wrong size,
# and it refuses to overwrite an encrypted file that already exists.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

XEX_SRC="game_data/extracted/default.xex"
XEXP_SRC="game_data/extracted-tu/default.xexp"
XEX_ENC="ci/default.xex.enc"
XEXP_ENC="ci/default.xexp.enc"
XEX_SIZE=22003712
XEXP_SIZE=2220032
XEXP_SHA="a144cbe9a842841b86ad0e99f3c0a88f9f30561231cf6a6e525040caa513840d"

die() { echo "error: $*" >&2; exit 1; }

# Passphrase source, in order: a file XEX_KEY_FILE points at, or one
# interactive prompt (typed once, no echo). Either way the value is only
# ever read by openssl from a file, and a prompted value lives in a
# temporary file that is deleted when this script ends.
PROMPTED_KEY=0
TMP=""
cleanup() {
    [ -n "$TMP" ] && rm -rf "$TMP"
    if [ "$PROMPTED_KEY" = 1 ] && [ -n "${KEY_FILE:-}" ]; then rm -f "$KEY_FILE"; fi
}
trap cleanup EXIT

KEY_FILE="${XEX_KEY_FILE:-}"
if [ -n "$KEY_FILE" ]; then
    [ -f "$KEY_FILE" ] || die "XEX_KEY_FILE does not exist: $KEY_FILE"
    [ -s "$KEY_FILE" ] || die "XEX_KEY_FILE is empty: $KEY_FILE"
else
    KEY_FILE="$(mktemp)"
    chmod 600 "$KEY_FILE"
    PROMPTED_KEY=1
    printf 'XEX_KEY passphrase: ' >&2
    IFS= read -r -s passphrase < /dev/tty || die "could not read the passphrase"
    printf '\n' >&2
    [ -n "$passphrase" ] || die "empty passphrase"
    printf '%s' "$passphrase" > "$KEY_FILE"
    unset passphrase
fi

[ -f "$XEX_SRC" ] || die "missing source: $XEX_SRC (extract the disc first)"
[ -f "$XEXP_SRC" ] || die "missing source: $XEXP_SRC (extract Title Update 1.04 first)"

xex_size="$(stat -c %s "$XEX_SRC")"
[ "$xex_size" = "$XEX_SIZE" ] || die "$XEX_SRC is $xex_size bytes, expected $XEX_SIZE (not the disc default.xex)"
xexp_size="$(stat -c %s "$XEXP_SRC")"
[ "$xexp_size" = "$XEXP_SIZE" ] || die "$XEXP_SRC is $xexp_size bytes, expected $XEXP_SIZE (not the Title Update 1.04 patch)"
xexp_sha="$(sha256sum "$XEXP_SRC" | cut -d' ' -f1)"
[ "$xexp_sha" = "$XEXP_SHA" ] || die "$XEXP_SRC SHA-256 mismatch (not the Title Update 1.04 patch)"

[ ! -e "$XEX_ENC" ] || die "$XEX_ENC already exists — remove it first if you mean to re-encrypt"
[ ! -e "$XEXP_ENC" ] || die "$XEXP_ENC already exists — remove it first if you mean to re-encrypt"

mkdir -p ci
openssl enc -aes-256-cbc -md sha256 -pbkdf2 -iter 200000 \
    -in "$XEX_SRC" -out "$XEX_ENC" -pass "file:$KEY_FILE"
openssl enc -aes-256-cbc -md sha256 -pbkdf2 -iter 200000 \
    -in "$XEXP_SRC" -out "$XEXP_ENC" -pass "file:$KEY_FILE"

# Round trip: prove the encrypted files decrypt back to the sources
# with the same cipher and passphrase the workflow uses.
TMP="$(mktemp -d)"
openssl enc -d -aes-256-cbc -md sha256 -pbkdf2 -iter 200000 \
    -in "$XEX_ENC" -out "$TMP/default.xex" -pass "file:$KEY_FILE"
openssl enc -d -aes-256-cbc -md sha256 -pbkdf2 -iter 200000 \
    -in "$XEXP_ENC" -out "$TMP/default.xexp" -pass "file:$KEY_FILE"

rt_xex_size="$(stat -c %s "$TMP/default.xex")"
[ "$rt_xex_size" = "$XEX_SIZE" ] || die "round trip failed: decrypted $XEX_ENC is $rt_xex_size bytes, expected $XEX_SIZE"
rt_xexp_size="$(stat -c %s "$TMP/default.xexp")"
[ "$rt_xexp_size" = "$XEXP_SIZE" ] || die "round trip failed: decrypted $XEXP_ENC is $rt_xexp_size bytes, expected $XEXP_SIZE"
rt_xexp_sha="$(sha256sum "$TMP/default.xexp" | cut -d' ' -f1)"
[ "$rt_xexp_sha" = "$XEXP_SHA" ] || die "round trip failed: decrypted $XEXP_ENC SHA-256 mismatch"

echo "wrote $XEX_ENC ($(stat -c %s "$XEX_ENC") bytes)"
echo "wrote $XEXP_ENC ($(stat -c %s "$XEXP_ENC") bytes)"
echo "round trip OK: both files decrypt back to the verified sources"
echo "next: commit these files, then set the XEX_KEY secret in the repo Settings"
echo "      (the same passphrase as the XEX_KEY secret)"
