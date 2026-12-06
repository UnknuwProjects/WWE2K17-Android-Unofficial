#!/usr/bin/env python3
"""Locking test for tools/audit_addresses_tu_2k17.py (round 63).

    python3 tools/test_audit_addresses_tu_2k17.py [TU_IMAGE] [DISC_IMAGE]

Two halves, following tools/test_match_preflight_tu_2k17.py:

  * synthetic fixtures (no game data): the epilogue-target detector
    on hand-built instruction streams (lwz r12,-8(r1); mtlr r12;
    blr -- words 0x8181FFF8, 0x7D8803A6, 0x4E800020) and the config
    comment-claim parser on a temporary config (the "into" entry
    starts are FLAT addresses, the TU PE is a PE VA).
  * ground truth from the real TU 1.04 + disc images (skipped with a
    note when the images are absent): the full audit locks its
    measured counts -- 55 entries, 2 START / 53 INTERIOR / 0 gap,
    12 contained / 43 spanning / 0 unknown, 55 names ok, 55 comments
    ok, exactly 1 epilogue target (sub_82B4A208, the ZlibDecompress
    hook) -- and the audit fails on that one entry only.

Exit 0 only when every check passes (or is skipped for missing
images); any failure exits 1.
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audit_addresses_tu_2k17 as a  # noqa: E402

PASS = 0
FAIL = 0
SKIP = 0

TU_SHA_PREFIX = "57a7f066"
DISC_SHA_PREFIX = "10999172"

# The measured audit counts (round 63, re-run after the bctrl and
# tail-name fixes). Any change here means the audit itself moved --
# update the numbers deliberately, never silently.
EXPECT = {"total": 55, "START": 2, "INTERIOR": 53, "GAP": 0,
          "CONTAINED": 12, "SPANNING": 43, "UNKNOWN": 0,
          "name_ok": 55, "name_bad": 0,
          "comment_ok": 55, "comment_bad": 0, "epilogue": 1}


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


def skip(name):
    global SKIP
    SKIP += 1
    print("SKIP %s" % name)


class FakeImg:
    """Minimal stand-in for disas_linear: data + va2off only."""

    def __init__(self, code, base=0x1000):
        import struct
        self.data = struct.pack(">%dI" % len(code), *code)
        self.base = base

    def va2off(self, va):
        off = va - self.base
        return off if 0 <= off < len(self.data) else None


def test_synthetic():
    # The epilogue: lwz r12,-8(r1); mtlr r12; blr.
    epi = FakeImg([0x8181FFF8, 0x7D8803A6, 0x4E800020])
    check("epilogue detector fires on lwz/mtlr/blr",
          a.is_epilogue_target(epi, 0x1000))
    # A prologue is not an epilogue.
    pro = FakeImg([0x7D8802A6, 0x9181FFF8, 0x4E800020])
    check("epilogue detector quiet on mflr/stw/blr",
          not a.is_epilogue_target(pro, 0x1000))
    # Same shape but the wrong displacement is not the epilogue.
    other = FakeImg([0x81810008, 0x7D8803A6, 0x4E800020])
    check("epilogue detector quiet on lwz r12,8(r1)",
          not a.is_epilogue_target(other, 0x1000))
    # A return that is not the third word is not the epilogue either.
    short = FakeImg([0x8181FFF8, 0x4E800020, 0x60000000])
    check("epilogue detector quiet when mtlr is missing",
          not a.is_epilogue_target(short, 0x1000))

    # Comment claims: the "into" start is a FLAT address, the TU PE
    # is a PE VA, and a START entry starts at the target itself.
    text = (
        "0x82553B18 = { name = \"sub_82541300\" }  # stock setter; "
        "TU PE 0x82560F18; INTERIOR +0x28 into 0x825539F0 (size 0x220)\n"
        "0x82487EF0 = { name = \"sub_82475E08\" }  # dispatcher; "
        "TU PE 0x824952F0; START (size 0x188)\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as fh:
        fh.write(text)
        tmp = fh.name
    try:
        claims = a.parse_comment_claims(tmp)
        c = claims.get(0x82553B18, {})
        check("claims read the TU PE", c.get("tu_pe") == 0x82560F18,
              "%s" % (c,))
        check("claims read the flat entry start",
              c.get("entry_start") == 0x825539F0, "%s" % (c,))
        check("claims read the entry size", c.get("entry_size") == 0x220,
              "%s" % (c,))
        c2 = claims.get(0x82487EF0, {})
        check("START claim uses the flat target as its entry start",
              c2.get("entry_start") == 0x82487EF0, "%s" % (c2,))
        check("START claim reads the size", c2.get("entry_size") == 0x188,
              "%s" % (c2,))
    finally:
        os.unlink(tmp)


def find_images(argv):
    cands = []
    if len(argv) > 1:
        cands.append(argv[1])
    if len(argv) > 2:
        cands.append(argv[2])
    cands.append(os.path.join(os.path.dirname(HERE), "out",
                              "wwe2k17_tu_unpacked.bin"))
    cands.append(os.path.expanduser(
        "~/workspace/wwe2k17-android-prep55/out/wwe2k17_tu_unpacked.bin"))
    tu = next((p for p in cands if os.path.exists(p)), None)
    disc = tu.replace("wwe2k17_tu_unpacked.bin",
                      "wwe2k17_disc_unpacked.bin") if tu else None
    if disc and not os.path.exists(disc):
        disc = None
    return tu, disc


def test_ground_truth(tu_path, disc_path):
    if not tu_path or not disc_path:
        skip("ground truth (TU/disc images absent)")
        return
    check("TU image sha256", a.sha256(tu_path).startswith(TU_SHA_PREFIX),
          a.sha256(tu_path)[:12])
    check("disc image sha256", a.sha256(disc_path).startswith(DISC_SHA_PREFIX),
          a.sha256(disc_path)[:12])
    _passed, failed, _lines, summary = a.run_audit(tu_path, disc_path,
                                                   os.path.join(HERE, "..",
                                                                "config",
                                                                "functions.toml"))
    for key, want in EXPECT.items():
        check("audit count %s == %d" % (key, want), summary.get(key) == want,
              "got %s" % (summary.get(key),))
    check("audit fails on the epilogue entry only",
          failed == ["epilogue 0x82b74df0"], "%s" % (failed,))
    spanning = [l for l in _lines if l.startswith("spanning bodies:")]
    check("formatter body spans (round 58)", spanning and "0x8299e350" in spanning[0])
    check("tick body spans (round 59)", spanning and "0x82557ce8" in spanning[0])
    check("stock setter body is contained",
          any("flat 0x82553b18" in l and "CONTAINED" in l for l in _lines))
    check("epilogue entry is ZlibDecompress sub_82B4A208",
          any("flat 0x82b74df0" in l and "sub_82B4A208" in l for l in _lines))


def main(argv):
    tu_path, disc_path = find_images(argv)
    test_synthetic()
    test_ground_truth(tu_path, disc_path)
    print("test_audit_addresses_tu_2k17: %d passed, %d failed, %d skipped"
          % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
