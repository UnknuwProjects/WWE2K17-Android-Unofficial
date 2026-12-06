#!/usr/bin/env python3
"""Static hunt for the five cheat functions in the WWE 2K17 disc image.

    python3 tools/match_cheats_2k17.py [IMAGE] [--out FILE]

Reference bodies are the cheat functions of the same engine family,
read from the earlier port's unpacked image:

  meter setter   0x825F6D10  fmr f31,f1 + stfs f31,0x4c(r31); family prologue
                            lwz r11,0x20(rX) / lwz r10,0xe88(r11) / cmpwi 3
  meter getter   0x825F6C98  same prologue; worker 0x825EB760:
                            mulli r11,r4,0x38 / lfs f1,0x54(r11)
  meter full     0x825F6D88  lfs f13,0x4c(r31) + lfs f0,<1.0> + fcmpu,
                            return 1/0
  stock setter   0x825F6AC8  clamp [0,cap] via cap fn 0x825F69A8, then
                            stw r31,0x788(r11) after lwz r11,0x20(r30)
  stock inc      0x825F9310  cap check, then addi r11,r11,0x718 /
                            lwz r10,0x70(r11) / addi r10,1 / stw r10,0x70(r11)
  stock dec      0x825F6BF0  same block with addi r10,-1, clamped at 0
  reversal       move 1250 (0x4E2); executor bl sub_8265A618 (5-arg
                            interaction test) then li r5,0x4e2 /
                            bl sub_8253BE40 (move starter); state match
                            sub_825DB0C0 compares [B+0x4C4]==[A+0x28]

2K17 is a different build, so every layout constant (0x4c, 0x788,
0x718, 0x38, 0xe88, 0x20) may differ. The tool therefore scans in
layers: exact-constant scans first (decisive if the layout survived),
then shape scans (same instruction shape, any constant). A hit is
only a candidate: the enclosing function must be read by hand before
anything is called a match.

Reads the image only; writes nothing except the optional report file.
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from xex_dis_2k17 import Image  # noqa: E402


def d16(w):
    """Signed 16-bit displacement / immediate."""
    v = w & 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def load_words(img):
    """All .text words as (va, word), read once."""
    data = img.data
    words = []
    for off in range(img.text_off, img.text_off + img.text_size - 4, 4):
        w, = struct.unpack(">I", data[off:off + 4])
        words.append((img.text_va + (off - img.text_off), w))
    return words


def scan_words(words, pred):
    """VAs of words satisfying pred(word)."""
    return [va for va, w in words if pred(w)]


def group_by_func(img, vas):
    """{func_start: [va, ...]}; func_start None when outside .pdata."""
    out = {}
    for va in vas:
        f = img.func_of(va)
        out.setdefault(f[0] if f else None, []).append(va)
    return out


def report_grouped(img, title, grouped, limit_funcs=40):
    lines = ["## %s" % title]
    total = sum(len(v) for v in grouped.values())
    lines.append("hits: %d in %d functions" % (total, len(grouped)))
    for f in sorted(grouped, key=lambda k: (k is None, k))[:limit_funcs]:
        vas = grouped[f]
        lines.append("  func %#x: %s" % (f, [hex(v) for v in vas[:12]]))
    if len(grouped) > limit_funcs:
        lines.append("  ... %d more functions" % (len(grouped) - limit_funcs))
    return lines


def lis_users_of_set(img, words, targets):
    """Single-pass lis+use scan; returns {target: [(lis_va, use_va, text, func)]}.

    Same flow rule as Image.find_addr_users (use within 8 insns, stop
    at register overwrite or control flow), but resolves against a set
    of candidate VAs in one pass instead of one scan per target.
    Only lis sites whose base could reach a target (high 16 bits within
    1 of a target's) are followed. The displacement regex accepts a
    leading minus (round 49: port of the round-48 fix — Capstone
    prints a negative displacement as "-0x48cc", not "0x-48cc").
    """
    import re
    from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN
    md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
    highs = set((t >> 16) & 0xFFFF for t in targets)
    word_by_va = dict(words)
    hits = {}
    for va, w in words:
        if (w >> 26) != 15 or ((w >> 16) & 0x1F) != 0:
            continue
        rd = (w >> 21) & 0x1F
        base = ((w & 0xFFFF) << 16) & 0xFFFFFFFF
        hi = (base >> 16) & 0xFFFF
        if hi not in highs and ((hi + 1) & 0xFFFF) not in highs \
                and ((hi - 1) & 0xFFFF) not in highs:
            continue
        for k in range(1, 9):
            uva = va + 4 * k
            uw = word_by_va.get(uva)
            if uw is None:
                break
            ins = list(md.disasm(struct.pack(">I", uw), uva, count=1))
            if not ins:
                break
            ins = ins[0]
            ops = ins.op_str
            d = None
            m = re.search(r"(-?0x[0-9a-f]+|-?\d+)\(r%d\)" % rd, ops)
            if m:
                d = int(m.group(1), 0)
            else:
                m2 = re.search(r"r%d, (-?0x[0-9a-f]+|-?\d+)" % rd, ops)
                if m2 and ins.mnemonic in ("addi", "addis", "ori", "oris"):
                    d = int(m2.group(1), 0)
            if d is not None:
                tgt = (base + d) & 0xFFFFFFFF
                if tgt in targets:
                    f = img.func_of(va)
                    hits.setdefault(tgt, []).append(
                        (va, uva, ins.mnemonic + " " + ops,
                         f[0] if f else None))
                break
            first = ops.split(",")[0].strip()
            if first == "r%d" % rd:
                break
            if ins.mnemonic == "b" or ins.mnemonic.startswith(("bc", "bl")) \
                    or ins.mnemonic in ("ba", "bla", "bctr", "bctrl"):
                break
    return hits


def float_const_vas(img, value_bits):
    """VAs in .data holding the given 32-bit float bit pattern."""
    va, _vsz, rawsz, rawoff = img.sections[".data"]
    base = img.image_base + va
    out = []
    blob = img.data[rawoff:rawoff + rawsz]
    for i in range(0, len(blob) - 4, 4):
        w, = struct.unpack(">I", blob[i:i + 4])
        if w == value_bits:
            out.append(base + i)
    return out


# ---------------------------------------------------------------------------
# verify: the proven round-46 matches. Each entry is
#   (name, va, [(offset, mnemonic, op_str fragment), ...])
# All fragments must appear in the disassembly starting at va (the tool
# resumes after data words, like disas_func). Run:
#   python3 tools/match_cheats_2k17.py IMAGE verify
# ---------------------------------------------------------------------------
VERIFY = [
    ("cap (returns 3)", 0x825411E0, [
        (0x10, "li", "r4, 0x1f"),
        (0x18, "lwz", "0x20(r3)"),
        (0x20, "extsb", "r11, r3"),
        (0x24, "cmpwi", "r11, -1"),
        (0x8C, "li", "r3, 3"),
    ]),
    ("stock getter", 0x82541288, [
        (0x14, "bl", "0x82527560"),
        (0x20, "lwz", "0x20(r31)"),
        (0x24, "lwz", "0xfb0(r11)"),
        (0x28, "cmpwi", "r10, 3"),
        (0x40, "lwz", "0x5fc(r11)"),
        (0x44, "bl", "0x82526be0"),
        (0x60, "lwz", "0x7e4(r11)"),
    ]),
    ("stock setter", 0x82541300, [
        (0x1C, "bl", "0x825411e0"),
        (0x20, "cmpwi", "r31, 0"),
        (0x3C, "bl", "0x82527560"),
        (0x70, "bl", "0x82526c08"),
        (0x7C, "stw", "0x7e4(r11)"),
    ]),
    ("has-stock test", 0x82541398, [
        (0x14, "bl", "0x82527560"),
        (0x44, "bl", "0x82526be0"),
        (0x6C, "lwz", "0x7e4(r11)"),
    ]),
    ("stock decrement", 0x82541428, [
        (0x18, "bl", "0x82541398"),
        (0x58, "bl", "0x82526be0"),
        (0x78, "bl", "0x82526c08"),
        (0x80, "addi", "0x768"),
        (0x84, "lwz", "0x7c(r11)"),
        (0x88, "addi", "r10, r10, -1"),
        (0x8C, "stw", "0x7c(r11)"),
    ]),
    ("stock increment", 0x825440B8, [
        (0x18, "bl", "0x825411e0"),
        (0x24, "bl", "0x82541288"),
        (0x30, "bl", "0x82527560"),
        (0x60, "bl", "0x82526c28"),
        (0x6C, "addi", "0x768"),
        (0x70, "lwz", "0x7c(r11)"),
        (0x74, "addi", "r10, r10, 1"),
        (0x78, "stw", "0x7c(r11)"),
    ]),
    ("meter getter", 0x825414D0, [
        (0x14, "bl", "0x82527560"),
        (0x44, "bl", "0x82526c58"),
        (0x5C, "lfs", "0x4c(r31)"),
    ]),
    ("meter setter", 0x82541548, [
        (0x18, "fmr", "f31, f1"),
        (0x1C, "bl", "0x82527560"),
        (0x50, "bl", "0x82526c88"),
        (0x58, "stfs", "0x4c(r31)"),
    ]),
    ("meter-full test", 0x825415C0, [
        (0x14, "bl", "0x82527560"),
        (0x44, "bl", "0x82526c58"),
        (0x4C, "lfs", "-0x507c(r11)"),
        (0x50, "fcmpu", "f1, f0"),
        (0x5C, "lfs", "0x4c(r31)"),
        (0x68, "li", "r3, 1"),
        (0x70, "li", "r3, 0"),
    ]),
    ("CHP worker: stock load", 0x82526BE0, [
        (0x00, "cmpwi", "r4, 0"),
        (0x08, "cmpwi", "r4, 1"),
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "lwz", "0x50(r11)"),
    ]),
    ("CHP worker: stock store", 0x82526C08, [
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "stw", "0x50(r11)"),
    ]),
    ("CHP worker: stock inc", 0x82526C28, [
        (0x10, "mulli", "r4, 0x38"),
        (0x1C, "lwz", "0x50(r11)"),
        (0x20, "addi", "r10, r10, 1"),
        (0x24, "stw", "0x50(r11)"),
    ]),
    ("CHP worker: meter load", 0x82526C58, [
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "lfs", "0x54(r11)"),
    ]),
    ("CHP worker: meter cond-store", 0x82526C88, [
        (0x10, "mulli", "r4, 0x38"),
        (0x18, "lfs", "0x54(r11)"),
        (0x1C, "fcmpu", "f0, f1"),
        (0x24, "stfs", "0x54(r11)"),
    ]),
    ("reversal interaction test", 0x825B94D0, [
        (0x28, "cmplwi", "r6, 0"),
        (0x30, "lhz", "0xac6(r6)"),
        (0x44, "bl", "0x8250bb10"),
        (0x54, "bl", "0x8250bd88"),
        (0x58, "cmpwi", "r3, 1"),
        (0x60, "cmpwi", "r3, 2"),
        (0xD8, "stw", "0x87c(r31)"),
    ]),
    ("reversal state match", 0x8250BD88, [
        (0x28, "lwz", "0x8c(r30)"),
        (0x2C, "lwz", "0x28(r31)"),
        (0x8C, "li", "r11, 0x1e"),
        (0x90, "stb", "0xa93(r30)"),
        (0x9C, "stw", "0x38(r31)"),
    ]),
    ("reversal executor site 1", 0x82550468, [
        (0x10, "li", "r7, 1"),
        (0x1C, "li", "r4, 2"),
        (0x28, "bl", "0x825b94d0"),
        (0x2C, "stw", "0xf4(r31)"),
        (0x50, "li", "r5, 0x4e2"),
        (0x5C, "stb", "0x71c8(r9)"),
        (0x70, "bl", "0x824ed500"),
    ]),
    ("reversal executor site 2", 0x825505A0, [
        (0x10, "li", "r7, 1"),
        (0x1C, "li", "r4, 2"),
        (0x28, "bl", "0x825b94d0"),
        (0x2C, "stw", "0xf4(r31)"),
        (0x50, "li", "r5, 0x4e2"),
        (0x5C, "stb", "0x71c8(r9)"),
        (0x74, "bl", "0x824ed500"),
    ]),
]


def disas_linear(img, va, nbytes):
    """Disassemble linearly, resuming after data words and past blr.

    disas_func stops at the first blr, which hides the direct-store
    fallback paths that sit after the worker path's blr. The verify
    fragments live on both paths, so this helper keeps going.
    """
    from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN
    md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
    off = img.va2off(va)
    code = img.data[off:off + nbytes]
    out = {}
    i = 0
    while i < len(code):
        got = list(md.disasm(code[i:], va + i, count=1))
        if got:
            ins = got[0]
            out[ins.address - va] = (ins.mnemonic, ins.op_str)
            i += ins.size
        else:
            i += 4
    return out


def run_verify(img):
    """Check every VERIFY entry; return (passed, failed, lines)."""
    passed, failed, lines = [], [], []
    for name, va, frags in VERIFY:
        got = disas_linear(img, va, 0x200)
        missing = []
        for off, mn, frag in frags:
            m, o = got.get(off, (None, None))
            if m != mn or (o is not None and frag not in o):
                missing.append((off, mn, frag, m, o))
        if missing:
            failed.append(name)
            lines.append("FAIL %-28s %#x" % (name, va))
            for off, mn, frag, m, o in missing:
                lines.append("     +%#x want %s %s, got %s %s"
                             % (off, mn, frag, m, o))
        else:
            passed.append(name)
            lines.append("PASS %-28s %#x" % (name, va))
    return passed, failed, lines


def main(argv):
    image_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "out", "wwe2k17_disc_unpacked.bin")
    out_path = None
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]
    img = Image(image_path)
    if len(argv) > 2 and argv[2] == "verify":
        passed, failed, lines = run_verify(img)
        # The 1.0 constant the meter-full test compares against.
        off = img.va2off(0x8217AF84)
        w, = struct.unpack(">I", img.data[off:off + 4])
        one_ok = (w == 0x3F800000)
        lines.append("%s 1.0 float @0x8217AF84 (word %08x)"
                     % ("PASS" if one_ok else "FAIL", w))
        if not one_ok:
            failed.append("1.0 float")
        else:
            passed.append("1.0 float")
        lines.append("verify: %d passed, %d failed"
                     % (len(passed), len(failed)))
        text = "\n".join(lines) + "\n"
        if out_path:
            with open(out_path, "w") as fh:
                fh.write(text)
        sys.stdout.write(text)
        return 1 if failed else 0
    words = load_words(img)
    lines = ["# Cheat match scan — WWE 2K17 disc image",
             "image: %s" % image_path,
             ".text: %#x..%#x (%d functions, %d words)"
             % (img.text_va, img.text_va + img.text_size, len(img.funcs),
                len(words)),
             ""]

    # --- Layer 1: exact layout constants (same engine family) -----------
    scans = [
        ("lwz with displacement 0xe88 (role check, char+0xE88)",
         lambda w: (w >> 26) == 32 and d16(w) == 0xE88),
        ("lwz with displacement 0x788 (stock store, char+0x788)",
         lambda w: (w >> 26) == 32 and d16(w) == 0x788),
        ("stw with displacement 0x788 (stock store)",
         lambda w: (w >> 26) == 36 and d16(w) == 0x788),
        ("lfs with displacement 0x54 (meter worker load)",
         lambda w: (w >> 26) == 48 and d16(w) == 0x54),
        ("stfs with displacement 0x4c (meter direct store)",
         lambda w: (w >> 26) == 52 and d16(w) == 0x4C),
        ("lfs with displacement 0x4c (meter direct load)",
         lambda w: (w >> 26) == 48 and d16(w) == 0x4C),
        ("addi with displacement 0x718 (stock block base)",
         lambda w: (w >> 26) == 14 and d16(w) == 0x718),
        ("mulli by 0x38 (CHP entry stride)",
         lambda w: (w >> 26) == 7 and d16(w) == 0x38),
        ("li 1250 (0x4e2, reversal move)",
         lambda w: (w >> 26) == 14 and ((w >> 16) & 0x1F) == 0
         and d16(w) == 0x4E2),
        ("cmpwi 1250 (0x4e2, reversal move test)",
         lambda w: (w >> 26) == 11 and d16(w) == 0x4E2),
        ("cmplwi 1250 (0x4e2, reversal move test)",
         lambda w: (w >> 26) == 10 and (w & 0xFFFF) == 0x4E2),
        ("fmr fD, f1 (float-arg save, meter setter shape)",
         lambda w: (w >> 26) == 63 and ((w >> 1) & 0x3FF) == 72
         and ((w >> 11) & 0x1F) == 1),
        ("stw with displacement 0x50 (stock worker store)",
         lambda w: (w >> 26) == 36 and d16(w) == 0x50),
    ]
    for title, pred in scans:
        vas = scan_words(words, pred)
        lines += report_grouped(img, title, group_by_func(img, vas))
        lines.append("")

    # --- Layer 2: float 1.0 constants and their users -----------------
    ones = float_const_vas(img, 0x3F800000)
    lines.append("## float 1.0 (0x3F800000) dwords in .data: %d" % len(ones))
    if ones:
        users = lis_users_of_set(img, words, set(ones))
        used = sorted(users)
        lines.append("of those, %d are materialized by lis+use in .text"
                     % len(used))
        for tgt in used[:40]:
            for lis_va, use_va, text, f in users[tgt][:4]:
                lines.append("  1.0 @%#x: lis @%#x use @%#x %s (func %#x)"
                             % (tgt, lis_va, use_va, text, f))
        if len(used) > 40:
            lines.append("  ... %d more 1.0 constants with users"
                         % (len(used) - 40))
    lines.append("")

    # --- Layer 3: shape scans (constants may differ in 2K17) ---------
    # Functions containing both an fmr-from-f1 and an stfs: setter shape.
    fmr_funcs = set(group_by_func(
        img, scan_words(words, lambda w: (w >> 26) == 63
                        and ((w >> 1) & 0x3FF) == 72
                        and ((w >> 11) & 0x1F) == 1)).keys())
    stfs_funcs = set(group_by_func(
        img, scan_words(words, lambda w: (w >> 26) == 52)).keys())
    both = sorted(f for f in (fmr_funcs & stfs_funcs) if f is not None)
    lines.append("## shape: function has fmr fD,f1 AND an stfs: %d" % len(both))
    lines.append("  %s" % [hex(f) for f in both[:60]])
    if len(both) > 60:
        lines.append("  ... %d more" % (len(both) - 60))
    lines.append("")

    # fcmpu (XO 0) / fcmpo (XO 32): opcode 63, XO field (w>>1)&0x3FF.
    fcmpu = scan_words(words, lambda w: (w >> 26) == 63
                       and ((w >> 1) & 0x3FF) in (0, 32))
    lines.append("## shape: fcmpu/fcmpo sites: %d sites in %d functions"
                 % (len(fcmpu), len(group_by_func(img, fcmpu))))
    lines.append("  (disassemble the shortlisted functions; the meter-full"
                 " test pairs an fcmpu with an lfs of the 1.0 constant)")

    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
