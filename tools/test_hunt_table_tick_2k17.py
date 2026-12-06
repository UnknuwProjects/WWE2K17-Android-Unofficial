#!/usr/bin/env python3
"""Locking test for tools/hunt_table_tick_2k17.py (round 48).

    python3 tools/test_hunt_table_tick_2k17.py [IMAGE]

Two halves, following tools/test_match_cheats_2k17.py:

  * synthetic fixtures (no game data): the corrected lis+use
    displacement regex (the negative-displacement bug found in
    round 48 in match_cheats_2k17.lis_users_of_set /
    xex_dis_2k17 Image.find_addr_users), the D-form word builder,
    and the branch-target map on a hand-built instruction stream.
    Round 51 consolidated the hunt tool onto the canonical
    scanner: the local copy lis_users_fixed is deleted, so this
    file also checks that it is gone and that run_phase2 /
    run_phase3 still produce their pinned site counts through
    match_cheats_2k17.lis_users_of_set.
  * ground truth from the real disc image (skipped with a warning
    when the image is absent): the caller counts and addresses the
    round-48 hunt was built on — stock setter's sole caller, the CHP
    global's only store, the 9-slot table loop bound, the update
    function's zero static references, the role-3 writer, the
    0x835670FC stock-seed load, the sequence-test immediates, and
    the [X+0x50]=1 latch writer.

Exit 0 only when every check passes (or is skipped for a missing
image); any failure exits 1.
"""

import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import hunt_table_tick_2k17 as h  # noqa: E402
import match_cheats_2k17 as m  # noqa: E402
from xex_dis_2k17 import Image  # noqa: E402

PASS = 0
FAIL = 0
SKIP = 0

IMAGE_DEFAULT = os.path.join(HERE, "..", "out", "wwe2k17_disc_unpacked.bin")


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
    # The bug: the old displacement regex cannot match a negative
    # displacement, because Capstone prints the minus BEFORE the 0x
    # ("lwz r3, -0x48cc(r10)"). The old pattern reads "0x48cc" as
    # positive, so lis r10,-0x7ca9 + lwz r3,-0x48cc(r10) (= 0x8356B734)
    # is computed as 0x835748CC and never matches.
    buggy = r"(0x-?[0-9a-f]+|-?\d+)\(r10\)"
    fixed = r"(-?0x[0-9a-f]+|-?\d+)\(r10\)"
    ops = "r3, -0x48cc(r10)"
    mb = re.search(buggy, ops)
    mf = re.search(fixed, ops)
    check("buggy regex misses -0x48cc", mb is None or
          int(mb.group(1), 0) != -0x48CC)
    check("fixed regex reads -0x48cc",
          mf is not None and int(mf.group(1), 0) == -0x48CC)
    check("fixed regex reads +0x48cc",
          re.search(fixed, "r3, 0x48cc(r10)") is not None)

    # The two words of the getter's CHP-global materialization.
    check("lis r10,-0x7ca9 word",
          word(15, 10, 0, -0x7CA9) == 0x3D408357)
    check("lwz r3,-0x48cc(r10) word",
          word(32, 3, 10, -0x48CC) == 0x806AB734)
    check("lis+use resolves to 0x8356b734",
          ((0x8357 << 16) + (-0x48CC)) & 0xFFFFFFFF == 0x8356B734)
    check("buggy resolve gives 0x835748cc",
          ((0x8357 << 16) + 0x48CC) & 0xFFFFFFFF == 0x835748CC)

    # d16 signed displacement (from match_cheats_2k17).
    check("d16 -0x48cc", m.d16(0xB734) == -0x48CC)
    check("d16 0xfb0", m.d16(0x0FB0) == 0xFB0)

    # Branch-target decode, mirroring all_branch_targets exactly:
    # opcode 18, relative when bit 1 is clear, li = w & 0x03FFFFFC
    # sign-extended at bit 25, target = va + li, bl when bit 0 set.
    def decode(va, w):
        assert (w >> 26) == 18 and (w & 2) == 0
        li = w & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        return va + li, bool(w & 1)

    check("bl 0x100 -> 0x1000 decodes",
          decode(0x100, (18 << 26) | 0xF00 | 1) == (0x1000, True))
    check("b 0x104 -> 0x2000 decodes",
          decode(0x104, (18 << 26) | 0x1EFC) == (0x2000, False))
    check("b 0x1000 -> 0x800 decodes (negative li)",
          decode(0x1000, (18 << 26) | ((-0x800) & 0x03FFFFFC))
          == (0x800, False))

    # Round 51: the local scanner copy is gone — the hunt tool must
    # use the canonical lis_users_of_set from match_cheats_2k17.
    check("no local scanner copy remains",
          not hasattr(h, "lis_users_fixed"))


def test_ground_truth(img):
    words = m.load_words(img)
    branches = h.all_branch_targets(img, words)

    # 1. Stock setter 0x82541300: sole bl caller is 0x8252B050.
    bl, b = h.callers_of(branches, 0x82541300)
    check("stock setter sole caller is 0x8252b050",
          bl == [0x8252B050] and b == [],
          "bl=%s b=%s" % (bl, b))

    # 2. CHP global 0x8356B734: the canonical scanner
    # (match_cheats_2k17.lis_users_of_set, round 51 — the local
    # lis_users_fixed copy is deleted) finds the getter's
    # materialization (lis at 0x825412B8, use at 0x825412BC),
    # 31 sites total, exactly one store — use site 0x825276BC
    # (the CHP ctor).
    hits = m.lis_users_of_set(img, words, {0x8356B734})
    sites = hits.get(0x8356B734, [])
    check("chp global found by corrected scan", len(sites) == 31,
          "got %d" % len(sites))
    check("getter materializes chp global at 0x825412b8",
          (0x825412B8, 0x825412BC) in
          [(va, u) for (va, u, _, _) in sites],
          "sites=%s" % sites[:5])
    stores = [(va, u) for (va, u, t, _) in sites if t.startswith("stw")]
    check("chp global single store use site is 0x825276bc",
          len(stores) == 1 and stores[0][1] == 0x825276BC,
          "stores=%s" % stores)

    # 2b. Round 51 wiring: run_phase2 must still report the same
    # 31 sites for 0x8356B734 through the canonical scanner.
    check("phase2 reports 31 chp-global sites",
          "  0x8356b734: 31 sites" in h.run_phase2(img))

    # 3. Character table 0x834F5D80: role-setup scans it with an
    # explicit loop bound of 9 (cmplwi cr6, r10, 9 at 0x8264C858).
    insns = m.disas_linear(img, 0x8264C858, 4)
    check("table loop bound is 9",
          insns.get(0, ("", "")) == ("cmplwi", "cr6, r10, 9"),
          "got %s" % (insns,))

    # 4. Update (tick candidate) 0x82545558: zero static references —
    # no bl, no b, and the word never occurs in any section.
    bl, b = h.callers_of(branches, 0x82545558)
    check("update fn has no bl callers", bl == [], "bl=%s" % bl)
    check("update fn has no b callers", b == [], "b=%s" % b)
    word_hits = 0
    for (sva, vsz, rawsz, rawoff) in img.sections.values():
        blob = img.data[rawoff:rawoff + rawsz]
        for i in range(0, len(blob) - 4, 4):
            w, = struct.unpack(">I", blob[i:i + 4])
            if w == 0x82545558:
                word_hits += 1
    check("update fn never occurs as a word", word_hits == 0,
          "hits=%d" % word_hits)

    # 5. Role 3 writer: li r11, 3 at 0x82C671A4, stw r11, 0xfb0(r28)
    # at 0x82C671A8.
    w1 = struct.unpack(">I", img.data[img.va2off(0x82C671A4):
                                       img.va2off(0x82C671A4) + 4])[0]
    w2 = struct.unpack(">I", img.data[img.va2off(0x82C671A8):
                                       img.va2off(0x82C671A8) + 4])[0]
    check("role-3 writer li r11,3", w1 == word(14, 11, 0, 3),
          "got %#x" % w1)
    check("role-3 writer stw r11,0xfb0(r28)",
          w2 == word(36, 11, 28, 0xFB0), "got %#x" % w2)

    # 6. Round-46 claim, confirmed: the setter's caller loads its N
    # from [0x835670FC] — lis r9,-0x7caa at 0x8252B040, addi
    # r8,r9,0x6e18 at 0x8252B048 (r8 = 0x83566E18), lwz r4,0x2e4(r8)
    # at 0x8252B04C.
    w = struct.unpack(">I", img.data[img.va2off(0x8252B040):
                                      img.va2off(0x8252B040) + 4])[0]
    check("setter caller lis r9,-0x7caa", w == word(15, 9, 0, -0x7CAA),
          "got %#x" % w)
    w = struct.unpack(">I", img.data[img.va2off(0x8252B048):
                                      img.va2off(0x8252B048) + 4])[0]
    check("setter caller addi r8,r9,0x6e18",
          w == word(14, 8, 9, 0x6E18), "got %#x" % w)
    w = struct.unpack(">I", img.data[img.va2off(0x8252B04C):
                                      img.va2off(0x8252B04C) + 4])[0]
    check("setter caller lwz r4,0x2e4(r8)",
          w == word(32, 4, 8, 0x2E4), "got %#x" % w)
    check("0x83566e18 + 0x2e4 is 0x835670fc",
          0x83566E18 + 0x2E4 == 0x835670FC)

    # 7. Sequence predicates: test A (0x822593D8) subtracts 0x52
    # from [singleton+0] (addi r11,r11,-0x52 at 0x822593EC);
    # test B (0x822591F8) compares against 0x14 (cmpwi r11,0x14
    # at 0x8225920C).
    w = struct.unpack(">I", img.data[img.va2off(0x822593EC):
                                      img.va2off(0x822593EC) + 4])[0]
    check("test A addi -0x52", w == word(14, 11, 11, -0x52),
          "got %#x" % w)
    w = struct.unpack(">I", img.data[img.va2off(0x8225920C):
                                      img.va2off(0x8225920C) + 4])[0]
    # cmpwi cr6, r11, 0x14: opcode 11, BF=6, L=0, RA=11, SIMM=0x14.
    check("test B cmpwi 0x14", w == 0x2F0B0014, "got %#x" % w)

    # 8. [X+0x50]=1 latch writer: li r9,1 at 0x82559DF0, stw
    # r9,0x50(r31) at 0x82559DFC (reset function 0x82559D68).
    w = struct.unpack(">I", img.data[img.va2off(0x82559DF0):
                                      img.va2off(0x82559DF0) + 4])[0]
    check("latch writer li r9,1", w == word(14, 9, 0, 1),
          "got %#x" % w)
    w = struct.unpack(">I", img.data[img.va2off(0x82559DFC):
                                      img.va2off(0x82559DFC) + 4])[0]
    check("latch writer stw r9,0x50(r31)",
          w == word(36, 9, 31, 0x50), "got %#x" % w)

    # 9. Round 51 wiring: run_phase3 must still report the same
    # 1612 sites for the 9-slot table base 0x834F5D80 through the
    # canonical scanner.
    check("phase3 reports 1612 table-base sites",
          "  0x834f5d80: 1612 sites" in h.run_phase3(img))


def main(argv):
    test_synthetic()
    path = argv[1] if len(argv) > 1 else IMAGE_DEFAULT
    if not os.path.exists(path):
        global SKIP
        SKIP += 1
        print("SKIP ground truth: image not found at %s" % path)
    else:
        img = Image(path)
        test_ground_truth(img)
    print("test_hunt_table_tick_2k17: %d pass, %d fail, %d skip"
          % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
