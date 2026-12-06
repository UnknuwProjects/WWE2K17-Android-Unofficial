#!/usr/bin/env python3
"""Disassemble the unpacked WWE 2K17 disc image (PowerPC, big-endian).

    python3 tools/xex_dis_2k17.py IMAGE <command> [args]

    IMAGE is the unpacked image written by tools/xex_unpack_2k17.py
    (default: out/wwe2k17_disc_unpacked.bin).

    disas <va> [nbytes]   disassemble at a VA (resumes after data words)
    func  <va>            function start/size from .pdata + disassembly
    callers <va>          direct bl/b callers of a VA (raw-word scan)
    users <va>            lis/addi-style materializations of a VA
    string <va>           NUL-terminated string at a VA

The loader reads the PE section table for VA mapping and the .pdata
section for the function map. Two format facts, both read off the
real image (round 45):

  * .pdata entries are 8 bytes: (function-start VA, unwind word
    0x4000xxxx). 54,856 starts lie inside .text. Some entries are
    interior labels of a larger function rather than true entries
    (e.g. 0x82970598 is a fall-through join inside the code starting
    at 0x829704C8), so func_of() sizes are "until the next start",
    an approximation, not a promise.
  * Direct callers are found by scanning raw words for opcode-18
    b/bl with a sign-extended LI that lands on the target. This is
    the reliable search: Capstone linear disassembly stops at the
    first data word inside code. Many game functions have NO direct
    caller at all -- the game reaches them through vtables (bctrl).
"""

import bisect
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

try:
    from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN
except ImportError:  # pragma: no cover
    Cs = None


class Image:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        data = self.data
        if data[:2] != b"MZ":
            raise ValueError("%s is not a decrypted PE image (no MZ)" % path)
        pe = struct.unpack("<I", data[0x3C:0x40])[0]
        if data[pe:pe + 4] != b"PE\0\0":
            raise ValueError("no PE signature at e_lfanew %#x" % pe)
        self.machine, self.nsec = struct.unpack("<HH", data[pe + 4:pe + 8])
        optsize, = struct.unpack("<H", data[pe + 20:pe + 22])
        opt = pe + 24
        entry_rva, = struct.unpack("<I", data[opt + 16:opt + 20])
        self.image_base, = struct.unpack("<I", data[opt + 28:opt + 32])
        self.entry = self.image_base + entry_rva
        sec_off = opt + optsize
        self.sections = {}
        for i in range(self.nsec):
            s = data[sec_off + 40 * i:sec_off + 40 * (i + 1)]
            name = s[:8].rstrip(b"\0").decode("ascii", "replace")
            vsz, va, rawsz, rawoff = struct.unpack("<IIII", s[8:24])
            self.sections[name] = (va, vsz, rawsz, rawoff)
        text = self.sections[".text"]
        self.text_va = self.image_base + text[0]
        self.text_off = text[3]
        self.text_size = text[2]
        self._load_pdata()
        self.md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)

    def _load_pdata(self):
        va, _vsz, rawsz, rawoff = self.sections[".pdata"]
        blob = self.data[rawoff:rawoff + rawsz]
        starts = set()
        for i in range(0, len(blob) - 8, 8):
            start, _unwind = struct.unpack(">II", blob[i:i + 8])
            if self.text_va <= start < self.text_va + self.text_size:
                starts.add(start)
        self.funcs = sorted(starts)

    def va2off(self, va):
        rva = va - self.image_base
        for _name, (sva, vsz, rawsz, rawoff) in self.sections.items():
            if sva <= rva < sva + max(vsz, rawsz):
                return rawoff + (rva - sva)
        return None

    def func_of(self, va):
        """(start, size) of the .pdata entry containing va, or None."""
        j = bisect.bisect_right(self.funcs, va) - 1
        if j < 0:
            return None
        start = self.funcs[j]
        end = self.funcs[j + 1] if j + 1 < len(self.funcs) else self.text_va + self.text_size
        return (start, end - start)

    def disas_func(self, va, maxbytes=0x800):
        """Disassemble from va until blr, resuming after data words."""
        off = self.va2off(va)
        if off is None:
            raise ValueError("VA %#x is not mapped" % va)
        code = self.data[off:off + maxbytes]
        out = []
        i = 0
        while i < len(code):
            got = list(self.md.disasm(code[i:], va + i, count=1))
            if got:
                ins = got[0]
                out.append((ins.address, ins.mnemonic, ins.op_str))
                i += ins.size
                if ins.mnemonic == "blr":
                    break
            else:
                out.append((va + i, ".word", "%08x" % struct.unpack(">I", code[i:i + 4])[0]))
                i += 4
        return out

    def scan_branch_to(self, target, link=True):
        """VAs of direct b (link=False) or bl (link=True) to target."""
        hits = []
        for off in range(self.text_off, self.text_off + self.text_size - 4, 4):
            w, = struct.unpack(">I", self.data[off:off + 4])
            if (w >> 26) != 18 or (w & 2) != 0:
                continue
            if bool(w & 1) != link:
                continue
            li = w & 0x03FFFFFC
            if li & 0x02000000:
                li -= 0x04000000
            va = self.text_va + (off - self.text_off)
            if va + li == target:
                hits.append(va)
        return hits

    def find_addr_users(self, target):
        """Sites that materialize target as lis + a use within 8 insns.

        Returns [(lis_va, use_va, use_text, func_start)]. The address
        is built as (imm << 16) + sign-extended displacement, so the
        use may be an addi/ori or any load/store with a displacement
        off the lis register. The displacement regex accepts a leading
        minus (round 49: port of the round-48 fix — Capstone prints a
        negative displacement as "-0x48cc", not "0x-48cc"). The scan stops at the first instruction
        that overwrites the register or branches, so a hit means the
        lis value genuinely flows into the use (the compiler often
        interleaves other work between the lis and the use: the
        Play_MUS template is loaded 4 instructions after its lis).
        A lis whose register is never used with the matching
        displacement is not a hit.
        """
        hits = []
        for off in range(self.text_off, self.text_off + self.text_size - 8, 4):
            w, = struct.unpack(">I", self.data[off:off + 4])
            if (w >> 26) != 15 or ((w >> 16) & 0x1F) != 0:
                continue
            rd = (w >> 21) & 0x1F
            base = ((w & 0xFFFF) << 16) & 0xFFFFFFFF
            va = self.text_va + (off - self.text_off)
            for k in range(1, 9):
                o2 = off + 4 * k
                if o2 >= self.text_off + self.text_size:
                    break
                ins = list(self.md.disasm(self.data[o2:o2 + 4], va + 4 * k, count=1))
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
                if d is not None and (base + d) & 0xFFFFFFFF == target:
                    f = self.func_of(va)
                    hits.append((va, va + 4 * k, ins.mnemonic + " " + ops,
                                 f[0] if f else None))
                    break
                # The lis value dies here: overwritten, or control flow
                # leaves (a call clobbers r11-style volatiles; a branch
                # may not reach the use at all).
                first = ops.split(",")[0].strip()
                if first == "r%d" % rd:
                    break
                if ins.mnemonic == "b" or ins.mnemonic.startswith(("bc", "bl")) \
                        or ins.mnemonic in ("ba", "bla", "bctr", "bctrl"):
                    break
        return hits

    def read_string(self, va, maxlen=120):
        off = self.va2off(va)
        if off is None:
            raise ValueError("VA %#x is not mapped" % va)
        end = self.data.find(b"\0", off)
        return self.data[off:end][:maxlen]


def _va(arg):
    return int(arg, 0)


def main(argv):
    if Cs is None:
        raise SystemExit("capstone is required (pip install capstone)")
    image_path = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else None
    if image_path is None:
        image_path = os.path.join(ROOT, "out", "wwe2k17_disc_unpacked.bin")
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
    if cmd == "disas":
        for a, m, o in img.disas_func(_va(rest[0]), int(rest[1], 0) if len(rest) > 1 else 0x800):
            print("  %08X  %-8s %s" % (a, m, o))
    elif cmd == "func":
        f = img.func_of(_va(rest[0]))
        print("func: start=%#x size=%#x" % f if f else "func: none")
        if f:
            for a, m, o in img.disas_func(f[0], f[1] + 0x40):
                print("  %08X  %-8s %s" % (a, m, o))
    elif cmd == "callers":
        target = _va(rest[0])
        bl = img.scan_branch_to(target, link=True)
        b = img.scan_branch_to(target, link=False)
        print("bl callers of %#x (%d): %s" % (target, len(bl), [hex(x) for x in bl]))
        print("b  callers of %#x (%d): %s" % (target, len(b), [hex(x) for x in b]))
    elif cmd == "users":
        target = _va(rest[0])
        hits = img.find_addr_users(target)
        print("materializations of %#x (%d):" % (target, len(hits)))
        for va, uva, text, f in hits:
            print("  lis @%#x use @%#x %s (func %#x)" % (va, uva, text, f))
    elif cmd == "string":
        print(repr(img.read_string(_va(rest[0]))))
    else:
        raise SystemExit("unknown command: %s" % cmd)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
