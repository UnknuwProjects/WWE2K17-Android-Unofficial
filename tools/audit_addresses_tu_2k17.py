#!/usr/bin/env python3
"""Full address audit for config/functions.toml (round 63).

    python3 tools/audit_addresses_tu_2k17.py [TU_IMAGE] [DISC_IMAGE] [--out FILE]

Re-verifies every config entry against the real TU 1.04 image, from
scratch, under the skill rules (work/xbox_port_address_verification):
the shift is derived from each image's own PE section table (TU .text
0xD400, disc .text 0x5400 -- never copied from another game or image),
every entry is classified against .pdata (START / INTERIOR / gap),
every body is checked for containment (first blr vs the entry end --
a body that runs past its entry is SPANNING and unproven until the
first codegen run seals it), every name is checked (sub_<TU flat>,
the entry's own key; the comment's disc PE claim is verified against
the disc image; the three wwe2k17tu_tail_* entries are the documented
exception, proven by their own `b` callers), and
every target is checked not to be an epilogue (lwz r12, -8(r1);
mtlr; blr -- the tail of another function, which returns
immediately; that FAILS the audit, it is an identity finding).

Identity is not re-derived here: each TU PE must be one the hunt
tools already proved -- the round-56 preflight (38), the round-55
cheat hunt (34), the round-58 music hunt (6), the round-61 dispatcher
check, the round-56 tail proof, and the round-63 hunts below (3).
Those tools' own verify functions run as part of this audit, so a
drifted hunt fails here too.

Reads the images and the config only; writes nothing except the
optional report file. Exit 0 when every entry passes, 1 otherwise.
"""

import hashlib
import os
import re
import struct
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import match_cheats_2k17 as m  # noqa: E402
import match_cheats_tu_2k17 as cheats_tu  # noqa: E402
import match_music_tu_2k17 as music_tu  # noqa: E402
import match_preflight_tu_2k17 as preflight  # noqa: E402
from xex_dis_2k17 import Image  # noqa: E402

disas_linear = m.disas_linear

# The shifts this audit expects, each derived below from the image's
# own section table (shift = section RVA - rawptr). The audit FAILS
# if the table disagrees -- a wrong shift silently mis-addresses
# every entry — a wrong shift silently mis-addresses every entry.
EXPECT_SHIFT = {".text": 0xD400, ".data": 0x15E00, ".rdata": 0x0, ".pdata": 0x0}
EXPECT_DISC_SHIFT = {".text": 0x5400, ".data": 0x14000, ".rdata": 0x0, ".pdata": 0x0}

# Round-63 hunts for the three entries the audit found missing
# (work/2K17-ADDRESS-AUDIT-63.md): (name, disc PE, TU PE, fragments).
# Fragments are image-independent (no branch target, no address
# materialization); all must match at the TU PE. The D3D pair also
# carries the neighbour-shift check: both sit at the same block shift
# as SetScissorRect (disc -> TU +0x37888), which picks the 0x82be....
# copy over the 0x82c2.... template twin.
VERIFY_NEW = [
    ("PickStoryNotPlayedYet", 0x82A7CC20, 0x82AB4BE0, [
        (0x00, "mr", "r3, r31"),
        (0x3C, "fsubs", "f12, f0, f13"),
        (0x7C, "fcfid", "f6, f7"),
        (0xAC, "stfs", "f28, 0x210(r1)"),
        (0xDC, "stfs", "f31, 0x220(r1)"),
        (0x12C, "slwi", "r7, r8, 3"),
        (0x16C, "li", "r7, 0"),
        (0x1B8, "clrlwi", "r8, r9, 0x10"),
    ]),
    ("D3DDevice_SetStreamSource", 0x82BAF538, 0x82BE6DC0, [
        (0x00, "li", "r30, 1"),
        (0x44, "slwi", "r3, r30, 4"),
        (0x90, "fadds", "f0, f0, f31"),
        (0xC4, "lwz", "r9, 0x54(r1)"),
        (0xFC, "frsp", "f5, f5"),
        (0x134, "stfs", "f6, 0x10(r11)"),
        (0x174, "lwz", "r11, 0x5c(r31)"),
        (0x1B0, "cmpwi", "r9, 0x7fff"),
    ]),
    ("D3DDevice_SetIndices", 0x82BAF6E0, 0x82BE6F68, [
        (0x04, "frsp", "f30, f5"),
        (0x44, "cmpwi", "r11, -0x7fff"),
        (0x88, "lfd", "f30, -0x50(r1)"),
        (0xD0, "mr", "r27, r3"),
        (0x10C, "lwz", "r6, 0x20(r31)"),
        (0x13C, "add", "r8, r7, r8"),
        (0x178, "mr", "r3, r31"),
        (0x1CC, "slwi", "r25, r30, 2"),
    ]),
]

# The three tail entries and their annotated `b` callers (flat
# addresses, work/2K17-COORDINATES.md section 4).
TAIL_CALLERS = {
    0x826E3558: 0x8262714C,
    0x830CA7D0: 0x830CA98C,
    0x82E0E38C: 0x82E0E3C8,
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def section_shifts(img):
    """{section: RVA - rawptr} from the image's own section table."""
    return {name: va - rawoff
            for name, (va, _vsz, _rawsz, rawoff) in img.sections.items()}


def parse_comment_claims(config_path):
    """{flat: {tu_pe, entry_start, entry_size, b_caller, disc_pe}} from the
    trailing comments on each entry line. Missing keys mean the
    comment does not claim that value; the audit does not fail on a
    missing claim, only on a wrong one."""
    claims = {}
    pat_tu = re.compile(r"TU PE 0x([0-9A-Fa-f]+)")
    pat_disc = re.compile(r"disc PE 0x([0-9A-Fa-f]+)")
    pat_into = re.compile(r"into 0x([0-9A-Fa-f]+) \(size 0x([0-9a-f]+)\)")
    pat_start = re.compile(r"START \(size 0x([0-9a-f]+)\)")
    pat_b = re.compile(r"b from 0x([0-9A-Fa-f]+)")
    for line in open(config_path):
        m0 = re.match(r"\s*(0x[0-9A-Fa-f]+)\s*=\s*\{[^}]*\}\s*#?(.*)$", line)
        if not m0:
            continue
        flat = int(m0.group(1), 0)
        comment = m0.group(2)
        c = {}
        t = pat_tu.search(comment)
        if t:
            c["tu_pe"] = int(t.group(1), 16)
        d = pat_disc.search(comment)
        if d:
            c["disc_pe"] = int(d.group(1), 16)
        i = pat_into.search(comment)
        if i:
            c["entry_start"] = int(i.group(1), 16)
            c["entry_size"] = int(i.group(2), 16)
        s = pat_start.search(comment)
        if s:
            c["entry_start"] = flat  # a START entry starts at the target itself (flat)
            c["entry_size"] = int(s.group(1), 16)
        b = pat_b.search(comment)
        if b:
            c["b_caller"] = int(b.group(1), 16)
        claims[flat] = c
    return claims


def is_epilogue_target(img, va):
    """True when the first three instructions at va are exactly
    `lwz r12, -8(r1); mtlr r12; blr` -- the last three instructions
    of some other function, not a function body of its own. Such a
    target returns immediately: whatever calls it gets no work done,
    and the hunt fragments that "prove" it live in the code AFTER
    the blr (the following function), not in the target's own body.
    The one case in this config is sub_82B74DF0 (ZlibDecompress,
    the exit-menu / Indonesian hook): its body is the 12-byte tail
    of the wrapper at TU PE 0x82B821D0, and the hook can only fire
    if codegen seals that epilogue address and the wrapper's
    fall-through becomes a call to the sealed symbol -- unproven
    until the first codegen run and the first phone run."""
    got = disas_linear(img, va, 0xC)
    m0, o0 = got.get(0, (None, None))
    m1, _o1 = got.get(4, (None, None))
    m2, _o2 = got.get(8, (None, None))
    return (m0 == "lwz" and o0 is not None and "-8(r1)" in o0
            and m1 == "mtlr" and m2 == "blr")


def first_blr(img, va, nbytes=0x800):
    """Offset of the first `blr` at or after va (linear disassembly,
    resuming after data words), or None when none is found."""
    got = disas_linear(img, va, nbytes)
    for off in sorted(got):
        if got[off][0] == "blr":
            return off
    return None


def body_extent(img, va, entry_start, entry_end, max_insns=8192):
    """Control-flow walk of the code reachable from va, following
    direct branches (b/bc) but not calls (bl/bctrl return), and
    stopping at returns (blr/bctr). Returns (status, lo, hi, blrs,
    exits, unknown) where [lo, hi) is the reachable address range
    inside the entry, blrs are the reachable return addresses, and
    exits are the ways the body leaves the entry.

    CONTAINED when every way out is clean: a return inside the
    entry, or a branch to a .pdata START outside it (a tail call to
    a separately emitted function). SPANNING when the body needs
    code outside the entry: a return past its end, a fall-through
    past its end, or a branch to an INTERIOR address outside it.
    UNKNOWN when the walk hits undecodable code or the step budget
    before reaching any return.

    This is the containment measure that matters for codegen: the
    linear first-blr can be misled by an early unconditional branch
    (the code after it decodes linearly but never runs from here),
    and by a body whose returns are only reached through branches
    (no blr on the linear path at all -- 26 of 55 entries)."""
    from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN
    md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
    starts = set(img.funcs)
    lo = hi = va
    blrs = []
    exits = []
    seen = set()
    work = [va]
    unknown = False
    steps = 0
    while work and steps < max_insns:
        addr = work.pop()
        if addr in seen:
            continue
        seen.add(addr)
        steps += 1
        if addr < entry_start or addr >= entry_end:
            exits.append(("outside %#x" % addr))
            continue
        lo = min(lo, addr)
        hi = max(hi, addr + 4)
        off = img.va2off(addr)
        if off is None:
            unknown = True
            continue
        w, = struct.unpack(">I", img.data[off:off + 4])
        op = w >> 26
        if op == 19:
            # bclr family (XO 16: blr/blrl and the conditional
            # returns beqlr/bnelr/...) and bcctr (XO 528: bctr/bctrl
            # and conditional forms). Only an UNCONDITIONAL return
            # (BO 20) ends the path without a fall-through: a
            # conditional return falls through when not taken, and a
            # bctrl is a CALL (LK set) that returns. A bctr (BO 20,
            # LK clear) is a tail call out of the body -- a clean
            # exit, since the thunk just keeps the instruction. Any
            # other opcode-19 word (cr ops, isync, ...) is an
            # ordinary instruction: fall through.
            xo = (w >> 1) & 0x3FF
            bo = (w >> 21) & 0x1F
            lk = w & 1
            if xo == 16:
                blrs.append(addr)
                if bo != 20:
                    nxt = addr + 4
                    if nxt not in seen:
                        work.append(nxt)
                continue
            if xo == 528:
                if lk or bo != 20:
                    nxt = addr + 4
                    if nxt not in seen:
                        work.append(nxt)
                else:
                    exits.append(("indirect tail call %#x" % addr))
                continue
            nxt = addr + 4
            if nxt not in seen:
                work.append(nxt)
            continue
        if op == 18:
            # Direct branch. LK set = a call (bl/bcl): it returns,
            # so only the fall-through is followed. AA set =
            # absolute target: cannot happen in game code; recorded.
            # BO 20 (0b10100) = unconditional (b/bl); anything else
            # is conditional (bc/bcl). Target = addr + sign-extended
            # LI (same arithmetic as Image.scan_branch_to).
            lk = w & 1
            aa = (w >> 1) & 1
            bo = (w >> 21) & 0x1F
            li = w & 0x03FFFFFC
            if li & 0x02000000:
                li -= 0x04000000
            if lk:
                nxt = addr + 4
                if nxt not in seen:
                    work.append(nxt)
                continue
            if aa:
                exits.append(("absolute branch %#x" % addr))
                continue
            tgt = addr + li
            if bo == 20:
                # Unconditional: target only, no fall-through.
                if entry_start <= tgt < entry_end:
                    if tgt not in seen:
                        work.append(tgt)
                elif tgt in starts:
                    exits.append(("tail call to start %#x" % tgt))
                else:
                    exits.append(("branch to interior %#x" % tgt))
            else:
                # Conditional: target and fall-through.
                if entry_start <= tgt < entry_end:
                    if tgt not in seen:
                        work.append(tgt)
                elif tgt in starts:
                    exits.append(("branch to start %#x" % tgt))
                else:
                    exits.append(("branch to interior %#x" % tgt))
                nxt = addr + 4
                if nxt not in seen:
                    work.append(nxt)
            continue
        nxt = addr + 4
        if nxt not in seen:
            work.append(nxt)
    if steps >= max_insns:
        unknown = True
    if not blrs and not exits:
        status = "UNKNOWN"
    elif any(e.startswith(("outside", "branch to interior", "absolute branch",
                           "unparsed branch")) for e in exits):
        status = "SPANNING"
    elif any(b < entry_start or b >= entry_end for b in blrs):
        status = "SPANNING"
    elif not blrs:
        status = "UNKNOWN"
    else:
        status = "CONTAINED"
    return status, lo, hi, blrs, exits, unknown


def run_audit(tu_path, disc_path, config_path):
    """Returns (passed, failed, lines, summary)."""
    passed, failed, lines = [], [], []
    tu = Image(tu_path)
    disc = Image(disc_path)
    lines.append("image TU: %s" % tu_path)
    lines.append("  sha256 %s entry %#x base %#x" % (sha256(tu_path), tu.entry, tu.image_base))
    lines.append("image disc: %s" % disc_path)
    lines.append("  sha256 %s entry %#x base %#x" % (sha256(disc_path), disc.entry, disc.image_base))
    for img, expect, label in ((tu, EXPECT_SHIFT, "TU"), (disc, EXPECT_DISC_SHIFT, "disc")):
        got = section_shifts(img)
        for sec, want in expect.items():
            if got.get(sec) != want:
                failed.append("shift %s %s" % (label, sec))
                lines.append("FAIL shift %s %s: table says %#x, expected %#x"
                             % (label, sec, got.get(sec), want))
            else:
                lines.append("PASS shift %s %s = %#x (RVA %#x - rawptr %#x)"
                             % (label, sec, want, img.sections[sec][0], img.sections[sec][3]))
    shift = EXPECT_SHIFT[".text"]

    # Identity: every TU PE the hunt tools proved, by tool.
    proven = {}
    for entry in preflight.VERIFY_TU:
        proven[entry[2]] = "preflight-56"
    for entry in cheats_tu.VERIFY_TU:
        proven[entry[1]] = "cheats-tu-55"
    for entry in music_tu.VERIFY_TU:
        proven[entry[1]] = "music-tu-58"
    for name, _disc_pe, tu_pe, _frags in VERIFY_NEW:
        proven[tu_pe] = "audit-63-hunt"
    # The dispatcher is the music tool's "stop poster" entry
    # (0x824952F0); the tail entries are proven by their `b` callers.
    for flat in TAIL_CALLERS:
        proven[flat + shift] = "tail-b-caller"

    # The hunt tools' own verify runs (a drifted hunt fails the audit).
    for label, fn in (("preflight-56", preflight.run_verify),
                      ("cheats-tu-55", cheats_tu.run_verify),
                      ("music-tu-58", music_tu.run_verify)):
        p, f, _ls = fn(tu)
        if f:
            failed.append("verify %s" % label)
            lines.append("FAIL hunt verify %s: %d passed, %d failed (%s)"
                         % (label, len(p), len(f), ", ".join(f)))
        else:
            lines.append("PASS hunt verify %s: %d passed, 0 failed" % (label, len(p)))
    for name, _disc_pe, tu_pe, frags in VERIFY_NEW:
        got = disas_linear(tu, tu_pe, 0x200)
        missing = [(off, mn, frag) for off, mn, frag in frags
                   if got.get(off, (None, None))[0] != mn
                   or frag not in (got.get(off, (None, ""))[1] or "")]
        if missing:
            failed.append("hunt %s" % name)
            lines.append("FAIL hunt %s at %#x: %d/%d fragments match"
                         % (name, tu_pe, len(frags) - len(missing), len(frags)))
        else:
            lines.append("PASS hunt %s at %#x: %d/%d fragments match"
                         % (name, tu_pe, len(frags), len(frags)))
    # Neighbour-shift check for the D3D pair (same block shift as
    # SetScissorRect, +0x37888; the 0x82c2.... twin is +0x772d8).
    for name, disc_pe, tu_pe, _frags in VERIFY_NEW[1:]:
        delta = tu_pe - disc_pe
        if delta != 0x37888:
            failed.append("shift %s" % name)
            lines.append("FAIL %s block shift %#x, want +0x37888 (SetScissorRect)"
                         % (name, delta))
        else:
            lines.append("PASS %s block shift +0x37888 (same as SetScissorRect)" % name)

    with open(config_path, "rb") as fh:
        entries = tomllib.load(fh)["functions"]
    claims = parse_comment_claims(config_path)
    lines.append("config: %d entries" % len(entries))

    summary = {"total": 0, "START": 0, "INTERIOR": 0, "GAP": 0,
               "CONTAINED": 0, "SPANNING": 0, "UNKNOWN": 0,
               "name_ok": 0, "name_bad": 0, "comment_ok": 0, "comment_bad": 0,
               "epilogue": 0}
    spanning = []
    for flat_s in sorted(entries, key=lambda k: int(k, 0)):
        flat = int(flat_s, 0)
        name = entries[flat_s].get("name", "")
        summary["total"] += 1
        tu_pe = flat + shift
        # Flat must be inside .text (flat = image base + file offset).
        lo = tu.image_base + tu.text_off
        hi = lo + tu.text_size
        if not (lo <= flat < hi):
            failed.append("range %#x" % flat)
            lines.append("FAIL %#x (%s): flat outside .text [%#x, %#x)"
                         % (flat, name, lo, hi))
            continue
        func = tu.func_of(tu_pe)
        if func is None:
            status, start, size, off = "GAP", None, None, None
        else:
            start, size = func
            off = tu_pe - start
            status = "START" if off == 0 else "INTERIOR"
        summary[status] += 1
        # Containment: the control-flow walk from the target -- does
        # the body stay inside its entry, or does it need code past
        # the entry end (a return, a fall-through, or a branch to an
        # interior address outside it)? The linear first-blr is kept
        # alongside as a cross-check.
        if func is None:
            contain, linear_blr = "UNKNOWN", None
        else:
            contain, _lo, _hi, _blrs, _exits, _unk = body_extent(
                tu, tu_pe, start, start + size)
            blr = first_blr(tu, tu_pe)
            linear_blr = blr
        summary[contain] += 1
        if contain == "SPANNING":
            spanning.append((flat, name))
        # Name: sub_<TU flat>, the entry's own key (round 82: disc-PE
        # names collided with the codegen's auto-named functions at
        # link time, dev run #13); the three tail entries name their
        # flat address instead. The disc PE the name used to carry now
        # lives in the comment claim ("disc PE 0x...") and is checked
        # against the disc image below, so the disc-side verification
        # is kept -- it just no longer rides in the symbol name.
        name_ok = False
        disc_note = ""
        if name == "sub_%08X" % flat:
            name_ok = True
        elif name.startswith("wwe2k17tu_tail_") and name[len("wwe2k17tu_tail_"):] == "%08X" % flat:
            name_ok = True
            disc_note = "tail entry (name is the flat address)"
        # Disc side: the comment's disc PE claim, checked against the
        # disc image (same START/INTERIOR classification as before).
        # A claim that points at no disc function fails the audit --
        # it is the same identity finding the name check used to catch.
        disc_pe = claims.get(flat, {}).get("disc_pe")
        if disc_pe is not None:
            df = disc.func_of(disc_pe)
            if df is None:
                disc_note = "disc PE %#x not covered" % disc_pe
                name_ok = False
            else:
                dstart, dsize = df
                disc_note = "disc %s +0x%x into %#x (size %#x)" % (
                    "START" if disc_pe == dstart else "INTERIOR",
                    disc_pe - dstart, dstart, dsize)
        if name_ok:
            summary["name_ok"] += 1
        else:
            summary["name_bad"] += 1
            failed.append("name %#x" % flat)
        # Epilogue target: the address is the tail of another
        # function, not a body of its own (see is_epilogue_target).
        # This FAILS the audit -- it is a real identity finding, not
        # a shape question like spanning.
        epilogue = is_epilogue_target(tu, tu_pe)
        if epilogue:
            summary["epilogue"] += 1
            failed.append("epilogue %#x" % flat)
            lines.append("FAIL %#x (%s): target is an epilogue "
                         "(lwz r12, -8(r1); mtlr r12; blr), not a "
                         "function body -- the hook's identity is "
                         "unproven; see work/2K17-ADDRESS-AUDIT-63.md"
                         % (flat, name))
        # Comment claims, where the comment makes one. The "into"
        # entry starts in the comments are FLAT addresses (like the
        # config keys); the TU PE is a PE VA -- add the shift first.
        claim = claims.get(flat, {})
        claim_bad = []
        if "tu_pe" in claim and claim["tu_pe"] != tu_pe:
            claim_bad.append("TU PE %#x != %#x" % (claim["tu_pe"], tu_pe))
        if func is not None and "entry_start" in claim and claim["entry_start"] + shift != start:
            claim_bad.append("entry start %#x != %#x" % (claim["entry_start"], start - shift))
        if func is not None and "entry_size" in claim and claim["entry_size"] != size:
            claim_bad.append("entry size %#x != %#x" % (claim["entry_size"], size))
        if claim_bad:
            summary["comment_bad"] += 1
            failed.append("comment %#x" % flat)
        else:
            summary["comment_ok"] += 1
        # Identity: the TU PE must be one the hunts proved.
        ident = proven.get(tu_pe)
        if ident is None:
            failed.append("identity %#x" % flat)
            lines.append("FAIL %#x (%s): TU PE %#x is not in any hunt's proven set"
                         % (flat, name, tu_pe))
            continue
        # Tail `b` caller check (the caller is a flat address; the
        # branch is read at its TU PE).
        tail_note = ""
        if flat in TAIL_CALLERS:
            caller_flat = TAIL_CALLERS[flat]
            caller_pe = caller_flat + shift
            got = disas_linear(tu, caller_pe, 4)
            mn, o = got.get(0, (None, None))
            want = "%#x" % tu_pe
            if mn != "b" or o is None or want not in o:
                failed.append("tail %#x" % flat)
                lines.append("FAIL tail %#x: caller %#x (PE %#x) is %s %s, want b %s"
                             % (flat, caller_flat, caller_pe, mn, o, want))
                continue
            tail_note = "b from %#x confirmed" % caller_flat
        line = ("%-12s flat %#x TU PE %#x %-9s entry %#x+0x%x %-10s name %-16s %s %s %s linblr %s"
                % ("PASS" if status != "GAP" and name_ok
                   and not claim_bad and ident and not epilogue else "FAIL",
                   flat, tu_pe, status,
                   start if start is not None else 0, size if size is not None else 0,
                   contain, name, disc_note,
                   ("[%s]" % ident) if ident else "[unproven]",
                   tail_note,
                   ("+0x%x" % linear_blr) if linear_blr is not None else "?"))
        lines.append(line)
        # A spanning body is NOT an audit failure: it is a known
        # unproven shape (skill: unproven until codegen seals it),
        # reported and counted above, not a reason to fail the audit.
        if status == "GAP" or not name_ok or claim_bad or not ident:
            failed.append("entry %#x" % flat)
    lines.append("spanning bodies: %s"
                 % (", ".join("%#x (%s)" % (f, n) for f, n in spanning) or "none"))
    lines.append("summary: %(total)d entries, %(START)d START, %(INTERIOR)d INTERIOR, "
                 "%(GAP)d gap, %(CONTAINED)d contained, %(SPANNING)d spanning, "
                 "%(UNKNOWN)d unknown, %(name_ok)d names ok, %(name_bad)d names bad, "
                 "%(comment_ok)d comments ok, %(comment_bad)d comments bad, "
                 "%(epilogue)d epilogue targets" % summary)
    return passed, failed, lines, summary


def main(argv):
    tu_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "..", "wwe2k17-android-prep55", "out",
        "wwe2k17_tu_unpacked.bin")
    disc_path = argv[2] if len(argv) > 2 else os.path.join(
        os.path.dirname(HERE), "..", "wwe2k17-android-prep55", "out",
        "wwe2k17_disc_unpacked.bin")
    out_path = None
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]
    config_path = os.path.join(os.path.dirname(HERE), "config", "functions.toml")
    _passed, failed, lines, _summary = run_audit(tu_path, disc_path, config_path)
    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
