#!/usr/bin/env python3
"""Redo the Play_MUS_* bank sweep with the full template (round 58).

    python3 tools/sweep_music_events_2k17.py [GAME_DATA_ROOT]
        [--id-max N] [--var-max N] [--mode-max N] [--out FILE]

Round 42 swept only Play_MUS_%04d and Play_MUS_%04d_0_0 (20,000
candidates, zero event hits) and concluded those spellings do
not apply to 2K17. Round 45 proved the real template from the
decrypted disc XEX: Play_MUS_%04d_%02d_%01d_0 -- a two-digit
variation and a one-digit mode the round-42 sweep never generated.
This tool re-runs the sweep with the full format, over the (id,
variation, mode) triple the builder reads from the music object
([obj+4], [obj+0x58], [obj+0x5c]; round 45).

Method: load all 12 .pck packages (10 disc + 2 TU patch) with
tools/bkhd_parse.py, build the union event set (4,334 unique
events), then generate candidates and check the 32-bit FNV-1 hash
(lower-cased, round 42) against that set. The hash is computed
incrementally: the "play_mus_" prefix state is shared, and each
(id, variation, mode) feeds only its 13 tail bytes, so the full
10M-candidate sweep (id 0..9999, var 0..99, mode 0..9) runs in
tens of seconds. Every hit is resolved through the
event -> action -> sound -> media chain (direct actions,
Actor-Mixer children and Random/Sequence containers, whose
child list round 60 decoded; Switch and Layer containers are
still reported as unresolved, round 42 §4).

Reads the packages only; writes nothing except the optional
report file. Exit 0 always (a sweep with zero hits is a result,
not a failure); the report states the ranges swept and the hits.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bkhd_parse as b  # noqa: E402

PACKAGES = [
    "sound/comm_ch_e_s.pck",
    "sound/comm_common_e_s.pck",
    "sound/crowd_chants_e_s.pck",
    "sound/game_sound_e_s.pck",
    "sound/ra_e_s.pck",
]
TU_PACKAGES = [
    "sound/patch_02.pck",
    "sound/patch_04.pck",
]
# Media-only packages: no banks or events, but their tables carry
# the media durations the chain resolution needs. The _e_s.pck
# files above hold no media at all, so without these every resolved
# sound reports "no duration".
MEDIA_PACKAGES = [
    "sound/comm_ch0_m.pck",
    "sound/comm_common0_m.pck",
    "sound/crowd_chants_m.pck",
    "sound/game_sound_m.pck",
    "sound/ra_m.pck",
]

FNV_BASIS = 2166136261
FNV_PRIME = 16777619
MASK = 0xFFFFFFFF

PREFIX = b"play_mus_"


def _fnv_step(h, ch):
    return ((h * FNV_PRIME) & MASK) ^ ch


def _prefix_state():
    h = FNV_BASIS
    for ch in PREFIX:
        h = _fnv_step(h, ch)
    return h


def _hash_tail(h, tail):
    for ch in tail:
        h = _fnv_step(h, ch)
    return h


def load_all(root):
    """Load every package under root; return the inventory.

    inventory: {
      'events': {event_id: (package, bank_id)},
      'objects': {obj_id: (package, bank_id, type, payload)},
      'media_durations': {media_id: seconds or None},
      'packages': {package: inventory dict from load_pck},
    }
    Disc and TU packages share bank ids (the TU overlays patch
    the same banks), so later loads only add objects the earlier
    ones lack; the event map keeps the first package that holds
    each event.
    """
    events = {}
    objects = {}
    media_durations = {}
    packages = {}
    for rel in PACKAGES:
        path = os.path.join(root, rel)
        inv = b.load_pck(path)
        packages[rel] = inv
        _absorb(inv, rel, events, objects, media_durations)
    tu_root = os.path.join(root, "..", "extracted-tu")
    for rel in TU_PACKAGES:
        path = os.path.join(tu_root, rel)
        inv = b.load_pck(path)
        packages["tu/" + rel] = inv
        _absorb(inv, "tu/" + rel, events, objects, media_durations)
    for rel in MEDIA_PACKAGES:
        path = os.path.join(root, rel)
        inv = b.load_pck(path)
        packages["media:" + rel] = inv
        _absorb(inv, "media:" + rel, events, objects, media_durations)
    return {"events": events, "objects": objects,
            "media_durations": media_durations, "packages": packages}


def _absorb(inv, rel, events, objects, media_durations):
    for oid, (bank, otype, payload) in inv["objects"].items():
        objects.setdefault(oid, (rel, bank, otype, payload))
        if otype == 4:
            events.setdefault(oid, (rel, bank))
    for mid, dur in inv["media_durations"].items():
        media_durations.setdefault(mid, dur)


def resolve_chain(inv, event_id, depth=0):
    """Resolve one event id through action -> target -> media.

    Returns a list of (kind, detail) steps, rendered from
    bkhd_parse.resolve_event_media (round 60): direct sounds,
    Actor-Mixer children and Random/Sequence containers (whose
    child list is now decoded) resolve to media + duration;
    Switch and Layer containers are still reported unresolved
    — their child lists are not decoded (round 42 §4, round 60).
    The `depth` argument is kept for callers and no longer
    limits the walk; the resolver caps the chain itself.
    """
    objects = {oid: (bank, otype, payload)
               for oid, (_, bank, otype, payload)
               in inv["objects"].items()}
    steps = []
    for step in b.resolve_event_media(objects, inv["media_durations"],
                                      event_id):
        aid = step["action"]
        verb = step["verb"]
        target = step["target"]
        if step["status"] == "resolved":
            path = step["path"]
            # path is [event, action, target, ... , sound]; name
            # the hops between the action target and the sound.
            via = ""
            if len(path) > 3:
                via = " via " + " -> ".join(
                    "%#x" % oid for oid in path[2:-1])
            dur = step["duration"]
            steps.append(
                ("action %#x %s -> sound %#x%s"
                 % (aid, verb, step["sound"], via),
                 "media %#x %s"
                 % (step["media"],
                    ("%.1fs" % dur) if dur is not None else "no duration")))
        elif aid is not None and verb is not None:
            steps.append(("action %#x %s -> %#x" % (aid, verb, target),
                          step["reason"]))
        elif aid is not None:
            steps.append(("action %#x" % aid, step["reason"]))
        else:
            steps.append(("unresolved", step["reason"]))
    return steps


def sweep(inv, id_max=9999, var_max=99, mode_max=9):
    """Generate Play_MUS_%04d_%02d_%01d_0 candidates, return hits.

    Each hit is (name, event_id, (package, bank)). The nested loops
    share the hash state after the id and variation digits, so only
    the mode digit and the constant "_0" tail are hashed per
    candidate.
    """
    events = inv["events"]
    h0 = _prefix_state()
    hits = []
    tried = 0
    # Precompute the two-byte variation tails once: "_%02d_" + mode
    # digit + "_0" is hashed per candidate below; the id prefix state
    # is shared across all (var, mode) for one id.
    for mid in range(id_max + 1):
        h_id = _hash_tail(h0, ("%04d_" % mid).encode("ascii"))
        for var in range(var_max + 1):
            h_var = _hash_tail(h_id, ("%02d_" % var).encode("ascii"))
            for mode in range(mode_max + 1):
                h = _hash_tail(h_var, ("%d_0" % mode).encode("ascii"))
                tried += 1
                if h in events:
                    name = "Play_MUS_%04d_%02d_%01d_0" % (mid, var, mode)
                    hits.append((name, h, events[h]))
    return hits, tried


def check_names(inv, names):
    """Hash literal names; return [(name, hash, object or None)].

    Looks up objects of any type, not just events: the bus names
    round 42 proved resolve to type-8 Bus objects, and the stop
    event names resolve to nothing at all.
    """
    out = []
    for name in names:
        h = b.fnv1(name)
        out.append((name, h, inv["objects"].get(h)))
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root = argv[0] if argv and not argv[0].startswith("--") else None
    if root is None:
        root = os.path.join(os.path.dirname(HERE), "..", "xbox-ports",
                            "WWE2K17-Android", "game_data", "extracted")
        root = os.path.normpath(root)
    id_max, var_max, mode_max = 9999, 99, 9
    out_path = None
    i = 1
    while i < len(argv):
        if argv[i] == "--id-max":
            id_max = int(argv[i + 1]); i += 2
        elif argv[i] == "--var-max":
            var_max = int(argv[i + 1]); i += 2
        elif argv[i] == "--mode-max":
            mode_max = int(argv[i + 1]); i += 2
        elif argv[i] == "--out":
            out_path = argv[i + 1]; i += 2
        else:
            i += 1
    lines = ["# Play_MUS_* sweep (full template) — WWE 2K17 disc + TU 1.04",
             "root: %s" % root]
    inv = load_all(root)
    lines.append("packages: %d, unique events: %d, unique objects: %d"
                 % (len(inv["packages"]), len(inv["events"]),
                    len(inv["objects"])))
    # Sanity: the control names round 42 proved.
    controls = ["init", "music", "entrance", "sfx",
                "Play_Stop_Entrance_Music", "Play_Stop_Entrance_Music_Short"]
    for name, h, match in check_names(inv, controls):
        # Union objects are (package, bank, type, payload) — see _absorb.
        if match is None:
            desc = "no object match"
        elif match[2] == 8:
            desc = "bus in %s bank %#x" % (match[0], match[1])
        else:
            desc = "type %d object in %s" % (match[2], match[0])
        lines.append("control %-32s %#010x %s" % (name, h, desc))
    hits, tried = sweep(inv, id_max, var_max, mode_max)
    lines.append("swept %d candidates (id 0..%d, var 0..%d, mode 0..%d): %d hits"
                 % (tried, id_max, var_max, mode_max, len(hits)))
    for name, h, (pkg, bank) in hits:
        lines.append("HIT %-28s %#010x event in %s bank %#x" % (name, h, pkg, bank))
        for kind, detail in resolve_chain(inv, h):
            lines.append("      %-46s %s" % (kind, detail))
    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
