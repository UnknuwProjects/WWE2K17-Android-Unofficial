#!/usr/bin/env python3
"""Static hunt/verify for the music builder callers and the music lookup
table in the WWE 2K17 TU 1.04 image.

    python3 tools/hunt_music_caller_tu_2k17.py [IMAGE] verify
    python3 tools/hunt_music_caller_tu_2k17.py LEAF table [--names CSV]
    python3 tools/hunt_music_caller_tu_2k17.py [IMAGE] [--out FILE]

Round 60, part A. Round 58 proved the music builder family on the TU
image; this tool locks the other end of the chain: who calls the
builder, where the (id, variation, mode) triple comes from, and the
offline table the ids are read from.

Coordinates: every code address below is a TU PE VA. Code addresses
convert to codegen/config (flat) addresses by subtracting the TU
.text shift 0xD400 (round 56); .rdata addresses need no shift.
Absolute data addresses are guest VAs as encoded in guest
instructions. Field offsets are relative and never converted.

What the hunt proved (see work/2K17-MUSIC-HUNT-60.md for evidence):

  * The builder continuation (START 0x829A7998) has 0 direct bl/b
    callers; the builder head (0x829A78A0) has exactly 4 bl callers:
    the entrance lookup+build method 0x82896B38, the virtual-call
    method 0x829A5298, and the two request state machines
    0x829A7BF8 / 0x829A7EA8. No code address of the builder family
    appears as a raw word in any data section, so there is no
    vtable entry pointing at it; dispatch is by direct bl.
  * Every caller builds the same 0x64-byte source sub-object
    (id [sub+4], variation [sub+0x58], mode [sub+0x5c], check
    argument [sub+0x60]) and passes it as r5 with a stack buffer
    of class yMusicJukeBoxInfo (vtable guest VA 0x82045130) as r3.
  * The id comes from a packed code read from a lookup table:
    lookup 0x82759F10 -> table reader 0x82896328, which returns
    [base + key*0x20 + 0xC] from a table whose header pointer is
    [global 0x835254FC + 0x10]; the global is zero in the static
    image (heap-built at runtime by the manager initializer
    0x8275F068). The key range is 0..1200 (0x4B1); a key-validity
    bitmap is consulted by predicate 0x82759BA0.
  * The packed code decodes as id*1000 + variation*10 + mode
    (getters 0x82493CE0 / 0x82493D00 / 0x82493D40, threshold
    100000, fallbacks from r4); codes below 100000 are returned
    unchanged as the id.
  * The offline table is leaf 00000006.bin of pac/misc05_save
    (TU overlay misc05_save_p40.pac): magic "MEMU", count, then
    count records of 0x20 bytes (name string id +0x0, theme
    string id +0x4, album string id +0x8, packed code +0xC,
    flag byte +0x11, track number u16 +0x12, character id u16
    +0x14). TU count is 160; the disc leaf has the same first
    153 records and the TU adds 7 (keys 153-159). The record
    layout matches the table accessors exactly: stride 0x20,
    code at +0xC, sentinel 99999 (0x1869F) for a missing field,
    +0x12 valid only for the soundtrack rows (flag 0x1),
    +0x14 valid only for the entrance rows (flag 0x6).
  * The jukebox build function 0x829A7348 collects every key the
    predicate accepts (0..1200), shuffles the list with the
    random helper 0x82B86308, and caches the decoded triple of
    the current key ([bigobj+0x6C0]) at +0x1988/+0x198C/+0x1990.
  * The entrance path reads its key from the match participant
    record: key = [ctx+0xEC + slot*0x60] (slot [ctx+0xF8]),
    music object [ctx+0x114], in function 0x82A21668 at
    0x82A21738. The participant records are runtime data; who
    writes [ctx+0xEC]/[ctx+0xF8] was not traced offline.

Reads the image / leaf only; writes nothing except the optional
report file.
"""

import csv
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import match_cheats_2k17 as m  # noqa: E402
from xex_dis_2k17 import Image  # noqa: E402

disas_linear = m.disas_linear

# TU .text shift (round 56): flat = PE - 0xD400. .rdata shift is 0.
TEXT_SHIFT = 0xD400

# Key range of the music lookup table (lookup, predicate, jukebox).
KEY_MAX = 0x4B1  # 1201 keys, 0..1200
RECORD_STRIDE = 0x20
MISSING = 99999  # 0x1869F, sentinel for a missing string id / field


def flat(va):
    """PE VA -> flat (codegen/config) address for .text addresses."""
    return va - TEXT_SHIFT


# ---------------------------------------------------------------------------
# Packed-code decoders (mirrors getters 0x82493CE0 / 0x82493D00 /
# 0x82493D40; see VERIFY_TU below). Codes below 100000 are returned
# unchanged as the id, with the caller's fallback for var/mode.
# ---------------------------------------------------------------------------
def decode_packed(code, fallback_var=0, fallback_mode=0):
    """Packed code -> (music id, variation, mode)."""
    if code < 100000:
        return code, fallback_var, fallback_mode
    return (code // 1000, (code % 1000) // 10, (code % 1000) % 10)


def encode_packed(music_id, variation, mode):
    """(music id, variation, mode) -> packed code (inverse of decode)."""
    return music_id * 1000 + variation * 10 + mode


# ---------------------------------------------------------------------------
# MEMU leaf (pac/misc05_save, leaf 00000006.bin):
#   +0x00  magic "MEMU" (LE 0x554D454D)
#   +0x04  record count (LE)
#   +0x08  count records of 0x20 bytes:
#     +0x00  name string id (u32 LE)
#     +0x04  theme string id (u32 LE)
#     +0x08  album string id (u32 LE), 99999 when absent
#     +0x0C  packed music code (u32 LE)
#     +0x11  flag byte (0x1 soundtrack, 0x6 entrance)
#     +0x12  track number (u16 LE), 0xFFFF when absent
#     +0x14  character id (u16 LE), 0xFFFF when absent
# ---------------------------------------------------------------------------
MEMU_MAGIC = 0x554D454D  # "MEMU"


def parse_memu_leaf(data):
    """Decode a MEMU leaf; return a list of record dicts.

    Raises ValueError on a bad magic, a short file, or a count that
    does not fit the data.
    """
    if len(data) < 8:
        raise ValueError("leaf too short: %d bytes" % len(data))
    magic, count = struct.unpack_from("<II", data, 0)
    if magic != MEMU_MAGIC:
        raise ValueError("bad magic %#x, want MEMU %#x" % (magic, MEMU_MAGIC))
    if 8 + count * RECORD_STRIDE > len(data):
        raise ValueError("count %d does not fit %d bytes"
                         % (count, len(data)))
    records = []
    for key in range(count):
        base = 8 + key * RECORD_STRIDE
        name_id, theme_id, album_id, code = struct.unpack_from(
            "<IIII", data, base)
        flag = data[base + 0x11]
        track_no, char_id = struct.unpack_from("<HH", data, base + 0x12)
        music_id, variation, mode = decode_packed(code)
        records.append({
            "key": key,
            "name_id": name_id,
            "theme_id": theme_id,
            "album_id": None if album_id == MISSING else album_id,
            "code": code,
            "music_id": music_id,
            "variation": variation,
            "mode": mode,
            "flag": flag,
            "track_no": None if track_no == 0xFFFF else track_no,
            "char_id": None if char_id == 0xFFFF else char_id,
        })
    return records


def load_names(csv_path):
    """p40 string table CSV (id,English,...) -> {id: text}."""
    names = {}
    with open(csv_path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                names[int(row["id"])] = row["English"]
            except (KeyError, ValueError):
                continue
    return names


def format_record(rec, names=None):
    """One MEMU record as a readable line (names resolved if given)."""
    def text(sid):
        if sid is None:
            return "-"
        if names is None:
            return str(sid)
        return names.get(sid, "?%d" % sid)
    return ("key %3d  id %4d var %d mode %d  code %7d  char %s  "
            "name %s / theme %s / album %s" % (
                rec["key"], rec["music_id"], rec["variation"], rec["mode"],
                rec["code"],
                "-" if rec["char_id"] is None else rec["char_id"],
                text(rec["name_id"]), text(rec["theme_id"]),
                text(rec["album_id"])))


# ---------------------------------------------------------------------------
# verify: the proven round-60 TU matches. Each entry is
#   (name, va, [(offset, mnemonic, op_str fragment), ...])
# All fragments must appear in the disassembly starting at va. Run:
#   python3 tools/hunt_music_caller_tu_2k17.py IMAGE verify
# ---------------------------------------------------------------------------
VERIFY_TU = [
    ("packed getter id", 0x82493CE0, [
        (0x00, "lis", "r11, 1"),
        (0x04, "ori", "0x86a0"),
        (0x08, "cmplw", "r3, r10"),
        (0x0C, "bltlr", "cr6"),
        (0x10, "li", "r11, 0x3e8"),
        (0x14, "divwu", "r3, r3, r11"),
    ]),
    ("packed getter variation", 0x82493D00, [
        (0x00, "lis", "r10, 1"),
        (0x08, "ori", "0x86a0"),
        (0x0C, "cmplw", "r3, r9"),
        (0x10, "blt", "0x82493d38"),
        (0x20, "mulhwu", "r7, r3, r8"),
        (0x2C, "subf", "r4, r5, r3"),
        (0x30, "divwu", "r3, r4, r9"),
        (0x38, "mr", "r3, r4"),
    ]),
    ("packed getter mode", 0x82493D40, [
        (0x08, "ori", "0x86a0"),
        (0x0C, "cmplw", "r3, r9"),
        (0x10, "blt", "0x82493d90"),
        (0x34, "mulhwu", "r11, r3, r7"),
        (0x48, "subf", "r3, r9, r3"),
        (0x50, "mr", "r3, r4"),
    ]),
    ("music lookup", 0x82759F10, [
        (0x00, "lwz", "0(r3)"),
        (0x0C, "lis", "r11, -0x7cae"),
        (0x10, "lwz", "0x54fc(r11)"),
        (0x1C, "lwz", "0x10(r11)"),
        (0x28, "cmplwi", "r4, 0x4b1"),
        (0x30, "b", "0x82896328"),
        (0x34, "li", "r3, -1"),
    ]),
    ("table reader (code +0xC)", 0x82896328, [
        (0x00, "lwz", "0(r3)"),
        (0x14, "lwz", "4(r11)"),
        (0x18, "cmplw", "r4, r11"),
        (0x20, "slwi", "r11, r4, 5"),
        (0x28, "lwz", "0xc(r11)"),
    ]),
    ("key-validity predicate", 0x82759BA0, [
        (0x00, "lwz", "0(r3)"),
        (0x0C, "cmplwi", "r4, 0x4b1"),
        (0x14, "lbzx", "r11, r11, r4"),
        (0x1C, "cmplwi", "r11, 0"),
    ]),
    ("jukebox key-list build", 0x829A7348, [
        (0x6C, "bl", "0x82759ba0"),
        (0x98, "cmplwi", "r30, 0x4b1"),
        (0xB0, "bl", "0x82b86308"),
        (0x148, "bl", "0x82759f10"),
        (0x154, "bl", "0x82493d00"),
        (0x164, "bl", "0x82493d40"),
        (0x170, "bl", "0x82493ce0"),
    ]),
    ("entrance key load", 0x82A21738, [
        (0x00, "lwz", "0xf8(r31)"),
        (0x04, "lwz", "0xec(r31)"),
        (0x08, "slwi", "r10, r11, 1"),
        (0x0C, "lwz", "0x114(r31)"),
        (0x10, "add", "r8, r11, r10"),
        (0x14, "slwi", "r7, r8, 5"),
        (0x18, "lwzx", "r4, r7, r9"),
        (0x1C, "bl", "0x82896b38"),
    ]),
    ("allocator A1 (id arg)", 0x829A8218, [
        (0x60, "li", "r3, 0x1c0"),
        (0x64, "bl", "0x8224d450"),
        (0xA4, "stw", "0x128(r31)"),
        (0xB0, "stw", "0x124(r31)"),
    ]),
    ("allocator A2 (sub-object copy)", 0x829A8380, [
        (0x74, "li", "r3, 0x1c0"),
        (0x78, "bl", "0x8224d450"),
        (0xB8, "li", "r5, 0x64"),
        (0xC4, "addi", "r3, r31, 0x124"),
        (0xC8, "bl", "0x82b38c58"),
    ]),
    ("caller A (lookup+build)", 0x82896B38, [
        (0x1C, "cmplwi", "r4, 0x4b1"),
        (0x4C, "bl", "0x82759f10"),
        (0x54, "bl", "0x82493ce0"),
        (0x64, "bl", "0x82493d00"),
        (0x74, "bl", "0x82493d40"),
        (0xB4, "bl", "0x829a78a0"),
    ]),
    ("state machine C builder source", 0x829A7D1C, [
        (0x00, "addi", "r5, r31, 0x124"),
    ]),
    ("state machine D builder source", 0x829A800C, [
        (0x00, "addi", "r5, r31, 0x124"),
    ]),
]

# ---------------------------------------------------------------------------
# caller counts: (name, va, expected count, expected caller VAs)
# ---------------------------------------------------------------------------
CALLERS_TU = [
    ("builder head", 0x829A78A0, 4,
     [0x82896BEC, 0x829A5378, 0x829A7E08, 0x829A80D8]),
    ("builder continuation", 0x829A7998, 0, []),
    ("music lookup", 0x82759F10, 7,
     [0x82896B84, 0x829A684C, 0x829A7490, 0x829A7534, 0x829A7778,
      0x82A1FD20, 0x82A21794]),
    ("packed getter id", 0x82493CE0, 18,
     [0x82270ECC, 0x822CCA1C, 0x822CCD68, 0x822CFDC8, 0x822CFFD4,
      0x824D1AEC, 0x824D6C70, 0x8254B1C0, 0x8266DAC4, 0x8266DB70,
      0x82686748, 0x8273E418, 0x82896B8C, 0x829A6874, 0x829A74B8,
      0x829A755C, 0x829A77A0, 0x82A2179C]),
    ("packed getter variation", 0x82493D00, 12,
     [0x82270EB0, 0x822CCA2C, 0x822CCD78, 0x822CFE1C, 0x824D6D38,
      0x8273E514, 0x82896B9C, 0x829A6858, 0x829A749C, 0x829A7540,
      0x829A7784, 0x82A217AC]),
    ("packed getter mode", 0x82493D40, 12,
     [0x82270EC0, 0x822CCA3C, 0x822CCD88, 0x822CFE2C, 0x824D6D48,
      0x8273E524, 0x82896BAC, 0x829A6868, 0x829A74AC, 0x829A7550,
      0x829A7794, 0x82A217BC]),
    ("key-validity predicate", 0x82759BA0, 3,
     [0x829A73B4, 0x829A76DC, 0x82A1FEF4]),
    ("allocator A1", 0x829A8218, 1, [0x82494DF8]),
    ("allocator A2", 0x829A8380, 3,
     [0x82494968, 0x82494E70, 0x829A86F0]),
    ("allocator A3", 0x829A8500, 4,
     [0x824949D8, 0x82494EE8, 0x829A8A5C, 0x829A8B04]),
    ("state machine C", 0x829A7BF8, 4,
     [0x829A7FC8, 0x829A8338, 0x829A84BC, 0x829A863C]),
    ("state machine D", 0x829A7EA8, 3,
     [0x82494A40, 0x82494F4C, 0x829A8920]),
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


def run_callers(img):
    """Check every CALLERS_TU entry; return (passed, failed, lines)."""
    passed, failed, lines = [], [], []
    for name, va, want_n, want_list in CALLERS_TU:
        got = sorted(img.scan_branch_to(va, link=True))
        if len(got) == want_n and got == want_list:
            passed.append(name)
            lines.append("PASS %-34s %#x %d callers"
                         % (name, va, len(got)))
        else:
            failed.append(name)
            lines.append("FAIL %-34s %#x want %d callers %s, got %d %s"
                         % (name, va, want_n, want_list, len(got),
                            ["%#x" % c for c in got]))
    return passed, failed, lines


def run_table(leaf_path, names_path=None):
    """Decode a MEMU leaf; return (records, lines)."""
    with open(leaf_path, "rb") as fh:
        data = fh.read()
    records = parse_memu_leaf(data)
    names = load_names(names_path) if names_path else None
    lines = ["MEMU leaf %s: %d records" % (leaf_path, len(records))]
    for rec in records:
        lines.append(format_record(rec, names))
    return records, lines


def main(argv):
    out_path = None
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]
    names_path = None
    if "--names" in argv:
        names_path = argv[argv.index("--names") + 1]

    if len(argv) > 2 and argv[2] == "table":
        records, lines = run_table(argv[1], names_path)
        text = "\n".join(lines) + "\n"
        if out_path:
            with open(out_path, "w") as fh:
                fh.write(text)
        sys.stdout.write(text)
        return 0

    image_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "out", "wwe2k17_tu_unpacked.bin")
    img = Image(image_path)
    if len(argv) > 2 and argv[2] == "verify":
        passed, failed, lines = [], [], []
        for run in (run_verify, run_callers):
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

    # Default: hunt report — the caller chain with flat addresses.
    lines = ["music builder callers, TU 1.04 (PE VA; flat = PE - 0xD400)"]
    for name, va, _n, _lst in CALLERS_TU:
        entry = img.func_of(va)
        start, size = entry if entry else (None, None)
        kind = ("START" if start == va else
                "INTERIOR +%#x" % (va - start)) if start else "?"
        lines.append("%-34s %#x flat %#x %s into %#x (size %#x)"
                     % (name, va, flat(va), kind, start, size))
    lines.append("table global guest VA 0x835254FC (zero in static image)")
    lines.append("table reader stride 0x20, packed code at record+0xC")
    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
