#!/usr/bin/env python3
"""Regression test for tools/xex_unpack_2k17.py + tools/xex_dis_2k17.py.

    python3 tools/test_xex_unpack_2k17.py [STAGING_ROOT]

Locks the round-45 results (see work/2K17-XEX-UNPACK.md):

  * the disc XEX unpacks with the standard procedure (session key at
    security-info +0x150, AES-128-CBC, IV 0) into a valid PowerPC PE;  * the File Format Info is entry 0x0003 at 0x2710, not 0x0002;
  * the Play_MUS event-name templates live in the decrypted image
    and the builder that formats them is named with addresses;
  * the two framerate "functions" are one function (0x82A94948),
    have no direct caller, and the disc image never materializes
    the timing-block address 0x837C4710 (the TU body does -- the
    mode-word hunt needs the TU unpack, not the disc).

Round 49 adds: a synthetic lis+lwz pair with a negative displacement
(the bug this round fixes) and ground truth for the CHP global
0x8356B734 (31 materializations on the real image).

Two parts:
  1. Synthetic fixtures built in memory (no game data needed): a
     minimal XEX2 header (entry table, security info, FFI) and a
     minimal PE image with a lis/addi pair, exercising the header
     parser, the session-key functional check, the PE verifier,
     the .pdata map and the address resolver.
  2. Ground truth from the real files (skipped with a note when the
     staging game_data root is not found): file hashes, header
     fields, PE fields, template strings and builder call sites.

Exit code 0 when every check that ran passes, 1 otherwise. The
session key is never written to a file; the test proves it by what
it unlocks (the first image block decrypts to MZ) instead of by
matching its value.
"""

import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import xex_unpack_2k17 as unpack
import xex_dis_2k17 as dis

FAILURES = []
SKIPPED = []
PASSED = [0]


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ((" -- " + detail) if detail else ""))
    if ok:
        PASSED[0] += 1
    else:
        FAILURES.append(name)
    return ok


def skip(name):
    print("SKIP " + name)
    SKIPPED.append(name)


# ---------------------------------------------------------------- part 1
def test_synthetic_header():
    """A minimal XEX2 header: 2 entries, security info, FFI."""
    hdr_size = 0x400
    entries = {0x0003: (0xFF, 0x100), 0x0101: (0x00, 0x82242580)}
    nentries = len(entries)
    data = bytearray(b"\0" * hdr_size)
    data[0:4] = b"XEX2"
    struct.pack_into(">5I", data, 4, 0x1, hdr_size, 0, 0xA0, nentries)
    for i, (eid, (t, v)) in enumerate(sorted(entries.items())):
        struct.pack_into(">2I", data, 24 + 8 * i, (eid << 8) | t, v)
    secinfo = 24 + 8 * nentries
    # FFI at 0x100: size 0x28, enc 1, comp 1, image_size, window 0x8000.
    struct.pack_into(">I", data, 0x100, 0x28)
    struct.pack_into(">2H", data, 0x104, 1, 1)
    struct.pack_into(">2I", data, 0x108, 0x1000, 0x8000)
    flags, hs, _ss, ents, sec = unpack.parse_xex_header(bytes(data))
    check("synthetic: header parses", flags == 0x1 and hs == hdr_size
          and sec == secinfo and ents[0x0101][1] == 0x82242580)
    ffi = unpack.parse_file_format_info(bytes(data), ents)
    check("synthetic: FFI is entry 0x0003 at 0x100",
          ffi["offset"] == 0x100 and ffi["size"] == 0x28)
    check("synthetic: FFI enc/comp/window", ffi["encryption"] == 1
          and ffi["compression"] == 1 and ffi["window"] == 0x8000)


def test_session_key_functional(root):
    """The +0x150 key decrypts the disc's first image block to MZ.

    Functional check, not a value comparison: the session key is
    never written down anywhere, so the test proves it by what it
    unlocks instead of by matching its hex.
    """
    try:
        from Crypto.Cipher import AES
    except ImportError:
        skip("session-key functional check (no pycryptodome)")
        return
    disc = os.path.join(root, "game_data", "default.xex")
    if not os.path.exists(disc):
        skip("session-key functional check (no game_data/default.xex)")
        return
    data = open(disc, "rb").read()
    _flags, hdr_size, _ss, _entries, sec = unpack.parse_xex_header(data)
    sess = unpack.derive_session_key(data, sec)
    first = AES.new(sess, AES.MODE_CBC, bytes(16)).decrypt(data[hdr_size:hdr_size + 16])
    check("session key at +0x150 decrypts the image to MZ",
          first[:2] == b"MZ" and len(sess) == 16)


def _synthetic_pe():
    """Minimal PE: MZ, one .text section, one .pdata entry, one lis+addi.

    Layout: headers at 0x0, .text file bytes at 0x200 (RVA 0x1000),
    .pdata at 0x400 (RVA 0x2000). Entry RVA 0x1000, base 0x82000000.
    The .text holds: lis r11,0x8205 ; addi r4,r11,0x4c2c ; blr.
    That materializes 0x82054c2c, the Play_MUS %04d template address.
    After the blr (so the disassembly check above is unaffected):
    lis r10,0x8357 ; lwz r3,-0x48cc(r10) ; blr — the stock getter's
    negative-displacement materialization of 0x8356b734 (round 49);
    lis r12,0x8205 ; lwz r3,-1(r12) ; blr — the decimal "-1" form.
    """
    img = bytearray(b"\0" * 0x600)
    img[0:2] = b"MZ"
    struct.pack_into("<I", img, 0x3C, 0x80)
    img[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", img, 0x84, 0x1F2, 2, 0, 0, 0, 0xE0, 0)
    opt = 0x80 + 24
    struct.pack_into("<I", img, opt + 16, 0x1000)       # entry RVA
    struct.pack_into("<I", img, opt + 28, 0x82000000)   # image base
    sec = opt + 0xE0
    img[sec:sec + 8] = b".text\0\0\0"
    struct.pack_into("<IIII", img, sec + 8, 0x100, 0x1000, 0x100, 0x200)
    img[sec + 40:sec + 48] = b".pdata\0\0"
    struct.pack_into("<IIII", img, sec + 48, 0x10, 0x2000, 0x10, 0x400)
    # .text code
    struct.pack_into(">I", img, 0x200, 0x3D608205)  # lis r11,0x8205
    struct.pack_into(">I", img, 0x204, 0x388B4C2C)  # addi r4,r11,0x4c2c
    struct.pack_into(">I", img, 0x208, 0x4E800020)  # blr
    struct.pack_into(">I", img, 0x20C, 0x3D408357)  # lis r10,0x8357
    struct.pack_into(">I", img, 0x210, 0x806AB734)  # lwz r3,-0x48cc(r10)
    struct.pack_into(">I", img, 0x214, 0x4E800020)  # blr
    struct.pack_into(">I", img, 0x218, 0x3D808205)  # lis r12,0x8205
    struct.pack_into(">I", img, 0x21C, 0x806CFFFF)  # lwz r3,-1(r12)
    struct.pack_into(">I", img, 0x220, 0x4E800020)  # blr
    # .pdata: one entry (0x82001000, unwind)
    struct.pack_into(">II", img, 0x400, 0x82001000, 0x40001305)
    return bytes(img)


def test_synthetic_pe_and_disas():
    img_bytes = _synthetic_pe()
    ok, sections = unpack.verify_pe(img_bytes, 0x82001000)
    check("synthetic: PE verifies (entry/base/machine)", ok)
    check("synthetic: .text section read",
          sections[0][0] == ".text" and sections[0][3] == 0x100)
    # Write it to a temp file for the disassembler (it takes a path).
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        f.write(img_bytes)
        path = f.name
    try:
        image = dis.Image(path)
        check("synthetic: disassembler loads", image.entry == 0x82001000)
        check("synthetic: func_of finds the .pdata start",
              image.func_of(0x82001004) == (0x82001000, 0x100))
        got = image.disas_func(0x82001000, 0xC)
        check("synthetic: disassembly reads lis/addi/blr",
              [m for _a, m, _o in got] == ["lis", "addi", "blr"])
        hits = image.find_addr_users(0x82054C2C)
        check("synthetic: resolver finds lis+addi for 0x82054c2c",
              len(hits) == 1 and hits[0][0] == 0x82001000)
        check("synthetic: resolver ignores a wrong address",
              image.find_addr_users(0x82054C30) == [])
        # Round 49: negative displacements (the bug this round fixes).
        hits = image.find_addr_users(0x8356B734)
        check("synthetic: resolver finds lis+lwz -0x48cc for 0x8356b734",
              len(hits) == 1 and hits[0][0] == 0x8200100C
              and hits[0][1] == 0x82001010,
              "hits=%s" % hits)
        check("synthetic: resolver does not report the buggy 0x835748cc",
              image.find_addr_users(0x835748CC) == [])
        hits = image.find_addr_users(0x8204FFFF)
        check("synthetic: resolver finds lis+lwz -1 (decimal) for 0x8204ffff",
              len(hits) == 1 and hits[0][0] == 0x82001018
              and hits[0][1] == 0x8200101C,
              "hits=%s" % hits)
    finally:
        os.unlink(path)


# ---------------------------------------------------------------- part 2
DISC_SHA256 = "5bf7c6b184bb909a421d3cfa0febe231648b0d75477b7359bf81a53a2e63d3df"
TU_SHA256 = "a144cbe9a842841b86ad0e99f3c0a88f9f30561231cf6a6e525040caa513840d"
IMAGE_SHA256 = "109991728837f7519517e19293e6e990ba3beac03f8462850730ae2c5f97d882"


def test_ground_truth(root):
    game_data = os.path.join(root, "game_data")
    disc = os.path.join(game_data, "default.xex")
    tu = os.path.join(game_data, "default.xexp")
    unpacked = os.path.join(root, "out", "wwe2k17_disc_unpacked.bin")
    if not os.path.exists(disc):
        skip("ground truth (no game_data/default.xex under %s)" % root)
        return
    data = open(disc, "rb").read()
    check("disc SHA-256", hashlib.sha256(data).hexdigest() == DISC_SHA256)
    check("TU SHA-256", os.path.exists(tu)
          and hashlib.sha256(open(tu, "rb").read()).hexdigest() == TU_SHA256)
    flags, hdr_size, _ss, entries, sec = unpack.parse_xex_header(data)
    check("header: 17 entries, hdr 0x4000, secinfo 0xA0",
          len(entries) == 17 and hdr_size == 0x4000 and sec == 0xA0)
    check("header: entry point 0x82242580, image base 0x82000000",
          entries[0x0101][1] == 0x82242580 and entries[0x0102][1] == 0x82000000)
    check("header: entry 0x0002 is the media-ID struct, not FFI",
          entries[0x0002][1] == 0x26FC)
    ffi = unpack.parse_file_format_info(data, entries)
    check("FFI: entry 0x0003 at 0x2710, size 0x28, enc 1, comp 1, window 0x8000",
          ffi["offset"] == 0x2710 and ffi["size"] == 0x28
          and ffi["encryption"] == 1 and ffi["compression"] == 1
          and ffi["window"] == 0x8000)
    try:
        sess = unpack.derive_session_key(data, sec)
        from Crypto.Cipher import AES as _AES
        first = _AES.new(sess, _AES.MODE_CBC, bytes(16)).decrypt(data[hdr_size:hdr_size + 16])
        check("session key at +0x150 decrypts the image to MZ",
              first[:2] == b"MZ" and len(sess) == 16)
    except ImportError:
        skip("session key (no pycryptodome)")
    if not os.path.exists(unpacked):
        skip("ground truth on unpacked image (run xex_unpack_2k17.py first)")
        return
    image_bytes = open(unpacked, "rb").read()
    check("unpacked image SHA-256", hashlib.sha256(image_bytes).hexdigest() == IMAGE_SHA256)
    ok, sections = unpack.verify_pe(image_bytes, 0x82242580)
    check("unpacked image verifies as PE", ok)
    text = [s for s in sections if s[0] == ".text"][0]
    check(".text RVA 0x230000 rawsz 0x111c000",
          text[1] == 0x230000 and text[3] == 0x111C000)
    image = dis.Image(unpacked)
    check("disassembler: 54,856 .text functions", len(image.funcs) == 54856)
    for va, want in ((0x82054C2C, b"Play_MUS_%04d_%02d_%01d_0"),
                     (0x82054C48, b"Play_MUS_%MUSICID%_%VARIATION%_%MUSICMODE%"),
                     (0x82012BB8, b"Play_Stop_Entrance_Music"),
                     (0x82012BD4, b"Play_Stop_Entrance_Music_Short"),
                     (0x8200547C, b"Play_%s")):
        check("string at %#x" % va, image.read_string(va) == want)
    # Builder: the %04d template is loaded at 0x82970488 inside the
    # 0x829703B0 code, and the %MUSICID% template at 0x82970624.
    users_04d = image.find_addr_users(0x82054C2C)
    check("builder loads Play_MUS %04d template (lis 0x82970478, addi 0x82970488)",
          any(u[0] == 0x82970478 and u[1] == 0x82970488 for u in users_04d),
          "users=%s" % [(hex(u[0]), hex(u[1])) for u in users_04d])
    users_named = image.find_addr_users(0x82054C48)
    check("builder loads Play_MUS %MUSICID% template at 0x8297061c",
          any(u[0] == 0x8297061C for u in users_named))
    check("formatter sub_829740B8 is a .pdata start",
          0x829740B8 in image.funcs)
    callers_fmt = image.scan_branch_to(0x829740B8, link=True)
    check("Play_MUS call site 0x82970490 calls the formatter",
          0x82970490 in callers_fmt, "callers=%d" % len(callers_fmt))
    callers_post = image.scan_branch_to(0x82955478, link=True)
    check("event poster has exactly the two builder callers",
          callers_post == [0x82970428, 0x8297046C],
          "callers=%s" % [hex(x) for x in callers_post])
    # Mode-word negatives (disc image).
    check("framerate labels are one function starting 0x82A94948",
          image.func_of(0x82A94AA8)[0] == 0x82A94948
          and image.func_of(0x82A94B48)[0] == 0x82A94948)
    check("no direct bl caller of sub_82A94AA8",
          image.scan_branch_to(0x82A94AA8, link=True) == [])
    check("no direct bl caller of sub_82A94B48",
          image.scan_branch_to(0x82A94B48, link=True) == [])
    check("timing-block address 0x837C4710 is never materialized",
          image.find_addr_users(0x837C4710) == [])
    # Round 49: the negative-displacement fix, locked on the real image.
    users_chp = image.find_addr_users(0x8356B734)
    check("chp global 0x8356b734 has 31 materializations incl. getter 0x825412b8",
          len(users_chp) == 31
          and any(u[0] == 0x825412B8 and u[1] == 0x825412BC
                  for u in users_chp),
          "sites=%d" % len(users_chp))
    # Decode sanity on a deterministic sample of .text words.
    import random
    rnd = random.Random(45)
    bad = 0
    tried = 0
    for _ in range(4000):
        off = image.text_off + 4 * rnd.randrange(image.text_size // 4)
        got = list(image.md.disasm(image.data[off:off + 4],
                                   image.text_va + (off - image.text_off), count=1))
        tried += 1
        if not got:
            bad += 1
    check(".text sample decodes as PPC (undecodable < 10%%)",
          bad * 10 < tried, "bad=%d/%d" % (bad, tried))


def main(argv):
    root = argv[1] if len(argv) > 1 else ROOT
    test_synthetic_header()
    test_session_key_functional(root)
    test_synthetic_pe_and_disas()
    test_ground_truth(root)
    print("----")
    print("passed: %d; skipped: %d; failed: %d"
          % (PASSED[0], len(SKIPPED), len(FAILURES)))
    if FAILURES:
        print("FAILURES: " + ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
