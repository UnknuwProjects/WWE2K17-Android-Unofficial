#!/usr/bin/env python3
"""Locking test for tools/hunt_music_caller_tu_2k17.py (round 60).

    python3 tools/test_hunt_music_caller_tu_2k17.py [IMAGE] [--leaf PATH]

Two halves, following tools/test_match_music_tu_2k17.py:

  * synthetic fixtures (no game data): the packed-code decode /
    encode round-trip (including the below-100000 fallback and the
    multiply-high var/mode splits), the MEMU leaf parser on a
    hand-built leaf (soundtrack row, entrance row, tag-team row),
    and the flat-address conversion.
  * ground truth from the real TU 1.04 image (skipped with a warning
    when the image is absent): the verify table passes 25/25
    (13 fragments + 12 caller counts), the builder continuation
    has 0 callers, the builder head has exactly the 4 known callers,
    and no raw word in the image points at a builder-family address
    outside .pdata (no vtable entry for the builder).
  * ground truth from the real MEMU leaf (only when --leaf PATH is
    given): 160 records, every code valid, the 5 duration-proven
    codes at their proven keys, and the disc/TU difference (keys
    153-159 are TU-only). The leaf is leaf 00000006.bin of
    pac/misc05_save_p40.pac (SHA-256
    397ca0ec178c0d61b38247a3ae6c717087284075a1d7a57e212fbfcbfa4f8eb5).

Exit 0 only when every check passes (or is skipped for missing
image / leaf); any failure exits 1.
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import hunt_music_caller_tu_2k17 as h  # noqa: E402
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


def build_leaf(rows):
    """Hand-built MEMU leaf from (name, theme, album, code, flag,
    track_no, char_id); None means the 99999 / 0xFFFF sentinel."""
    out = bytearray(struct.pack("<II", h.MEMU_MAGIC, len(rows)))
    for name, theme, album, code, flag, track_no, char_id in rows:
        rec = bytearray(0x20)
        struct.pack_into("<IIII", rec, 0, name, theme,
                         99999 if album is None else album, code)
        rec[0x11] = flag
        struct.pack_into("<HH", rec, 0x12,
                         0xFFFF if track_no is None else track_no,
                         0xFFFF if char_id is None else char_id)
        out += rec
    return bytes(out)


def test_synthetic():
    # Packed-code decode: the getter arithmetic, including the
    # multiply-high splits (var = (code % 1000) / 10, mode = % 10).
    check("decode 343000", h.decode_packed(343000) == (343, 0, 0))
    check("decode 409000", h.decode_packed(409000) == (409, 0, 0))
    check("decode 576010", h.decode_packed(576010) == (576, 1, 0))
    check("decode 576090", h.decode_packed(576090) == (576, 9, 0))
    check("decode 8012009", h.decode_packed(8012009) == (8012, 0, 9))
    check("decode 7042009", h.decode_packed(7042009) == (7042, 0, 9))
    check("decode 9001000", h.decode_packed(9001000) == (9001, 0, 0))
    check("decode below threshold", h.decode_packed(576) == (576, 0, 0))
    check("decode below threshold fallback",
          h.decode_packed(576, 3, 7) == (576, 3, 7))
    check("decode threshold edge", h.decode_packed(100000) == (100, 0, 0))
    check("decode 99999 edge", h.decode_packed(99999) == (99999, 0, 0))
    for code in (343000, 409000, 576010, 576090, 8012009, 7042009,
                 9001000, 100000):
        mid, var, mode = h.decode_packed(code)
        check("encode round-trip %d" % code,
              h.encode_packed(mid, var, mode) == code)

    # MEMU leaf parser on a hand-built leaf: one soundtrack row,
    # one entrance row, one tag-team row.
    leaf = build_leaf([
        (36350, 36351, 36352, 9001000, 0x1, 1, None),   # soundtrack
        (72055, 72054, None, 343000, 0x6, None, 343),  # Lesnar
        (72355, 72354, None, 8012009, 0x6, None, 358),  # DX, mode 9
    ])
    recs = h.parse_memu_leaf(leaf)
    check("synthetic leaf count", len(recs) == 3, len(recs))
    check("synthetic soundtrack row",
          recs[0]["music_id"] == 9001 and recs[0]["album_id"] == 36352
          and recs[0]["track_no"] == 1 and recs[0]["char_id"] is None,
          recs[0])
    check("synthetic entrance row",
          recs[1]["music_id"] == 343 and recs[1]["variation"] == 0
          and recs[1]["mode"] == 0 and recs[1]["album_id"] is None
          and recs[1]["track_no"] is None and recs[1]["char_id"] == 343,
          recs[1])
    check("synthetic tag-team row",
          recs[2]["music_id"] == 8012 and recs[2]["mode"] == 9
          and recs[2]["char_id"] == 358, recs[2])
    check("synthetic format row",
          "key   1  id  343" in h.format_record(recs[1]),
          h.format_record(recs[1]))

    # Bad leaves are rejected, not silently misread.
    for bad, name in [
            (b"", "empty"),
            (struct.pack("<II", 0xDEADBEEF, 1) + b"\0" * 32, "bad magic"),
            (struct.pack("<II", h.MEMU_MAGIC, 5) + b"\0" * 32,
             "count overruns file"),
    ]:
        try:
            h.parse_memu_leaf(bad)
            check("reject %s leaf" % name, False, "no error raised")
        except ValueError:
            check("reject %s leaf" % name, True)

    # Flat conversion (TU .text shift 0xD400).
    check("flat lookup", h.flat(0x82759F10) == 0x8274CB10)
    check("flat reader", h.flat(0x82896328) == 0x82888F28)
    check("flat caller A", h.flat(0x82896B38) == 0x82889738)
    check("flat jukebox build", h.flat(0x829A7348) == 0x82999F48)


def test_ground_truth_image(image_path):
    global SKIP
    if not os.path.exists(image_path):
        print("SKIP ground truth image: not found at %s" % image_path)
        SKIP += 1
        return
    img = Image(image_path)
    p, f, _lines = h.run_verify(img)
    check("verify fragments 13/13", len(p) == 13 and not f, "%s %s" % (p, f))
    p, f, _lines = h.run_callers(img)
    check("verify callers 12/12", len(p) == 12 and not f, "%s %s" % (p, f))

    # The builder continuation has no direct caller at all, and the
    # builder head has exactly the 4 known callers (locked again
    # here so the negative result is visible on its own).
    got = sorted(img.scan_branch_to(0x829A7998, link=True))
    check("builder continuation 0 callers", got == [], got)
    got = sorted(img.scan_branch_to(0x829A78A0, link=True))
    check("builder head 4 callers",
          got == [0x82896BEC, 0x829A5378, 0x829A7E08, 0x829A80D8], got)

    # No raw word in the image points at a builder-family address
    # outside .pdata: no vtable entry for the builder. (.pdata
    # self-references are the function's own entry records.)
    pdata_va, _vsz, _rawsz, pdata_off = img.sections[".pdata"]
    pdata_end = pdata_off + _rawsz
    targets = {0x829A78A0, 0x829A7998, 0x829A7860, 0x829A7A20,
               0x829A7AC8, 0x829A7BA0, 0x829A7BF8, 0x829A7EA8,
               0x82896B38, 0x828969E8, 0x829A8218, 0x829A8380, 0x829A8500}
    outside = {}
    data = img.data
    for off in range(0, len(data) - 3, 4):
        w, = struct.unpack(">I", data[off:off + 4])
        if w in targets and not (pdata_off <= off < pdata_end):
            outside.setdefault(w, []).append(hex(off))
    check("no builder address in data words", not outside, outside)

    # The table global is zero in the static image: the table is
    # heap-built at runtime, not baked into .data.
    check("table global zero in image",
          img.data[img.va2off(0x835254FC):
                   img.va2off(0x835254FC) + 4] == b"\0\0\0\0")


def test_ground_truth_leaf(leaf_path):
    global SKIP
    if not leaf_path or not os.path.exists(leaf_path):
        print("SKIP ground truth leaf: no --leaf path given")
        SKIP += 1
        return
    with open(leaf_path, "rb") as fh:
        data = fh.read()
    recs = h.parse_memu_leaf(data)
    check("leaf has 160 records", len(recs) == 160, len(recs))
    check("leaf keys are 0..159",
          [r["key"] for r in recs] == list(range(160)))
    check("leaf codes all decode",
          all(h.encode_packed(r["music_id"], r["variation"], r["mode"])
              == r["code"] for r in recs))
    check("leaf flags are 1 or 6",
          all(r["flag"] in (0x1, 0x6) for r in recs))
    check("leaf soundtrack rows are keys 0..12",
          all(r["flag"] == 0x1 for r in recs[:13])
          and all(r["flag"] == 0x6 for r in recs[13:]))
    # The 5 duration-proven codes at their proven keys (bank sweep
    # + durations, work/2K17-BKHD-RESULT.md section 6).
    proven = {34: (343, 0, 0), 105: (409, 0, 0), 119: (576, 1, 0),
              120: (576, 9, 0), 141: (8012, 0, 9)}
    for key, (mid, var, mode) in proven.items():
        r = recs[key]
        check("leaf key %d is id %d var %d mode %d" % (key, mid, var, mode),
              (r["music_id"], r["variation"], r["mode"]) == (mid, var, mode),
              r)
    # Solo themes carry the wrestler id in +0x14; tag-team themes
    # (mode 9 / 7000-7500 series, keys 132-152 and 158-159) link a
    # representative character instead. Keys 153-157 are TU-added
    # solo themes (char == music id, like the disc solo rows).
    check("leaf solo rows char == music id",
          all(r["char_id"] == r["music_id"] for r in recs[13:132])
          and all(r["char_id"] == r["music_id"] for r in recs[153:158]))
    check("leaf tag rows char != music id",
          all(r["char_id"] != r["music_id"] for r in recs[132:153])
          and all(r["char_id"] != r["music_id"] for r in recs[158:160]))
    check("leaf TU-only rows are 153..159",
          [r["music_id"] for r in recs[153:]]
          == [118, 225, 233, 237, 241, 7501, 7502])


def main(argv):
    image_path = argv[1] if len(argv) > 1 and not argv[1].startswith("--") \
        else os.path.join(os.path.dirname(HERE), "out",
                          "wwe2k17_tu_unpacked.bin")
    leaf_path = None
    if "--leaf" in argv:
        leaf_path = argv[argv.index("--leaf") + 1]
    test_synthetic()
    test_ground_truth_image(image_path)
    test_ground_truth_leaf(leaf_path)
    print("test: %d passed, %d failed, %d skipped" % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
