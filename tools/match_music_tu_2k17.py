#!/usr/bin/env python3
"""Static hunt/verify for the music builder family in the WWE 2K17 TU 1.04 image.

    python3 tools/match_music_tu_2k17.py [IMAGE] [verify] [--out FILE]

Round 58. Round 45 proved the music builder (P5) on the DISC image,
but the build uses TU 1.04 and the TU image is a rebuild (entry
+0x10118, .text +0x10000), so every disc address is dead for it.
This tool locks the TU equivalents, found by the round-46/55 method
(function-body signatures, constants, lis/addi patterns, callers) —
see work/2K17-MUSIC-MODS.md (round 58) for the hunt evidence behind
each address.

Coordinates: every address below is a PE VA. Code addresses convert
to codegen/config (flat) addresses by subtracting the TU .text shift
0xD400 (round 56); .rdata addresses need no shift (shift 0), so a
template string's PE VA is also its flat VA — and, being a guest
address as encoded in guest instructions, it is the VA the mute
hook must compare against at runtime (round 57 §6).

Disc -> TU map (PE VA):

  template Play_MUS_%04d_%02d_%01d_0   0x82054C2C -> 0x82059714
  template %MUSICID%                  0x82054C48 -> 0x82059730
  Play_%s                             0x8200547C -> 0x8200556C
  Play_Stop_Entrance_Music            0x82012BB8 -> 0x82012F38
  Play_Stop_Entrance_Music_Short      0x82012BD4 -> 0x82012F54
  builder head                        0x829703B0 -> 0x829A78A0
  builder continuation (Play_MUS call) 0x82970488/90 -> 0x829A79E0/E8
  formatter sub_829740B8              0x829740B8 -> 0x829AB750
  poster sub_82955478                 0x82955478 -> 0x8298C9F8
  stop poster                         0x82475E08 -> 0x824952F0
  sprintf                             0x822422E0 -> 0x8225A2F8
  check function                      0x82272980 -> 0x8228AD70
  MUSICID fragment (func)             0x8297061C -> 0x829A7B74

The TU builder is split across two consecutive .pdata entries: the
head 0x829A78A0 (INTERIOR +0x40 into 0x829A7860, 0x138) holds the
check + Play_%s sprintf + poster + "%s" formatter call, and the
continuation 0x829A7998 (START, 0x130) holds the Play_MUS template
load (lis 0x829A79D0 / addi 0x829A79E0, the ONLY lis+use site of
0x82059714 in the whole image) and the formatter call with
id [obj+4], variation [obj+0x58], mode [obj+0x5c] — the exact
round-45 disc shape. The formatter has 10 direct bl callers in
both images; the poster has exactly 2, both in the builder; the
check function has exactly 2, both in the builder head.

The formatter body [0x829AB750, 0x829AB7D4) CROSSES its containing
.pdata entry's end (entry 0x829AB700, size 0x60): interior entries seal
at link time when their bodies fit the entry, so this spanning shape is
unproven until the first codegen run.

Reads the image only; writes nothing except the optional report file.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import match_cheats_2k17 as m  # noqa: E402
from xex_dis_2k17 import Image  # noqa: E402

disas_linear = m.disas_linear

# TU .text shift (round 56): flat = PE - 0xD400. .rdata shift is 0.
TEXT_SHIFT = 0xD400


def flat(va):
    """PE VA -> flat (codegen/config) address for .text addresses."""
    return va - TEXT_SHIFT


# ---------------------------------------------------------------------------
# Template strings (.rdata: PE VA == flat VA)
# ---------------------------------------------------------------------------
STRINGS_TU = [
    ("template Play_MUS_%04d_%02d_%01d_0", 0x82059714,
     b"Play_MUS_%04d_%02d_%01d_0"),
    ("template Play_MUS_%MUSICID%_%VARIATION%_%MUSICMODE%",
     0x82059730, b"Play_MUS_%MUSICID%_%VARIATION%_%MUSICMODE%"),
    ("Play_%s", 0x8200556C, b"Play_%s"),
    ("Play_Stop_Entrance_Music", 0x82012F38, b"Play_Stop_Entrance_Music"),
    ("Play_Stop_Entrance_Music_Short", 0x82012F54,
     b"Play_Stop_Entrance_Music_Short"),
]

# ---------------------------------------------------------------------------
# verify: the proven round-58 TU matches. Each entry is
#   (name, va, [(offset, mnemonic, op_str fragment), ...])
# All fragments must appear in the disassembly starting at va. Run:
#   python3 tools/match_music_tu_2k17.py IMAGE verify
# ---------------------------------------------------------------------------
VERIFY_TU = [
    ("builder head", 0x829A78A0, [
        (0x00, "mflr", "r12"),
        (0x60, "lwz", "0x60(r31)"),
        (0x68, "lwz", "0x5c(r31)"),
        (0x70, "lwz", "0x58(r31)"),
        (0x74, "lwz", "4(r31)"),
        (0x78, "bl", "0x8228ad70"),
        (0x84, "addi", "r30, r11, 0x556c"),
        (0xD4, "bl", "0x8225a2f8"),
        (0xE0, "bl", "0x8298c9f8"),
        (0xFC, "bl", "0x829ab750"),
    ]),
    ("builder continuation", 0x829A7998, [
        (0x00, "mr", "r3, r27"),
        (0x04, "bl", "0x829ab750"),
        (0x38, "lis", "r11, -0x7dfa"),
        (0x3C, "lwz", "0x5c(r31)"),
        (0x44, "lwz", "0x58(r31)"),
        (0x48, "addi", "r4, r11, -0x68ec"),
        (0x4C, "lwz", "4(r31)"),
        (0x50, "bl", "0x829ab750"),
    ]),
    ("formatter sub_829740B8", 0x829AB750, [
        (0x00, "mflr", "r12"),
        (0x30, "li", "r4, 0x80"),
        (0x34, "addi", "r3, r1, 0x60"),
        (0x58, "li", "r6, 0x7f"),
        (0x64, "addi", "r3, r31, 8"),
        (0x68, "bl", "0x82b3dcd8"),
        (0x6C, "li", "r3, 0"),
    ]),
    ("poster sub_82955478", 0x8298C9F8, [
        (0x00, "mflr", "r12"),
        (0x0C, "lis", "r11, -0x7c84"),
        (0x10, "lwz", "r11, -0x538(r11)"),
        (0x28, "bl", "0x82db9c88"),
        (0x34, "bl", "0x82dbc6b0"),
    ]),
    ("stop poster", 0x824952F0, [
        (0x2C, "lis", "r11, -0x7dff"),
        (0x34, "addi", "r4, r11, 0x2f74"),
        (0x38, "bl", "0x8237f0c8"),
        (0x44, "addi", "r4, r10, 0x2f54"),
    ]),
    ("MUSICID fragment", 0x829A7AC8, [
        (0xAC, "lis", "r11, -0x7dfa"),
        (0xB0, "lis", "r10, -0x7e00"),
        (0xB4, "addi", "r5, r11, -0x68d0"),
        (0xB8, "addi", "r4, r10, 0xcd8"),
        (0xC0, "bl", "0x8225a2f8"),
    ]),
]

# ---------------------------------------------------------------------------
# caller counts: (name, va, expected count, expected caller VAs or None)
# ---------------------------------------------------------------------------
CALLERS_TU = [
    ("formatter sub_829740B8", 0x829AB750, 10, [
        0x82993064, 0x829940CC, 0x8299CDE8, 0x8299CFC8, 0x829A447C,
        0x829A799C, 0x829A79E8, 0x829AC57C, 0x829B1154, 0x82A34600,
    ]),
    ("poster sub_82955478", 0x8298C9F8, 2, [0x829A7980, 0x829A79C4]),
    ("check function", 0x8228AD70, 2, [0x829A7918, 0x829A794C]),
    ("stop poster", 0x824952F0, 0, []),
]


def run_verify(img):
    """Check every VERIFY_TU entry; return (passed, failed, lines)."""
    passed, failed, lines = [], [], []
    for name, va, frags in VERIFY_TU:
        got = disas_linear(img, va, 0x200)
        missing = []
        for off, mn, frag in frags:
            mm, o = got.get(off, (None, None))
            if mm != mn or (o is not None and frag not in o):
                missing.append((off, mn, frag, mm, o))
        if missing:
            failed.append(name)
            lines.append("FAIL %-34s %#x" % (name, va))
            for off, mn, frag, mm, o in missing:
                lines.append("     +%#x want %s %s, got %s %s"
                             % (off, mn, frag, mm, o))
        else:
            passed.append(name)
            lines.append("PASS %-34s %#x" % (name, va))
    return passed, failed, lines


def run_strings(img):
    """Check every STRINGS_TU entry; return (passed, failed, lines)."""
    passed, failed, lines = [], [], []
    for name, va, want in STRINGS_TU:
        got = img.read_string(va)
        if got == want:
            passed.append(name)
            lines.append("PASS %-46s %#x" % (name, va))
        else:
            failed.append(name)
            lines.append("FAIL %-46s %#x want %r got %r"
                         % (name, va, want, got))
    return passed, failed, lines


def run_callers(img):
    """Check every CALLERS_TU entry; return (passed, failed, lines)."""
    passed, failed, lines = [], [], []
    for name, va, want_n, want_list in CALLERS_TU:
        got = sorted(img.scan_branch_to(va, link=True))
        if len(got) == want_n and (want_list is None or got == want_list):
            passed.append(name)
            lines.append("PASS %-34s %#x %d callers"
                         % (name, va, len(got)))
        else:
            failed.append(name)
            lines.append("FAIL %-34s %#x want %d callers %s, got %d %s"
                         % (name, va, want_n, want_list, len(got),
                            ["%#x" % c for c in got]))
    return passed, failed, lines


def main(argv):
    image_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "out", "wwe2k17_tu_unpacked.bin")
    out_path = None
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]
    img = Image(image_path)
    if len(argv) > 2 and argv[2] == "verify":
        passed, failed, lines = [], [], []
        for run in (run_verify, run_strings, run_callers):
            p, f, ls = run(img)
            passed += p
            failed += f
            lines += ls
        lines.append("verify: %d passed, %d failed"
                     % (len(passed), len(failed)))
        text = "\n".join(lines) + "\n"
        if out_path:
            with open(out_path, "w") as fh:
                fh.write(text)
        sys.stdout.write(text)
        return 1 if failed else 0

    # Default: hunt report — the disc -> TU map with flat addresses.
    lines = ["music builder family, TU 1.04 (PE VA; flat = PE - 0xD400)"]
    for name, va, want in STRINGS_TU:
        got = img.read_string(va)
        lines.append("%-46s %#x flat %#x %s"
                     % (name, va, va, "OK" if got == want else "MISMATCH %r" % got))
    for name, va, _frags in VERIFY_TU:
        entry = img.func_of(va)
        start, size = entry if entry else (None, None)
        kind = "START" if start == va else "INTERIOR +%#x" % (va - start)
        lines.append("%-46s %#x flat %#x %s into %#x (size %#x)"
                     % (name, va, flat(va), kind, start, size))
    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
