#!/usr/bin/env python3
"""Tests for tools/hunt_mode_word_tu_2k17.py (round 57).

Run: python3 tools/test_hunt_mode_word_tu_2k17.py [GAME_DATA_ROOT]
The synthetic half needs no game data; the ground-truth half needs
the unpacked TU image at <root>/wwe2k17_tu_unpacked.bin (or
./out/wwe2k17_tu_unpacked.bin). The follow logic is unit-tested on
hand-built instruction streams through a fake image; the counts are
locked against the real TU image.
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN

import hunt_mode_word_tu_2k17 as h


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    return bool(cond)


class FakeImage:
    """Minimal Image stand-in: raw words at VAs, capstone disassembly."""

    def __init__(self, words, base_va):
        self.md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
        self.base = base_va
        self.words = words

    def va2off(self, va):
        idx = (va - self.base) // 4
        if 0 <= idx < len(self.words):
            return idx * 4
        return None

    @property
    def data(self):
        return b"".join(struct.pack(">I", w) for w in self.words)


def _enc(op, rd, ra, imm):
    """Encode a D-form instruction word (opcode, rd, ra, imm16)."""
    return (op << 26) | (rd << 21) | (ra << 16) | (imm & 0xFFFF)


def _enc_xo(op, rd, ra, rb, xo):
    return (op << 26) | (rd << 21) | (ra << 16) | (rb << 11) | (xo << 1)


# Opcodes: addi 14, lwz 32, stw 36, mr is or(31,444) with rb=ra.
def run_synthetic():
    ok = True
    base = 0x82000000
    # Stream 1: addi r10, r11, 0x4710; lwz r9, 8(r10)  -> load disp 8.
    words = [_enc(14, 10, 11, 0x4710), _enc(32, 9, 10, 8)]
    img = FakeImage(words, base)
    f = h.follow_use(img, base, base, "addi r10, r11, 0x4710", 0x837C4710)
    ok &= check("synthetic: addi then lwz +8 -> load disp 8",
                f["kind"] == "load" and f["disp"] == 8)
    # Stream 2: addi r10, r11, 0x4710; stw r9, 12(r10) -> store disp 12.
    words = [_enc(14, 10, 11, 0x4710), _enc(36, 9, 10, 12)]
    img = FakeImage(words, base)
    f = h.follow_use(img, base, base, "addi r10, r11, 0x4710", 0x837C4710)
    ok &= check("synthetic: addi then stw +12 -> store disp 12",
                f["kind"] == "store" and f["disp"] == 12)
    # Stream 3: addi r10, r11, 0x4710; mr r3, r10; bl x -> arg.
    # NOTE: `mr RT, RS` is `or RT, RS, RS` with the fields in RS, RT,
    # RS order (bits 21-25 = RS, bits 16-20 = RT, bits 11-15 = RS).
    words = [_enc(14, 10, 11, 0x4710),
             (31 << 26) | (10 << 21) | (3 << 16) | (10 << 11) | (444 << 1),
             (18 << 26) | 1 | 0x100]
    img = FakeImage(words, base)
    f = h.follow_use(img, base, base, "addi r10, r11, 0x4710", 0x837C4710)
    ok &= check("synthetic: addi, mr r3, bl -> arg", f["kind"] == "arg")
    # Stream 4: addi then an overwriting addi -> address-only.
    words = [_enc(14, 10, 11, 0x4710), _enc(14, 10, 1, 0x20)]
    img = FakeImage(words, base)
    f = h.follow_use(img, base, base, "addi r10, r11, 0x4710", 0x837C4710)
    ok &= check("synthetic: addi then overwrite -> address-only",
                f["kind"] == "address-only")
    # Stream 5: direct lwz use, disp == low half -> load disp 0.
    img = FakeImage([_enc(32, 11, 11, 0x4710)], base)
    f = h.follow_use(img, base, base, "lwz r11, 0x4710(r11)", 0x837C4710)
    ok &= check("synthetic: direct lwz low half -> load disp 0",
                f["kind"] == "load" and f["disp"] == 0)
    # Stream 6: addi then b (branch away) -> address-only.
    words = [_enc(14, 10, 11, 0x4710), (18 << 26) | 0x40]
    img = FakeImage(words, base)
    f = h.follow_use(img, base, base, "addi r10, r11, 0x4710", 0x837C4710)
    ok &= check("synthetic: addi then b -> address-only",
                f["kind"] == "address-only")
    return ok


def run_ground_truth():
    ok = True
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "out")
    tu_path = os.path.join(root, "wwe2k17_tu_unpacked.bin")
    if not os.path.exists(tu_path):
        print("SKIP ground truth: no TU image at %s" % tu_path)
        return ok
    from xex_dis_2k17 import Image
    img = Image(tu_path)
    rows = h.classify_sites(img, 0x837C4710)
    ok &= check("ground truth: 872 timing-block sites", len(rows) == 872)
    by_kind, by_func = h.summarize(rows)
    # The three direct lwz sites load at offset 0.
    loads0 = by_kind.get(("load", 0), 0)
    ok &= check("ground truth: exactly 3 direct loads at offset 0",
                loads0 == 3)
    # The three lwz sites sit in functions 0x82774B98 (x2) / 0x827752E8.
    lwz_funcs = sorted({f for (_l, _u, _t, func, d) in rows
                        if d["kind"] == "load" and d["disp"] == 0
                        for f in [func]})
    ok &= check("ground truth: lwz sites in 0x82774b98 + 0x827752e8",
                lwz_funcs == [0x82774B98, 0x827752E8])
    # Most sites are addi completions followed by a real access.
    total_classified = sum(by_kind.values())
    ok &= check("ground truth: every site classified",
                total_classified == 872)
    # No site may claim the forbidden verdict: the rate word (+8) is
    # an anti-candidate, so loads at +8 must be reported, not hidden.
    ok &= check("ground truth: rate loads at +8 are visible in output",
                ("load", 8) in by_kind)
    print("  by (kind, offset): %s"
          % sorted(by_kind.items(), key=lambda kv: -kv[1])[:8])
    print("  distinct functions: %d" % len(by_func))
    # The setter scan: small-immediate stores to .data globals.
    rows = h.find_setters(img)
    by_global = {}
    for g, v, _va, _f in rows:
        by_global.setdefault(g, set()).add(v)
    ok &= check("ground truth: 454 small-immediate stores",
                len(rows) == 454)
    ok &= check("ground truth: 345 distinct globals written",
                len(by_global) == 345)
    multi = {g: vs for g, vs in by_global.items() if len(vs) > 1}
    ok &= check("ground truth: 23 globals with >1 small value",
                len(multi) == 23)
    ok &= check("ground truth: 0x83526158 <- [0, 1, 2, 3]",
                by_global.get(0x83526158) == {0, 1, 2, 3})
    ok &= check("ground truth: 0x837dd038 <- [1, 2]",
                by_global.get(0x837DD038) == {1, 2})
    ok &= check("ground truth: 0x837bfe00 <- [0, 8]",
                by_global.get(0x837BFE00) == {0, 8})
    return ok


def main():
    ok = run_synthetic()
    ok &= run_ground_truth()
    print("test_hunt_mode_word_tu_2k17: %s"
          % ("ALL PASSED" if ok else "FAILURES PRESENT"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
