#!/usr/bin/env python3
"""Locking test for tools/match_cheats_tu_2k17.py (round 55).

    python3 tools/test_match_cheats_tu_2k17.py [IMAGE]

Two halves, following tools/test_match_cheats_2k17.py:

  * synthetic fixtures (no game data): the TU word predicates, the
    signed-displacement helper, the linear disassembler + fragment
    matcher on a hand-built instruction stream, and the lis+use
    resolver on the TU addresses (CHP global, character table,
    1.0 float — all reached by negative displacements).
  * ground truth from the real TU 1.04 image (skipped with a warning
    when the image is absent): the verify table passes 36/36
    (34 entries + 1.0/0.0 floats), the caller counts of the cheat
    family match the hunt report, and the raw scans reproduce the
    counts the hunt was built on.

Exit 0 only when every check passes (or is skipped for a missing
image); any failure exits 1.
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import match_cheats_tu_2k17 as m  # noqa: E402
from xex_dis_2k17 import Image  # noqa: E402

PASS = 0
FAIL = 0
SKIP = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


def word(op, rt, ra, d):
    """Build a D-form word: opcode | RT | RA | signed 16-bit D."""
    return (op << 26) | (rt << 21) | (ra << 16) | (d & 0xFFFF)


def test_synthetic():
    # d16: signed 16-bit displacement.
    check("d16 positive", m.d16(0x00001020) == 0x1020)
    check("d16 negative", m.d16(0x0000FFFF) == -1)
    check("d16 -0x590", m.d16(0x0000FA70) == -0x590)
    check("d16 -0x452c", m.d16(0x0000BAD4) == -0x452C)

    # TU predicates from the layer-1 scans, on synthetic words.
    check("lwz 0x1020 matches",
          m.d16(word(32, 10, 11, 0x1020)) == 0x1020)
    check("lwz 0xfb0 is not 0x1020",
          m.d16(word(32, 10, 11, 0xFB0)) != 0x1020)
    check("lwz 0xda4 matches",
          m.d16(word(32, 10, 11, 0xDA4)) == 0xDA4)
    check("lhz 0xb3e matches",
          (word(40, 11, 6, 0xB3E) >> 26) == 40
          and m.d16(word(40, 11, 6, 0xB3E)) == 0xB3E)
    check("li 1250 shape",
          (word(14, 5, 0, 0x4E2) >> 26) == 14
          and ((word(14, 5, 0, 0x4E2) >> 16) & 0x1F) == 0
          and m.d16(word(14, 5, 0, 0x4E2)) == 0x4E2)
    check("mulli 0x38 shape",
          (word(7, 11, 4, 0x38) >> 26) == 7
          and m.d16(word(7, 11, 4, 0x38)) == 0x38)
    check("cmpwi 0x16f shape",
          (word(11, 3, 3, 0x16F) >> 26) == 11
          and m.d16(word(11, 3, 3, 0x16F)) == 0x16F)

    # disas_linear + fragment matching on a hand-built stream:
    #   mflr r12; stw r12,-8(r1); bl 0x1000; blr; li r3,3; blr
    # The li must still be found past the first blr (the direct-store
    # fallbacks sit after the worker path's blr).
    code = struct.pack(">6I", 0x7D8802A6, 0x9181FFF8, 0x4BFFFFF9,
                       0x4E800020, 0x38600003, 0x4E800020)

    class FakeImg:
        data = code

        def va2off(self, va):
            return 0 if va == 0x1000 else None

    got = m.disas_linear(FakeImg(), 0x1000, len(code))
    check("linear disas finds mflr at +0",
          got.get(0) == ("mflr", "r12"))
    check("linear disas finds bl at +8",
          got.get(8, ("", ""))[0] == "bl")
    check("linear disas finds li past the first blr",
          got.get(0x10) == ("li", "r3, 3"))

    # lis_users_of_set on the TU addresses (round 55).
    # CHP global 0x8359bad4: lis r10,-0x7ca6 (base 0x835a0000) +
    # addi r3,r10,-0x452c. Table 0x83526120: lis r11,-0x7cae (base
    # 0x83520000) + addi r9,r11,0x6120. 1.0 float 0x8217fa70:
    # lis r11,-0x7de8 (base 0x82180000) + lfs f0,-0x590(r11).
    class FakeImg2:
        def func_of(self, va):
            return (va & ~0xFFF, 0x1000)

    def lis(rd, imm):
        return (15 << 26) | (rd << 21) | (imm & 0xFFFF)

    tu_words = [
        (0x1000, lis(10, -0x7CA6)),
        (0x1004, word(14, 3, 10, -0x452C)),   # -> 0x8359bad4
        (0x2000, lis(11, -0x7CAE)),
        (0x2004, word(14, 9, 11, 0x6120)),    # -> 0x83526120
        (0x3000, lis(11, -0x7DE8)),
        (0x3004, word(48, 0, 11, -0x590)),    # -> 0x8217fa70
        (0x4000, lis(10, -0x7CA6)),
        (0x4004, word(32, 3, 10, -0x452D)),   # -> 0x8359bad3, off by one
    ]
    hits = m.lis_users_of_set(
        FakeImg2(), tu_words,
        {0x8359BAD4, 0x83526120, 0x8217FA70, 0x8359BAD3})
    check("lis+use finds CHP global 0x8359bad4",
          hits.get(0x8359BAD4, [None])[0][:3]
          == (0x1000, 0x1004, "addi r3, r10, -0x452c"))
    check("lis+use finds character table 0x83526120",
          hits.get(0x83526120, [None])[0][:3]
          == (0x2000, 0x2004, "addi r9, r11, 0x6120"))
    check("lis+use finds 1.0 float 0x8217fa70",
          hits.get(0x8217FA70, [None])[0][:3]
          == (0x3000, 0x3004, "lfs f0, -0x590(r11)"))
    check("lis+use off-by-one target is a different address",
          hits.get(0x8359BAD3, [None])[0][:3]
          == (0x4000, 0x4004, "lwz r3, -0x452d(r10)"))


def test_ground_truth(image_path):
    global SKIP
    if not os.path.exists(image_path):
        SKIP += 1
        print("SKIP ground truth (no image at %s)" % image_path)
        return
    img = Image(image_path)
    passed, failed, _lines = m.run_verify(img)
    check("verify table 34/34", not failed and len(passed) == 34,
          "failed=%s passed=%d" % (failed, len(passed)))
    off = img.va2off(m.TU_ONE)
    w, = struct.unpack(">I", img.data[off:off + 4])
    check("1.0 float @0x8217fa70", w == 0x3F800000, "%08x" % w)
    off = img.va2off(m.TU_ZERO)
    w, = struct.unpack(">I", img.data[off:off + 4])
    check("0.0 float @0x821801cc", w == 0x00000000, "%08x" % w)

    words = m.load_words(img)

    def callers(target):
        out = []
        for va, ww in words:
            if (ww >> 26) != 18 or (ww & 2) != 0 or not (ww & 1):
                continue
            li = ww & 0x03FFFFFC
            if li & 0x02000000:
                li -= 0x04000000
            if va + li == target:
                out.append(va)
        return out

    expected_callers = {
        0x82560DF8: 5,    # cap
        0x82560EA0: 21,   # stock getter
        0x82560F18: 2,    # stock setter (disc: 1)
        0x82560FB0: 22,   # has-stock test
        0x82561040: 13,   # stock decrement
        0x825610E8: 14,   # meter getter
        0x82561160: 10,   # meter setter
        0x825611D8: 32,   # meter-full test
        0x82563D10: 12,   # stock increment
        0x82563DA8: 1,    # add-N loop
        0x82563E88: 6,    # meter fill
        0x82546F78: 19,   # validator
        0x82546570: 4,    # worker: stock load
        0x82546598: 5,    # worker: stock store
        0x825465B8: 1,    # worker: stock inc
        0x825465E8: 2,    # worker: meter load
        0x82546618: 3,    # worker: meter cond-store
        0x82546648: 1,    # worker: float store-both (TU only)
        0x82546678: 2,    # worker: float load +0x58
        0x825466A8: 1,    # worker: float store +0x58
        0x825D9498: 49,   # reversal interaction test
        0x8252B5D8: 2,    # reversal gate
        0x8252B800: 1,    # reversal state match
        0x8250CD40: 293,  # move starter
        0x825590D8: 0,    # reversal-attempt helper (disc: 6)
        0x825650E8: 1,    # tick (disc: 0)
        0x825660B0: 0,    # tick parent (big match-update function)
        0x82546FC0: 1,    # CHP ctor (called once by the factory)
        0x82549408: 1,    # CHP factory (disc: 0)
        0x82547180: 0,    # CHP reset
        0x82546E68: 0,    # meter reset
        0x82565880: 2,    # X ctor
        0x8256B1A8: 1,    # teammate search
        0x82571C80: 8,    # dispatcher
        0x8233AB70: 300,  # character table accessor
    }
    for target, want in expected_callers.items():
        got = callers(target)
        check("callers %#x == %d" % (target, want), len(got) == want,
              "got %d: %s" % (len(got), [hex(c) for c in got[:6]]))

    # The tick's single caller is the big match-update function.
    tick_calls = callers(0x825650E8)
    check("tick caller is 0x82566a94 inside 0x825660b0",
          tick_calls == [0x82566A94],
          "got %s" % [hex(c) for c in tick_calls])

    # Layer-1 scan counts the hunt was built on.
    scan_counts = [
        ("lwz 0x1020 (role)", 32, 0x1020, 773),
        ("lwz 0xfb0 (disc role)", 32, 0xFB0, 28),
        ("lwz 0xda4 (cap field)", 32, 0xDA4, 192),
        ("lwz 0x7e4", 32, 0x7E4, 13),
        ("stw 0x7e4", 36, 0x7E4, 14),
        ("lfs 0x54", 48, 0x54, 1092),
        ("stfs 0x4c", 52, 0x4C, 182),
        ("lfs 0x4c", 48, 0x4C, 141),
        ("addi 0x768", 14, 0x768, 17),
        ("mulli 0x38", 7, 0x38, 122),
        ("lhz 0xb3e", 40, 0xB3E, 13),
        ("lwz 0x5fc", 32, 0x5FC, 800),
        ("cmpwi 0x16f", 11, 0x16F, 2),
        ("lwz 0xdc8", 32, 0xDC8, 23),
    ]
    for name, op, disp, want in scan_counts:
        got = m.scan_words(words, lambda w, op=op, disp=disp:
                           (w >> 26) == op and m.d16(w) == disp)
        check("%s: %d hits" % (name, want), len(got) == want,
              "got %d" % len(got))
    got = m.scan_words(words, lambda w: (w >> 26) == 14
                       and ((w >> 16) & 0x1F) == 0
                       and m.d16(w) == 0x4E2)
    check("li 1250: 16 hits", len(got) == 16, "got %d" % len(got))
    got = m.scan_words(words, lambda w: (w >> 26) == 11
                       and m.d16(w) == 0x4E2)
    check("cmpwi 1250: 4 hits", len(got) == 4, "got %d" % len(got))
    got = m.scan_words(words, lambda w: (w >> 26) == 10
                       and (w & 0xFFFF) == 0x4E2)
    check("cmplwi 1250: 1 hit", len(got) == 1, "got %d" % len(got))

    # Layer 2: the TU constants and their users.
    chp = m.lis_users_of_set(img, words, {m.CHP_GLOBAL})
    sites = chp.get(m.CHP_GLOBAL, [])
    check("chp global 0x8359bad4: 31 lis+use sites",
          len(sites) == 31, "got %d" % len(sites))
    stores = [(va, u) for (va, u, t, _f) in sites if t.startswith("stw")]
    check("chp global single store use site is 0x825470d4",
          len(stores) == 1 and stores[0][1] == 0x825470D4,
          "stores=%s" % stores)
    check("chp global users include the stock getter 0x82560ed0",
          (0x82560ED0, 0x82560ED4) in [(va, u) for (va, u, _t, _f) in sites])

    table = m.lis_users_of_set(img, words, {m.CHAR_TABLE})
    sites = table.get(m.CHAR_TABLE, [])
    check("character table 0x83526120: 1611 lis+use sites",
          len(sites) == 1611, "got %d" % len(sites))
    stores = [(va, u) for (va, u, t, _f) in sites if t.startswith("stw")]
    check("character table single store use site is 0x831bfd70",
          len(stores) == 1 and stores[0][1] == 0x831BFD70,
          "stores=%s" % stores)

    counter = m.lis_users_of_set(img, words, {m.COUNTER_BYTE})
    sites = counter.get(m.COUNTER_BYTE, [])
    check("counter byte 0x837d7708: 253 lis+use sites",
          len(sites) == 253, "got %d" % len(sites))
    # The executor sites load the counter base too far before the stb
    # for the lis+use window (8 insns), so check them by raw word scan:
    # stb with displacement 0x7708.
    stb = m.scan_words(words, lambda w: (w >> 26) == 38
                       and m.d16(w) == 0x7708)
    check("counter byte stb users include both executor sites",
          0x8257033C in stb and 0x82570474 in stb,
          "stb 0x7708 sites=%s" % [hex(v) for v in stb[:6]])

    sing = m.lis_users_of_set(img, words, {m.SINGLETON})
    check("singleton 0x8359f098: 7 lis+use sites",
          len(sing.get(m.SINGLETON, [])) == 7,
          "got %d" % len(sing.get(m.SINGLETON, [])))

    one = m.lis_users_of_set(img, words, {m.TU_ONE})
    check("1.0 float 0x8217fa70: 2591 lis+use sites",
          len(one.get(m.TU_ONE, [])) == 2591,
          "got %d" % len(one.get(m.TU_ONE, [])))

    ones = m.float_const_vas(img, 0x3F800000)
    check("1.0 dwords in .data: 669", len(ones) == 669,
          "got %d" % len(ones))


def main(argv):
    image_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "out", "wwe2k17_tu_unpacked.bin")
    test_synthetic()
    test_ground_truth(image_path)
    print("test_match_cheats_tu_2k17: %d passed, %d failed, %d skipped"
          % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
