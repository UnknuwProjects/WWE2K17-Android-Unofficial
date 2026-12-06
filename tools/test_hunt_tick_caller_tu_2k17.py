#!/usr/bin/env python3
"""Locking test for the round-59 tick-caller + gate hunt (TU 1.04 image).

    python3 tools/test_hunt_tick_caller_tu_2k17.py [IMAGE]

Ground truth only (no synthetic half: every check below is a fact
about the real TU image, read with tools/xex_dis_2k17.py). Skipped
with a warning when the image is absent.

What it locks (work/2K17-CHEAT-HUNT-59.md §2):

  * the tick (TU PE 0x825650E8) has exactly one `bl` caller,
    0x82566A94, inside the match-update function 0x825664D8
    (mflr prologue, first blr at 0x82566B34);
  * 0x825664D8 has exactly 5 direct `bl` callers and 0 `b` callers,
    and occurs as a word 0 times (not in any vtable);
  * the tick body ends at its only blr, TU PE 0x825652E8 (flat
    0x82557EE8), 0xC8 past its .pdata entry's end (flat entry
    0x82557BD8, size 0x248) -- the spanning shape the config entry
    records;
  * the role-10 loop 0x822BF320 has 0 callers (role writes are
    distributed, no single role-setup function);
  * the slot-0 writer 0x822BF160 has exactly 1 caller;
  * the executor sites call the reversal test (TU PE 0x825D9498),
    so their lr filter values are 0x8257030C / 0x82570444;
  * the cheat-family caller counts the round-59 implementation
    relies on (reversal test 49, stock setter 2, meter setter 10,
    meter-full 32, increment 12).

Exit 0 only when every check passes (or is skipped for a missing
image); any failure exits 1.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from xex_dis_2k17 import Image  # noqa: E402

PASS = 0
FAIL = 0
SKIP = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


def main(argv):
    global SKIP
    image = argv[1] if len(argv) > 1 else os.path.join(HERE, "..", "out",
                                                       "wwe2k17_tu_unpacked.bin")
    if not os.path.exists(image):
        # Also try the prep55 staging copy, where the image lives.
        alt = os.path.expanduser(
            "~/workspace/wwe2k17-android-prep55/out/wwe2k17_tu_unpacked.bin")
        image = alt if os.path.exists(alt) else image
    if not os.path.exists(image):
        SKIP += 1
        print("SKIP image not found: %s" % image)
        print("passed %d failed %d skipped %d" % (PASS, FAIL, SKIP))
        return 0
    tu = Image(image)

    # --- The tick and its caller -------------------------------------
    tick_callers = tu.scan_branch_to(0x825650E8, link=True)
    check("tick has exactly 1 bl caller", tick_callers == [0x82566A94],
          str([hex(x) for x in tick_callers]))
    caller_callers = tu.scan_branch_to(0x825664D8, link=True)
    check("tick caller has exactly 5 bl callers",
          caller_callers == [0x824A2A88, 0x825DAD30, 0x825DBFCC, 0x825DC1A0, 0x82738044],
          str([hex(x) for x in caller_callers]))
    check("tick caller has 0 b callers",
          tu.scan_branch_to(0x825664D8, link=False) == [])

    # The caller function: mflr prologue at 0x825664D8, tick call at
    # 0x82566A94, first blr at 0x82566B34. (disas_func returns
    # (address, mnemonic, op_str) tuples and stops at the first blr.)
    head = tu.disas_func(0x825664D8, 0x40)
    check("caller head is mflr",
          head and head[0] == (0x825664D8, "mflr", "r12"),
          str(head[:2]))
    body = tu.disas_func(0x825664D8, 0x660)
    check("tick call at 0x82566A94 in caller body",
          any(a == 0x82566A94 and m == "bl" and o == "0x825650e8"
              for (a, m, o) in body))
    check("caller first blr at 0x82566B34",
          body and body[-1] == (0x82566B34, "blr", ""),
          str(body[-1:]))

    # --- The tick body span ------------------------------------------
    entry, size = tu.func_of(0x825650E8)
    check("tick .pdata entry is 0x82564FD8 size 0x248",
          (entry, size) == (0x82564FD8, 0x248), "(%s, %s)" % (hex(entry), hex(size)))
    tick_body = tu.disas_func(0x825650E8, 0x798)
    rets = [a for (a, m, o) in tick_body if m == "blr"]
    check("tick body first blr at 0x825652E8", rets and rets[0] == 0x825652E8,
          str([hex(x) for x in rets]))
    check("tick body overhang is 0xC8 past the entry end",
          0x825652E8 - (entry + size) == 0xC8)
    check("tick flat is 0x82557CE8", 0x825650E8 - 0xD400 == 0x82557CE8)
    check("tick entry flat is 0x82557BD8", entry - 0xD400 == 0x82557BD8)

    # --- Role-setup: still no single function -------------------------
    check("role-10 loop 0x822BF320 has 0 callers",
          tu.scan_branch_to(0x822BF320, link=True) == [])
    check("slot-0 writer 0x822BF160 has exactly 1 caller",
          tu.scan_branch_to(0x822BF160, link=True) == [0x822BF954])

    # --- Executor lr filter values ------------------------------------
    ex1 = tu.disas_func(0x825702E0, 0x60)
    check("executor 1 calls the test at 0x82570308 (lr 0x8257030C)",
          any(a == 0x82570308 and m == "bl" and o == "0x825d9498"
              for (a, m, o) in ex1))
    ex2 = tu.disas_func(0x82570418, 0x60)
    check("executor 2 calls the test at 0x82570440 (lr 0x82570444)",
          any(a == 0x82570440 and m == "bl" and o == "0x825d9498"
              for (a, m, o) in ex2))

    # --- Cheat-family caller counts -----------------------------------
    check("reversal test has 49 bl callers",
          len(tu.scan_branch_to(0x825D9498, link=True)) == 49)
    check("stock setter has 2 bl callers",
          len(tu.scan_branch_to(0x82560F18, link=True)) == 2)
    check("meter setter has 10 bl callers",
          len(tu.scan_branch_to(0x82561160, link=True)) == 10)
    check("meter-full test has 32 bl callers",
          len(tu.scan_branch_to(0x825611D8, link=True)) == 32)
    check("stock increment has 12 bl callers",
          len(tu.scan_branch_to(0x82563D10, link=True)) == 12)

    print("passed %d failed %d skipped %d" % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
