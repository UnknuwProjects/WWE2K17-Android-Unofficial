#!/usr/bin/env python3
"""Locking test for tools/match_music_tu_2k17.py (round 58).

    python3 tools/test_match_music_tu_2k17.py [IMAGE]

Two halves, following tools/test_match_cheats_tu_2k17.py:

  * synthetic fixtures (no game data): the flat-address conversion
    (TU .text shift 0xD400), the linear disassembler + fragment
    matcher on a hand-built instruction stream, and the string /
    caller checks on a fake image.
  * ground truth from the real TU 1.04 image (skipped with a warning
    when the image is absent): the verify table passes 15/15
    (6 fragments + 5 strings + 4 caller counts), the template
    string is the only lis+use site of 0x82059714, and the formatter
    flat address is 0x8299E350 (not the 0x829A8350 a naive
    subtraction gives — the borrow crosses the 0x829A boundary).

Exit 0 only when every check passes (or is skipped for a missing
image); any failure exits 1.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import match_music_tu_2k17 as m  # noqa: E402
import match_cheats_2k17 as c  # noqa: E402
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


def test_synthetic():
    # Flat conversion: PE - 0xD400, with the borrow that fooled the
    # first draft of the round-58 report (0x829AB750 -> 0x8299E350).
    check("flat formatter", m.flat(0x829AB750) == 0x8299E350)
    check("flat builder head", m.flat(0x829A78A0) == 0x8299A4A0)
    check("flat builder continuation", m.flat(0x829A7998) == 0x8299A598)
    check("flat poster", m.flat(0x8298C9F8) == 0x8297F5F8)
    check("flat stop poster", m.flat(0x824952F0) == 0x82487EF0)
    check("flat stock setter (round 56)", m.flat(0x82560F18) == 0x82553B18)

    # Fragment matcher on a hand-built stream: mflr r12; li r4, 0x80;
    # addi r3, r1, 0x60 — the formatter prologue shape.
    words = bytes.fromhex(
        "7d8802a6"  # mflr r12 (0x7c0802a6 | 12 << 21)
        "38800080"  # li r4, 0x80
        "38610060"  # addi r3, r1, 0x60
    )

    class FakeImage(object):
        def __init__(self, data):
            self.data = data

        def va2off(self, va):
            return va - 0x82000000

    img = FakeImage(words)
    got = c.disas_linear(img, 0x82000000, len(words))
    check("synthetic disas mflr", got.get(0) == ("mflr", "r12"), got)
    check("synthetic disas li", got.get(4) == ("li", "r4, 0x80"), got)
    check("synthetic disas addi", got.get(8) == ("addi", "r3, r1, 0x60"),
          got)


def test_ground_truth(image_path):
    global SKIP
    if not os.path.exists(image_path):
        print("SKIP ground truth: image not found at %s" % image_path)
        SKIP += 1
        return
    img = Image(image_path)
    p, f, _lines = m.run_verify(img)
    check("verify fragments 6/6", len(p) == 6 and not f, "%s %s" % (p, f))
    p, f, _lines = m.run_strings(img)
    check("verify strings 5/5", len(p) == 5 and not f, "%s %s" % (p, f))
    p, f, _lines = m.run_callers(img)
    check("verify callers 4/4", len(p) == 4 and not f, "%s %s" % (p, f))

    # The Play_MUS template has exactly one lis+use site, in the
    # builder continuation, loading r4 for the formatter call.
    words = c.load_words(img)
    sites = c.lis_users_of_set(img, words, {0x82059714})
    got = sites.get(0x82059714, [])
    check("template has 1 lis+use site", len(got) == 1, got)
    if got:
        lis_va, use_va, _text, func = got[0]
        check("template lis site", lis_va == 0x829A79D0, hex(lis_va))
        check("template use site", use_va == 0x829A79E0, hex(use_va))
        check("template site function", func == 0x829A7998, hex(func))

    # The %MUSICID% template has exactly one site, in the tail.
    sites = c.lis_users_of_set(img, words, {0x82059730})
    got = sites.get(0x82059730, [])
    check("MUSICID template has 1 site", len(got) == 1, got)
    if got:
        check("MUSICID site function", got[0][3] == 0x829A7AC8,
              hex(got[0][3]))

    # Formatter .pdata coverage (round 56 §6): flat 0x8299E350 is
    # INTERIOR +0x50 into flat entry 0x8299E300 (size 0x60) — not
    # in a gap (the v0.6.6 FC mode does not apply to this entry).
    start, size = img.func_of(0x829AB750)
    check("formatter entry start", start == 0x829AB700, hex(start))
    check("formatter entry size", size == 0x60, hex(size))
    check("formatter interior offset",
          0x829AB750 - start == 0x50, hex(0x829AB750 - start))
    check("formatter flat in entry",
          m.flat(0x829AB750) - m.flat(start) == 0x50)

    # Builder head is interior, continuation is a start.
    start, _size = img.func_of(0x829A78A0)
    check("builder head interior", start == 0x829A7860, hex(start))
    start, _size = img.func_of(0x829A7998)
    check("builder continuation is start", start == 0x829A7998,
          hex(start))


def main(argv):
    test_synthetic()
    image_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "out", "wwe2k17_tu_unpacked.bin")
    test_ground_truth(image_path)
    print("test_match_music_tu_2k17: %d passed, %d failed, %d skipped"
          % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
