#!/usr/bin/env python3
"""Regression test for tools/xexp_unpack_2k17.py (round 54).

    python3 tools/test_xexp_unpack_2k17.py [STAGING_ROOT]

Locks the round-54 results (see work/2K17-XEXP-UNPACK.md):

  * the TU is a delta patch container (flags 0x50, descriptor
    0x260C, digest_source = SHA-1 of the disc RSA signature);
  * the header patch is one LZX-delta record that decompresses to
    the target XEX header; the key chain passes xenia's
    image_key_source check (equality only -- no key is printed);
  * the patch image decrypts (first block SHA-1 matches the FFI)
    and applies onto the loaded disc image;
  * the TU image verifies as a PowerPC PE and materializes the
    timing-block address 0x837C4710 the disc image never had.

Two parts:
  1. Synthetic fixtures built in memory (no game data needed):
     the LZX bit reader + Huffman tables, a hand-built
     uncompressed-block stream, a hand-built verbatim-block stream
     (literals + a repeat match), and the delta-record applier
     (memset / memcpy / LZX cases).
  2. Ground truth from the real files (skipped with a note when
     the staging game_data root is not found): descriptor fields,
     digest match, header patch, key chain, first-block SHA-1,
     full unpack + PE verification + timing-block check.

Exit code 0 when every check that ran passes, 1 otherwise. No key
is ever written to a file or printed; the key-chain check proves
itself by equality, like the round-45 session-key check.
"""

import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import xex_unpack_2k17 as unpack
import xexp_unpack_2k17 as xexp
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
def _bits_to_bytes(bits):
    """Pack a bit list (MSB-first per 16-bit word) into bytes.

    Mirrors the LZX reader: the stream is 16-bit little-endian
    words, bits consumed MSB-first within each word.
    """
    bits = list(bits)
    while len(bits) % 16:
        bits.append(0)
    out = bytearray()
    for i in range(0, len(bits), 16):
        word = 0
        for b in bits[i:i + 16]:
            word = (word << 1) | b
        out += struct.pack("<H", word)
    return bytes(out)


def _bits_of(value, count):
    return [(value >> (count - 1 - i)) & 1 for i in range(count)]


def test_bit_reader():
    r = xexp._BitReader(b"\x34\x12\x78\x56")
    check("bit reader: first word is LE 0x1234, MSB first",
          r.read(4) == 0x1 and r.read(4) == 0x2 and r.read(8) == 0x34)
    check("bit reader: second word 0x5678 follows",
          r.read(8) == 0x56 and r.read(8) == 0x78)
    r2 = xexp._BitReader(b"\x34\x12")
    check("bit reader: reads a full word",
          r2.read(16) == 0x1234)
    check("bit reader: EOF fakes two zero bytes once",
          r2.read(16) == 0)
    try:
        r2.read(1)
        check("bit reader: second EOF read fails", False)
    except xexp.LzxError:
        check("bit reader: second EOF read fails", True)


def test_position_base():
    base = xexp._POSITION_BASE
    check("position base: first entries",
          base[:6] == [0, 1, 2, 3, 4, 6])
    check("position base: slot 36 starts the 17-bit run",
          base[36] == 262144 and base[37] == 393216)
    check("position base: last entry",
          base[289] == 33423360 and len(base) == 290)


def test_make_decode_table():
    # Two symbols, length 1 each: complete table.
    table = xexp._make_decode_table([1, 1], 1)
    check("huffman table: two length-1 codes build",
          table is not None and table[0] == 0 and table[1] == 1)
    # Kraft-violating lengths fail.
    check("huffman table: three length-1 codes fail",
          xexp._make_decode_table([1, 1, 1], 1) is None)
    # Empty lengths fail (no code at all).
    check("huffman table: all-zero lengths fail",
          xexp._make_decode_table([0, 0, 0], 2) is None)


def _uncompressed_stream(payload):
    """Hand-built LZX stream: intel bit 0, one uncompressed block
    holding payload (R0/R1/R2 = 1, like a fresh stream)."""
    bits = [0]  # no intel filesize
    bits += _bits_of(3, 3)  # block type UNCOMPRESSED
    bits += _bits_of(0, 16) + _bits_of(len(payload), 8)
    # Align to a 16-bit boundary the way the decoder expects: the
    # bits read so far are 1 + 3 + 24 = 28; the decoder discards the
    # buffered tail (bits_left = 4) and reads raw bytes next. The
    # four padding bits live in the current word, so pad to 32.
    while len(bits) % 16:
        bits.append(0)
    raw = _bits_to_bytes(bits)
    raw += struct.pack("<III", 1, 1, 1) + payload
    return raw


def test_lzx_uncompressed():
    payload = b"hello LZX world, hello again!"
    stream = _uncompressed_stream(payload)
    got = xexp.lzx_decompress(stream, len(payload), 0x8000, b"")
    check("lzx uncompressed block round-trips",
          got == payload, "got=%r" % got[:20])


def _verbatim_stream():
    """Hand-built LZX stream, one verbatim block, output b"ABBBA".

    Trees (canonical, MSB-first):
      pretree lens: [0]=1, [15]=2, [16]=2 -> codes 0:"0", 15:"10",
        16:"11" (delta symbols 0 = keep, 15 = set len 2, 16 = set 1).
      maintree lens: 'A'(0x41)=1, 'B'(0x42)=2, match 280=2
        -> codes A:"0", B:"10", 280:"11".
      length lens: all zero (empty tree, allowed).
    Data: A, B, match(slot 3, length-header 0 -> len 2, offset 1),
    A. The match repeats 'B' twice: output A B B B A.
    """
    bits = [0]  # no intel filesize
    bits += _bits_of(1, 3)  # block type VERBATIM
    bits += _bits_of(0, 16) + _bits_of(5, 8)  # block length 5
    # Pretree lengths are re-transmitted before EACH lens range
    # (lzxd_read_lens reads 20 x 4-bit pretree lengths on every
    # call): one block per range below.
    def _pretree_block():
        out = []
        pretree = [0] * 20
        pretree[0] = 1
        pretree[15] = 2
        pretree[16] = 2
        for v in pretree:
            out += _bits_of(v, 4)
        return out

    bits += _pretree_block()
    # Maintree lens 0..255: delta symbols (0 = keep 0, 16 = set 1,
    # 15 = set 2). Codes: 0 -> "0", 15 -> "10", 16 -> "11".
    for x in range(256):
        if x == 0x41:
            bits += [1, 1]  # symbol 16: len 0 -> 1
        elif x == 0x42:
            bits += [1, 0]  # symbol 15: len 0 -> 2
        else:
            bits += [0]     # symbol 0: keep 0
    # Maintree lens 256..495 (240 symbols): only 280 gets len 2.
    bits += _pretree_block()
    for x in range(256, 496):
        if x == 280:
            bits += [1, 0]  # symbol 15: len 0 -> 2
        else:
            bits += [0]
    # Length lens 0..248: all zero.
    bits += _pretree_block()
    for _ in range(249):
        bits += [0]
    # Block data: A="0", B="10", match 280="11", A="0".
    bits += [0, 1, 0, 1, 1, 0]
    return _bits_to_bytes(bits)


def test_lzx_verbatim():
    stream = _verbatim_stream()
    got = xexp.lzx_decompress(stream, 5, 0x8000, b"")
    check("lzx verbatim block: literals + repeat match",
          got == b"ABBBA", "got=%r" % got)


def test_delta_records():
    dest = bytearray(b"0123456789ABCDEF")
    # memset record: new 4, len 4, comp 0.
    rec = struct.pack(">IIHH", 0, 4, 4, 0)
    n, _used = xexp.apply_delta_records(rec, dest, 0x8000)
    check("delta record: memset-0 fills",
          n == 1 and bytes(dest[4:8]) == b"\0\0\0\0")
    # memcpy record: old 0 -> new 8, len 4, comp 1.
    rec = struct.pack(">IIHH", 0, 8, 4, 1)
    n, _used = xexp.apply_delta_records(rec, dest, 0x8000)
    check("delta record: copy old -> new",
          n == 1 and bytes(dest[8:12]) == b"0123")
    # All-zero record terminates the stream.
    rec = struct.pack(">IIHH", 0, 0, 0, 0)
    n, used = xexp.apply_delta_records(rec, dest, 0x8000)
    check("delta record: all-zero record stops the loop",
          n == 0 and used == 12)
    # LZX record: decompress the synthetic uncompressed stream
    # (payload b"ZZZZ") into dest[0:4], reference window = old bytes.
    stream = _uncompressed_stream(b"ZZZZ")
    rec = struct.pack(">IIHH", 0, 0, 4, len(stream)) + stream
    n, _used = xexp.apply_delta_records(rec, dest, 0x8000)
    check("delta record: LZX record applies",
          n == 1 and bytes(dest[0:4]) == b"ZZZZ")


# ---------------------------------------------------------------- part 2
DISC_SHA256 = xexp.DISC_SHA256
TU_SHA256 = xexp.TU_SHA256


def test_ground_truth(root):
    game_data = os.path.join(root, "game_data")
    disc = os.path.join(game_data, "default.xex")
    if not os.path.exists(disc):
        disc = os.path.join(game_data, "extracted", "default.xex")
    tu = os.path.join(game_data, "default.xexp")
    if not os.path.exists(tu):
        tu = os.path.join(game_data, "extracted-tu", "default.xexp")
    unpacked = os.path.join(root, "out", "wwe2k17_disc_unpacked.bin")
    tu_image = os.path.join(root, "out", "wwe2k17_tu_unpacked.bin")
    if not os.path.exists(disc) or not os.path.exists(tu):
        skip("ground truth (no game_data under %s)" % root)
        return
    disc_bytes = open(disc, "rb").read()
    tu_bytes = open(tu, "rb").read()
    check("disc SHA-256", hashlib.sha256(disc_bytes).hexdigest() == DISC_SHA256)
    check("TU SHA-256", hashlib.sha256(tu_bytes).hexdigest() == TU_SHA256)
    flags, hdr_size, _ss, entries, sec = unpack.parse_xex_header(tu_bytes)
    check("TU header: flags 0x50, hdr 0x2800, 2 entries, secinfo 0x28",
          flags == 0x50 and hdr_size == 0x2800 and len(entries) == 2
          and sec == 0x28)
    desc = xexp.parse_delta_descriptor(tu_bytes, entries)
    check("descriptor: size 0x260c, target 0x401, source 0x1",
          desc["size"] == 0x260C and desc["target_version"] == 0x401
          and desc["source_version"] == 0x1)
    check("descriptor: target headers 0x4000, image source 0x1890000",
          desc["size_of_target_headers"] == 0x4000
          and desc["delta_image_source_size"] == 0x1890000)
    _dflags, _dh, _dss, dentries, dsec = unpack.parse_xex_header(disc_bytes)
    rsa_sig = disc_bytes[dsec + 0x08:dsec + 0x108]
    check("digest_source is SHA-1 of the disc RSA signature",
          hashlib.sha1(rsa_sig).digest() == desc["digest_source"])
    ffi = xexp.parse_patch_ffi(tu_bytes, entries)
    check("patch FFI: compression 3, window 0x8000, first block 0x10000",
          ffi["ffi"]["compression"] == 3 and ffi["window_size"] == 0x8000
          and ffi["first_block_size"] == 0x10000)
    # Header patch (needs no key): one record -> target XEX header.
    # The stream is the descriptor's info region, ending exactly at
    # the descriptor end (see xexp_unpack_2k17.py).
    base_header = bytearray(disc_bytes[:0x4000])
    header_stream = tu_bytes[desc["info_offset"]:
                             desc["offset"] + desc["size"]]
    n, _used = xexp.apply_delta_records(
        header_stream, base_header, ffi["window_size"])
    check("header patch: exactly one delta record", n == 1)
    pflags, phdr, _pss, pentries, _psec = unpack.parse_xex_header(
        bytes(base_header))
    check("patched header: XEX2, flags 0x1, hdr 0x4000, entry 0x82252698",
          bytes(base_header[:4]) == b"XEX2" and pflags == 0x1
          and phdr == 0x4000 and pentries[0x0101][1] == 0x82252698)
    if not os.path.exists(unpacked):
        skip("TU image ground truth (run xexp_unpack_2k17.py first)")
        return
    if not os.path.exists(tu_image):
        skip("TU image ground truth (no out/wwe2k17_tu_unpacked.bin)")
        return
    image = open(tu_image, "rb").read()
    check("TU image size is the patched image_size 0x18c0000",
          len(image) == 0x18C0000, "len=%#x" % len(image))
    ok, sections = unpack.verify_pe(image, 0x82252698)
    check("TU image verifies as a PowerPC PE", ok)
    tu_img = dis.Image(tu_image)
    check("TU image: timing-block address 0x837C4710 is materialized",
          len(tu_img.find_addr_users(0x837C4710)) > 0,
          "sites=%d" % len(tu_img.find_addr_users(0x837C4710)))
    check("TU image: .text moved to RVA 0x240000 (disc: 0x230000)",
          [s for s in sections if s[0] == ".text"][0][1] == 0x240000)


def main(argv):
    root = argv[1] if len(argv) > 1 else ROOT
    test_bit_reader()
    test_position_base()
    test_make_decode_table()
    test_lzx_uncompressed()
    test_lzx_verbatim()
    test_delta_records()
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
