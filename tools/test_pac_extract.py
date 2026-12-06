#!/usr/bin/env python3
"""Regression test for tools/pac_extract.py:shdc_children (round 40).

    python3 tools/test_pac_extract.py [GAME_DATA_ROOT]

Locks the SHDC layout the round-40 probe proved on raw bytes (see
work/2K17-CREATEMODE.md): the entry table sits at u32@0x1C times the
u32@0x0C offset unit (1, 64 or 2048), not at u32@0x1C as a byte
offset. The old reading was only right when the unit is 1, so every
multi-entry SHDC with unit 2048 (createmode.pac and its TU overlays)
was mis-sliced and every TU overlay child came out 0 bytes.

Two parts, both stdlib-only:
  1. Synthetic fixtures built in memory (no game data needed):
     one valid SHDC per unit (1, 16, 64, 2048) plus malformed inputs
     that must raise ValueError with a clear message, never dump junk.
  2. Ground truth from the real files (skipped with a note when the
     game data root is not found): string_360.pac must come out
     byte-identical to the old tool, and createmode.pac + the four TU
     overlays must yield whole children with the inventoried ids,
     sizes and move names.

Exit code 0 when every check that ran passes, 1 otherwise.
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pac_extract
import string_tables
import xctd_unpack

FAILURES = []


def check(label, cond, detail=""):
    print("  %-58s %s %s" % (label, "ok" if cond else "FAIL", detail))
    if not cond:
        FAILURES.append(label)


def build_shdc(unit, entries):
    """One valid SHDC blob: entries is [(id, payload bytes)]. Lays the
    blob out the way the real files do (index, then table, then
    4-byte-aligned payloads starting on the next unit boundary)."""
    count = len(entries)
    idx_off = {1: 64, 16: 5, 64: 2, 2048: 1}[unit]
    tab_off = {1: 64 + 20 * count, 16: 8, 64: 4, 2048: 2}[unit]
    table = tab_off * unit
    first = (table + 16 * count + unit - 1) // unit * unit if unit > 1 \
        else (table + 16 * count + 3) // 4 * 4
    blob = bytearray(first)
    blob[0:4] = b"SHDC"
    struct.pack_into("<I", blob, 0x04, 2010)
    struct.pack_into("<I", blob, 0x08, 64)
    struct.pack_into("<I", blob, 0x0C, unit)
    struct.pack_into("<I", blob, 0x10, 526380592)  # fixed build stamp
    struct.pack_into("<I", blob, 0x14, idx_off)
    struct.pack_into("<I", blob, 0x18, 20 * count)
    struct.pack_into("<I", blob, 0x1C, tab_off)
    struct.pack_into("<I", blob, 0x20, 16 * count)
    struct.pack_into("<I", blob, 0x38, count)
    off = first
    for i, (cid, payload) in enumerate(entries):
        struct.pack_into("<QIIi", blob, idx_off * unit + 20 * i,
                         0x1000 + i, 0, 16 * i, -1)
        struct.pack_into("<IIII", blob, table + 16 * i, cid, off,
                         len(payload), 0)
        blob += payload
        pad = (-len(blob)) % 4
        blob += b"\x00" * pad
        off = len(blob)
    span = ((off + 3) // 4 * 4 - first) if entries else 0
    struct.pack_into("<I", blob, 0x3C, span)
    if unit == 2048 and entries:
        last_end = off
        k = -(-last_end // unit)
        struct.pack_into("<I", blob, 0x24, k)
        struct.pack_into("<I", blob, 0x28, 112)
        struct.pack_into("<I", blob, 0x2C, k + 1)
        struct.pack_into("<I", blob, 0x30, 400 * count)
    return bytes(blob)


def expect_error(label, blob):
    try:
        list(pac_extract.shdc_children(blob))
    except ValueError as e:
        check(label, True, "(%s)" % e)
    except Exception as e:  # e.g. struct.error from an unchecked parse
        check(label, False, "(raised %s instead of ValueError: %s)"
              % (type(e).__name__, e))
    else:
        check(label, False, "(no error raised)")


def synthetic_checks():
    print("synthetic fixtures (no game data needed)")
    cases = {
        1: [(20, b"A" * 100), (30, b"B" * 7)],
        16: [(20, b"G" * 100), (30, b"H" * 50)],
        64: [(20, b"C" * 384), (10020, b"D" * 156)],
        2048: [(20, b"E" * 672), (30, b"F" * 7168)],
    }
    for unit, entries in cases.items():
        blob = build_shdc(unit, entries)
        got = list(pac_extract.shdc_children(blob))
        check("unit=%d parses %d entries" % (unit, len(entries)),
              [c for c, _ in got] == [c for c, _ in entries]
              and [bytes(b) for _, b in got] == [p for _, p in entries],
              "ids=%s sizes=%s" % ([c for c, _ in got],
                                   [len(b) for _, b in got]))
        # string_tables.py carries the same parser; the two must agree.
        twin = list(string_tables.shdc_children(blob))
        check("unit=%d string_tables agrees" % unit, twin == got)
    # The unit-2048 fixture is the old bug in miniature: reading +0x1c
    # (2) as a byte offset would slice the header, not the table.
    blob = build_shdc(2048, [(20, b"Dragon Sleeper 3" + b"\x00" * 80)])
    got = list(pac_extract.shdc_children(blob))
    check("unit=2048 entry is the payload, not header bytes",
          got == [(20, b"Dragon Sleeper 3" + b"\x00" * 80)])

    print("malformed input (must raise ValueError, never dump junk)")
    expect_error("empty input", b"")
    expect_error("short input", b"SHDC" + b"\x00" * 10)
    expect_error("not SHDC", b"HSPC" + b"\x00" * 60)
    good = bytearray(build_shdc(1, [(20, b"X" * 40)]))
    bad = bytes(good[:0x0C]) + struct.pack("<I", 7) + bytes(good[0x10:])
    expect_error("offset unit 7 is not a power of two", bad)
    bad = bytes(good[:0x0C]) + struct.pack("<I", 0) + bytes(good[0x10:])
    expect_error("offset unit 0", bad)
    bad = bytes(good[:0x20]) + struct.pack("<I", 32) + bytes(good[0x24:])
    expect_error("table size disagrees with count", bad)
    bad = bytes(good[:0x1C]) + struct.pack("<I", 10 ** 6) + bytes(good[0x20:])
    expect_error("table offset past the end", bad)
    bad = bytearray(good)
    struct.pack_into("<I", bad, 84 + 8, 10 ** 6)  # entry size past end
    expect_error("entry size past the end", bytes(bad))


def find_game_data(argv):
    if argv:
        return argv[0]
    for cand in (os.path.join(HERE, "..", "game_data"),
                 os.path.expanduser(
                     "~/workspace/xbox-ports/WWE2K17-Android/game_data")):
        if os.path.isdir(cand):
            return cand
    return None


def load_hspc(path):
    """Unpacked HSPC bytes of a pac file (XCTD unpacked if needed)."""
    with open(path, "rb") as f:
        raw = f.read()
    data, info = xctd_unpack.unpack(raw)
    if not info.get("xctd"):
        data = raw
    assert data[:4] == b"HSPC", "%s is not HSPC after unpack" % path
    return data


def hspc_children(path):
    return dict(pac_extract.hspc_children(load_hspc(path)))


def move_names(leaf):
    return [leaf[r * 96 + 32:(r + 1) * 96].split(b"\x00")[0].decode("ascii")
            for r in range(len(leaf) // 96)]


def leaf(entries, cid):
    """Leaf bytes for an entry id, or None when the parser did not
    return it — a wrong parse reports FAIL here instead of crashing."""
    return dict(entries).get(cid)


def census_units(d, counter, depth=0):
    """Count SHDCs by offset unit over the recursive walk
    (HSPC -> SHDC -> unwrap -> nested SHDC), as pac_extract.walk does."""
    d = string_tables.unwrap(d)[0]
    if d[:4] == b"SHDC" and len(d) >= 0x40:
        counter[struct.unpack_from("<I", d, 0x0C)[0]] += 1
        if depth < 6:
            for _cid, sub in pac_extract.shdc_children(d):
                census_units(sub, counter, depth + 1)
    elif d[:4] == b"HSPC":
        for _h, child in pac_extract.hspc_children(d):
            census_units(child, counter, depth + 1)


def real_file_checks(root):
    print("ground truth from the real files (%s)" % root)
    disc = os.path.join(root, "extracted", "pac")
    tu = os.path.join(root, "extracted-tu", "pac")

    # string_360.pac: the old tool was right here, so the new one must
    # return the same leaves byte for byte.
    kids = hspc_children(os.path.join(disc, "string_360.pac"))
    check("string_360 has 6 HSPC children", len(kids) == 6)
    en = list(pac_extract.shdc_children(kids["70a7a82bad4d313f"]))
    check("string_360 EN: 1 entry, id 0", len(en) == 1 and en[0][0] == 0)
    raw = string_tables.unwrap(en[0][1])[0] if len(en) == 1 else b""
    check("string_360 EN unwraps to 1002496 bytes", len(raw) == 1002496)
    check("string_360 EN starts with the string table",
          raw[:8] == b"\x00\x00\x00\x00\x06\x61\x00\x00")  # (0, 24838)
    man = list(pac_extract.shdc_children(kids["c8049038448bb659"]))
    check("string_360 manifest is the 96-byte build stamp",
          len(man) == 1 and man[0][1] == (
              b"CL#2898106_09/08/2016 17:26:05 START yukesadmin\r\n"
              b"CL#2898106_09/08/2016 17:45:02 END yukesadmin\r\n"))

    # createmode.pac (disc): child 7 is the move database, child 11
    # the match-rules defaults — both were mis-sliced by the old tool.
    kids = hspc_children(os.path.join(disc, "createmode.pac"))
    ch7 = list(pac_extract.shdc_children(kids["9768711332124635"]))
    check("disc child 7: ids 20/30/40/41",
          [c for c, _ in ch7] == [20, 30, 40, 41])
    check("disc child 7: sizes 331296/7168/35216/7172",
          [len(b) for _, b in ch7] == [331296, 7168, 35216, 7172])
    e20 = leaf(ch7, 20)
    names = move_names(e20) if e20 is not None else []
    check("disc child 7 entry 20: 3451 records, all names ASCII",
          len(names) == 3451 and all(n.isascii() for n in names))
    check("disc child 7 entry 20: first/last moves",
          len(names) == 3451 and names[0] == "10 Count Punch"
          and names[3449] == "Zig Zag 2",
          "first=%r last=%r" % (names[0], names[3449])
          if len(names) == 3451 else "(no entry 20)")
    ch11 = list(pac_extract.shdc_children(kids["bed62c790d067f62"]))
    check("disc child 11: ids 1..10",
          [c for c, _ in ch11] == list(range(1, 11)))
    check("disc child 11: sizes 979/979/979/979/88/264/534/534/192/114",
          [len(b) for _, b in ch11] ==
          [979, 979, 979, 979, 88, 264, 534, 534, 192, 114])
    e2 = leaf(ch11, 2)
    check("disc child 11 entry 2 is real data, not empty",
          e2 is not None and e2[:11] == b"22222222222")

    # TU overlays: every child used to dump as a 0-byte file.
    p10 = hspc_children(os.path.join(tu, "createmode_p10.pac"))
    ov = list(pac_extract.shdc_children(p10["84e78826d65aab90"]))
    check("p10: ids 20/30, sizes 384/7168",
          [c for c, _ in ov] == [20, 30]
          and [len(b) for _, b in ov] == [384, 7168])
    e20 = leaf(ov, 20)
    check("p10 moves are the 4 DLC moves",
          e20 is not None and move_names(e20) == [
              "Dragon Sleeper 3", "High Flyer Comeback",
              "Phenomenal Forearm 2", "Slingshot Leg Drop"])
    p20 = hspc_children(os.path.join(tu, "createmode_p20.pac"))
    ov = list(pac_extract.shdc_children(p20["ceb16e95226af7d0"]))
    check("p20: 1 entry id 20, 672 bytes, 7 moves",
          len(ov) == 1 and ov[0][0] == 20 and len(ov[0][1]) == 672
          and move_names(ov[0][1])[0] == "Ankle Lock 4"
          and len(move_names(ov[0][1])) == 7)
    p30 = hspc_children(os.path.join(tu, "createmode_p30.pac"))
    ov = list(pac_extract.shdc_children(p30["d302320d5555abd3"]))
    check("p30 d302: 1 entry id 20, 192 bytes, 2 moves",
          len(ov) == 1 and ov[0][0] == 20 and len(ov[0][1]) == 192
          and move_names(ov[0][1]) == [
              "Diving Elbro Drop", "Running Front Chop Block 1"])
    ov = list(pac_extract.shdc_children(p30["b2aa411eac9f0764"]))
    check("p30 b2aa: ids 20/30/40/41, sizes 96/7168/35216/7172",
          [c for c, _ in ov] == [20, 30, 40, 41]
          and [len(b) for _, b in ov] == [96, 7168, 35216, 7172])
    e20 = leaf(ov, 20)
    check("p30 b2aa entry 20 is the 1 DLC move",
          e20 is not None and move_names(e20) == ["Diving Elbro Drop"])
    p40 = hspc_children(os.path.join(tu, "createmode_p40.pac"))
    ov = list(pac_extract.shdc_children(p40["b2aa411eac9f0764"]))
    check("p40: ids 20/30/40/41, sizes 4800/7168/35216/7172",
          [c for c, _ in ov] == [20, 30, 40, 41]
          and [len(b) for _, b in ov] == [4800, 7168, 35216, 7172])
    e20 = leaf(ov, 20)
    names = move_names(e20) if e20 is not None else []
    check("p40 entry 20: 50 moves, last two Wishbone/Wrist Clutch",
          len(names) == 50 and names[48] == "Wishbone"
          and names[49] == "Wrist Clutch Lever Pull")

    # The overlays re-ship tables 30/40/41 unchanged; only table 20
    # carries the DLC delta.
    d7 = dict(ch7)

    def same_as_disc(entries, cid):
        want = d7.get(cid)
        return want is not None and leaf(entries, cid) == want

    p30b = list(pac_extract.shdc_children(p30["b2aa411eac9f0764"]))
    p40b = list(pac_extract.shdc_children(p40["b2aa411eac9f0764"]))
    check("tables 30/40/41 are byte-identical disc vs p30/p40",
          all(same_as_disc(p30b, cid) and same_as_disc(p40b, cid)
              for cid in (30, 40, 41)))
    check("table 30 is byte-identical disc vs p10",
          same_as_disc(list(pac_extract.shdc_children(
              p10["84e78826d65aab90"])), 30))

    # The other two units, for the same parser: evtdata.pac is unit 1
    # with 26 entries (the old tool already handled it), and
    # evtgdhd.pac is unit 64 (table at 4*64, index at 2*64).
    evt = os.path.join(root, "extracted", "pac", "evt")
    kids = hspc_children(os.path.join(evt, "evtdata.pac"))
    sh = [c for c in kids.values() if c[:4] == b"SHDC"][0]
    ents = list(pac_extract.shdc_children(sh))
    check("evtdata: 26 entries, ids 101..126",
          [c for c, _ in ents] == list(range(101, 127)))
    check("evtdata: sizes match the raw table",
          [len(b) for _, b in ents] ==
          [352, 684, 671, 222, 150, 122, 107, 61, 296, 71, 46, 71, 120,
           295, 120, 70, 90, 65, 1250, 54, 65, 66, 105, 62, 287, 136])
    raw = string_tables.unwrap(ents[0][1])[0] if ents else b""
    check("evtdata entry 101 unwraps to the numeric schedule table",
          raw[:40] == b"102400 2528 2812 2813 2797 2798 2720 272")
    kids = list(pac_extract.hspc_children(
        load_hspc(os.path.join(evt, "evtgdhd.pac"))))
    shs = [c for _, c in kids if c[:4] == b"SHDC"]
    check("evtgdhd: 35 SHDC children", len(shs) == 35)
    ents = list(pac_extract.shdc_children(shs[0]))
    check("evtgdhd first SHDC: ids 20/10020/20000/20030/20031/20050",
          [c for c, _ in ents] == [20, 10020, 20000, 20030, 20031, 20050])
    check("evtgdhd first SHDC: sizes 14506/156/93352/69289/6325/93352",
          [len(b) for _, b in ents] == [14506, 156, 93352, 69289, 6325,
                                         93352])
    check("evtgdhd first SHDC entry 20 is a ZLIB leaf",
          bool(ents) and ents[0][1][:4] == b"ZLIB")

    # LoadHD.pac: the previously-working path at scale (84 top-level
    # SHDCs, 449 entries — the round-37 count), plus the nested
    # unit-16 SHDCs the old allowlist would have rejected.
    from collections import Counter
    data = load_hspc(os.path.join(root, "extracted", "pac", "menu",
                                  "LoadHD.pac"))
    kids = list(pac_extract.hspc_children(data))
    check("LoadHD: 84 HSPC children", len(kids) == 84)
    top = sum(len(list(pac_extract.shdc_children(c)))
              for _h, c in kids if c[:4] == b"SHDC")
    check("LoadHD: 449 top-level SHDC entries", top == 449)
    counter = Counter()
    census_units(data, counter)
    check("LoadHD: 130 SHDCs, units 1 x84 + 16 x46",
          sum(counter.values()) == 130 and counter.get(1) == 84
          and counter.get(16) == 46, "units=%s" % dict(counter))


def main():
    argv = sys.argv[1:]
    synthetic_checks()
    root = find_game_data(argv)
    if root is None:
        print("real-file checks SKIPPED: game data root not found "
              "(pass it as argv[1])")
    else:
        real_file_checks(root)
    print()
    if FAILURES:
        print("FAIL: %d check(s) failed: %s" % (len(FAILURES), FAILURES))
        return 1
    print("PASS: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
