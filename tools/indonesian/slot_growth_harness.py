# Copyright (c) 2026 UnknuwProjects
# SPDX-License-Identifier: GPL-3.0-or-later
"""Slot-growth proof harness (round 26). Standard library only.

Proves, offline, that the p40 English string table can be rebuilt in
place -- in the same guest buffer, no new allocation, no caller
redirect -- so Indonesian texts longer than their slot finally fit.

Why this is provable offline: the table format is fully known
(header (0, count); count entries of (offset, length, id); then
NUL-terminated UTF-8 text; offsets ascend in entry order), and the
working CSV (tools/indonesian/indonesian-p40-en.csv) determines the table
byte-for-byte: entry order is id-ascending, every entry's length is
its en_bytes column, and the text area is packed with no gaps (all
measured on the real p40 leaf in round 26: leaf 1,019,339 bytes,
directory 303,584, text 715,755, 0 gaps, 0 slack). The harness
reconstructs that table from the CSV and asserts the reconstruction
is exactly 1,019,339 bytes -- a cross-check against the measured
leaf, not an assumption.

The harness then runs the SAME rebuild algorithm the C++ hook will
use (src/string_table_rebuild.h: snapshot the text area, resolve each
entry's final text, rewrite offsets/lengths, zero the tail) and
verifies the result independently (fresh re-parse, no shared code
with the rebuild):

  mode A  the 19,862 real translations only (no growth ids).
  mode B  A + the 447 remaining ids grown with the MEASURED deficit
          profile (total exactly 919 bytes, max 7 per id): the
          grown texts are synthetic length-matched stand-ins
          ("X" * need), because the mechanism depends on byte
          lengths, not wording -- the exact 447 wordings are a
          translator-verification step, not part of this proof.
  mode C  worst case: every one of the 447 grown by 7 bytes (the
          measured maximum), total +3,129 -- bounds any per-id
          assignment error or wording change in mode B.
  mode D  mode B, but the ids whose English has a glossary-stated
          rendering use the real words (22 renderings verified from
          tools/indonesian/glossary.md and the round-26 deficit
          measurement) -- proves real Indonesian flows through.

Exit 0 only if every check passes in every mode.

Usage:
    python3 slot_growth_harness.py --csv tools/indonesian/indonesian-p40-en.csv \
        --empty work/batch11_remaining_empty.csv
"""

import argparse
import csv
import struct
import sys

EXPECTED_LEAF_BYTES = 1019339  # measured p40 English leaf (round 26)
TABLE_END_ID = 200000          # sentinel: last entry, empty
EXIT_ID = 35178                # "WWE SHOP" -> "EXIT" before the rebuild

# Deficit profile of the 447, measured on the FINAL translations
# (round 27, the real renderings -- not the round-26 estimate, which
# had 30 ids at deficit <= 0; the translators' real words are longer:
# only 6 fit their old slot). Deficit -> how many ids need exactly
# that many extra bytes. Total 982 net (+983 over, -1 under).
DEFICIT_PROFILE = {-1: 1, 0: 5, 1: 181, 2: 105, 3: 92, 4: 16, 5: 33, 6: 11, 7: 3}

# Real Indonesian renderings for the 447, verified from the glossary's
# short-slot table and the round-26 per-English deficit table. Keyed by
# the English text; only used where the id's English matches exactly.
REAL_RENDERINGS = {
    "EMPTY": "KOSONG",
    "NONE": "TIDAK ADA",
    "NO": "TIDAK",
    "ALL": "SEMUA",
    "NEW": "BARU",
    "DOWN": "BAWAH",
    "UP": "ATAS",
    "COPY": "SALIN",
    "WOMEN": "WANITA",
    "LOW": "RENDAH",
    "HIGH": "TINGGI",
    "BACK": "KEMBALI",
    "ADD": "TAMBAH",
    "ANY": "APA SAJA",
    "HEAD": "KEPALA",
    "STAGE": "PANGGUNG",
    "ARMS": "LENGAN",
    "NEXT": "BERIKUTNYA",
    "ADDED": "DITAMBAHKAN",
    "NO COUNT": "TANPA HITUNGAN",
    "AUTO SAVE": "SIMPAN OTOMATIS",
    "NEXT SHOW": "ACARA BERIKUTNYA",
    "KEY RING": "GANTUNGAN KUNCI",
    "EXIT": "KELUAR",
    "ALL ROPES": "SEMUA TALI RING",
    "Next Event": "Acara Berikutnya",
}


def fail(msg):
    raise AssertionError(msg)


def read_master_csv(path):
    """Rows in file order: (id, english, indonesian, en_bytes)."""
    rows = []
    with open(path, "r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            rows.append((int(row["id"]), row["English"], row["Indonesian"],
                         int(row["en_bytes"])))
    ids = [r[0] for r in rows]
    if ids != sorted(ids):
        fail("master CSV is not in ascending id order (table entry order)")
    if len(set(ids)) != len(ids):
        fail("master CSV has duplicate ids")
    for text_id, english, _ind, en_bytes in rows:
        want = len(english.encode("utf-8")) + 1
        if want != en_bytes:
            fail("id %d: en_bytes %d but English needs %d"
                 % (text_id, en_bytes, want))
    return rows


def reconstruct_table(rows):
    """The p40 English table, byte-for-byte, from the CSV.

    Entry order is id-ascending (== offset order, measured); every
    text is packed back-to-back with no gaps; first offset is the end
    of the directory; the buffer size must equal the measured leaf.
    Returns (buf bytearray, entries [(offset, length, id)]).
    """
    count = len(rows)
    table_end = 8 + count * 12
    buf = bytearray()
    buf += struct.pack("<II", 0, count)
    entries = []
    off = table_end
    for text_id, english, _ind, en_bytes in rows:
        entries.append((off, en_bytes, text_id))
        off += en_bytes
    for (o, ln, i) in entries:
        buf += struct.pack("<III", o, ln, i)
    for _text_id, english, _ind, _en in rows:
        buf += english.encode("utf-8") + b"\x00"
    if len(buf) != EXPECTED_LEAF_BYTES:
        fail("reconstruction is %d bytes, measured leaf is %d -- "
             "the CSV does not determine the table"
             % (len(buf), EXPECTED_LEAF_BYTES))
    return buf, entries


def parse_table(buf):
    """Fresh parse: (count, [(offset, length, id)]). No rebuild code."""
    zero, count = struct.unpack_from("<II", buf, 0)
    if zero != 0:
        fail("header word 0 is not 0")
    if not 1 <= count <= 50000:
        fail("count %d out of range" % count)
    table_end = 8 + count * 12
    if table_end > len(buf):
        fail("entry table past the buffer")
    entries = []
    for i in range(count):
        o, ln, sid = struct.unpack_from("<III", buf, 8 + i * 12)
        entries.append((o, ln, sid))
    if entries[0][0] != table_end:
        fail("first entry offset %d != table_end %d" % (entries[0][0], table_end))
    return count, entries, table_end


def rebuild(buf, finals):
    """The rebuild algorithm (mirror of src/string_table_rebuild.h).

    finals: id -> final text bytes (no NUL). Entries without a final
    keep their current text. Returns (ok, stats-or-reason). The buffer
    is only touched when every precondition holds; on failure it is
    left exactly as it was (the caller falls back to fit-only).
    Never raises on bad input: every structural problem is a
    (False, reason) return, so the hook can fall back safely.
    """
    if len(buf) < 20:
        return False, "buffer smaller than a table header"
    zero, count = struct.unpack_from("<II", buf, 0)
    if zero != 0:
        return False, "header word 0 is not 0"
    if not 1 <= count <= 50000:
        return False, "count %d out of range" % count
    table_end = 8 + count * 12
    if table_end > len(buf):
        return False, "entry table past the buffer"
    entries = []
    for i in range(count):
        o, ln, sid = struct.unpack_from("<III", buf, 8 + i * 12)
        entries.append((o, ln, sid))
    if entries[0][0] != table_end:
        return False, "first entry not at table_end"
    text_area = bytes(buf[table_end:])  # snapshot before any write
    area_size = len(buf) - table_end
    # Strict pre-validation of every entry.
    for (o, ln, _sid) in entries:
        if o < table_end or o + ln > len(buf) or ln < 1:
            return False, "entry offset/length outside the buffer"
        if text_area[o - table_end + ln - 1] != 0:
            return False, "entry text does not end in NUL"
    # Resolve every final text first; nothing is written yet.
    resolved = []
    total_new = 0
    substituted = 0
    for (o, ln, sid) in entries:
        if sid in finals:
            data = finals[sid]
            substituted += 1
        else:
            data = text_area[o - table_end:o - table_end + ln - 1]
        total_new += len(data) + 1
        resolved.append((sid, data))
    if total_new > area_size:
        return False, ("new text %d bytes does not fit the %d-byte text area"
                       % (total_new, area_size))
    # Commit: rewrite texts back-to-back, then the directory, then
    # zero the tail. The directory is rewritten last so a crash
    # mid-write cannot leave a half-moved entry behind (the hook runs
    # synchronously; this is ordering hygiene, not a crash guarantee).
    w = table_end
    new_entries = []
    for (sid, data) in resolved:
        buf[w:w + len(data)] = data
        buf[w + len(data)] = 0
        new_entries.append((w, len(data) + 1, sid))
        w += len(data) + 1
    for i, (o, ln, sid) in enumerate(new_entries):
        struct.pack_into("<III", buf, 8 + i * 12, o, ln, sid)
    tail = len(buf) - w
    buf[w:] = b"\x00" * tail
    return True, {"count": count, "substituted": substituted,
                  "old_text_bytes": area_size, "new_text_bytes": total_new,
                  "tail_bytes": tail}


def verify(buf, expected, grown_ids):
    """Independent verification of a rebuilt table. `expected`: id ->
    final text bytes (no NUL). Returns a list of failures (empty =
    pass). Re-parses from scratch; shares no code with rebuild()."""
    problems = []
    count, entries, table_end = parse_table(buf)
    if count != len(expected):
        problems.append("count %d != expected %d ids" % (count, len(expected)))
    ids = [sid for (_o, _ln, sid) in entries]
    if ids != sorted(ids):
        problems.append("entry ids are no longer ascending")
    prev_end = table_end
    for idx, (o, ln, sid) in enumerate(entries):
        if o < table_end or o + ln > len(buf) or ln < 1:
            problems.append("id %d: offset/length out of range" % sid)
            continue
        if o != prev_end:
            problems.append("id %d: offset %d, previous entry ends %d "
                            "(gap or overlap)" % (sid, o, prev_end))
        chunk = bytes(buf[o:o + ln])
        if chunk[-1] != 0:
            problems.append("id %d: text does not end in NUL" % sid)
        if b"\x00" in chunk[:-1]:
            problems.append("id %d: interior NUL" % sid)
        want = expected.get(sid)
        if want is None:
            problems.append("id %d: no expected text" % sid)
        elif chunk[:-1] != want:
            problems.append("id %d: text mismatch (got %r, want %r)"
                            % (sid, chunk[:-1][:40], want[:40]))
        try:
            chunk[:-1].decode("utf-8")
        except UnicodeDecodeError:
            problems.append("id %d: text is not valid UTF-8" % sid)
        prev_end = o + ln
    tail = bytes(buf[prev_end:])
    if any(tail):
        problems.append("tail after last entry is not all zeros (%d bytes)"
                        % len(tail))
    # Lookup simulation, two ways: a linear scan (the simplest reader
    # the game could use) and a binary search over the ascending ids.
    # Both must answer every id, and agree everywhere.
    by_id = {sid: bytes(buf[o:o + ln - 1]) for (o, ln, sid) in entries}
    if len(by_id) != count:
        problems.append("duplicate ids in the rebuilt directory")
    for sid, want in expected.items():
        got = by_id.get(sid)
        if got != want:
            problems.append("lookup id %d: got %r, want %r"
                            % (sid, (got or b"")[:40], want[:40]))
            break
    lo, hi = 0, len(entries) - 1
    for sid in sorted(expected):
        a, b = 0, len(entries) - 1
        found = None
        while a <= b:
            m = (a + b) // 2
            if entries[m][2] == sid:
                found = m
                break
            if entries[m][2] < sid:
                a = m + 1
            else:
                b = m - 1
        if found is None or entries[found][2] != sid:
            problems.append("binary search misses id %d" % sid)
            break
        o, ln, _s = entries[found]
        if bytes(buf[o:o + ln - 1]) != expected[sid]:
            problems.append("binary search id %d: wrong text" % sid)
            break
    for sid in grown_ids:
        o, ln, _s = entries[ids.index(sid)]
        if bytes(buf[o:o + ln - 1]) != expected[sid]:
            problems.append("grown id %d does not hold its full text" % sid)
    return problems


def read_empty(path):
    """The 447: (id, english, en_bytes), ascending id order."""
    rows = []
    with open(path, "r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            rows.append((int(row["id"]), row["English"], int(row["en_bytes"])))
    if [r[0] for r in rows] != sorted(r[0] for r in rows):
        fail("remaining-empty list is not in ascending id order")
    return rows


def grown_texts(empty_rows, mode, real_rows):
    """id -> grown text bytes for the 447, per mode. Returns
    (texts, real_count, synthetic_count, total_deficit)."""
    texts = {}
    real = 0
    if mode in ("profile", "real"):
        # Real words first, where the glossary states one for this
        # exact English text; the rest get a synthetic text of the
        # measured deficit (profile order, id-ascending).
        deficit_bag = []
        for d, n in sorted(DEFICIT_PROFILE.items()):
            deficit_bag += [d] * n
        if len(deficit_bag) != len(empty_rows):
            fail("deficit profile covers %d ids, empty list has %d"
                 % (len(deficit_bag), len(empty_rows)))
        bag_i = 0
        for (text_id, english, en_bytes) in empty_rows:
            if mode == "real" and english in REAL_RENDERINGS:
                data = REAL_RENDERINGS[english].encode("utf-8")
                texts[text_id] = data
                real += 1
                continue
            d = deficit_bag[bag_i]
            bag_i += 1
            need = en_bytes + d
            texts[text_id] = b"X" * (need - 1)
    elif mode == "worst":
        for (text_id, _english, en_bytes) in empty_rows:
            texts[text_id] = b"X" * (en_bytes + 7 - 1)
    else:
        fail("unknown mode %r" % mode)
    total = sum(len(t) + 1 - en for (i, _e, en), t in
                zip(empty_rows, (texts[r[0]] for r in empty_rows)))
    return texts, real, len(texts) - real, total


def run_mode(name, rows, empty_rows, real_translations, grown_mode):
    """One mode: reconstruct, apply EXIT, rebuild, verify. Returns a
    one-line report; raises on any failure."""
    buf, _entries = reconstruct_table(rows)
    by_id = {r[0]: r for r in rows}
    # The EXIT patch runs before the rebuild in the real hook: the
    # base text of 35178 is "EXIT", and the Indonesian lookup then
    # answers on top of it (the CSV's Indonesian for 35178).
    finals = {}
    for (text_id, english, indonesian, _en) in rows:
        if indonesian:
            finals[text_id] = indonesian.encode("utf-8")
    # The EXIT patch runs before the rebuild in the real hook: the base
    # text of 35178 is "EXIT", and the Indonesian lookup then answers
    # on top of it. So 35178's final text is the CSV's Indonesian when
    # present, else "EXIT" -- never the English "WWE SHOP".
    if not by_id[EXIT_ID][2]:
        finals[EXIT_ID] = b"EXIT"
    grown = {}
    total_deficit = 0
    if grown_mode is not None:
        grown, real_n, synth_n, total_deficit = grown_texts(
            empty_rows, grown_mode, rows)
        if grown_mode == "profile" and total_deficit != 982:
            fail("mode profile: grown deficit %d, measured 982"
                 % total_deficit)
        finals.update(grown)
    else:
        real_n = synth_n = 0
    expected = {}
    for (text_id, english, _ind, _en) in rows:
        expected[text_id] = finals.get(text_id, english.encode("utf-8"))
    # 35178's expected text is its final (EXIT or its Indonesian).
    expected[EXIT_ID] = finals[EXIT_ID]
    ok, stats = rebuild(buf, finals)
    if not ok:
        fail("mode %s: rebuild refused: %s" % (name, stats))
    problems = verify(buf, expected, set(grown))
    if problems:
        fail("mode %s: %d verification failures, first: %s"
             % (name, len(problems), problems[0]))
    return ("mode %-7s OK  final text %6d bytes (was 715755, spare %6d)  "
            "tail %6d zeroed  substituted %5d (real words %3d, synthetic %3d)  "
            "grown deficit %+d bytes"
            % (name, stats["new_text_bytes"],
               715755 - stats["new_text_bytes"], stats["tail_bytes"],
               stats["substituted"], real_n, synth_n, total_deficit))


def fit_only_count(buf, finals, only=None):
    """The CURRENT hook's logic (in-place, skip what does not fit),
    counted on a fresh table: how many of `finals` would stay
    English. A control proving the harness can tell growth apart
    from fit-only. `only` scopes the count to one id set (the 447):
    older rows lengthened by the round-27 uniformity pass (INTENSITAS,
    BATAS WAKTU, 3/4/5/6 ORANG) also rely on growth, and mode A is
    their proof -- they must not leak into this control."""
    _count, entries, table_end = parse_table(buf)
    stay_english = 0
    for (o, ln, sid) in entries:
        if only is not None and sid not in only:
            continue
        if sid in finals and len(finals[sid]) + 1 > ln:
            stay_english += 1
    return stay_english


def run_negative_controls(rows, empty_rows):
    """Three controls that must fail/pass exactly as stated. Each
    proves the harness is not vacuous: it refuses what it must
    refuse, and it can tell the old behaviour from the new one."""
    # Control 1: a final text far too big for the whole text area --
    # rebuild must refuse and leave the buffer byte-identical.
    buf, _e = reconstruct_table(rows)
    before = bytes(buf)
    finals = {rows[0][0]: b"X" * 800000}
    ok, why = rebuild(buf, finals)
    if ok:
        fail("control 1: rebuild accepted an 800,000-byte text")
    if bytes(buf) != before:
        fail("control 1: refused rebuild still modified the buffer")
    print("control 1 OK  oversize text refused (%s), buffer untouched" % why)
    # Control 2: one corrupted directory entry (offset 0) -- rebuild
    # must refuse and leave the buffer byte-identical (as corrupted:
    # the comparison is against the buffer handed to rebuild).
    buf, _e = reconstruct_table(rows)
    struct.pack_into("<I", buf, 8, 0)  # first entry's offset -> 0
    before = bytes(buf)
    ok, why = rebuild(buf, {})
    if ok:
        fail("control 2: rebuild accepted a corrupt directory")
    if bytes(buf) != before:
        fail("control 2: refused rebuild still modified the buffer")
    print("control 2 OK  corrupt entry refused (%s), buffer untouched" % why)
    # Control 3: the OLD fit-only logic on mode B's finals -- the 447
    # minus the 6 that already fit (deficit <= 0) must stay English.
    # Growth, not the harness, is what fills them. Scoped to the 447:
    # six older rows were lengthened past their slots by the round-27
    # uniformity pass and also rely on growth (mode A proves them).
    buf, _e = reconstruct_table(rows)
    grown, _rn, _sn, _td = grown_texts(empty_rows, "profile", rows)
    finals = {}
    for (text_id, _en, ind, _eb) in rows:
        if ind:
            finals[text_id] = ind.encode("utf-8")
    finals.update(grown)
    stayed = fit_only_count(buf, finals, set(r[0] for r in empty_rows))
    if stayed != 441:
        fail("control 3: fit-only left %d in English, want exactly 441 "
             "(the 447 minus the 6 with deficit <= 0)" % stayed)
    print("control 3 OK  fit-only would leave %d of the 447 in English; "
          "the rebuild fills all 447" % stayed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, help="tools/indonesian/indonesian-p40-en.csv")
    ap.add_argument("--empty", required=True,
                    help="work/batch11_remaining_empty.csv")
    a = ap.parse_args()
    rows = read_master_csv(a.csv)
    empty_rows = read_empty(a.empty)
    real_translations = sum(1 for r in rows if r[2])
    print("master CSV: %d rows, %d with Indonesian; empty list: %d ids"
          % (len(rows), real_translations, len(empty_rows)))
    print("reconstruction cross-check: table rebuilds to exactly %d bytes "
          "(measured p40 leaf)" % EXPECTED_LEAF_BYTES)
    print(run_mode("A", rows, empty_rows, real_translations, None))
    print(run_mode("B", rows, empty_rows, real_translations, "profile"))
    print(run_mode("C", rows, empty_rows, real_translations, "worst"))
    print(run_mode("D", rows, empty_rows, real_translations, "real"))
    run_negative_controls(rows, empty_rows)
    print("ALL MODES PASS: in-place repack fits every grown string, "
          "every other string byte-identical, directory order unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
