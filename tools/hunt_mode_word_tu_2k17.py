#!/usr/bin/env python3
"""Hunt the 2K17 in-match mode word in the TU 1.04 image (round 57).

    python3 tools/hunt_mode_word_tu_2k17.py IMAGE <command> [args]

    IMAGE is the unpacked TU image written by tools/xexp_unpack_2k17.py
    (default: out/wwe2k17_tu_unpacked.bin).

    classify <target>   classify every materialization site of target:
                        follow the computed address register forward to
                        the first load/store/call/compare that uses it,
                        and report (function, offset, load/store/arg).
    setters             small-immediate stores to .data globals (the
                        "set state" shape); lists globals written with
                        more than one distinct small value.
    callers <va>        direct bl/b callers of a VA (raw-word scan).
    disas <va> [n]      disassemble at a VA (resumes after data words).

All addresses printed are PE-table VAs (the addresses guest code
itself uses for data; round 56: data addresses are NOT flat). Code
addresses in this tool are PE VAs too; convert to flat with
flat = PE - 0xD400 (.text, TU) only when naming a CONFIG entry.

Method (rounds 46/55/56): function-body signature and caller
evidence, never a guessed address. The timing-block rate (+8) is an
ANTI-candidate (60 in match AND menu, 30 in scenes) and is never
reported as a mode word.
"""

import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

sys.path.insert(0, HERE)

try:
    from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN
except ImportError:  # pragma: no cover
    Cs = None

from xex_dis_2k17 import Image  # noqa: E402

LOAD_OPS = ("lwz", "lwzx", "lbz", "lhz", "lfs", "lfd", "lha", "lmw")
STORE_OPS = ("stw", "stwx", "stb", "sth", "stfs", "stfd", "stmw")
CMP_OPS = ("cmpwi", "cmpw", "cmplwi", "cmplw")


def _parse_reg(token):
    token = token.strip()
    m = re.fullmatch(r"r(\d+)", token)
    return int(m.group(1)) if m else None


def _disasm_one(img, va):
    off = img.va2off(va)
    if off is None:
        return None
    got = list(img.md.disasm(img.data[off:off + 4], va, count=1))
    return got[0] if got else None


def follow_use(img, lis_va, use_va, use_text, target, window=16):
    """Follow the register holding `target` from its use instruction.

    Returns a dict: kind in {"load", "store", "arg", "compare",
    "address-only", "unknown"}, plus "disp" (offset from target for
    load/store), "mnemonic", "at" (VA of the deciding instruction).

    The use instruction is either the address computation itself
    (addi/addis/ori completing the address into Rd) or a direct
    load/store with the low half as displacement (disp == target low
    half means offset 0). From there the register is followed forward
    until a load/store off it, a move into r3/r4 (call argument), a
    compare, a store of the register itself, or control flow.
    """
    parts = use_text.split(None, 1)
    mnem = parts[0]
    ops = parts[1] if len(parts) > 1 else ""

    # Direct load/store use: the displacement IS the low half of the
    # target, so the access is at target + 0.
    if mnem in LOAD_OPS + STORE_OPS:
        m = re.search(r"(-?0x[0-9a-f]+|-?\d+)\(r(\d+)\)", ops)
        if m:
            disp = int(m.group(1), 0)
            low = target & 0xFFFF
            if low >= 0x8000:
                low -= 0x10000
            if disp == low:
                return {"kind": "load" if mnem in LOAD_OPS else "store",
                        "disp": 0, "mnemonic": mnem, "at": use_va}
        return {"kind": "unknown", "disp": None, "mnemonic": mnem,
                "at": use_va}

    # Address computation: find the destination register.
    rd = None
    if mnem in ("addi", "addis", "ori", "oris"):
        first = ops.split(",")[0].strip()
        rd = _parse_reg(first)
    if rd is None:
        return {"kind": "unknown", "disp": None, "mnemonic": mnem,
                "at": use_va}

    cur = rd
    va = use_va + 4
    for _ in range(window):
        ins = _disasm_one(img, va)
        if ins is None:
            break
        m = ins.mnemonic
        o = ins.op_str
        # Control flow: the register does not reach a use here.
        if m in ("b", "ba", "blr", "bctr", "bctrl") or m.startswith(("bc", "bl")):
            if m.startswith("bl") or m == "bctrl":
                # A call with the register as r3/r4 is the arg case;
                # a plain call before any use ends the trail.
                if cur in (3, 4):
                    return {"kind": "arg", "disp": None, "mnemonic": m,
                            "at": va}
            return {"kind": "address-only", "disp": None,
                    "mnemonic": m, "at": va}
        # Load/store off the tracked register.
        if m in LOAD_OPS + STORE_OPS:
            mm = re.search(r"(-?0x[0-9a-f]+|-?\d+)\(r(\d+)\)", o)
            if mm and int(mm.group(2)) == cur:
                return {"kind": "load" if m in LOAD_OPS else "store",
                        "disp": int(mm.group(1), 0), "mnemonic": m,
                        "at": va}
            # A load/store off another register does not kill the
            # trail unless it overwrites the tracked register.
            first = o.split(",")[0].strip()
            if m in LOAD_OPS and _parse_reg(first) == cur:
                return {"kind": "address-only", "disp": None,
                        "mnemonic": m, "at": va}
            va += 4
            continue
        # Move into another register: keep following the value.
        if m in ("mr", "or"):
            dst = _parse_reg(o.split(",")[0])
            src = _parse_reg(o.split(",")[1]) if "," in o else None
            if src == cur and dst is not None:
                cur = dst
                va += 4
                continue
            if dst == cur:
                return {"kind": "address-only", "disp": None,
                        "mnemonic": m, "at": va}
            va += 4
            continue
        # Compare of the tracked register (address or a value in it).
        if m in CMP_OPS:
            regs = [_parse_reg(t) for t in o.split(",")]
            if cur in regs:
                return {"kind": "compare", "disp": None, "mnemonic": m,
                        "at": va}
            va += 4
            continue
        # Any instruction writing the tracked register kills the trail.
        first = o.split(",")[0].strip()
        if _parse_reg(first) == cur:
            return {"kind": "address-only", "disp": None,
                    "mnemonic": m, "at": va}
        va += 4
    return {"kind": "address-only", "disp": None, "mnemonic": None,
            "at": None}


def classify_sites(img, target):
    """[(lis_va, use_va, use_text, func_start, follow_dict)]."""
    out = []
    for lis_va, use_va, use_text, func in img.find_addr_users(target):
        out.append((lis_va, use_va, use_text, func,
                    follow_use(img, lis_va, use_va, use_text, target)))
    return out


def find_setters(img, lo=0, hi=64, window=12):
    """Small-immediate stores to .data globals.

    Scans .text for lis rD, hi (base inside img .data) followed within
    `window` instructions by stw rS, disp(rD), where rS was loaded by
    li with a small immediate (lo..hi) in between. Returns
    [(global_va, value, lis_va, func_start)]. The pattern is the
    "set state" shape: a function writing a small enum/flag to a
    global. A global written with several distinct small values from
    one or a few functions is a mode-word suspect; a global written
    with one value, or a whole stride-0x38 array of them, is not.
    """
    data = img.sections[".data"]
    data_lo = img.image_base + data[0]
    data_hi = data_lo + max(data[1], data[2])
    hits = []
    for off in range(img.text_off, img.text_off + img.text_size - 4, 4):
        w, = struct.unpack(">I", img.data[off:off + 4])
        if (w >> 26) != 15 or ((w >> 16) & 0x1F) != 0:
            continue
        rd = (w >> 21) & 0x1F
        base = ((w & 0xFFFF) << 16) & 0xFFFFFFFF
        if not (data_lo <= base < data_hi):
            continue
        va = img.text_va + (off - img.text_off)
        li_vals = {}
        for k in range(1, window + 1):
            ins = _disasm_one(img, va + 4 * k)
            if ins is None:
                break
            m, o = ins.mnemonic, ins.op_str
            if m == "li":
                mm = re.match(r"r(\d+), (-?\d+)", o)
                if mm:
                    li_vals[int(mm.group(1))] = int(mm.group(2))
            if m == "stw":
                mm = re.search(r"r(\d+), (-?0x[0-9a-f]+|-?\d+)\(r(\d+)\)", o)
                if mm and int(mm.group(3)) == rd:
                    disp = int(mm.group(2), 0)
                    src = int(mm.group(1))
                    if src in li_vals and lo <= li_vals[src] <= hi:
                        f = img.func_of(va)
                        hits.append((base + disp, li_vals[src], va,
                                     f[0] if f else None))
                break
            if m in ("b", "ba", "blr", "bctr", "bctrl") \
                    or m.startswith(("bc", "bl")):
                break
            first = o.split(",")[0].strip()
            if first == "r%d" % rd:
                break
    return hits


def summarize(rows):
    """{(kind, disp): count} plus per-function counts."""
    by_kind = {}
    by_func = {}
    for lis_va, _uv, _ut, func, f in rows:
        key = (f["kind"], f["disp"])
        by_kind[key] = by_kind.get(key, 0) + 1
        by_func[func] = by_func.get(func, 0) + 1
    return by_kind, by_func


def main(argv):
    if Cs is None:
        raise SystemExit("capstone is required (pip install capstone)")
    image_path = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else None
    if image_path is None:
        image_path = os.path.join(ROOT, "out", "wwe2k17_tu_unpacked.bin")
        args = argv[1:]
    else:
        args = argv[2:]
    img = Image(image_path)
    if not args:
        print("entry=%#x image_base=%#x .text=%#x..%#x functions=%d"
              % (img.entry, img.image_base, img.text_va,
                 img.text_va + img.text_size, len(img.funcs)))
        return 0
    cmd, rest = args[0], args[1:]
    if cmd == "classify":
        target = int(rest[0], 0)
        rows = classify_sites(img, target)
        by_kind, by_func = summarize(rows)
        print("sites of %#x: %d in %d functions" % (target, len(rows), len(by_func)))
        print("by (kind, offset):")
        for (kind, disp), n in sorted(by_kind.items(), key=lambda kv: -kv[1]):
            print("  %-10s disp=%s: %d" % (kind, hex(disp) if disp is not None else "-", n))
        print("top functions:")
        for f, n in sorted(by_func.items(), key=lambda kv: -kv[1])[:15]:
            print("  func %#x: %d" % (f, n))
        return 0
    if cmd == "setters":
        rows = find_setters(img)
        by_global = {}
        for g, v, va, f in rows:
            by_global.setdefault(g, set()).add(v)
        print("small-immediate stores: %d to %d globals"
              % (len(rows), len(by_global)))
        multi = {g: sorted(v) for g, v in by_global.items() if len(v) > 1}
        print("globals with >1 distinct small value: %d" % len(multi))
        for g, vs in sorted(multi.items()):
            funcs = sorted({f for gg, _v, _va, f in rows if gg == g})
            print("  %#x <- %s (funcs %s)"
                  % (g, vs, [hex(x) for x in funcs[:4]]))
        return 0
    if cmd == "callers":
        target = int(rest[0], 0)
        bl = img.scan_branch_to(target, link=True)
        b = img.scan_branch_to(target, link=False)
        print("bl callers of %#x (%d): %s" % (target, len(bl), [hex(x) for x in bl]))
        print("b  callers of %#x (%d): %s" % (target, len(b), [hex(x) for x in b]))
        return 0
    if cmd == "disas":
        for a, m, o in img.disas_func(int(rest[0], 0), int(rest[1], 0) if len(rest) > 1 else 0x800):
            print("  %08X  %-8s %s" % (a, m, o))
        return 0
    raise SystemExit("unknown command: %s" % cmd)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
