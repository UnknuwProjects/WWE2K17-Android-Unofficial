#!/usr/bin/env python3
"""Static hunt/verify for the cheat family in the WWE 2K17 TU 1.04 image.

    python3 tools/match_cheats_tu_2k17.py [IMAGE] [verify] [--out FILE]

Round 55. The disc addresses are dead for TU: the TU image is a
rebuild (entry +0x10118, .text +0x10000), and 0 of the 49 round-53
config entries hold the same bytes at the same VA in TU. This tool
locks the re-hunted TU addresses found by the round-46 method
(function-body signatures, constants, lis/addi patterns, callers) —
see work/2K17-CHEAT-HUNT-55.md for the hunt evidence behind each
address.

The layout did NOT survive intact. Two struct shifts matter:

  * role [comp+0xFB0] -> [comp+0x1020] (+0x70); the cap's
    [comp+0xD34] -> [comp+0xDA4], the gate's [arg+0xD58] ->
    [arg+0xDC8], the meter-reset's [entry+0xD24] -> [entry+0xD94]
    (same +0x70);
  * move-state fields +0x78: test lhz 0xAC6 -> 0xB3E, state-match
    mode byte 0xA93 -> 0xB0B, helper [char+0xB34] -> [char+0xBAC];
  * X-object fields +0x1C: test success stw 0x87C -> 0x898,
    clears 0x9A7..0x9AA -> 0x9C3..0x9C6, set 0x9BC -> 0x9D8.

Unchanged: stride 0x38, stock worker +0x50, meter worker +0x54,
+0x58, stock direct [comp+0x7E4], block addi 0x768 + 0x7C,
meter [obj+0x4C], index [comp+0x5FC], validator bytes +0x3A/+0x3D,
[comp+0x41C]/[comp+0x41D], singleton bytes +0x3B4A/+0x3B7A,
latch [X+0x50], [X+0xAC]==4 -> stock 3, tick timers
[X+0x70/74/78/7C], teammate type 0x16F, cap 3, 30-frame timer.

The 1.0 float moved: disc 0x8217AF84 -> TU 0x8217FA70.
The 0.0 float is at TU 0x821801CC. The CHP global is TU
0x8359BAD4 (31 lis+use sites, 1 store @0x825470D4); the 9-slot
character table is TU 0x83526120 (1,611 sites, 1 store at
0x831BFD6C = slot 0); the accessor is TU 0x8233AB70.

Reads the image only; writes nothing except the optional report file.
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import match_cheats_2k17 as m  # noqa: E402
from xex_dis_2k17 import Image  # noqa: E402

# Reuse the disc tool's helpers (word scans, lis+use, float constants,
# linear disassembler). The TU tool only redefines the data: the
# verify table, the scan predicates and the ground-truth constants.
d16 = m.d16
load_words = m.load_words
scan_words = m.scan_words
group_by_func = m.group_by_func
report_grouped = m.report_grouped
lis_users_of_set = m.lis_users_of_set
float_const_vas = m.float_const_vas
disas_linear = m.disas_linear

TU_ONE = 0x8217FA70      # float 1.0 in .data (disc: 0x8217AF84)
TU_ZERO = 0x821801CC     # float 0.0 in .data
CHP_GLOBAL = 0x8359BAD4  # disc: 0x8356B734
CHAR_TABLE = 0x83526120   # 9 slots x 4 bytes, disc: 0x834F5D80
COUNTER_BYTE = 0x837D7708  # disc: 0x837A71C8
SINGLETON = 0x8359F098    # disc: 0x8356ECF8
TABLE_ACCESSOR = 0x8233AB70
TICK = 0x825650E8
MOVE_STARTER = 0x8250CD40

# ---------------------------------------------------------------------------
# verify: the proven round-55 TU matches. Each entry is
#   (name, va, [(offset, mnemonic, op_str fragment), ...]) or
#   (name, va, [(offset, mnemonic, op_str fragment), ...], nbytes)
# All fragments must appear in the disassembly starting at va. Run:
#   python3 tools/match_cheats_tu_2k17.py IMAGE verify
# ---------------------------------------------------------------------------
VERIFY_TU = [
    ("cap (returns 3)", 0x82560DF8, [
        (0x10, "li", "r4, 0x1f"),
        (0x18, "lwz", "0x20(r3)"),
        (0x20, "extsb", "r11, r3"),
        (0x24, "cmpwi", "r11, -1"),
        (0x5C, "lwz", "0xda4(r11)"),
        (0x8C, "li", "r3, 3"),
    ]),
    ("stock getter", 0x82560EA0, [
        (0x14, "bl", "0x82546f78"),
        (0x20, "lwz", "0x20(r31)"),
        (0x24, "lwz", "0x1020(r11)"),
        (0x28, "cmpwi", "r10, 3"),
        (0x40, "lwz", "0x5fc(r11)"),
        (0x44, "bl", "0x82546570"),
        (0x60, "lwz", "0x7e4(r11)"),
    ]),
    ("stock setter", 0x82560F18, [
        (0x1C, "bl", "0x82560df8"),
        (0x20, "cmpwi", "r31, 0"),
        (0x3C, "bl", "0x82546f78"),
        (0x70, "bl", "0x82546598"),
        (0x7C, "stw", "0x7e4(r11)"),
    ]),
    ("has-stock test", 0x82560FB0, [
        (0x14, "bl", "0x82546f78"),
        (0x44, "bl", "0x82546570"),
        (0x6C, "lwz", "0x7e4(r11)"),
    ]),
    ("stock decrement", 0x82561040, [
        (0x18, "bl", "0x82560fb0"),
        (0x58, "bl", "0x82546570"),
        (0x78, "bl", "0x82546598"),
        (0x80, "addi", "0x768"),
        (0x84, "lwz", "0x7c(r11)"),
        (0x88, "addi", "r10, r10, -1"),
        (0x8C, "stw", "0x7c(r11)"),
    ]),
    ("stock increment", 0x82563D10, [
        (0x18, "bl", "0x82560df8"),
        (0x24, "bl", "0x82560ea0"),
        (0x30, "bl", "0x82546f78"),
        (0x60, "bl", "0x825465b8"),
        (0x6C, "addi", "0x768"),
        (0x70, "lwz", "0x7c(r11)"),
        (0x74, "addi", "r10, r10, 1"),
        (0x78, "stw", "0x7c(r11)"),
    ]),
    ("meter getter", 0x825610E8, [
        (0x14, "bl", "0x82546f78"),
        (0x44, "bl", "0x825465e8"),
        (0x5C, "lfs", "0x4c(r31)"),
    ]),
    ("meter setter", 0x82561160, [
        (0x18, "fmr", "f31, f1"),
        (0x1C, "bl", "0x82546f78"),
        (0x50, "bl", "0x82546618"),
        (0x58, "stfs", "0x4c(r31)"),
    ]),
    ("meter-full test", 0x825611D8, [
        (0x14, "bl", "0x82546f78"),
        (0x44, "bl", "0x825465e8"),
        (0x4C, "lfs", "-0x590(r11)"),
        (0x50, "fcmpu", "f1, f0"),
        (0x5C, "lfs", "0x4c(r31)"),
        (0x68, "li", "r3, 1"),
        (0x70, "li", "r3, 0"),
    ]),
    ("meter fill", 0x82563E88, [
        (0x14, "bl", "0x82546f78"),
        (0x24, "lwz", "0x1020(r11)"),
        (0x48, "lfs", "-0x590(r10)"),
        (0x4C, "bl", "0x82546618"),
    ]),
    ("add-N loop", 0x82563DA8, [
        (0x24, "bl", "0x82546f78"),
        (0x50, "bl", "0x82546570"),
        (0x74, "lwz", "0x50(r30)"),
        (0xB0, "bl", "0x82546598"),
    ]),
    ("validator", 0x82546F78, [
        (0x0C, "bl", "0x82758cc8"),
        (0x10, "lbz", "0x3a(r3)"),
        (0x20, "lbz", "0x3d(r3)"),
    ]),
    ("CHP worker: stock load", 0x82546570, [
        (0x00, "cmpwi", "r4, 0"),
        (0x08, "cmpwi", "r4, 1"),
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "lwz", "0x50(r11)"),
    ]),
    ("CHP worker: stock store", 0x82546598, [
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "stw", "0x50(r11)"),
    ]),
    ("CHP worker: stock inc", 0x825465B8, [
        (0x10, "mulli", "r4, 0x38"),
        (0x1C, "lwz", "0x50(r11)"),
        (0x20, "addi", "r10, r10, 1"),
        (0x24, "stw", "0x50(r11)"),
    ]),
    ("CHP worker: meter load", 0x825465E8, [
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "lfs", "0x54(r11)"),
    ]),
    ("CHP worker: meter cond-store", 0x82546618, [
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "lfs", "0x54(r11)"),
        (0x1C, "fcmpu", "f0, f1"),
        (0x24, "stfs", "0x54(r11)"),
    ]),
    ("CHP worker: float store-both (TU only)", 0x82546648, [
        (0x10, "mulli", "r4, 0x38"),
        (0x24, "stfs", "0x5c(r11)"),
        (0x28, "stfs", "0x58(r11)"),
    ]),
    ("CHP worker: float load +0x58", 0x82546678, [
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "lfs", "0x58(r11)"),
    ]),
    ("CHP worker: float store +0x58", 0x825466A8, [
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "stfs", "0x58(r11)"),
    ]),
    ("reversal interaction test", 0x825D9498, [
        (0x28, "cmplwi", "r6, 0"),
        (0x30, "lhz", "0xb3e(r6)"),
        (0x44, "bl", "0x8252b5d8"),
        (0x54, "bl", "0x8252b800"),
        (0x58, "cmpwi", "r3, 1"),
        (0x60, "cmpwi", "r3, 2"),
        (0xD8, "stw", "0x898(r31)"),
    ]),
    ("reversal gate", 0x8252B5D8, [
        (0x24, "lwz", "0xdc8(r3)"),
        (0x30, "lis", "0x5241"),
        (0x34, "ori", "0x4653"),
    ]),
    ("reversal state match", 0x8252B800, [
        (0x28, "lwz", "0x8c(r30)"),
        (0x2C, "lwz", "0x28(r31)"),
        (0x8C, "li", "r11, 0x1e"),
        (0x90, "stb", "0xb0b(r30)"),
        (0x9C, "stw", "0x38(r31)"),
    ]),
    ("reversal executor site 1", 0x825702E0, [
        (0x10, "li", "r7, 1"),
        (0x1C, "li", "r4, 2"),
        (0x28, "bl", "0x825d9498"),
        (0x2C, "stw", "0xf4(r31)"),
        (0x50, "li", "r5, 0x4e2"),
        (0x5C, "stb", "0x7708(r9)"),
        (0x70, "bl", "0x8250cd40"),
    ]),
    ("reversal executor site 2", 0x82570418, [
        (0x10, "li", "r7, 1"),
        (0x1C, "li", "r4, 2"),
        (0x28, "bl", "0x825d9498"),
        (0x2C, "stw", "0xf4(r31)"),
        (0x50, "li", "r5, 0x4e2"),
        (0x5C, "stb", "0x7708(r9)"),
        (0x74, "bl", "0x8250cd40"),
    ]),
    ("move starter", 0x8250CD40, [
        (0x10, "sth", "0x50(r1)"),
        (0x14, "stb", "0x52(r1)"),
        (0x34, "bl", "0x8266b5e8"),
        (0x38, "bl", "0x8266bf48"),
    ]),
    ("reversal-attempt helper", 0x825590D8, [
        (0x45C, "bl", "0x825d9498"),
        (0x468, "lbz", "0x90(r31)"),
        (0x46C, "cmplwi", "r11, 9"),
    ], 0xA00),
    ("tick", 0x825650E8, [
        (0x3B4, "bl", "0x825611d8"),
        (0x414, "fctiwz", "f13, f0"),
        (0x574, "bl", "0x82563d10"),
        (0x5CC, "addi", "r11, r11, -1"),
        (0x620, "bl", "0x82561040"),
        (0x62C, "addi", "r11, r11, -1"),
    ], 0xA00),
    ("CHP ctor", 0x82546FC0, [
        (0x10, "lis", "0x5461"),
        (0x18, "ori", "0x6753"),
        (0x114, "stw", "-0x452c(r10)"),
    ]),
    ("character table accessor", 0x8233AB70, [
        (0x08, "cmpwi", "r3, 9"),
        (0x10, "lis", "-0x7cae"),
        (0x18, "addi", "0x6120"),
    ]),
    ("teammate search", 0x8256B1A8, [
        (0x84, "bl", "0x8233ab70"),
        (0xA4, "lwz", "0x5fc(r3)"),
        (0xD4, "cmpwi", "0x16f"),
        (0x17C, "cmplwi", "r28, 6"),
    ]),
    ("dispatcher", 0x82571C80, [
        (0x10, "lwz", "0x1020(r4)"),
        (0x18, "cmpwi", "r11, 1"),
        (0x20, "lwz", "0x34(r3)"),
        (0x24, "cmplw", "r11, r4"),
        (0xF0, "bl", "0x825702e0"),
        (0xFC, "bl", "0x82570418"),
    ]),
    ("X ctor", 0x82565880, [
        (0xD8, "stfs", "0x4c(r31)"),
        (0x138, "stw", "0x50(r31)"),
        (0x140, "stw", "0x70(r31)"),
        (0x170, "lbz", "0x3b7a(r3)"),
    ]),
    ("meter reset", 0x82546E68, [
        (0x18, "li", "r29, 3"),
        (0x34, "lwz", "0xd94(r11)"),
        (0x48, "bl", "0x82561160"),
        (0x4C, "stw", "0x70(r31)"),
    ]),
]


def run_verify(img):
    """Check every VERIFY_TU entry; return (passed, failed, lines)."""
    passed, failed, lines = [], [], []
    for entry in VERIFY_TU:
        name, va, frags = entry[0], entry[1], entry[2]
        nbytes = entry[3] if len(entry) > 3 else 0x200
        got = disas_linear(img, va, nbytes)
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


def main(argv):
    image_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "out", "wwe2k17_tu_unpacked.bin")
    out_path = None
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]
    img = Image(image_path)
    if len(argv) > 2 and argv[2] == "verify":
        passed, failed, lines = run_verify(img)
        # The 1.0 / 0.0 floats the meter tests compare against.
        for name, va, want in (("1.0 float", TU_ONE, 0x3F800000),
                               ("0.0 float", TU_ZERO, 0x00000000)):
            off = img.va2off(va)
            w, = struct.unpack(">I", img.data[off:off + 4])
            ok = (w == want)
            lines.append("%s %s @%#x (word %08x)"
                         % ("PASS" if ok else "FAIL", name, va, w))
            if ok:
                passed.append(name)
            else:
                failed.append(name)
        lines.append("verify: %d passed, %d failed"
                     % (len(passed), len(failed)))
        text = "\n".join(lines) + "\n"
        if out_path:
            with open(out_path, "w") as fh:
                fh.write(text)
        sys.stdout.write(text)
        return 1 if failed else 0

    words = load_words(img)
    lines = ["# Cheat match scan — WWE 2K17 TU 1.04 image",
             "image: %s" % image_path,
             ".text: %#x..%#x (%d functions, %d words)"
             % (img.text_va, img.text_va + img.text_size, len(img.funcs),
                len(words)),
             ""]

    # --- Layer 1: TU layout constants (role moved to 0x1020) ---------
    scans = [
        ("lwz with displacement 0x1020 (role check, comp+0x1020)",
         lambda w: (w >> 26) == 32 and d16(w) == 0x1020),
        ("lwz with displacement 0xfb0 (disc role offset, expect ~28)",
         lambda w: (w >> 26) == 32 and d16(w) == 0xFB0),
        ("lwz with displacement 0xda4 (cap comp field)",
         lambda w: (w >> 26) == 32 and d16(w) == 0xDA4),
        ("lwz with displacement 0x7e4 (stock direct load)",
         lambda w: (w >> 26) == 32 and d16(w) == 0x7E4),
        ("stw with displacement 0x7e4 (stock direct store)",
         lambda w: (w >> 26) == 36 and d16(w) == 0x7E4),
        ("lfs with displacement 0x54 (meter worker load)",
         lambda w: (w >> 26) == 48 and d16(w) == 0x54),
        ("stfs with displacement 0x4c (meter direct store)",
         lambda w: (w >> 26) == 52 and d16(w) == 0x4C),
        ("lfs with displacement 0x4c (meter direct load)",
         lambda w: (w >> 26) == 48 and d16(w) == 0x4C),
        ("addi with displacement 0x768 (stock block base)",
         lambda w: (w >> 26) == 14 and d16(w) == 0x768),
        ("mulli by 0x38 (CHP entry stride)",
         lambda w: (w >> 26) == 7 and d16(w) == 0x38),
        ("li 1250 (0x4e2, reversal move)",
         lambda w: (w >> 26) == 14 and ((w >> 16) & 0x1F) == 0
         and d16(w) == 0x4E2),
        ("cmpwi 1250 (0x4e2, reversal move test)",
         lambda w: (w >> 26) == 11 and d16(w) == 0x4E2),
        ("cmplwi 1250 (0x4e2, reversal move test)",
         lambda w: (w >> 26) == 10 and (w & 0xFFFF) == 0x4E2),
        ("lhz with displacement 0xb3e (test move field)",
         lambda w: (w >> 26) == 40 and d16(w) == 0xB3E),
        ("lwz with displacement 0x5fc (participant index)",
         lambda w: (w >> 26) == 32 and d16(w) == 0x5FC),
        ("cmpwi 0x16f (teammate type)",
         lambda w: (w >> 26) == 11 and d16(w) == 0x16F),
        ("lwz with displacement 0xdc8 (gate field)",
         lambda w: (w >> 26) == 32 and d16(w) == 0xDC8),
        ("fmr fD, f1 (float-arg save, meter setter shape)",
         lambda w: (w >> 26) == 63 and ((w >> 1) & 0x3FF) == 72
         and ((w >> 11) & 0x1F) == 1),
        ("stw with displacement 0x50 (stock worker store)",
         lambda w: (w >> 26) == 36 and d16(w) == 0x50),
    ]
    for title, pred in scans:
        vas = scan_words(words, pred)
        lines += report_grouped(img, title, group_by_func(img, vas))
        lines.append("")

    # --- Layer 2: the TU constants and their users --------------------
    ones = float_const_vas(img, 0x3F800000)
    lines.append("## float 1.0 (0x3F800000) dwords in .data: %d" % len(ones))
    # TU_ONE lives in .rdata, not .data, so check the word directly.
    off = img.va2off(TU_ONE)
    w, = struct.unpack(">I", img.data[off:off + 4])
    lines.append("## float 1.0 at TU 0x8217fa70: %s (word %08x)"
                 % ("present" if w == 0x3F800000 else "MISSING", w))
    for tgt, label in ((CHP_GLOBAL, "CHP global 0x8359bad4"),
                       (CHAR_TABLE, "character table 0x83526120"),
                       (COUNTER_BYTE, "counter byte 0x837d7708"),
                       (SINGLETON, "singleton 0x8359f098"),
                       (TU_ONE, "1.0 float 0x8217fa70")):
        users = lis_users_of_set(img, words, {tgt})
        sites = users.get(tgt, [])
        lines.append("## %s: %d lis+use sites" % (label, len(sites)))
        stores = [(va, u) for (va, u, t, _f) in sites
                  if t.startswith("stw")]
        if stores:
            lines.append("   store uses: %s"
                         % [(hex(va), hex(u)) for va, u in stores])
        for lis_va, use_va, text, f in sites[:8]:
            lines.append("   lis @%#x use @%#x %s (func %#x)"
                         % (lis_va, use_va, text, f))
        if len(sites) > 8:
            lines.append("   ... %d more sites" % (len(sites) - 8))
    lines.append("")

    # --- Layer 3: shape scans ----------------------------------------
    fmr_funcs = set(group_by_func(
        img, scan_words(words, lambda w: (w >> 26) == 63
                        and ((w >> 1) & 0x3FF) == 72
                        and ((w >> 11) & 0x1F) == 1)).keys())
    stfs_funcs = set(group_by_func(
        img, scan_words(words, lambda w: (w >> 26) == 52)).keys())
    both = sorted(f for f in (fmr_funcs & stfs_funcs) if f is not None)
    lines.append("## shape: function has fmr fD,f1 AND an stfs: %d" % len(both))
    lines.append("  %s" % [hex(f) for f in both[:60]])
    if len(both) > 60:
        lines.append("  ... %d more" % (len(both) - 60))
    lines.append("")

    fcmpu = scan_words(words, lambda w: (w >> 26) == 63
                       and ((w >> 1) & 0x3FF) in (0, 32))
    lines.append("## shape: fcmpu/fcmpo sites: %d sites in %d functions"
                 % (len(fcmpu), len(group_by_func(img, fcmpu))))

    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
