#!/usr/bin/env python3
"""Locking test for tools/match_cheats_2k17.py (round 46).

    python3 tools/test_match_cheats_2k17.py [IMAGE]

Two halves, following tools/test_xex_unpack_2k17.py:

  * synthetic fixtures (no game data): the word predicates, the
    signed-displacement helper, and the linear disassembler + fragment
    matcher on a hand-built instruction stream.
  * ground truth from the real disc image (skipped with a warning when
    the image is absent): the verify table passes 19/19, the caller
    counts of the five targets match the hunt report, and the raw
    scans reproduce the counts the hunt was built on.

Round 49 adds: synthetic lis+use fixtures with negative displacements
(the bug this round fixes) and ground truth for the CHP global
0x8356B734 (31 sites) and the corrected float-1.0 user counts.

Exit 0 only when every check passes (or is skipped for a missing
image); any failure exits 1.
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import match_cheats_2k17 as m  # noqa: E402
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
    check("d16 positive", m.d16(0x00000E88) == 0xE88)
    check("d16 negative", m.d16(0x0000FFFF) == -1)
    check("d16 -0x507c", m.d16(0x0000AF84) == -0x507C)

    # Predicates from the layer-1 scans, on synthetic words.
    check("lwz 0xe88 matches",
          (word(32, 10, 11, 0xE88) >> 26) == 32
          and m.d16(word(32, 10, 11, 0xE88)) == 0xE88)
    check("lwz other disp does not match 0xe88",
          m.d16(word(32, 10, 11, 0x788)) != 0xE88)
    check("li 1250 shape",
          (word(14, 5, 0, 0x4E2) >> 26) == 14
          and ((word(14, 5, 0, 0x4E2) >> 16) & 0x1F) == 0
          and m.d16(word(14, 5, 0, 0x4E2)) == 0x4E2)
    check("li other value does not match 1250",
          m.d16(word(14, 5, 0, 0x4E3)) != 0x4E2)
    check("mulli 0x38 shape",
          (word(7, 11, 4, 0x38) >> 26) == 7
          and m.d16(word(7, 11, 4, 0x38)) == 0x38)
    check("fmr f31,f1 exact word",
          0xFFE00890 == ((63 << 26) | (31 << 21) | (0 << 16)
                         | (1 << 11) | (72 << 1)))
    fmr = 0xFFE00890
    check("fmr predicate accepts fmr f31,f1",
          (fmr >> 26) == 63 and ((fmr >> 1) & 0x3FF) == 72
          and ((fmr >> 11) & 0x1F) == 1)
    check("fmr predicate rejects fmr f31,f2",
          not ((0xFFE01090 >> 26) == 63 and ((0xFFE01090 >> 1) & 0x3FF) == 72
               and ((0xFFE01090 >> 11) & 0x1F) == 1))

    # disas_linear + fragment matching on a hand-built stream:
    #   mflr r12; stw r12,-8(r1); bl 0x1000; blr; li r3,3; blr
    # The li must still be found past the first blr (that is the whole
    # point of the linear helper: the direct-store fallbacks sit after
    # the worker path's blr).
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
          got.get(8) == ("bl", "0x1000") or got.get(8, ("", ""))[0] == "bl")
    check("linear disas finds li past the first blr",
          got.get(0x10) == ("li", "r3, 3"))

    # lis_users_of_set with negative displacements (round 49 fix).
    # The old regex read "-0x48cc" as "+0x48cc", so it both missed the
    # true target and reported a false one: lis r10,-0x7cc2 (base
    # 0x833e0000) + lwz r4,-0x8fc(r10) loads 0x833df704, not
    # 0x833e08fc. Capstone prints -1 as decimal "-1(r10)".
    class FakeImg2:
        def func_of(self, va):
            return (va & ~0xFFF, 0x1000)

    def lis(rd, imm):
        return (15 << 26) | (rd << 21) | (imm & 0xFFFF)

    neg_words = [
        (0x1000, lis(10, 0x8357)),
        (0x1004, word(32, 3, 10, -0x48CC)),   # -> 0x8356b734
        (0x2000, lis(10, 0x8357)),
        (0x2004, word(32, 3, 10, -1)),        # -> 0x8356ffff
        (0x3000, lis(11, 0x8205)),
        (0x3004, word(14, 4, 11, 0x4C2C)),    # -> 0x82054c2c
        (0x4000, lis(10, -0x7CC2)),
        (0x4004, word(32, 4, 10, -0x8FC)),    # -> 0x833df704
    ]
    hits = m.lis_users_of_set(
        FakeImg2(), neg_words,
        {0x8356B734, 0x8356FFFF, 0x82054C2C, 0x833E08FC, 0x833DF704})
    check("lis+use negative hex displacement finds 0x8356b734",
          hits.get(0x8356B734, [None])[0][:3]
          == (0x1000, 0x1004, "lwz r3, -0x48cc(r10)"))
    check("lis+use negative decimal displacement finds 0x8356ffff",
          hits.get(0x8356FFFF, [None])[0][:3]
          == (0x2000, 0x2004, "lwz r3, -1(r10)"))
    check("lis+use positive addi still finds 0x82054c2c",
          hits.get(0x82054C2C, [None])[0][:3]
          == (0x3000, 0x3004, "addi r4, r11, 0x4c2c"))
    check("lis+use does not report the false 0x833e08fc",
          0x833E08FC not in hits)
    check("lis+use reports the true 0x833df704 for -0x8fc",
          hits.get(0x833DF704, [None])[0][:3]
          == (0x4000, 0x4004, "lwz r4, -0x8fc(r10)"))


def test_ground_truth(image_path):
    global SKIP
    if not os.path.exists(image_path):
        SKIP += 1
        print("SKIP ground truth (no image at %s)" % image_path)
        return
    img = Image(image_path)
    passed, failed, _lines = m.run_verify(img)
    check("verify table 18/18", not failed and len(passed) == 18,
          "failed=%s passed=%d" % (failed, len(passed)))
    off = img.va2off(0x8217AF84)
    w, = struct.unpack(">I", img.data[off:off + 4])
    check("1.0 float @0x8217AF84", w == 0x3F800000, "%08x" % w)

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
        0x825411E0: 4,    # cap
        0x82541288: 20,   # stock getter
        0x82541300: 1,    # stock setter
        0x82541398: 22,   # has-stock test
        0x82541428: 13,   # stock decrement
        0x825414D0: 13,   # meter getter
        0x82541548: 9,    # meter setter
        0x825415C0: 32,   # meter-full test
        0x825440B8: 12,   # stock increment
        0x825B94D0: 48,   # reversal interaction test
        0x8250BD88: 1,    # reversal state match
        0x824ED500: 293,  # move starter
    }
    for target, want in expected_callers.items():
        got = callers(target)
        check("callers %#x == %d" % (target, want), len(got) == want,
              "got %d: %s" % (len(got), [hex(c) for c in got[:6]]))

    check("lwz 0xe88: exactly 1 hit",
          len(m.scan_words(words, lambda w: (w >> 26) == 32
                           and m.d16(w) == 0xE88)) == 1)
    check("li 1250: 16 hits",
          len(m.scan_words(words, lambda w: (w >> 26) == 14
                           and ((w >> 16) & 0x1F) == 0
                           and m.d16(w) == 0x4E2)) == 16)
    check("stfs 0x4c: hits include the meter setter",
          0x825415A0 in m.scan_words(
              words, lambda w: (w >> 26) == 52 and m.d16(w) == 0x4C),
          "setter store @0x825415a0 not found")

    # Round 49: the negative-displacement fix, locked on the real image.
    chp = m.lis_users_of_set(img, words, {0x8356B734})
    sites = chp.get(0x8356B734, [])
    check("chp global 0x8356b734: 31 lis+use sites",
          len(sites) == 31, "got %d" % len(sites))
    check("chp global users include the stock getter 0x825412b8",
          (0x825412B8, 0x825412BC) in [(va, u) for (va, u, _, _) in sites])
    stores = [(va, u) for (va, u, t, _) in sites if t.startswith("stw")]
    check("chp global single store use site is 0x825276bc",
          len(stores) == 1 and stores[0][1] == 0x825276BC,
          "stores=%s" % stores)

    # Layer 2 (float 1.0 in .data): the fix removes the 0x833e08fc
    # false positives and adds the true negative-displacement users.
    ones = m.float_const_vas(img, 0x3F800000)
    check("1.0 dwords in .data: 694", len(ones) == 694,
          "got %d" % len(ones))
    one_users = m.lis_users_of_set(img, words, set(ones))
    check("1.0 .data constants with lis+use users: 10",
          len(one_users) == 10, "got %d" % len(one_users))
    check("1.0 .data users: 15 sites total",
          sum(len(v) for v in one_users.values()) == 15)
    check("1.0 users: false 0x833e08fc is gone",
          0x833E08FC not in one_users)
    check("1.0 users: true 0x833df378 is found",
          0x833DF378 in one_users)

    # Image-wide 1.0 count (round-46 report section 6): the buggy
    # scan found 39 of 2,897 with users (137 sites); the fix finds
    # 47 (2,676 sites), dominated by the 1.0 constant @0x8217af84
    # loaded by "lfs f?, -0x507c(r?)" (2,578 sites).
    all_ones = set()
    for _name, (sva, _vsz, rawsz, rawoff) in img.sections.items():
        base = img.image_base + sva
        blob = img.data[rawoff:rawoff + rawsz]
        for i in range(0, len(blob) - 4, 4):
            w, = struct.unpack(">I", blob[i:i + 4])
            if w == 0x3F800000:
                all_ones.add(base + i)
    check("1.0 dwords image-wide: 2897", len(all_ones) == 2897,
          "got %d" % len(all_ones))
    all_users = m.lis_users_of_set(img, words, all_ones)
    check("1.0 image-wide constants with users: 47",
          len(all_users) == 47, "got %d" % len(all_users))
    check("1.0 image-wide sites: 2676",
          sum(len(v) for v in all_users.values()) == 2676)
    check("1.0 @0x8217af84: 2578 sites",
          len(all_users.get(0x8217AF84, [])) == 2578)


def main(argv):
    image_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "out", "wwe2k17_disc_unpacked.bin")
    test_synthetic()
    test_ground_truth(image_path)
    print("test_match_cheats_2k17: %d passed, %d failed, %d skipped"
          % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
