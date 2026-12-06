#!/usr/bin/env python3
"""Parse an Audiokinetic Wwise package (.pck) the way WWE 2K17 stores it.

    python3 tools/bkhd_parse.py SOUND.pck [--events] [--hash NAME ...]
    python3 tools/bkhd_parse.py SOUND.pck --media

- The input is read-only; nothing is written except stdout.
- `--events` lists every event id in the package; `--hash NAME`
  prints the Wwise name hash of each NAME (FNV-1, lower-cased) and
  whether it matches an object in the package.
- `--media` lists the media files (WEM) with their durations.

Written fresh in Python for the WWE 2K17 Android port. Every layout
below was re-checked against the game's own files before it was
trusted (see work/2K17-BKHD-RESULT.md); nothing is copied from a
generic Wwise description without a byte check on this disc.

Container layout (big-endian, verified on game_sound_e_s.pck):

AKPK package: magic ``AKPK``, then 8 big-endian u32s, then two
NUL-terminated strings (language, e.g. ``english(us)``, and a
category, e.g. ``sfx``), then a bank table (u32 count, then 20-byte
entries: file id, block size 2048, file size, block offset in
2048-byte blocks, language flag) and a media table of the same
shape. A file's data sits at block offset x block size; files do
not follow in table order (the table is sorted by id), so the
offset must be read, not accumulated. The u32 at +0x04 (1068
for game_sound_e_s.pck, 30948 for game_sound_m.pck) is not
interpreted: it equals the table end exactly for the bank package
but is 4 short of it for the media package, so no claim is made
about what it means.

Bank: a run of chunks (4-byte magic + big-endian u32 size + body).
``BKHD`` opens the bank: chunk size 20/24/28/32 (it varies), then
u32 version 113 (Wwise 2015.1), u32 bank id, u32 language id
(0 = SFX, no language; 12 = the language-specific banks), then
trailing words that are constant across all 50 banks in
game_sound_e_s.pck (0, 0x0B21, 0, ...) and are not interpreted.
The chunks after BKHD are ``HIRC`` (object hierarchy), ``DIDX`` +
``DATA`` (embedded media with a prefetch index), or, in the Init
bank only, ``STMG`` + ``HIRC`` + ``ENVS`` + ``PLAT``. No bank in
any package on this disc carries an ``STID`` chunk: there is no
name table anywhere, so every name below is a hash.

HIRC: u32 object count, then objects of ``u8 type, u32 size, body``.
Object types for bank version 113 (wwiser's table, checked against
the bytes: the types present here are 1-9, 14, 15, 18-20, and no
10-13 music object appears in any package): 1 State, 2 Sound,
3 Action, 4 Event, 5 Random/Sequence container, 6 Switch
container, 7 Actor-Mixer, 8 Bus, 9 Layer container, 10 Music
segment, 11 Music track, 12 Music switch container, 13 Music
random/sequence container, 14 Attenuation, 15 Dialogue event,
18 FxShareSet, 19 FxCustom, 20 Auxiliary bus.

Event body: u32 id, u32 action count, then that many u32 action
ids. (Verified: the size formula holds for all 3,564 event items
in game_sound_e_s.pck, zero mismatches.)

Action body: u32 id, u16 type (big-endian: high byte is the verb,
low byte the scope — Play is 0x0403, Stop 0x01xx, Set Bus Volume
0x0C02, Set Switch 0x1901, Enable/Disable Bypass 0x1A02, Seek
0x1E03), u32 target object id, then parameters and a trailing
bank id. The tail is not fully decoded: in the common 18-byte
form the u32 after the target is always 4 and the last u32 is
the owning bank id (3,495 of 3,505); longer forms carry extra
parameters. Only id, verb/scope and target are used here.

Sound body: u32 id, u32 plugin id (0x00040001 for ordinary
sounds; 0x00650002 for two plugin sounds with no media),
u8 stream type (0 = embedded, 2 = streamed), u32 source media
id, u32 prefetch size, then volume/pitch/bus fields that are not
decoded here. The source id resolves to a media file id in a
``*_m.pck`` table or a ``DIDX`` entry (checked: 4,467 of 4,477
sound items in game_sound_e_s.pck resolve; the 10 that do not
are the two plugin sounds plus 8 streamed sounds whose prefetch
bank lives in another package).

Random/Sequence container body (type 5, round 60): after a
variable-length front (node base + container settings) come
u16 field A (18 in 1,203 of 1,222 containers in
game_sound_e_s.pck, 282 in 18, 274 in 1; its meaning is not
proven), u16 0, u16 child count, that many u32 child ids,
then u16 playlist count and that many (u32 child id, u32
0x0000C350) playlist entries. The playlist is the play
order: it usually lists the children in a different order
and may repeat a child, and in commentary banks it holds
ids the child list omits (366 in one container) — the
parent pointer proves those are children of the container
all the same, so the resolver walks the union of both lists.
Empty containers have both counts 0. Verified on every
type-5 object in all 12 packages (24,796 of 24,796 parse).
Switch (6) and Layer (9) containers do not share this layout
and are still not decoded (see work/2K17-CONTAINER-60.md).

DIDX: 12-byte entries (u32 file id, u32 offset into DATA, u32
prefetch size). The size is the prefetch length, not the full
file: for 1,125 of 2,625 entries it is smaller than the file the
RIFX header declares, and the RIFX-declared size always matches
the ``*_m.pck`` table entry for the same id.

WEM media: big-endian RIFF (``RIFX`` + ``WAVE`` + ``fmt `` +
optional ``smpl``/``cue ``/``LIST`` + ``data``). The fmt chunk
is 66 bytes, ``WAVE_FORMAT_EXTENSIBLE`` (0xFFFF). Duration is
``data size / avg bytes per second`` from the file's own fmt
chunk. A Sound's media duration is what separates a song
(minutes) from a stinger or a line (seconds).

Names: Wwise stores names as 32-bit hashes, FNV-1 over the
lower-cased name (offset basis 2166136261, prime 16777619,
multiply then xor). Proven on this disc, not assumed: the hash
of ``init`` is the Init bank id, and ``sfx``, ``music``,
``crowd``, ``commentary``, ``entrance``, ``cinematics``,
``voice``, ``crowd chants``, ``entrance_base``, ``pyro``,
``system`` and ``weapons`` are the Bus objects of the Init bank
(see work/2K17-BKHD-RESULT.md for the full list and the
chance-collision analysis).
"""

import argparse
import struct
import sys

# HIRC object types for bank version 113 (see the module docstring).
HIRC_TYPES = {
    1: "State", 2: "Sound", 3: "Action", 4: "Event",
    5: "Random/Sequence", 6: "Switch", 7: "Actor-Mixer", 8: "Bus",
    9: "Layer", 10: "Music segment", 11: "Music track",
    12: "Music switch", 13: "Music random/sequence",
    14: "Attenuation", 15: "Dialogue event", 16: "FeedbackBus",
    17: "FeedbackNode", 18: "FxShareSet", 19: "FxCustom",
    20: "Auxiliary bus",
}

# Action verbs (high byte of the u16 action type).
ACTION_VERBS = {
    1: "Stop", 2: "Pause", 3: "Resume", 4: "Play", 5: "Trigger",
    6: "Mute", 7: "UnMute", 8: "Set Voice Pitch",
    9: "Reset Voice Pitch", 10: "Set Voice Volume",
    11: "Reset Voice Volume", 12: "Set Bus Volume",
    13: "Reset Bus Volume", 14: "Set Voice Low-pass Filter",
    15: "Reset Voice Low-pass Filter", 16: "Enable State",
    17: "Disable State", 18: "Set State", 19: "Set Game Parameter",
    20: "Reset Game Parameter", 25: "Set Switch",
    26: "Enable/Disable Bypass", 27: "Reset Bypass Effect",
    28: "Break", 30: "Seek",
}


def fnv1(name):
    """Wwise name hash: 32-bit FNV-1 over the lower-cased name."""
    h = 2166136261
    for ch in name.lower().encode("ascii", "ignore"):
        h = ((h * 16777619) & 0xFFFFFFFF) ^ ch
    return h


def _u32be(data, off):
    return struct.unpack_from(">I", data, off)[0]


def _read_cstr(data, off):
    end = data.index(b"\x00", off)
    return data[off:end].decode("latin1"), end + 1


def parse_akpk(data):
    """Parse an AKPK package header.

    Returns (banks, media, table_end) where banks and media are
    lists of dicts with keys id, block_size, size, block_offset,
    lang_flag. Raises ValueError on a bad header.
    """
    if len(data) < 64 or data[:4] != b"AKPK":
        raise ValueError("not an AKPK package (bad magic)")
    off = 48
    try:
        language, off = _read_cstr(data, off)
        category, off = _read_cstr(data, off)
    except ValueError:
        raise ValueError("AKPK header strings are not NUL-terminated")
    if off + 4 > len(data):
        raise ValueError("AKPK header ends before the bank table")
    count = _u32be(data, off)
    off += 4
    banks = []
    for _ in range(count):
        if off + 20 > len(data):
            raise ValueError("AKPK bank table overruns the file")
        fid, blk, size, boff, lang = struct.unpack_from(">5I", data, off)
        off += 20
        banks.append({"id": fid, "block_size": blk, "size": size,
                      "block_offset": boff, "lang_flag": lang})
    if off + 4 > len(data):
        raise ValueError("AKPK header ends before the media table")
    count = _u32be(data, off)
    off += 4
    media = []
    for _ in range(count):
        if off + 20 > len(data):
            raise ValueError("AKPK media table overruns the file")
        fid, blk, size, boff, lang = struct.unpack_from(">5I", data, off)
        off += 20
        media.append({"id": fid, "block_size": blk, "size": size,
                      "block_offset": boff, "lang_flag": lang})
    return banks, media, off


def akpk_file_offsets(data):
    """Map each table entry id to its file-data offset in the package.

    The offset is the entry's block offset times its block size
    (2048 everywhere on this disc). Files do not follow in table
    order — the table is sorted by id — so offsets are read from
    the table, never accumulated.
    """
    banks, media, _ = parse_akpk(data)
    out = {}
    for entry in banks + media:
        out[entry["id"]] = entry["block_offset"] * entry["block_size"]
    return out


def parse_bank(data, offset, size):
    """Walk one bank's chunks. Returns a list of (magic, body).

    The walk must end exactly at offset + size, else ValueError.
    """
    if offset + size > len(data):
        raise ValueError("bank overruns the package")
    if data[offset:offset + 4] != b"BKHD":
        raise ValueError("bank does not start with BKHD at %#x" % offset)
    chunks = []
    pos = offset
    end = offset + size
    while pos + 8 <= end:
        magic = data[pos:pos + 4]
        csize = _u32be(data, pos + 4)
        if csize == 0 or pos + 8 + csize > end:
            raise ValueError(
                "bad chunk %r size %d at %#x" % (magic, csize, pos))
        chunks.append((magic, data[pos + 8:pos + 8 + csize]))
        pos += 8 + csize
    if pos != end:
        raise ValueError(
            "bank chunk walk ends at %#x, bank ends at %#x" % (pos, end))
    return chunks


def parse_bkhd(body):
    """Parse a BKHD chunk body. The trailing words are returned raw
    and not interpreted (constant across this disc's banks)."""
    if len(body) < 16:
        raise ValueError("BKHD body too short (%d bytes)" % len(body))
    version, bank_id, language = struct.unpack_from(">III", body, 0)
    return {"version": version, "id": bank_id, "language": language,
            "rest": body[12:]}


def parse_hirc(body):
    """Parse a HIRC chunk body. Returns a list of (type, id, payload).

    The item walk must end exactly at the body end, else ValueError.
    """
    if len(body) < 4:
        raise ValueError("HIRC body too short (%d bytes)" % len(body))
    count = _u32be(body, 0)
    items = []
    pos = 4
    for _ in range(count):
        if pos + 5 > len(body):
            raise ValueError("HIRC item overruns the chunk")
        otype = body[pos]
        size = _u32be(body, pos + 1)
        if pos + 5 + size > len(body):
            raise ValueError("HIRC item overruns the chunk")
        payload = body[pos + 5:pos + 5 + size]
        if len(payload) < 4:
            raise ValueError("HIRC item has no id")
        items.append((otype, _u32be(payload, 0), payload))
        pos += 5 + size
    if pos != len(body):
        raise ValueError(
            "HIRC item walk ends at %d, chunk is %d bytes"
            % (pos, len(body)))
    return items


def parse_event(payload):
    """Event body: id, action count, action ids."""
    if len(payload) < 8:
        raise ValueError("event body too short (%d bytes)" % len(payload))
    count = _u32be(payload, 4)
    if len(payload) != 8 + 4 * count:
        raise ValueError(
            "event body is %d bytes for %d actions" % (len(payload), count))
    return [_u32be(payload, 8 + 4 * i) for i in range(count)]


def parse_action(payload):
    """Action body: id, u16 type (verb, scope), target id, raw tail."""
    if len(payload) < 10:
        raise ValueError("action body too short (%d bytes)" % len(payload))
    atype = struct.unpack_from(">H", payload, 4)[0]
    return {"id": _u32be(payload, 0), "verb": atype >> 8,
            "verb_name": ACTION_VERBS.get(atype >> 8, "verb %#x" % (atype >> 8)),
            "scope": atype & 0xFF,
            "target": _u32be(payload, 6), "tail": payload[10:]}


def parse_sound(payload):
    """Sound body: id, plugin id, stream type, source id, prefetch."""
    if len(payload) < 17:
        raise ValueError("sound body too short (%d bytes)" % len(payload))
    return {"id": _u32be(payload, 0),
            "plugin": _u32be(payload, 4), "stream": payload[8],
            "source": _u32be(payload, 9),
            "prefetch": _u32be(payload, 13)}


def actor_mixer_children(payload, known_ids):
    """Actor-Mixer children: the exact trailing run of known ids.

    The u32 just before the run must equal the run length; returns
    ([child ids], count field) and raises ValueError otherwise.
    A mixer with no children returns ([], None).
    """
    size = len(payload)
    pos = size - 4
    run = 0
    while pos >= 4 and _u32be(payload, pos) in known_ids:
        run += 1
        pos -= 4
    if run == 0:
        return [], None
    count = _u32be(payload, pos)
    if count != run:
        raise ValueError(
            "actor-mixer child count %d != trailing run %d" % (count, run))
    children = [_u32be(payload, size - 4 * (i + 1)) for i in range(run)]
    return children[::-1], count


# Random/Sequence container (HIRC type 5) tail layout, round 60.
# Every playlist entry ends with this constant word; its meaning
# is not proven, but it is 0x0000C350 in every playlist entry of
# every type-5 object in all 12 packages on this disc.
CONTAINER_PLAYLIST_SUFFIX = 0x0000C350
# Values seen for the u16 just before the child count (field A):
# 18 in all but 19 containers in game_sound_e_s.pck, 282 in 18,
# 274 in 1. The field's meaning is not proven; the decoder only
# uses it to pin down where the child list starts.
CONTAINER_FIELD_A_VALUES = (18, 274, 282)


def _u16be(data, off):
    return struct.unpack_from(">H", data, off)[0]


def parse_random_sequence_container(payload):
    """Parse a Random/Sequence container body (HIRC type 5).

    Layout (big-endian), verified on every type-5 object in all
    12 packages on this disc (24,796 of 24,796 parse):

        FRONT (variable length: node base + container settings)
        u16 field A (18, 274 or 282 on this disc)
        u16 0
        u16 child count, then that many u32 child ids
        u16 playlist count, then that many
            (u32 child id, u32 0x0000C350) playlist entries

    Returns {"children": [...], "playlist": [...],
    "field_a": int, "front_len": int} where front_len is the
    number of payload bytes before field A (after the 4-byte
    object id). The playlist is the play order: it usually
    lists the children in a different order and may repeat a
    child, and in commentary banks it holds ids the child
    list omits — the resolver walks the union of both lists.
    Empty containers have both counts 0.

    The parse is structural: it checks the playlist suffix,
    both counts, and the field A / zero pair that brackets
    the child count, so it never depends on whether a child
    id happens to be loaded. A child id the extract does not
    hold is still returned, never a reason to fail.
    Raises ValueError when the tail does not match the layout.
    """
    size = len(payload)
    if size < 12:
        raise ValueError("container body too short (%d bytes)" % size)
    # Playlist: a run of 8-byte entries at the very end, each
    # ending with the constant suffix word. The suffix alone
    # delimits the run; the count field below confirms it.
    count = 0
    while size - 8 * (count + 1) >= 4:
        off = size - 8 * (count + 1)
        if _u32be(payload, off + 4) != CONTAINER_PLAYLIST_SUFFIX:
            break
        count += 1
    plist_pos = size - 8 * count - 2
    if plist_pos < 4:
        raise ValueError("container has no room for a playlist count")
    if _u16be(payload, plist_pos) != count:
        raise ValueError(
            "container playlist count %d != %d entries"
            % (_u16be(payload, plist_pos), count))
    # Children: the list ends where the playlist count starts.
    # The child count field sits 2 + 4 * n bytes before that;
    # the (field A, zero) pair in front of it pins n down to
    # exactly one value, which the loop below requires.
    matches = []
    for n in range((plist_pos - 6) // 4 + 1):
        count_pos = plist_pos - 2 - 4 * n
        if count_pos < 4:
            continue
        if _u16be(payload, count_pos) != n:
            continue
        if _u16be(payload, count_pos - 2) != 0:
            continue
        if _u16be(payload, count_pos - 4) not in CONTAINER_FIELD_A_VALUES:
            continue
        matches.append(n)
    if len(matches) != 1:
        raise ValueError(
            "container child count candidates %s (expected exactly one)"
            % (matches,))
    n_children = matches[0]
    count_pos = plist_pos - 2 - 4 * n_children
    children = [_u32be(payload, count_pos + 2 + 4 * i)
                for i in range(n_children)]
    playlist = [_u32be(payload, size - 8 * (count - i))
                for i in range(count)]
    return {"children": children, "playlist": playlist,
            "field_a": _u16be(payload, count_pos - 4),
            "front_len": count_pos - 8}


def _resolve_target(objects, media_durations, target_id, path, seen,
                    max_depth):
    """Walk one action target to the media it can play.

    Returns (resolved, unresolved). A resolved item is a dict
    with keys sound, media, duration (seconds or None when the
    media file is not in a loaded *_m.pck table) and path (the
    object ids from the event down to the sound, action id
    included). An unresolved item is a dict with keys target
    and reason. Sounds resolve directly; Actor-Mixer children
    and Random/Sequence children (playlist order first, then
    any child the playlist omits) recurse; nested containers
    recurse too, cycle-safe through `seen`. Switch and Layer
    containers are reported unresolved — their child lists are
    not decoded — as are missing targets and bad containers.
    """
    resolved = []
    unresolved = []
    if len(path) > max_depth:
        return resolved, [{"target": target_id,
                           "reason": "chain too deep",
                           "path": path}]
    entry = objects.get(target_id)
    if entry is None:
        return resolved, [{"target": target_id,
                           "reason": "target %#x missing "
                           "(bank not in this extract?)" % target_id,
                           "path": path}]
    _, otype, payload = entry
    if otype == 2:
        try:
            sound = parse_sound(payload)
        except ValueError as exc:
            return resolved, [{"target": target_id,
                               "reason": "sound body: %s" % exc,
                               "path": path}]
        return [{"sound": target_id, "media": sound["source"],
                 "duration": media_durations.get(sound["source"]),
                 "path": path}], []
    if otype == 7:
        try:
            children, _ = actor_mixer_children(payload, set(objects))
        except ValueError as exc:
            return resolved, [{"target": target_id,
                               "reason": "mixer children: %s" % exc,
                               "path": path}]
        for child in children:
            sub, unsub = _resolve_target(
                objects, media_durations, child, path + [child],
                seen, max_depth)
            resolved += sub
            unresolved += unsub
        return resolved, unresolved
    if otype == 5:
        if target_id in seen:
            return resolved, [{"target": target_id,
                               "reason": "container cycle at %#x"
                               % target_id,
                               "path": path}]
        try:
            container = parse_random_sequence_container(payload)
        except ValueError as exc:
            return resolved, [{"target": target_id,
                               "reason": "container child list: %s" % exc,
                               "path": path}]
        order = list(dict.fromkeys(
            container["playlist"] + container["children"]))
        if not order:
            return resolved, [{"target": target_id,
                               "reason": "empty container (no children)",
                               "path": path}]
        for child in order:
            sub, unsub = _resolve_target(
                objects, media_durations, child, path + [child],
                seen | {target_id}, max_depth)
            resolved += sub
            unresolved += unsub
        return resolved, unresolved
    if otype in (6, 9):
        return resolved, [{"target": target_id,
                           "reason": "unresolved %s container "
                           "(child list not decoded)"
                           % HIRC_TYPES.get(otype, "?"),
                           "path": path}]
    return resolved, [{"target": target_id,
                       "reason": "type %d (%s), not followed"
                       % (otype, HIRC_TYPES.get(otype, "?")),
                       "path": path}]


def resolve_event_media(objects, media_durations, event_id,
                        max_depth=6):
    """Walk one event to every media file it can play.

    `objects` is the load_pck shape {id: (bank, type, payload)};
    `media_durations` maps media id to seconds (or None).
    Returns a list of dicts, one per action branch that reaches
    a sound plus one per branch that stops short, each with
    keys action, verb, target, status ("resolved" or
    "unresolved"), sound, media, duration, path and reason
    (reason is "" for resolved branches). Every action of the
    event is followed, whatever its verb — a Set Voice Volume
    action names its sound directly, a Play action reaches it
    through a container, and both count as the event reaching
    that media (the round-58 sweep already treated them the
    same way). A container that plays one sound reaches it
    once per action that names it; the same sound reached
    through several actions is listed once per path, so the
    container path and the direct path can be compared.
    """
    steps = []
    entry = objects.get(event_id)
    if entry is None:
        return [{"action": None, "verb": None, "target": event_id,
                 "status": "unresolved", "sound": None, "media": None,
                 "duration": None, "path": [event_id],
                 "reason": "event %#x not in any loaded package"
                 % event_id}]
    try:
        actions = parse_event(entry[2])
    except ValueError as exc:
        return [{"action": None, "verb": None, "target": event_id,
                 "status": "unresolved", "sound": None, "media": None,
                 "duration": None, "path": [event_id],
                 "reason": "event body: %s" % exc}]
    for aid in actions:
        aentry = objects.get(aid)
        if aentry is None:
            steps.append({"action": aid, "verb": None, "target": aid,
                          "status": "unresolved", "sound": None,
                          "media": None, "duration": None,
                          "path": [event_id, aid],
                          "reason": "action %#x missing object" % aid})
            continue
        if aentry[1] != 3:
            steps.append({"action": aid, "verb": None, "target": aid,
                          "status": "unresolved", "sound": None,
                          "media": None, "duration": None,
                          "path": [event_id, aid],
                          "reason": "type %d, not an action" % aentry[1]})
            continue
        try:
            action = parse_action(aentry[2])
        except ValueError as exc:
            steps.append({"action": aid, "verb": None, "target": aid,
                          "status": "unresolved", "sound": None,
                          "media": None, "duration": None,
                          "path": [event_id, aid],
                          "reason": "action body: %s" % exc})
            continue
        target = action["target"]
        resolved, unresolved = _resolve_target(
            objects, media_durations, target,
            [event_id, aid, target], set(), max_depth)
        for item in resolved:
            steps.append({"action": aid, "verb": action["verb_name"],
                          "target": target, "status": "resolved",
                          "sound": item["sound"], "media": item["media"],
                          "duration": item["duration"],
                          "path": item["path"], "reason": ""})
        for item in unresolved:
            steps.append({"action": aid, "verb": action["verb_name"],
                          "target": target, "status": "unresolved",
                          "sound": None, "media": None, "duration": None,
                          "path": item["path"],
                          "reason": item["reason"]})
    return steps


def parse_didx(body):
    """DIDX body: 12-byte entries (file id, DATA offset, prefetch)."""
    if len(body) % 12:
        raise ValueError("DIDX body is %d bytes, not a multiple of 12"
                         % len(body))
    return [struct.unpack_from(">3I", body, i)
            for i in range(0, len(body), 12)]


def wem_duration(data, offset, size):
    """Duration in seconds of one RIFX/WAVE file, from its own fmt
    chunk (data size / avg bytes per second). Returns None when the
    file has no data chunk or a zero average rate."""
    if data[offset:offset + 4] != b"RIFX":
        raise ValueError("media file at %#x is not RIFX" % offset)
    pos = offset + 12
    avg = None
    data_size = None
    while pos + 8 <= offset + size:
        magic = data[pos:pos + 4]
        csize = _u32be(data, pos + 4)
        if magic == b"fmt ":
            if csize < 12:
                raise ValueError("fmt chunk too short (%d)" % csize)
            avg = _u32be(data, pos + 8 + 8)
        elif magic == b"data":
            data_size = csize
            break
        pos += 8 + csize
    if avg is None or data_size is None or avg == 0:
        return None
    return data_size / avg


def load_pck(path):
    """Full inventory of one .pck file (read-only).

    Returns a dict: banks (id -> bank dict), objects (id -> (bank,
    type, payload)), media (id -> size), media_offsets (id ->
    offset), media_durations (id -> seconds or None).
    """
    with open(path, "rb") as f:
        data = f.read()
    banks, media, _ = parse_akpk(data)
    offsets = akpk_file_offsets(data)
    bank_by_id = {b["id"]: b for b in banks}
    objects = {}
    for bank in banks:
        off = offsets[bank["id"]]
        chunks = parse_bank(data, off, bank["size"])
        bkhd = parse_bkhd(chunks[0][1]) if chunks else None
        bank["bkhd"] = bkhd
        bank["chunks"] = [m for m, _ in chunks]
        for magic, body in chunks:
            if magic == b"HIRC":
                for otype, oid, payload in parse_hirc(body):
                    objects.setdefault(oid, (bank["id"], otype, payload))
            if magic == b"DIDX":
                bank["didx"] = parse_didx(body)
    durations = {}
    for entry in media:
        off = offsets[entry["id"]]
        try:
            durations[entry["id"]] = wem_duration(data, off, entry["size"])
        except ValueError:
            durations[entry["id"]] = None
    return {"banks": bank_by_id, "objects": objects,
            "media": {m["id"]: m["size"] for m in media},
            "media_offsets": offsets, "media_durations": durations,
            "data": data}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Parse a WWE 2K17 Wwise .pck package (read-only).")
    parser.add_argument("pck", help="package file, e.g. game_sound_e_s.pck")
    parser.add_argument("--events", action="store_true",
                        help="list every event id in the package")
    parser.add_argument("--hash", nargs="+", metavar="NAME",
                        help="hash NAMEs (FNV-1, lower-cased) and "
                        "report matches in the package")
    parser.add_argument("--media", action="store_true",
                        help="list media files with durations")
    args = parser.parse_args(argv)
    inv = load_pck(args.pck)
    banks = inv["banks"]
    objects = inv["objects"]
    print("%s: %d banks, %d objects, %d media files"
          % (args.pck, len(banks), len(objects), len(inv["media"])))
    for bid, bank in sorted(banks.items()):
        print("  bank %#010x lang=%s chunks=%s"
              % (bid, bank["bkhd"]["language"] if bank["bkhd"] else "?",
                 ",".join(m.decode("latin1") for m in bank["chunks"])))
    if args.events:
        events = sorted(oid for oid, (_, otype, _) in objects.items()
                        if otype == 4)
        print("events (%d):" % len(events))
        for oid in events:
            print("  %#010x" % oid)
    if args.hash:
        for name in args.hash:
            h = fnv1(name)
            match = objects.get(h)
            if match:
                print("%s -> %#010x type %d %s in bank %#x"
                      % (name, h, match[1],
                         HIRC_TYPES.get(match[1], "?"), match[0]))
            elif h in banks:
                print("%s -> %#010x bank in this package" % (name, h))
            else:
                print("%s -> %#010x no match" % (name, h))
    if args.media:
        rows = sorted(inv["media_durations"].items(),
                      key=lambda kv: -(kv[1] or 0))
        for fid, dur in rows:
            print("  media %#010x %d bytes %s"
                  % (fid, inv["media"][fid],
                     ("%.1fs" % dur) if dur is not None else "no duration"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
