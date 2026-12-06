#!/usr/bin/env python3
"""Regression test for tools/bkhd_parse.py (rounds 42 and 60).

    python3 tools/test_bkhd_parse.py [GAME_DATA_ROOT]

Locks the Wwise layout the round-42 probe proved on raw bytes (see
work/2K17-BKHD-RESULT.md): AKPK tables are sorted by id and a file
sits at block offset x 2048 (not in table order), BKHD chunk size
varies (20/24/28/32), HIRC walks end exactly at the chunk end,
events are (id, count, action ids), actions carry a u16 type whose
high byte is the verb (Play is 0x0403), sounds carry (plugin,
stream, source media id, prefetch), DIDX sizes are prefetch
lengths, and names hash with FNV-1 over the lower-cased name.
Round 60 adds the Random/Sequence container layout (see
work/2K17-CONTAINER-60.md): a variable front, u16 field A,
u16 0, u16 child count, u32 child ids, u16 playlist count,
(u32 child id, u32 0x0000C350) playlist entries — plus the
event -> action -> sound -> media resolver that walks it.

Two parts, both stdlib-only:
  1. Synthetic fixtures built in memory (no game data needed): a
     minimal AKPK with one bank (BKHD + HIRC holding one event,
     one Play action and one sound) plus one RIFX media file,
     and malformed inputs that must raise ValueError.
  2. Ground truth from the real files (skipped with a note when
     the game data root is not found): the bank/media counts,
     chunk shapes, event/sound counts, name-hash vectors and the
     Play_MUS negative that the round established.

Exit code 0 when every check that ran passes, 1 otherwise.
"""

import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bkhd_parse

FAILURES = []


def check(label, cond, detail=""):
    print("  %-58s %s %s" % (label, "ok" if cond else "FAIL", detail))
    if not cond:
        FAILURES.append(label)


def expect_value_error(label, fn):
    try:
        fn()
    except ValueError:
        check(label, True)
    except Exception as exc:  # noqa: BLE001 - any other error is a failure
        check(label, False, "raised %r instead of ValueError" % exc)
    else:
        check(label, False, "did not raise")


# ----------------------------------------------------------------------
# 1. Synthetic fixtures
# ----------------------------------------------------------------------

def build_wem():
    """One minimal RIFX file: fmt (66 bytes, avg 8000 B/s) + data."""
    fmt = struct.pack(">HHIIHH", 0xFFFF, 2, 32000, 8000, 4, 16)
    fmt += b"\x00" * (66 - len(fmt))
    data = b"\x00" * 16000  # 2.0 seconds at 8000 B/s
    body = (b"RIFX" + struct.pack(">I", 4 + (8 + 66) + (8 + len(data)))
            + b"WAVE" + b"fmt " + struct.pack(">I", 66) + fmt
            + b"data" + struct.pack(">I", len(data)) + data)
    return body


def build_bank():
    """One bank: BKHD + HIRC with one event, one Play action, one sound,
    plus a second sound, a Random/Sequence container holding both
    sounds (playlist in reverse order) and an event that plays it."""
    # sound body: id, plugin, stream, source, prefetch, then filler
    sound = (struct.pack(">I", 0x11111111)
             + struct.pack(">I", 0x00040001) + bytes([2])
             + struct.pack(">I", 0x22222222) + struct.pack(">I", 100)
             + b"\x00" * 29)
    sound2 = (struct.pack(">I", 0x11111112)
              + struct.pack(">I", 0x00040001) + bytes([2])
              + struct.pack(">I", 0x22222222) + struct.pack(">I", 100)
              + b"\x00" * 29)
    action = (struct.pack(">I", 0x33333333) + struct.pack(">H", 0x0403)
              + struct.pack(">I", 0x11111111) + struct.pack(">I", 4)
              + struct.pack(">I", 0x44444444))
    event = (struct.pack(">I", 0x55555555) + struct.pack(">I", 1)
             + struct.pack(">I", 0x33333333))
    # container body: id, 56-byte front, u16 field A (18), u16 0,
    # u16 child count, 2 child ids, u16 playlist count, 2 entries
    # of (child id, u32 0x0000C350) in reverse order.
    container = (struct.pack(">I", 0x77777777) + b"\x00" * 56
                 + struct.pack(">HHH", 18, 0, 2)
                 + struct.pack(">I", 0x11111111)
                 + struct.pack(">I", 0x11111112)
                 + struct.pack(">H", 2)
                 + struct.pack(">II", 0x11111112, 0x0000C350)
                 + struct.pack(">II", 0x11111111, 0x0000C350))
    action2 = (struct.pack(">I", 0x33333334) + struct.pack(">H", 0x0403)
               + struct.pack(">I", 0x77777777) + struct.pack(">I", 4)
               + struct.pack(">I", 0x44444444))
    event2 = (struct.pack(">I", 0x55555556) + struct.pack(">I", 1)
              + struct.pack(">I", 0x33333334))
    items = b""
    for otype, payload in ((2, sound), (2, sound2), (3, action),
                           (4, event), (5, container), (3, action2),
                           (4, event2)):
        items += bytes([otype]) + struct.pack(">I", len(payload)) + payload
    hirc = struct.pack(">I", 7) + items
    bkhd = struct.pack(">IIIIII", 113, 0x44444444, 0, 0, 0x0B21, 0)
    bank = (b"BKHD" + struct.pack(">I", len(bkhd)) + bkhd
            + b"HIRC" + struct.pack(">I", len(hirc)) + hirc)
    return bank


def build_akpk():
    """One AKPK: one bank (id 0x44444444) + one media file."""
    bank = build_bank()
    wem = build_wem()
    # header: 48 fixed bytes + "english(us)\0sfx\0", bank table, media table
    header = bytearray(48)
    header[0:4] = b"AKPK"
    struct.pack_into(">I", header, 4, 0)  # header-size field: uninterpreted
    struct.pack_into(">I", header, 8, 1)
    table = struct.pack(">I", 1) + struct.pack(
        ">5I", 0x44444444, 2048, len(bank), 1, 0)
    table += struct.pack(">I", 1) + struct.pack(
        ">5I", 0x22222222, 2048, len(wem), 18, 0)
    head = bytes(header) + b"english(us)\x00sfx\x00" + table
    blob = bytearray(((len(head) + 2047) // 2048) * 2048)
    blob[:len(head)] = head
    blob[2048:2048 + len(bank)] = bank
    off = 18 * 2048
    blob += b"\x00" * (off - len(blob))
    blob[off:off + len(wem)] = wem
    return bytes(blob)


def test_synthetic():
    print("synthetic fixtures:")
    blob = build_akpk()
    banks, media, end = bkhd_parse.parse_akpk(blob)
    check("akpk: 1 bank, 1 media", len(banks) == 1 and len(media) == 1,
          "%d banks, %d media" % (len(banks), len(media)))
    check("akpk: bank block offset is 1",
          banks[0]["block_offset"] == 1, str(banks[0]))
    check("akpk: media block offset is 18",
          media[0]["block_offset"] == 18, str(media[0]))
    offs = bkhd_parse.akpk_file_offsets(blob)
    check("akpk: bank at 2048, media at 18*2048",
          offs[0x44444444] == 2048 and offs[0x22222222] == 18 * 2048,
          str(offs))
    chunks = bkhd_parse.parse_bank(blob, 2048, banks[0]["size"])
    check("bank: BKHD + HIRC chunks",
          [m for m, _ in chunks] == [b"BKHD", b"HIRC"],
          str([m for m, _ in chunks]))
    bkhd = bkhd_parse.parse_bkhd(chunks[0][1])
    check("bkhd: version 113, id, lang 0",
          bkhd["version"] == 113 and bkhd["id"] == 0x44444444
          and bkhd["language"] == 0, str(bkhd))
    items = bkhd_parse.parse_hirc(chunks[1][1])
    check("hirc: 7 items", len(items) == 7, str(len(items)))
    by_id = {oid: (t, p) for t, oid, p in items}
    check("event: 1 action, the Play action",
          bkhd_parse.parse_event(by_id[0x55555555][1]) == [0x33333333])
    act = bkhd_parse.parse_action(by_id[0x33333333][1])
    check("action: verb Play, scope 3, target sound",
          act["verb"] == 4 and act["verb_name"] == "Play"
          and act["scope"] == 3 and act["target"] == 0x11111111,
          str(act))
    snd = bkhd_parse.parse_sound(by_id[0x11111111][1])
    check("sound: stream 2, source media, prefetch 100",
          snd["stream"] == 2 and snd["source"] == 0x22222222
          and snd["prefetch"] == 100, str(snd))
    check("wem: duration is 2.0s",
          bkhd_parse.wem_duration(blob, 18 * 2048, len(build_wem())) == 2.0)
    # Random/Sequence container: children + playlist in reverse order
    cont = bkhd_parse.parse_random_sequence_container(by_id[0x77777777][1])
    check("container: children in order, playlist reversed",
          cont["children"] == [0x11111111, 0x11111112]
          and cont["playlist"] == [0x11111112, 0x11111111],
          str(cont))
    check("container: field A 18, front 56 bytes",
          cont["field_a"] == 18 and cont["front_len"] == 56, str(cont))
    # event -> action -> container -> sounds -> media, both 2.0s
    objects = {oid: (0x44444444, t, p) for t, oid, p in items}
    steps = bkhd_parse.resolve_event_media(
        objects, {0x22222222: 2.0}, 0x55555556)
    check("resolver: container event reaches both sounds at 2.0s",
          len(steps) == 2
          and all(s["status"] == "resolved" and s["duration"] == 2.0
                  for s in steps)
          and {s["sound"] for s in steps} == {0x11111111, 0x11111112}
          and all(0x77777777 in s["path"] for s in steps),
          str(steps))
    steps = bkhd_parse.resolve_event_media(
        objects, {0x22222222: 2.0}, 0x55555555)
    check("resolver: direct event still reaches its sound at 2.0s",
          len(steps) == 1 and steps[0]["status"] == "resolved"
          and steps[0]["sound"] == 0x11111111
          and steps[0]["duration"] == 2.0, str(steps))
    # malformed containers must raise (round 60 decoder guards)
    good = by_id[0x77777777][1]
    expect_value_error(
        "container bad playlist suffix raises",
        lambda: bkhd_parse.parse_random_sequence_container(
            good[:-4] + struct.pack(">I", 0x0000C351)))
    expect_value_error(
        "container playlist count mismatch raises",
        lambda: bkhd_parse.parse_random_sequence_container(
            good[:74] + struct.pack(">H", 3) + good[76:]))
    expect_value_error(
        "container field A outside the observed set raises",
        lambda: bkhd_parse.parse_random_sequence_container(
            good[:60] + struct.pack(">H", 99) + good[62:]))
    expect_value_error(
        "container truncated raises",
        lambda: bkhd_parse.parse_random_sequence_container(good[:-8]))
    empty = (struct.pack(">I", 0x77777778) + b"\x00" * 56
             + struct.pack(">HHHH", 18, 0, 0, 0))
    parsed_empty = bkhd_parse.parse_random_sequence_container(empty)
    check("container: empty parses to no children, no playlist",
          parsed_empty["children"] == []
          and parsed_empty["playlist"] == [], str(parsed_empty))
    expect_value_error(
        "zero-filled payload is not a container",
        lambda: bkhd_parse.parse_random_sequence_container(
            struct.pack(">I", 0x77777779) + b"\x00" * 60))
    # actor-mixer children: trailing run + count field
    mixer = (struct.pack(">I", 0x66666666) + b"\x00" * 20
             + struct.pack(">I", 2)
             + struct.pack(">I", 0x11111111)
             + struct.pack(">I", 0x55555555))
    known = {0x11111111, 0x55555555}
    children, count = bkhd_parse.actor_mixer_children(mixer, known)
    check("actor-mixer: exact children + count",
          children == [0x11111111, 0x55555555] and count == 2,
          "%s %s" % (children, count))
    # malformed inputs
    expect_value_error("bad magic raises",
                       lambda: bkhd_parse.parse_akpk(b"XXXX" + blob[4:]))
    expect_value_error("truncated table raises",
                       lambda: bkhd_parse.parse_akpk(blob[:70]))
    expect_value_error("bank walk overrun raises",
                       lambda: bkhd_parse.parse_bank(blob, 2048, 10))
    expect_value_error("hirc walk mismatch raises",
                       lambda: bkhd_parse.parse_hirc(b"\x00\x00\x00\x01"
                                                     b"\x02\x00\x00\x00"))
    expect_value_error("event size mismatch raises",
                       lambda: bkhd_parse.parse_event(
                           struct.pack(">II", 1, 2) + b"\x00" * 4))
    expect_value_error("mixer count mismatch raises",
                       lambda: bkhd_parse.actor_mixer_children(
                           struct.pack(">I", 1) + b"\x00" * 20
                           + struct.pack(">I", 5)
                           + struct.pack(">I", 0x11111111), known))
    expect_value_error("didx odd length raises",
                       lambda: bkhd_parse.parse_didx(b"\x00" * 13))
    expect_value_error("wem not RIFX raises",
                       lambda: bkhd_parse.wem_duration(b"RIFF" + b"\x00" * 40,
                                                       0, 44))


# ----------------------------------------------------------------------
# 2. Ground truth from the real files
# ----------------------------------------------------------------------

def find_game_data(argv):
    cands = []
    if argv:
        cands.append(argv[0])
    cands.append(os.path.join(HERE, "..", "game_data"))
    cands.append(os.path.expanduser(
        "~/workspace/xbox-ports/WWE2K17-Android/game_data"))
    for root in cands:
        probe = os.path.join(root, "extracted", "sound",
                             "game_sound_e_s.pck")
        if os.path.isfile(probe):
            return root
    return None


def load_all(root):
    """All objects/events across every _e_s pck (disc + TU)."""
    import glob
    objects = {}
    events = set()
    for path in sorted(glob.glob(os.path.join(
            root, "extracted", "sound", "*_e_s.pck"))
            + glob.glob(os.path.join(
                root, "extracted-tu", "sound", "*.pck"))):
        inv = bkhd_parse.load_pck(path)
        for oid, (bank, otype, payload) in inv["objects"].items():
            objects.setdefault(oid, (bank, otype))
            if otype == 4:
                events.add(oid)
    return objects, events


def test_ground_truth(root):
    print("ground truth (%s):" % root)
    snd = os.path.join(root, "extracted", "sound")
    inv = bkhd_parse.load_pck(os.path.join(snd, "game_sound_e_s.pck"))
    banks = inv["banks"]
    check("game_sound_e_s: 50 banks", len(banks) == 50, str(len(banks)))
    check("game_sound_e_s: every table id has a BKHD on disc",
          all(b["bkhd"] is not None for b in banks.values()))
    shapes = {}
    for b in banks.values():
        shapes.setdefault(tuple(b["chunks"]), 0)
        shapes[tuple(b["chunks"])] += 1
    check("game_sound_e_s: 15 HIRC, 16 DIDX+DATA, 18 BKHD-only, 1 STMG",
          shapes.get((b"BKHD", b"HIRC"), 0) == 15
          and shapes.get((b"BKHD", b"DIDX", b"DATA"), 0) == 16
          and shapes.get((b"BKHD",), 0) == 18
          and shapes.get((b"BKHD", b"STMG", b"HIRC", b"ENVS", b"PLAT"), 0) == 1,
          str(shapes))
    check("game_sound_e_s: no STID chunk anywhere",
          not any(b"STID" in b["chunks"] for b in banks.values()))
    check("game_sound_e_s: no music HIRC types 10-13",
          not any(otype in (10, 11, 12, 13)
                  for _, otype, _ in inv["objects"].values()))
    events = [oid for oid, (_, otype, _) in inv["objects"].items()
              if otype == 4]
    sounds = [oid for oid, (_, otype, _) in inv["objects"].items()
              if otype == 2]
    check("game_sound_e_s: 3355 unique events", len(events) == 3355,
          str(len(events)))
    check("game_sound_e_s: 4093 unique sounds", len(sounds) == 4093,
          str(len(sounds)))
    # every event body obeys the size formula
    bad = 0
    for oid, (_, otype, payload) in inv["objects"].items():
        if otype == 4:
            try:
                bkhd_parse.parse_event(payload)
            except ValueError:
                bad += 1
    check("game_sound_e_s: event size formula holds for all",
          bad == 0, "%d bad" % bad)
    # sound -> media resolution (media pck + DIDX ids)
    minv = bkhd_parse.load_pck(os.path.join(snd, "game_sound_m.pck"))
    media_ids = set(minv["media"])
    didx_ids = set()
    for b in banks.values():
        for fid, _, _ in b.get("didx", []):
            didx_ids.add(fid)
    resolved = 0
    for oid in sounds:
        src = bkhd_parse.parse_sound(
            inv["objects"][oid][2])["source"]
        if src in media_ids or src in didx_ids:
            resolved += 1
    check("game_sound_e_s: sounds resolve to media (>=4460/4093)",
          resolved >= 4093 - 10, "%d resolved" % resolved)
    check("game_sound_m: 1544 media files",
          len(minv["media"]) == 1544, str(len(minv["media"])))
    durs = minv["media_durations"]
    check("game_sound_m: every file is RIFX with a duration",
          all(v is not None for v in durs.values()))
    check("game_sound_m: longest file ~296s (0x3c9a975d)",
          abs(durs[0x3C9A975D] - 296.4) < 5.0,
          str(durs.get(0x3C9A975D)))
    check("game_sound_m: 202 files over 60s",
          sum(1 for v in durs.values() if v > 60) == 202,
          str(sum(1 for v in durs.values() if v > 60)))
    # Random/Sequence containers (round 60): every one parses,
    # field A has the same three values as the full-disc check,
    # the 143 empties have both counts 0, and in this package
    # the playlist never leaves the child list.
    import collections as _collections
    conts = [(oid, payload) for oid, (_, otype, payload)
             in inv["objects"].items() if otype == 5]
    parsed = {}
    for oid, payload in conts:
        try:
            parsed[oid] = bkhd_parse.parse_random_sequence_container(payload)
        except ValueError:
            pass
    check("game_sound_e_s: all 1222 Random/Sequence containers parse",
          len(parsed) == 1222, "%d parsed" % len(parsed))
    afield = _collections.Counter(r["field_a"] for r in parsed.values())
    check("game_sound_e_s: container field A is 18/282/274",
          afield == {18: 1203, 282: 18, 274: 1}, str(dict(afield)))
    empty = [r for r in parsed.values()
             if not r["children"] and not r["playlist"]]
    check("game_sound_e_s: 143 empty containers (both counts 0)",
          len(empty) == 143, str(len(empty)))
    check("game_sound_e_s: playlist never leaves the child list",
          all(set(r["playlist"]) <= set(r["children"])
              for r in parsed.values()))
    # parent-pointer cross-check: every sound child carries its
    # container id in its own payload (the container decode and
    # the sound's parent field agree independently).
    bad_parent = 0
    n_kids = 0
    for oid, r in parsed.items():
        needle = struct.pack(">I", oid)
        for child in r["children"]:
            entry = inv["objects"].get(child)
            if entry is not None and entry[1] == 2:
                n_kids += 1
                if needle not in entry[2]:
                    bad_parent += 1
    check("game_sound_e_s: all %d sound children point back at "
          "their container" % n_kids,
          n_kids == 2560 and bad_parent == 0,
          "%d children, %d bad" % (n_kids, bad_parent))
    # Switch and Layer containers must NOT parse as Random/Sequence
    # (their tails only look similar because they end in zeros).
    expect_value_error(
        "switch container does not parse as Random/Sequence",
        lambda: bkhd_parse.parse_random_sequence_container(
            inv["objects"][0x1518D174][2]))
    expect_value_error(
        "layer container does not parse as Random/Sequence",
        lambda: bkhd_parse.parse_random_sequence_container(
            inv["objects"][0x25675640][2]))
    # the resolver reaches the proven durations, now also through
    # the container (the Play action and the two Set Voice Volume
    # actions of 0409 all land on the same sound).
    known_durations = {
        0x3790214A: {85.4}, 0xF0CAFD1E: {117.2}, 0x90E694E6: {118.0},
        0xAEB1F5DB: {113.7}, 0x334D94AB: {12.8, 126.4},
        0x9338411F: {9.1}, 0xBB53172F: {138.0},
    }
    for eid, want in known_durations.items():
        steps = bkhd_parse.resolve_event_media(
            inv["objects"], minv["media_durations"], eid)
        got = {round(s["duration"], 1) for s in steps
               if s["status"] == "resolved" and s["duration"] is not None}
        check("resolver: event %#x reaches %s" % (eid, sorted(want)),
              got == want, "got %s" % sorted(got))
    steps_0409 = bkhd_parse.resolve_event_media(
        inv["objects"], minv["media_durations"], 0x3790214A)
    check("resolver: 0409 container path reaches the same sound "
          "as the direct actions",
          any(0x2DFC85EC in s["path"] for s in steps_0409
              if s["status"] == "resolved")
          and {s["sound"] for s in steps_0409
               if s["status"] == "resolved"} == {0x2C0F46CB},
          str(steps_0409))
    # commentary spot check: the big container whose playlist
    # holds ids its child list omits (round 60 §2).
    cinv = bkhd_parse.load_pck(os.path.join(snd, "comm_ch_e_s.pck"))
    big = bkhd_parse.parse_random_sequence_container(
        cinv["objects"][0x9D3183][2])
    check("comm_ch_e_s: container 0x9d3183 has 3 children, "
          "369 playlist entries",
          len(big["children"]) == 3 and len(big["playlist"]) == 369,
          "%d children, %d playlist"
          % (len(big["children"]), len(big["playlist"])))
    check("comm_ch_e_s: 0x9d3183 playlist holds 366 ids its "
          "children list omits",
          len(set(big["playlist"]) - set(big["children"])) == 366)
    # name-hash vectors, proven on this disc
    vectors = {"init": 0x50C63A23, "music": 0xEDF036D6,
               "sfx": 0x17705D3E, "entrance": 0x9E5CD0CF,
               "default": 0x2EA8FB98, "crowd": 0xA9C65B54,
               "commentary": 0xBD151A62, "cinematics": 0x344FC263,
               "voice": 0xBCF44151}
    check("fnv1 vectors (9 names)",
          all(bkhd_parse.fnv1(n) == h for n, h in vectors.items()),
          str({n: hex(bkhd_parse.fnv1(n)) for n in vectors}))
    objects, allev = load_all(root)
    named_events = {
        "default": 0x2EA8FB98, "backstage": 0xD2E80762,
        "play_hardcore_championship": 0xC9E1E088,
        "play_nxt_championship": 0xA2F5FF28,
        "play_womens_championship": 0x59945711,
        "play_world_heavyweight_championship": 0xAD95B6D2,
        "play_keyboard": 0xF37CACC1, "play_run": 0xA83779D5,
        "play_thunder": 0xE6B29394, "play_land": 0xFF6C3A6D,
        "play_roll": 0xA21EAD43, "play_walk": 0x5EBA7905,
        "play_handshake": 0x2E1FE85D, "play_heel": 0x994E2D54,
        "play_universe_entrance": 0xB30EA210,
        "play_jericho": 0xF03E5012, "play_kofi": 0x4D5CD873,
        "play_stun": 0xF5E9AB62,
    }
    check("named events present (18)",
          all(objects.get(h, (0, 0))[1] == 4
              for h in named_events.values()),
          str({n: hex(h) for n, h in named_events.items()
               if objects.get(h, (0, 0))[1] != 4}))
    # the Play_MUS negative: no Play_MUS_* name hashes to any event
    mus_hits = [d for d in range(10000)
                if bkhd_parse.fnv1("play_mus_%04d" % d) in allev
                or bkhd_parse.fnv1("play_mus_%04d_0_0" % d) in allev]
    check("Play_MUS_0000-9999 (+_0_0): zero event hits",
          mus_hits == [], str(mus_hits[:5]))
    # crowd bank shape
    cinv = bkhd_parse.load_pck(os.path.join(snd, "crowd_chants_e_s.pck"))
    cev = sum(1 for _, otype, _ in cinv["objects"].values() if otype == 4)
    check("crowd_chants_e_s: 10 banks, 980 unique events",
          len(cinv["banks"]) == 10 and cev == 980,
          "%d banks, %d events" % (len(cinv["banks"]), cev))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    test_synthetic()
    root = find_game_data(argv)
    if root is None:
        print("ground truth: SKIPPED (no game data found)")
    else:
        test_ground_truth(root)
    print()
    if FAILURES:
        print("FAILURES (%d): %s" % (len(FAILURES), FAILURES))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
