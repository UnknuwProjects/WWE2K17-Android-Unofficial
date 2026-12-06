#!/usr/bin/env python3
"""Locking test for tools/match_preflight_tu_2k17.py (round 56).

    python3 tools/test_match_preflight_tu_2k17.py [IMAGE]

Two halves, following tools/test_match_cheats_tu_2k17.py:

  * synthetic fixtures (no game data): the signed-displacement
    helper, the linear disassembler + fragment matcher on a
    hand-built instruction stream, and structural checks on the
    verify/pdata tables themselves (38 entries, unique TU
    addresses, exactly one START, no GAP, every entry has >=4
    fragments).
  * ground truth from the real TU 1.04 image (skipped with a warning
    when the image is absent): the verify table passes 38/38, the
    .pdata status of every entry matches the image's own func_of,
    all 38 have 0 direct bl/b callers (as on disc -- vtable-reached),
    and the uniqueness / twin checks the hunt was built on.

Exit 0 only when every check passes (or is skipped for a missing
image); any failure exits 1.
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import match_preflight_tu_2k17 as m  # noqa: E402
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
    import match_cheats_2k17 as base
    # d16: signed 16-bit displacement.
    check("d16 positive", base.d16(0x00001020) == 0x1020)
    check("d16 negative", base.d16(0x0000FFFF) == -1)
    check("d16 -0x590", base.d16(0x0000FA70) == -0x590)

    # disas_linear + fragment matching on a hand-built stream:
    #   mflr r12; stw r12,-8(r1); bl 0x1000; blr; li r3,3; blr
    code = struct.pack(">6I", 0x7D8802A6, 0x9181FFF8, 0x4BFFFFF9,
                       0x4E800020, 0x38600003, 0x4E800020)

    class FakeImg:
        data = code

        def va2off(self, va):
            return 0 if va == 0x1000 else None

    got = base.disas_linear(FakeImg(), 0x1000, len(code))
    check("linear disas finds mflr at +0",
          got.get(0) == ("mflr", "r12"))
    check("linear disas finds bl at +8",
          got.get(8, ("", ""))[0] == "bl")
    check("linear disas finds li past the first blr",
          got.get(0x10) == ("li", "r3, 3"))

    # Table structure (no image needed).
    check("VERIFY_TU has 38 entries", len(m.VERIFY_TU) == 38,
          "got %d" % len(m.VERIFY_TU))
    check("PDATA_TU has 38 entries", len(m.PDATA_TU) == 38,
          "got %d" % len(m.PDATA_TU))
    tu_vas = [e[2] for e in m.VERIFY_TU]
    check("38 unique TU addresses", len(set(tu_vas)) == 38,
          "got %d unique" % len(set(tu_vas)))
    disc_vas = [e[1] for e in m.VERIFY_TU]
    check("38 unique disc addresses", len(set(disc_vas)) == 38,
          "got %d unique" % len(set(disc_vas)))
    check("verify and pdata tables agree on names and VAs",
          [(e[0], e[2]) for e in m.VERIFY_TU]
          == [(n, va) for n, va, _s, _o, _st in m.PDATA_TU])
    statuses = [e[4] for e in m.PDATA_TU]
    check("exactly one START (CreatePixelShader)",
          statuses.count("START") == 1
          and m.PDATA_TU[statuses.index("START")][0] == "CreatePixelShader",
          "statuses=%s" % statuses)
    check("37 INTERIOR, 0 GAP",
          statuses.count("INTERIOR") == 37 and "GAP" not in statuses,
          "statuses=%s" % statuses)
    check("every entry has >=4 fragments",
          all(len(e[3]) >= 4 for e in m.VERIFY_TU),
          "min=%d" % min(len(e[3]) for e in m.VERIFY_TU))
    check("every pdata offset is inside its enclosing size",
          all(0 <= o < 0x3000 for _n, _v, _s, o, _st in m.PDATA_TU))
    # The two Vertices entries share one enclosing function, as do
    # Resolve/CreatePixelShader and the two story-adjacent pairs.
    by_enc = {}
    for name, _va, start, _off, _st in m.PDATA_TU:
        by_enc.setdefault(start, []).append(name)
    check("Resolve + CreatePixelShader share enclosing 0x82be2660",
          sorted(by_enc.get(0x82BE2660, []))
          == ["CreatePixelShader", "Resolve"])
    check("End/BeginVertices + CreateVertexShader share 0x82be3b98",
          sorted(by_enc.get(0x82BE3B98, []))
          == ["BeginVertices", "CreateVertexShader", "EndVertices"])
    check("SetVertexDecl + CreateVertexDecl share 0x82be3508",
          sorted(by_enc.get(0x82BE3508, []))
          == ["CreateVertexDeclaration", "SetVertexDeclaration"])
    check("framerate pair shares enclosing 0x82acc580",
          sorted(by_enc.get(0x82ACC580, []))
          == ["framerate30", "framerate60"])
    check("story trio shares enclosing 0x82a913f8",
          sorted(by_enc.get(0x82A913F8, []))
          == ["IsStoryPlayed", "story+2", "story+3"])


def test_ground_truth(image_path):
    global SKIP
    if not os.path.exists(image_path):
        SKIP += 1
        print("SKIP ground truth (no image at %s)" % image_path)
        return
    img = Image(image_path)
    passed, failed, _lines = m.run_verify(img)
    check("verify table 38/38", not failed and len(passed) == 38,
          "failed=%s passed=%d" % (failed, len(passed)))

    # .pdata status from the image itself matches the locked table.
    for name, va, start, off, status in m.PDATA_TU:
        func = img.func_of(va)
        got_start, got_size = func if func else (None, None)
        got_status = "START" if va == got_start else "INTERIOR"
        check("pdata %s: %#x +0x%x %s" % (name, start, off, status),
              got_start == start and va - got_start == off
              and got_status == status,
              "got %#x +0x%x %s" % (got_start, va - got_start, got_status))

    # Direct callers: one pass over .text, counting bl/b targets.
    words = m.load_words(img) if hasattr(m, "load_words") else None
    if words is None:
        import match_cheats_2k17 as base
        words = base.load_words(img)
    bl_count = {}
    b_count = {}
    for va, ww in words:
        if (ww >> 26) != 18 or (ww & 2) != 0:
            continue
        li = ww & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        tgt = va + li
        if ww & 1:
            bl_count[tgt] = bl_count.get(tgt, 0) + 1
        else:
            b_count[tgt] = b_count.get(tgt, 0) + 1
    for name, _disc, va, _frags, *_rest in m.VERIFY_TU:
        check("callers %s %#x: 0 bl, 0 b" % (name, va),
              bl_count.get(va, 0) == 0 and b_count.get(va, 0) == 0,
              "bl=%d b=%d" % (bl_count.get(va, 0), b_count.get(va, 0)))

    # Uniqueness of the 16-word body at each TU target (raw search).
    def occurrences(va, nwords=16):
        off = img.va2off(va)
        pat = img.data[off:off + 4 * nwords]
        out = []
        start = 0
        while True:
            i = img.data.find(pat, start)
            if i < 0:
                break
            # Only count hits inside .text, aligned to a VA.
            if img.text_off <= i < img.text_off + img.text_size:
                out.append(img.text_va + (i - img.text_off))
            start = i + 1
        return out

    uniq1 = ["ZlibDecompress", "GetMenuItemDesc", "CheckMenuItemVisible",
             "ResolveMenuAction", "ConfirmCheckAndPopup", "InitDialogReq",
             "ShowDialog", "EnsureDialogManager", "PollDialogResult",
             "DialogUpdate", "GetDialogResult", "ResetDialog",
             "IsStoryPlayed", "story+2", "story+3", "framerate30",
             "framerate60", "shadowPass", "inflateStep", "IB_Unlock",
             "SetTexture", "SetPixelShader", "CreateVertexDeclaration",
             "SetDepthStencilSurface", "Swap", "Clear"]
    by_name = {e[0]: e[2] for e in m.VERIFY_TU}
    for name in uniq1:
        hits = occurrences(by_name[name])
        check("16-word body unique: %s" % name,
              hits == [by_name[name]],
              "hits=%s" % [hex(h) for h in hits])
    # Known twins (second copy in the 0x82c1.... transform cluster).
    hits = occurrences(by_name["VB_Unlock"])
    check("VB_Unlock 16-word body has exactly one twin (0x82c19694)",
          hits == [0x82BDDDF8, 0x82C19694],
          "hits=%s" % [hex(h) for h in hits])
    hits = occurrences(by_name["ringPoll"])
    check("ringPoll 16-word body has exactly one twin (0x82c237e8)",
          hits == [0x82BE8730, 0x82C237E8],
          "hits=%s" % [hex(h) for h in hits])
    # The BeginVertices twin discriminator: the enclosing function at
    # 0x82be4008 carries or r10,r10,r5 @+0x374 and or r10,r10,r3 @+0x390
    # (words 0x7d4a2b78 / 0x7d4a1b78); the 0x82be4fe0 twin has them swapped.
    def word_at(va):
        off = img.va2off(va)
        w, = struct.unpack(">I", img.data[off:off + 4])
        return w
    check("BeginVertices discriminator +0x374 is 0x7d4a2b78 (or r10,r10,r5)",
          word_at(0x82BE437C) == 0x7D4A2B78, "%08x" % word_at(0x82BE437C))
    check("BeginVertices discriminator +0x390 is 0x7d4a1b78 (or r10,r10,r3)",
          word_at(0x82BE4398) == 0x7D4A1B78, "%08x" % word_at(0x82BE4398))
    check("twin 0x82be4fe0 has the pair swapped",
          word_at(0x82BE4FE0 + 0x374) == 0x7D4A1B78
          and word_at(0x82BE4FE0 + 0x390) == 0x7D4A2B78,
          "%08x %08x" % (word_at(0x82BE4FE0 + 0x374),
                         word_at(0x82BE4FE0 + 0x390)))
    # Spacing preserved from disc: framerate points 0xa0 apart, story
    # points 0x60 / 0xe8 apart.
    check("framerate30/60 gap is 0xa0 in TU, as in disc",
          by_name["framerate60"] - by_name["framerate30"] == 0xA0)
    check("story+2 is 0x60 past IsStoryPlayed in TU, as in disc",
          by_name["story+2"] - by_name["IsStoryPlayed"] == 0x60)
    check("story+3 is 0x148 past IsStoryPlayed in TU, as in disc",
          by_name["story+3"] - by_name["IsStoryPlayed"] == 0x148)


def main(argv):
    image_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "out", "wwe2k17_tu_unpacked.bin")
    test_synthetic()
    test_ground_truth(image_path)
    print("test_match_preflight_tu_2k17: %d passed, %d failed, %d skipped"
          % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
