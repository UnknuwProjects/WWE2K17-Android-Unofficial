#!/usr/bin/env python3
"""Targeted static hunt for round 48: character table, per-frame tick,
human-seat and team gates in the WWE 2K17 disc image.

    python3 tools/hunt_table_tick_2k17.py [IMAGE] [--out FILE] [dump]

Round 48 of work/2K17-CHEATS.md. Round 46 proved the five cheat
functions; what still blocks the tab is (1) the character table +
slot stride, (2) a game-thread per-frame tick, (3) the in-match gate
and the team-match gate. This tool gathers, in one image pass, the
evidence for all three:

  * direct callers (bl and b) of every round-46 function, so the
    caller chain can be walked up toward the table and the tick;
  * lis+use materializations of the CHP globals (0x8356B734,
    0x835670FC) — who reads/writes the table pointer;
  * raw-word scans for the family offsets (role 0xFB0, index 0x5FC,
    object +0xD24, stock +0x7E4, flag +0x50) — who else touches
    those fields;
  * a mulli-immediate histogram — candidate table strides;
  * linear disassembly dumps (past blr, resuming after data words)
    of the functions the report names as evidence.

Reads the image only; writes nothing except the optional report file
and, with the `dump` subcommand, the out/ disassembly files.

Usage:
    python3 tools/hunt_table_tick_2k17.py [IMAGE] [--out FILE]
    python3 tools/hunt_table_tick_2k17.py [IMAGE] dump
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from xex_dis_2k17 import Image  # noqa: E402
from match_cheats_2k17 import (  # noqa: E402
    d16, load_words, scan_words, group_by_func, report_grouped,
    lis_users_of_set, disas_linear)

# Round-46 proven addresses (work/2K17-CHEAT-HUNT-46.md). Every
# caller list below is read off the disc image, never guessed.
TARGETS = {
    "validator 0x82527560": 0x82527560,
    "cap 0x825411E0": 0x825411E0,
    "stock getter 0x82541288": 0x82541288,
    "stock setter 0x82541300": 0x82541300,
    "has-stock 0x82541398": 0x82541398,
    "stock dec 0x82541428": 0x82541428,
    "stock inc 0x825440B8": 0x825440B8,
    "meter getter 0x825414D0": 0x825414D0,
    "meter setter 0x82541548": 0x82541548,
    "meter-full 0x825415C0": 0x825415C0,
    "meter fill 0x82544230": 0x82544230,
    "add-N loop 0x82544150": 0x82544150,
    "worker stock load 0x82526BE0": 0x82526BE0,
    "worker stock store 0x82526C08": 0x82526C08,
    "worker stock inc 0x82526C28": 0x82526C28,
    "worker meter load 0x82526C58": 0x82526C58,
    "worker meter cond-store 0x82526C88": 0x82526C88,
    "reversal test 0x825B94D0": 0x825B94D0,
    "reversal state match 0x8250BD88": 0x8250BD88,
    "reversal gate 0x8250BB10": 0x8250BB10,
    "move starter 0x824ED500": 0x824ED500,
    "executor fn 0x8254E230": 0x8254E230,
    "executor site 2 fn 0x825505A0": 0x825505A0,
}

# Globals the family prologue reads (round 46).
GLOBALS = [0x8356B734, 0x835670FC, 0x837A71C8]

# Functions dumped with `dump` (name, start VA, bytes).
DUMPS = [
    ("validator_825274e8", 0x825274E8, 0x3A0),
    ("meter_loop_caller_82527460", 0x82527460, 0x180),
    ("stock_setter_caller_8252b050", 0x8252B050, 0x200),
    ("addn_loop_82544150", 0x82544150, 0x180),
    ("addn_caller_82545df0", 0x82545DF0, 0x200),
    ("executor_fn_8254e230", 0x8254E230, 0x600),
    ("executor_site2_825505a0", 0x825505A0, 0x110),
    ("reversal_gate_8250bb10", 0x8250BB10, 0x200),
    ("stock_getter_82541288", 0x82541288, 0x100),
    ("meter_setter_82541548", 0x82541548, 0x100),
]

# Phase-2 targets: the caller chain above the family / executor, the
# CHP constructor, the resolver, and the role/index writers.
TARGETS2 = {
    "meter reset 0x82527418": 0x82527418,
    "chp cluster 0x825458b0": 0x825458B0,
    "momentum fn 0x825db708": 0x825DB708,
    "momentum fn 0x8254cb60": 0x8254CB60,
    "executor-site-2 caller 0x82551e08": 0x82551E08,
    "CHP constructor 0x825275a8": 0x825275A8,
    "resolver 0x82733cd0": 0x82733CD0,
    "finisher seq 0x825db630": 0x825DB630,
    "add-N caller head 0x82545d28": 0x82545D28,
}

DUMPS2 = [
    ("meter_reset_82527418", 0x82527418, 0x200),
    ("chp_cluster_825458b0", 0x825458B0, 0x500),
    ("momentum_825db708", 0x825DB708, 0x300),
    ("momentum_8254cb60", 0x8254CB60, 0x300),
    ("exec2_caller_82551e08", 0x82551E08, 0x500),
    ("resolver_82733cd0", 0x82733CD0, 0x100),
    ("role_writer_8264c550", 0x8264C550, 0x500),
    ("role_writer_82547058", 0x82547058, 0x200),
    ("stock_reader_8234c638", 0x8234C638, 0x200),
    ("stock_reader_82545408", 0x82545408, 0x200),
    ("addn_caller_head_82545d28", 0x82545D28, 0x300),
    ("stock_reader_8254d530", 0x8254D530, 0x200),
]


def run_phase2(img):
    lines = ["# Round-48 phase 2 — caller chain + corrected global scan",
             ""]
    words = load_words(img)
    branches = all_branch_targets(img, words)
    lines.append("## 1. Direct callers of the phase-2 targets")
    for name, tgt in TARGETS2.items():
        bl, b = callers_of(branches, tgt)
        lines.append("%s (%#x): bl=%d b=%d" % (name, tgt, len(bl), len(b)))
        if bl:
            by_func = {}
            for site in bl:
                f = img.func_of(site)
                by_func.setdefault(f[0] if f else None, []).append(site)
            for f in sorted(by_func, key=lambda k: (k is None, k)):
                lines.append("    func %#x: %s"
                             % (f, [hex(s) for s in by_func[f]]))
        if b:
            lines.append("    b sites: %s" % [hex(s) for s in b])
    lines.append("")

    lines.append("## 2. Corrected lis+use scan of the CHP globals")
    users = lis_users_of_set(img, words, set(GLOBALS))
    for tgt in GLOBALS:
        hits = users.get(tgt, [])
        lines.append("  %#x: %d sites" % (tgt, len(hits)))
        for lis_va, use_va, text, f in hits:
            lines.append("    lis @%#x use @%#x %s (func %#x)"
                         % (lis_va, use_va, text, f))
    lines.append("")

    scans = [
        ("stw displacement 0x5fc (index field write)",
         lambda w: (w >> 26) == 36 and d16(w) == 0x5FC),
        ("stw displacement 0xd24 (object +0xD24 write)",
         lambda w: (w >> 26) == 36 and d16(w) == 0xD24),
        ("lwz displacement 0xb34 (char+0xB34)",
         lambda w: (w >> 26) == 32 and d16(w) == 0xB34),
        ("lwz displacement 0x354 (char+0x354)",
         lambda w: (w >> 26) == 32 and d16(w) == 0x354),
    ]
    for title, pred in scans:
        vas = scan_words(words, pred)
        lines += report_grouped(img, title, group_by_func(img, vas))
        lines.append("")
    return "\n".join(lines) + "\n"


# Phase 3: the singleton flags, the 9-slot table base, the role-3
# writers, and the remaining function heads.
DUMPS3 = [
    ("update_head_82545600", 0x82545600, 0x600),
    ("role_setup_rest_8264ca50", 0x8264CA50, 0x700),
    ("teammate_search_rest_82552304", 0x82552304, 0x300),
    ("chp_factory_825298f0", 0x825298F0, 0x200),
    ("chp_global_reader_823951f8", 0x823951F8, 0x300),
    ("d24_writer_823417b8", 0x823417B8, 0x300),
    ("role_writer_82547010", 0x82547010, 0x200),
    ("role_writer_82547370", 0x82547370, 0x200),
    ("role_writer_825476c0", 0x825476C0, 0x200),
    ("test_a_822593d8", 0x822593D8, 0x80),
    ("test_b_822591f8", 0x822591F8, 0x80),
]

TARGETS3 = {
    "update fn head 0x82545778": 0x82545778,
    "teammate search 0x825521c0": 0x825521C0,
    "dispatcher 0x82551e08": 0x82551E08,
    "role setup 0x8264c598": 0x8264C598,
    "CHP factory 0x825298f0": 0x825298F0,
    "test A 0x822593d8": 0x822593D8,
    "test B 0x822591f8": 0x822591F8,
}


def run_phase3(img):
    """Resolver-call followers + table-base users + phase-3 callers.

    The resolver 0x82733CD0 returns the singleton 0x8356ECF8. Its
    flag bytes (+0x0E, +0x3A, +0x3D, +0x3B7A) are read by the
    validator and the X-object constructor, but they are WRITTEN by
    code that calls the resolver and then stores through r3 — a
    pattern the lis+use scan cannot see (r3 comes from a call, not
    a lis). So: for every bl to the resolver, disassemble the next
    40 instructions and report any load/store with a displacement
    in {0x0E, 0x3A, 0x3D, 0x3B7A} off r3 (or a register mr'd from
    r3). Loads name the readers; stores name the writers.
    """
    from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN
    md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
    lines = ["# Round-48 phase 3 — singleton flags + table base + callers",
             ""]
    words = load_words(img)
    branches = all_branch_targets(img, words)
    lines.append("## 1. Direct callers of the phase-3 targets")
    for name, tgt in TARGETS3.items():
        bl, b = callers_of(branches, tgt)
        lines.append("%s (%#x): bl=%d b=%d" % (name, tgt, len(bl), len(b)))
        if bl:
            by_func = {}
            for site in bl:
                f = img.func_of(site)
                by_func.setdefault(f[0] if f else None, []).append(site)
            for f in sorted(by_func, key=lambda k: (k is None, k)):
                lines.append("    func %#x: %s"
                             % (f, [hex(s) for s in by_func[f]]))
        if b:
            lines.append("    b sites: %s" % [hex(s) for s in b])
    lines.append("")

    lines.append("## 2. Corrected lis+use scan of the 9-slot table base")
    users = lis_users_of_set(img, words, {0x834F5D80})
    hits = users.get(0x834F5D80, [])
    lines.append("  0x834f5d80: %d sites" % len(hits))
    for lis_va, use_va, text, f in hits:
        lines.append("    lis @%#x use @%#x %s (func %#x)"
                     % (lis_va, use_va, text, f))
    lines.append("")

    lines.append("## 3. Resolver-call followers (singleton 0x8356ecf8 flags)")
    resolver_sites, _ = branches.get(0x82733CD0, ([], []))
    lines.append("  bl 0x82733cd0 sites: %d" % len(resolver_sites))
    flag_disps = {0x0E, 0x3A, 0x3D, 0x3B7A}
    readers, writers = {}, {}
    for site in resolver_sites:
        f = img.func_of(site)
        fstart = f[0] if f else None
        off = img.va2off(site + 4)
        code = img.data[off:off + 40 * 4]
        regs = {3}  # registers holding the resolver result
        for ins in md.disasm(code, site + 4):
            ops = ins.op_str
            # track mr rD, r3 (or rD, rS where rS is tracked)
            m = re_match_mr(ops)
            if m:
                dst, src = m
                if src in regs:
                    regs.add(dst)
                elif dst in regs:
                    regs.discard(dst)
                continue
            m2 = re_match_disp(ops)
            if m2:
                disp, base = m2
                if disp in flag_disps and base in regs:
                    key = (fstart, ins.mnemonic, disp)
                    if ins.mnemonic.startswith(("st",)):
                        writers.setdefault(key, []).append(ins.address)
                    else:
                        readers.setdefault(key, []).append(ins.address)
            if ins.mnemonic == "blr":
                break
            if ins.mnemonic in ("b", "bl", "bla", "bctrl", "bctr"):
                break
    lines.append("  flag-byte readers (func, insn, disp): %d groups"
                 % len(readers))
    for (f, mn, disp), vas in sorted(readers.items()):
        lines.append("    func %#x %s +0x%x: %d sites %s"
                     % (f, mn, disp, len(vas),
                        [hex(v) for v in vas[:6]]))
    lines.append("  flag-byte writers (func, insn, disp): %d groups"
                 % len(writers))
    for (f, mn, disp), vas in sorted(writers.items()):
        lines.append("    func %#x %s +0x%x: %d sites %s"
                     % (f, mn, disp, len(vas),
                        [hex(v) for v in vas[:6]]))
    lines.append("")
    return "\n".join(lines) + "\n"


def re_match_mr(ops):
    """(dst, src) for 'mr rD, rS', else None."""
    import re
    m = re.match(r"r(\d+), r(\d+)$", ops.strip())
    if m:
        return (int(m.group(1)), int(m.group(2)))
    return None


def re_match_disp(ops):
    """(disp, base_reg) for 'X disp(rB)' operand forms, else None."""
    import re
    m = re.search(r"(-?0x[0-9a-f]+|-?\d+)\(r(\d+)\)", ops)
    if m:
        return (int(m.group(1), 0), int(m.group(2)))
    return None


def all_branch_targets(img, words):
    """One pass over .text: {target: ([bl sites], [b sites])}."""
    out = {}
    for va, w in words:
        if (w >> 26) != 18 or (w & 2) != 0:
            continue
        li = w & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        tgt = va + li
        slot = out.setdefault(tgt, ([], []))
        slot[0 if (w & 1) else 1].append(va)
    return out


def callers_of(branches, target):
    bl, b = branches.get(target, ([], []))
    return bl, b


def mulli_histogram(words):
    """{immediate: count} for mulli (opcode 7) across .text."""
    hist = {}
    for _va, w in words:
        if (w >> 26) == 7:
            hist[d16(w)] = hist.get(d16(w), 0) + 1
    return hist


def format_disas(img, va, nbytes):
    lines = []
    for off, (mn, ops) in sorted(disas_linear(img, va, nbytes).items()):
        lines.append("  %08X  %-8s %s" % (va + off, mn, ops))
    return lines


def run_report(img):
    lines = ["# Round-48 hunt — character table, tick, human/team gates",
             "image: .text %#x..%#x (%d functions)"
             % (img.text_va, img.text_va + img.text_size, len(img.funcs)),
             ""]
    words = load_words(img)
    branches = all_branch_targets(img, words)

    # --- 1. Callers of every round-46 function ----------------------
    lines.append("## 1. Direct callers (one pass, bl + b)")
    for name, tgt in TARGETS.items():
        bl, b = callers_of(branches, tgt)
        lines.append("%s (%#x): bl=%d b=%d" % (name, tgt, len(bl), len(b)))
        if bl:
            by_func = {}
            for site in bl:
                f = img.func_of(site)
                by_func.setdefault(f[0] if f else None, []).append(site)
            for f in sorted(by_func, key=lambda k: (k is None, k)):
                lines.append("    func %#x: %s"
                             % (f, [hex(s) for s in by_func[f]]))
        if b:
            lines.append("    b sites: %s" % [hex(s) for s in b])
    lines.append("")

    # --- 2. Users of the CHP globals --------------------------------
    lines.append("## 2. lis+use materializations of the CHP globals")
    users = lis_users_of_set(img, words, set(GLOBALS))
    for tgt in GLOBALS:
        hits = users.get(tgt, [])
        lines.append("  %#x: %d sites" % (tgt, len(hits)))
        for lis_va, use_va, text, f in hits:
            lines.append("    lis @%#x use @%#x %s (func %#x)"
                         % (lis_va, use_va, text, f))
    lines.append("")

    # --- 3. Family-offset scans --------------------------------------
    scans = [
        ("lwz displacement 0xfb0 (role field)", lambda w: (w >> 26) == 32 and d16(w) == 0xFB0),
        ("stw displacement 0xfb0 (role field write)", lambda w: (w >> 26) == 36 and d16(w) == 0xFB0),
        ("lwz displacement 0x5fc (index field)", lambda w: (w >> 26) == 32 and d16(w) == 0x5FC),
        ("lwz displacement 0xd24 (object +0xD24)", lambda w: (w >> 26) == 32 and d16(w) == 0xD24),
        ("lwz displacement 0x7e4 (stock direct)", lambda w: (w >> 26) == 32 and d16(w) == 0x7E4),
        ("stw displacement 0x7e4 (stock direct write)", lambda w: (w >> 26) == 36 and d16(w) == 0x7E4),
        ("lwz displacement 0x50 (flag field)", lambda w: (w >> 26) == 32 and d16(w) == 0x50),
        ("lbz displacement 0x50 (flag byte)", lambda w: (w >> 26) == 34 and d16(w) == 0x50),
        ("lwz displacement 0x20 (comp link)", lambda w: (w >> 26) == 32 and d16(w) == 0x20),
        ("mulli by 0x38 (CHP stride)", lambda w: (w >> 26) == 7 and d16(w) == 0x38),
    ]
    for title, pred in scans:
        vas = scan_words(words, pred)
        lines += report_grouped(img, title, group_by_func(img, vas))
        lines.append("")

    # --- 4. mulli-immediate histogram (candidate table strides) ------
    hist = mulli_histogram(words)
    lines.append("## 4. mulli immediates (top 30 by count)")
    for imm, cnt in sorted(hist.items(), key=lambda kv: -kv[1])[:30]:
        lines.append("  0x%x (%d): %d sites" % (imm & 0xFFFF, imm, cnt))
    lines.append("")

    return "\n".join(lines) + "\n"


def run_dump(img, out_dir):
    made = []
    for name, va, nbytes in DUMPS:
        path = os.path.join(out_dir, "r48_%s.txt" % name)
        with open(path, "w") as fh:
            fh.write("# %s @ %#x (%d bytes)\n" % (name, va, nbytes))
            fh.write("\n".join(format_disas(img, va, nbytes)) + "\n")
        made.append(path)
    return made


def main(argv):
    image_path = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else None
    if image_path is None:
        image_path = os.path.join(
            os.path.dirname(HERE), "out", "wwe2k17_disc_unpacked.bin")
        args = argv[1:]
    else:
        args = argv[2:]
    out_path = None
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]
    img = Image(image_path)
    if args and args[0] == "dump":
        out_dir = os.path.join(os.path.dirname(HERE), "out")
        for p in run_dump(img, out_dir):
            print("wrote %s" % p)
        return 0
    if args and args[0] == "dump2":
        out_dir = os.path.join(os.path.dirname(HERE), "out")
        for name, va, nbytes in DUMPS2:
            path = os.path.join(out_dir, "r48_%s.txt" % name)
            with open(path, "w") as fh:
                fh.write("# %s @ %#x (%d bytes)\n" % (name, va, nbytes))
                fh.write("\n".join(format_disas(img, va, nbytes)) + "\n")
            print("wrote %s" % path)
        return 0
    if args and args[0] == "phase2":
        text = run_phase2(img)
        if out_path:
            with open(out_path, "w") as fh:
                fh.write(text)
        sys.stdout.write(text)
        return 0
    if args and args[0] == "dump3":
        out_dir = os.path.join(os.path.dirname(HERE), "out")
        for name, va, nbytes in DUMPS3:
            path = os.path.join(out_dir, "r48_%s.txt" % name)
            with open(path, "w") as fh:
                fh.write("# %s @ %#x (%d bytes)\n" % (name, va, nbytes))
                fh.write("\n".join(format_disas(img, va, nbytes)) + "\n")
            print("wrote %s" % path)
        return 0
    if args and args[0] == "phase3":
        text = run_phase3(img)
        if out_path:
            with open(out_path, "w") as fh:
                fh.write(text)
        sys.stdout.write(text)
        return 0
    text = run_report(img)
    if out_path:
        with open(out_path, "w") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
