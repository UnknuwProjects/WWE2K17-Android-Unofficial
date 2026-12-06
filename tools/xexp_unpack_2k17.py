#!/usr/bin/env python3
"""Unpack the WWE 2K17 Title Update patch (default.xexp) offline.

    python3 tools/xexp_unpack_2k17.py [XEXP] [DISC_XEX] [DISC_IMAGE] [OUT]

Defaults (staging layout): XEXP = game_data/default.xexp,
DISC_XEX = game_data/default.xex (or game_data/extracted/default.xex),
DISC_IMAGE = out/wwe2k17_disc_unpacked.bin (regenerated from the disc
XEX with tools/xex_unpack_2k17.py when missing),
OUT = out/wwe2k17_tu_unpacked.bin. Prints a verification report and
exits 0 only when every check passes.

Procedure (round 54; the patch container is NOT the disc container --
see work/2K17-XEX-UNPACK.md section 7 and work/2K17-XEXP-UNPACK.md).
It follows xenia's XexModule::ApplyPatch (src/xenia/cpu/xex_module.cc)
and its LZX decompressor (src/xenia/cpu/lzx.cc, libmspack lzxd):

  1. Parse the XEXP header: XEX2, flags 0x50 (MODULE_PATCH +
     PATCH_DELTA), header size 0x2800, 2 entries: 0x0003 File Format
     Info (size 0x24, encryption 1, compression 3 = DELTA) and
     0x0005 Delta Patch Descriptor (size 0x260C). Security info is at
     offset 0x28 and is 0x184 bytes long (its own size field) -- NOT
     0x28 bytes; the +0x150 image-key slot exists (file 0x178).
     The descriptor's digest_source is the SHA-1 of the base XEX's
     RSA signature, which pins the base to the disc default.xex.
  2. Expand the disc image to its loaded form: the disc FFI basic
     block table (4 blocks) interleaves zero runs into the stored
     image, so the loaded base is 0x1890000 bytes, not the stored
     0x14F8000. Delta addresses are loaded-image offsets.
  3. Apply the header patch: the descriptor carries one LZX-delta
     record (old 0, new 0, 0x4000 bytes out, 0x25b4 in) that
     decompresses to the target (0.0.4.1) XEX header, using the base
     header itself as the LZX reference window.
  4. Derive the keys (all in memory, never printed or stored):
     new base session key = AES-128-ECB(retail key, patched header's
     image key at security-info +0x150); patch session key =
     AES-128-ECB(new base session key, patch security-info +0x150);
     checked the xenia way -- AES-128-ECB(new base session key,
     descriptor image_key_source) must equal the original disc
     session key.
  5. Decrypt the patch image region [0x2800, EOF) with AES-128-CBC,
     patch session key, IV 0. It is a chain of blocks: the first
     block's (size, SHA-1) lives in the patch FFI, each block's
     region starts with the next block's 24-byte info, and each
     block's SHA-1 covers its whole region.
  6. Apply each block's LZX-delta records onto the loaded base
     image (memset-0 / memcpy-from-old / LZX-decompress-with-old-
     as-reference-window, per record). The result is the TU 1.04
     image, new_image_size bytes (0x18C0000).

The LZX decoder below is an original Python implementation of the
MS-LZX format as implemented by libmspack's lzxd (LGPL 2.1, Stuart
Caie) as vendored in xenia's third_party/mspack, following xenia's
lzx_decompress calling convention (regular LZX, 32 KiB window,
reference data pre-seeded at the window tail, ref_data_size =
window_size). It is validated end to end here: the header patch
must decompress to a valid XEX2 header, the patch session key must
pass xenia's image_key_source check, every patch block's SHA-1
must match, and the output must verify as a PowerPC PE.

Inputs are read-only. Nothing here decrypts ci/*.enc, touches a
keystore, or writes a key anywhere: the retail key is the public
xenia value (already used by tools/xex_unpack_2k17.py), every
derived key lives only in local variables and is never printed.
"""

import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import xex_unpack_2k17 as disc_unpack

try:
    from Crypto.Cipher import AES
except ImportError:  # pragma: no cover
    AES = None

FAILURES = []

# Public retail key, as published in xenia's source (same value as in
# tools/xex_unpack_2k17.py). It decrypts image keys, never game data.
RETAIL_KEY = bytes.fromhex("20B185A59D28FDC340583FBB0896BF91")

DELTA_DESCRIPTOR_ENTRY_ID = 0x0005
FFI_ENTRY_ID = 0x0003
IMAGE_KEY_OFFSET = 0x150  # inside security info (xex2_security_info.aes_key)

DISC_SHA256 = "5bf7c6b184bb909a421d3cfa0febe231648b0d75477b7359bf81a53a2e63d3df"
TU_SHA256 = "a144cbe9a842841b86ad0e99f3c0a88f9f30561231cf6a6e525040caa513840d"


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ((" -- " + detail) if detail else ""))
    if not ok:
        FAILURES.append(name)
    return ok


# ---------------------------------------------------------------- LZX
# MS-LZX decoder, faithful to libmspack's lzxd.c (is_delta = 0 path)
# with xenia's lzx_decompress window pre-seed. Bit order is MSB-first;
# the bitstream is 16-bit little-endian words injected into a 32-bit
# buffer, exactly as in readbits.h with BITS_ORDER_MSB.

class LzxError(Exception):
    pass


_LZX_MIN_MATCH = 2
_LZX_MAX_MATCH = 257
_LZX_NUM_CHARS = 256
_LZX_BLOCKTYPE_VERBATIM = 1
_LZX_BLOCKTYPE_ALIGNED = 2
_LZX_BLOCKTYPE_UNCOMPRESSED = 3
_LZX_PRETREE_NUM_ELEMENTS = 20
_LZX_ALIGNED_NUM_ELEMENTS = 8
_LZX_NUM_PRIMARY_LENGTHS = 7
_LZX_NUM_SECONDARY_LENGTHS = 249
_LZX_FRAME_SIZE = 32768

_POSITION_SLOTS = (30, 32, 34, 36, 38, 42, 50, 66, 98, 162, 290)
_EXTRA_BITS = (
    0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8,
    9, 9, 10, 10, 11, 11, 12, 12, 13, 13, 14, 14, 15, 15, 16, 16,
)
_POSITION_BASE = [0] * 290
for _i in range(1, 290):
    _POSITION_BASE[_i] = _POSITION_BASE[_i - 1] + (1 << _EXTRA_BITS[_i - 1]) \
        if _i - 1 < 36 else _POSITION_BASE[_i - 1] + (1 << 17)
del _i


class _BitReader(object):
    """MSB-first bit reader over a byte string (libmspack readbits.h).

    Raw bytes and bit-buffer refills share one position. At end of
    input, exactly two zero bytes are faked once, then reads fail --
    the read_input() behaviour in readbits.h.
    """

    __slots__ = ("data", "pos", "bit_buffer", "bits_left", "eof_faked")

    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.bit_buffer = 0
        self.bits_left = 0
        self.eof_faked = False

    def _next_byte(self):
        if self.pos < len(self.data):
            b = self.data[self.pos]
            self.pos += 1
            return b
        if self.pos < len(self.data) + 2:
            self.pos += 1
            self.eof_faked = True
            return 0
        raise LzxError("out of input bytes")

    def _read_bytes(self):
        b0 = self._next_byte()
        b1 = self._next_byte()
        word = (b1 << 8) | b0
        self.bit_buffer = (self.bit_buffer |
                           (word << (32 - 16 - self.bits_left))) & 0xFFFFFFFF
        self.bits_left += 16

    def ensure(self, nbits):
        while self.bits_left < nbits:
            self._read_bytes()

    def peek(self, nbits):
        return self.bit_buffer >> (32 - nbits)

    def remove(self, nbits):
        self.bit_buffer = (self.bit_buffer << nbits) & 0xFFFFFFFF
        self.bits_left -= nbits

    def read(self, nbits):
        self.ensure(nbits)
        val = self.peek(nbits)
        self.remove(nbits)
        return val


def _make_decode_table(lengths, nbits):
    """Canonical Huffman decode table (libmspack readhuff.h, MSB order).

    Returns a list, or None when the lengths do not form a complete
    table. Table layout: (1 << nbits) direct entries, then node
    space; 0xFFFF marks unused.
    """
    nsyms = len(lengths)
    table_mask = 1 << nbits
    bit_mask = table_mask >> 1
    table = [0xFFFF] * ((1 << nbits) + nsyms * 2)
    pos = 0
    for bit_num in range(1, nbits + 1):
        for sym in range(nsyms):
            if lengths[sym] != bit_num:
                continue
            leaf = pos
            pos += bit_mask
            if pos > table_mask:
                return None
            for _ in range(bit_mask):
                table[leaf] = sym
                leaf += 1
        bit_mask >>= 1
    if pos == table_mask:
        return table
    for sym in range(pos, table_mask):
        table[sym] = 0xFFFF
    next_symbol = nsyms if (table_mask >> 1) < nsyms else (table_mask >> 1)
    pos <<= 16
    table_mask <<= 16
    bit_mask = 1 << 15
    for bit_num in range(nbits + 1, 17):
        for sym in range(nsyms):
            if lengths[sym] != bit_num:
                continue
            if pos >= table_mask:
                return None
            leaf = pos >> 16
            for fill in range(bit_num - nbits):
                if table[leaf] == 0xFFFF:
                    table[next_symbol * 2] = 0xFFFF
                    table[next_symbol * 2 + 1] = 0xFFFF
                    table[leaf] = next_symbol
                    next_symbol += 1
                leaf = table[leaf] << 1
                if (pos >> (15 - fill)) & 1:
                    leaf += 1
            table[leaf] = sym
            pos += bit_mask
        bit_mask >>= 1
    return table if pos == table_mask else None


class _LzxDecoder(object):
    """One LZX stream: lzxd_init + lzxd_decompress, is_delta = 0.

    window_size must be a power of two (0x8000 here); window_data is
    the reference data xenia pre-seeds at the window tail, with
    ref_data_size = window_size (the xenia lzx_decompress hack: a
    match that reaches back past the bytes decoded so far wraps to
    the window tail, where the reference data sits).
    """

    def __init__(self, window_size, window_data, dest_len):
        if window_size & (window_size - 1):
            raise LzxError("window size is not a power of two")
        if len(window_data) > window_size:
            raise LzxError("reference data longer than the window")
        self.window_size = window_size
        self.window = bytearray(window_size)
        pad = window_size - len(window_data)
        self.window[pad:] = window_data
        self.ref_data_size = window_size
        self.length = dest_len
        import math
        window_bits = int(math.log2(window_size))
        self.num_offsets = _POSITION_SLOTS[window_bits - 15] << 3
        self.maintree_symbols = _LZX_NUM_CHARS + self.num_offsets
        self.reader = None
        self.R0 = self.R1 = self.R2 = 1
        self.header_read = False
        self.block_remaining = 0
        self.block_length = 0
        self.block_type = 0
        self.intel_filesize = 0
        self.intel_curpos = 0
        self.intel_started = False
        self.frame = 0
        self.frame_posn = 0
        self.window_posn = 0
        self.offset = 0  # bytes written to the output so far
        self.pretree_len = [0] * _LZX_PRETREE_NUM_ELEMENTS
        self.maintree_len = [0] * self.maintree_symbols
        self.length_len = [0] * (_LZX_NUM_SECONDARY_LENGTHS + 1)
        self.aligned_len = [0] * _LZX_ALIGNED_NUM_ELEMENTS
        self.pretree_table = None
        self.maintree_table = None
        self.length_table = None
        self.length_empty = False
        self.aligned_table = None

    # -- huffman helpers ------------------------------------------------
    def _read_huffsym(self, table, lengths, tablebits, nsyms):
        r = self.reader
        r.ensure(16)
        sym = table[r.peek(tablebits)]
        if sym >= nsyms:
            i = 1 << (32 - tablebits)
            while True:
                i >>= 1
                if i == 0:
                    raise LzxError("huffman traverse ran out of bits")
                sym = table[(sym << 1) | (1 if r.bit_buffer & i else 0)]
                if sym < nsyms:
                    break
        r.remove(lengths[sym])
        return sym

    def _build_table(self, lengths, tablebits):
        table = _make_decode_table(lengths, tablebits)
        if table is None:
            raise LzxError("failed to build huffman table")
        return table

    def _read_lens(self, lens, first, last):
        r = self.reader
        for x in range(20):
            self.pretree_len[x] = r.read(4)
        self.pretree_table = self._build_table(self.pretree_len, 6)
        x = first
        while x < last:
            z = self._read_huffsym(self.pretree_table, self.pretree_len,
                                   6, _LZX_PRETREE_NUM_ELEMENTS)
            if z == 17:
                y = r.read(4) + 4
                while y:
                    lens[x] = 0
                    x += 1
                    y -= 1
            elif z == 18:
                y = r.read(5) + 20
                while y:
                    lens[x] = 0
                    x += 1
                    y -= 1
            elif z == 19:
                y = r.read(1) + 4
                z = self._read_huffsym(self.pretree_table, self.pretree_len,
                                       6, _LZX_PRETREE_NUM_ELEMENTS)
                z = lens[x] - z
                if z < 0:
                    z += 17
                while y:
                    lens[x] = z
                    x += 1
                    y -= 1
            else:
                z = lens[x] - z
                if z < 0:
                    z += 17
                lens[x] = z
                x += 1

    # -- match copy ------------------------------------------------------
    def _copy_match(self, window_posn, match_offset, match_length):
        window = self.window
        if match_offset > window_posn:
            if match_offset > self.offset and \
                    (match_offset - window_posn) > self.ref_data_size:
                raise LzxError("match offset beyond LZX stream")
            j = match_offset - window_posn
            if j > self.window_size:
                raise LzxError("match offset beyond window boundaries")
            runsrc = self.window_size - j
            rundest = window_posn
            left = match_length
            if j < left:
                self._copy_into(runsrc, rundest, j)
                left -= j
                rundest += j
                runsrc = 0
            self._copy_into(runsrc, rundest, left)
        else:
            self._copy_into(window_posn - match_offset, window_posn,
                            match_length)

    def _copy_into(self, src, dst, count):
        window = self.window
        if count <= 0:
            return
        if src + count <= dst or dst + count <= src:
            window[dst:dst + count] = window[src:src + count]
            return
        for k in range(count):
            window[dst + k] = window[src + k]

    # -- main decode loop (lzxd_decompress, is_delta = 0) ---------------
    def decompress(self, data):
        r = _BitReader(data)
        self.reader = r
        out = bytearray()
        out_bytes = self.length
        if out_bytes == 0:
            return bytes(out)
        end_frame = (self.offset + out_bytes) // _LZX_FRAME_SIZE + 1
        window = self.window
        while self.frame < end_frame:
            if not self.header_read:
                bit = r.read(1)
                if bit:
                    hi = r.read(16)
                    lo = r.read(16)
                    self.intel_filesize = (hi << 16) | lo
                self.header_read = True
            frame_size = _LZX_FRAME_SIZE
            if self.length and (self.length - self.offset) < frame_size:
                frame_size = self.length - self.offset
            bytes_todo = self.frame_posn + frame_size - self.window_posn
            while bytes_todo > 0:
                if self.block_remaining == 0:
                    if self.block_type == _LZX_BLOCKTYPE_UNCOMPRESSED and \
                            (self.block_length & 1):
                        r._next_byte()  # realign after odd uncompressed block
                    self.block_type = r.read(3)
                    hi = r.read(16)
                    lo = r.read(8)
                    self.block_remaining = self.block_length = (hi << 8) | lo
                    if self.block_type == _LZX_BLOCKTYPE_ALIGNED:
                        for i in range(8):
                            self.aligned_len[i] = r.read(3)
                        self.aligned_table = self._build_table(
                            self.aligned_len, 7)
                        self._read_verbatim_header()
                    elif self.block_type == _LZX_BLOCKTYPE_VERBATIM:
                        self._read_verbatim_header()
                    elif self.block_type == _LZX_BLOCKTYPE_UNCOMPRESSED:
                        self.intel_started = True
                        if r.bits_left == 0:
                            r.ensure(16)
                        r.bits_left = 0
                        r.bit_buffer = 0
                        buf = bytes(r._next_byte() for _ in range(12))
                        self.R0 = struct.unpack("<I", buf[0:4])[0]
                        self.R1 = struct.unpack("<I", buf[4:8])[0]
                        self.R2 = struct.unpack("<I", buf[8:12])[0]
                    else:
                        raise LzxError("bad block type %d" % self.block_type)
                this_run = self.block_remaining
                if this_run > bytes_todo:
                    this_run = bytes_todo
                bytes_todo -= this_run
                self.block_remaining -= this_run
                if self.block_type == _LZX_BLOCKTYPE_VERBATIM:
                    this_run = self._decode_verbatim(this_run)
                elif self.block_type == _LZX_BLOCKTYPE_ALIGNED:
                    this_run = self._decode_aligned(this_run)
                elif self.block_type == _LZX_BLOCKTYPE_UNCOMPRESSED:
                    self._decode_uncompressed(this_run)
                else:
                    raise LzxError("bad block type %d" % self.block_type)
                if this_run < 0:
                    if -this_run > self.block_remaining:
                        raise LzxError("match overran the block")
                    self.block_remaining -= -this_run
            if (self.window_posn - self.frame_posn) != frame_size:
                raise LzxError("decode went past the frame limits")
            if r.bits_left > 0:
                r.ensure(16)
            if r.bits_left & 15:
                r.remove(r.bits_left & 15)
            frame_bytes = self._frame_bytes(frame_size)
            take = out_bytes if out_bytes < frame_size else frame_size
            out += frame_bytes[:take]
            self.offset += take
            out_bytes -= take
            self.frame_posn += frame_size
            self.frame += 1
            if self.window_posn == self.window_size:
                self.window_posn = 0
            if self.frame_posn == self.window_size:
                self.frame_posn = 0
        if out_bytes:
            raise LzxError("bytes left to output")
        return bytes(out)

    def _read_verbatim_header(self):
        self._read_lens(self.maintree_len, 0, 256)
        self._read_lens(self.maintree_len, 256, self.maintree_symbols)
        self.maintree_table = self._build_table(self.maintree_len, 12)
        if self.maintree_len[0xE8] != 0:
            self.intel_started = True
        self._read_lens(self.length_len, 0, _LZX_NUM_SECONDARY_LENGTHS)
        table = _make_decode_table(self.length_len, 12)
        self.length_empty = False
        if table is None:
            if any(self.length_len):
                raise LzxError("failed to build LENGTH table")
            self.length_empty = True
        else:
            self.length_table = table

    def _frame_bytes(self, frame_size):
        # Intel E8 reverse transform, exactly as in lzxd_decompress.
        if self.intel_started and self.intel_filesize and \
                self.frame <= 32768 and frame_size > 10:
            data = bytearray(self.window[self.frame_posn:
                                         self.frame_posn + frame_size])
            dataend = frame_size - 10
            curpos = self.intel_curpos
            filesize = self.intel_filesize
            i = 0
            while i < dataend:
                if data[i] != 0xE8:
                    i += 1
                    curpos += 1
                    continue
                i += 1
                abs_off = struct.unpack("<i", bytes(data[i:i + 4]))[0]
                if -curpos <= abs_off < filesize:
                    rel_off = abs_off - curpos if abs_off >= 0 \
                        else abs_off + filesize
                    data[i:i + 4] = struct.pack("<i", rel_off)
                i += 4
                curpos += 5
            self.intel_curpos += frame_size
            return bytes(data)
        if self.intel_filesize:
            self.intel_curpos += frame_size
        return bytes(self.window[self.frame_posn:
                                 self.frame_posn + frame_size])

    def _decode_verbatim(self, this_run):
        # Returns the (possibly negative) remaining run via mutation:
        # the caller reads it back from the shared cell below.
        run = [this_run]
        self._decode_match_block(run, aligned=False)
        return run[0]

    def _decode_aligned(self, this_run):
        run = [this_run]
        self._decode_match_block(run, aligned=True)
        return run[0]

    def _decode_match_block(self, run_cell, aligned):
        # Shared verbatim/aligned loop; run_cell[0] is this_run and is
        # updated in place so the caller's overrun check sees it.
        r = self.reader
        while run_cell[0] > 0:
            main_element = self._read_huffsym(
                self.maintree_table, self.maintree_len, 12,
                self.maintree_symbols)
            if main_element < _LZX_NUM_CHARS:
                self.window[self.window_posn] = main_element
                self.window_posn += 1
                run_cell[0] -= 1
                continue
            main_element -= _LZX_NUM_CHARS
            match_length = main_element & _LZX_NUM_PRIMARY_LENGTHS
            if match_length == _LZX_NUM_PRIMARY_LENGTHS:
                if self.length_empty:
                    raise LzxError("LENGTH symbol needed but tree is empty")
                match_length += self._read_huffsym(
                    self.length_table, self.length_len, 12,
                    _LZX_NUM_SECONDARY_LENGTHS + 1)
            match_length += _LZX_MIN_MATCH
            slot = main_element >> 3
            if slot == 0:
                match_offset = self.R0
            elif slot == 1:
                match_offset = self.R1
                self.R1 = self.R0
                self.R0 = match_offset
            elif slot == 2:
                match_offset = self.R2
                self.R2 = self.R0
                self.R0 = match_offset
            elif slot == 3 and not aligned:
                match_offset = 1
                self.R2 = self.R1
                self.R1 = self.R0
                self.R0 = match_offset
            else:
                if aligned:
                    extra = 17 if slot >= 36 else _EXTRA_BITS[slot]
                    match_offset = _POSITION_BASE[slot] - 2
                    if extra > 3:
                        extra -= 3
                        verbatim_bits = r.read(extra)
                        match_offset += verbatim_bits << 3
                        match_offset += self._read_huffsym(
                            self.aligned_table, self.aligned_len, 7,
                            _LZX_ALIGNED_NUM_ELEMENTS)
                    elif extra == 3:
                        match_offset += self._read_huffsym(
                            self.aligned_table, self.aligned_len, 7,
                            _LZX_ALIGNED_NUM_ELEMENTS)
                    elif extra > 0:
                        match_offset += r.read(extra)
                    else:
                        match_offset = 1
                else:
                    extra = 17 if slot >= 36 else _EXTRA_BITS[slot]
                    verbatim_bits = r.read(extra)
                    match_offset = _POSITION_BASE[slot] - 2 + verbatim_bits
                self.R2 = self.R1
                self.R1 = self.R0
                self.R0 = match_offset
            if (self.window_posn + match_length) > self.window_size:
                raise LzxError("match ran over window wrap")
            self._copy_match(self.window_posn, match_offset, match_length)
            run_cell[0] -= match_length
            self.window_posn += match_length

    def _decode_uncompressed(self, this_run):
        r = self.reader
        rundest = self.window_posn
        self.window_posn += this_run
        while this_run > 0:
            # Raw bytes straight from the input position (the bit
            # buffer was reset by the block header, so no bits are
            # pending). _next_byte() raises once the two fake EOF
            # bytes are spent, exactly like read_input().
            self.window[rundest] = r._next_byte()
            rundest += 1
            this_run -= 1


def lzx_decompress(data, dest_len, window_size, window_data):
    """One LZX stream, xenia lzx_decompress() semantics.

    Decompresses exactly dest_len bytes; window_data is the
    reference data pre-seeded at the window tail.
    """
    dec = _LzxDecoder(window_size, window_data, dest_len)
    return dec.decompress(data)


# ---------------------------------------------------------------- delta
def apply_delta_records(stream, dest, window_size):
    """Apply LZX-delta records (xenia lzxdelta_apply_patch) to dest.

    stream is the record bytes; dest is the bytearray being patched
    in place. Returns (records_applied, bytes_consumed). A record is
    12 bytes (old_addr, new_addr, uncompressed_len u16,
    compressed_len u16) plus patch_data when compressed_len >= 2.
    compressed_len 0 fills with zero, 1 copies old -> new.
    """
    pos = 0
    applied = 0
    end = len(stream)
    while pos + 12 <= end:
        old_addr, new_addr, uncomp_len, comp_len = struct.unpack(
            ">IIHH", stream[pos:pos + 12])
        if old_addr == 0 and new_addr == 0 and \
                uncomp_len == 0 and comp_len == 0:
            pos += 12
            break
        if new_addr + uncomp_len > len(dest):
            raise ValueError(
                "delta record writes past the image (%#x + %#x > %#x)"
                % (new_addr, uncomp_len, len(dest)))
        if comp_len == 0:
            dest[new_addr:new_addr + uncomp_len] = b"\0" * uncomp_len
            pos += 12
        elif comp_len == 1:
            if old_addr + uncomp_len > len(dest):
                raise ValueError("delta copy reads past the image")
            dest[new_addr:new_addr + uncomp_len] = \
                dest[old_addr:old_addr + uncomp_len]
            pos += 12
        else:
            patch_data = stream[pos + 12:pos + 12 + comp_len]
            if len(patch_data) != comp_len:
                raise ValueError("delta record overruns its stream")
            window_data = bytes(dest[old_addr:old_addr + uncomp_len])
            plain = lzx_decompress(patch_data, uncomp_len, window_size,
                                   window_data)
            dest[new_addr:new_addr + uncomp_len] = plain
            pos += 12 + comp_len
        applied += 1
    if pos < end and any(stream[pos:]):
        raise ValueError("trailing non-zero bytes after delta records")
    return applied, pos

# ---------------------------------------------------------------- XEXP

def parse_delta_descriptor(data, entries):
    """Return the Delta Patch Descriptor fields (xenia
    xex2_opt_delta_patch_descriptor)."""
    if DELTA_DESCRIPTOR_ENTRY_ID not in entries:
        raise ValueError("no Delta Patch Descriptor (optional header "
                         "0x%04x)" % DELTA_DESCRIPTOR_ENTRY_ID)
    off = entries[DELTA_DESCRIPTOR_ENTRY_ID][1]
    size, target_ver, source_ver = struct.unpack(">3I", data[off:off + 12])
    digest_source = data[off + 12:off + 32]
    image_key_source = data[off + 32:off + 48]
    fields = struct.unpack(">7I", data[off + 48:off + 76])
    return {
        "offset": off, "size": size,
        "target_version": target_ver, "source_version": source_ver,
        "digest_source": digest_source,
        "image_key_source": image_key_source,
        "size_of_target_headers": fields[0],
        "delta_headers_source_offset": fields[1],
        "delta_headers_source_size": fields[2],
        "delta_headers_target_offset": fields[3],
        "delta_image_source_offset": fields[4],
        "delta_image_source_size": fields[5],
        "delta_image_target_offset": fields[6],
        "info_offset": off + 76,
    }


def parse_patch_ffi(data, entries):
    """Return the patch File Format Info (normal-compression view):
    window size and the first block's (size, SHA-1)."""
    ffi = disc_unpack.parse_file_format_info(data, entries)
    if ffi["size"] < 0x24:
        raise ValueError("patch FFI too short for a normal block table")
    off = ffi["offset"]
    window_size, first_block_size = struct.unpack(
        ">2I", data[off + 8:off + 16])
    first_block_hash = data[off + 16:off + 36]
    return {"window_size": window_size,
            "first_block_size": first_block_size,
            "first_block_hash": first_block_hash,
            "ffi": ffi}


def parse_basic_blocks(data, entries):
    """Return the disc FFI basic block table [(data_size, zero_size)]."""
    ffi = disc_unpack.parse_file_format_info(data, entries)
    off = ffi["offset"]
    count = (ffi["size"] - 8) // 8
    blocks = []
    for i in range(count):
        data_size, zero_size = struct.unpack(
            ">2I", data[off + 8 + 8 * i:off + 16 + 8 * i])
        blocks.append((data_size, zero_size))
    return blocks


def expand_basic_image(stored, blocks, image_size):
    """Expand a basic-compressed stored image to its loaded form
    (xenia ReadImageBasicCompressed): data runs copied in order,
    zero runs inserted between them."""
    out = bytearray()
    pos = 0
    for data_size, zero_size in blocks:
        out += stored[pos:pos + data_size]
        pos += data_size
        out += b"\0" * zero_size
    if pos != len(stored):
        raise ValueError("basic blocks consume %#x stored bytes, file "
                         "holds %#x" % (pos, len(stored)))
    if len(out) != image_size:
        raise ValueError("basic expansion is %#x bytes, image_size "
                         "says %#x" % (len(out), image_size))
    return out


def _aes_ecb_decrypt(key, data16):
    return AES.new(key, AES.MODE_ECB).decrypt(data16)


def unpack(xexp_path, disc_xex_path, disc_image_path, out_path):
    if AES is None:
        raise SystemExit("pycryptodome is required (pip install pycryptodome)")
    tu = open(xexp_path, "rb").read()
    print("XEXP: %s (%d bytes, SHA-256 %s)"
          % (xexp_path, len(tu), hashlib.sha256(tu).hexdigest()))
    check("TU SHA-256", hashlib.sha256(tu).hexdigest() == TU_SHA256)
    disc = open(disc_xex_path, "rb").read()
    print("disc XEX: %s (%d bytes, SHA-256 %s)"
          % (disc_xex_path, len(disc), hashlib.sha256(disc).hexdigest()))
    check("disc SHA-256", hashlib.sha256(disc).hexdigest() == DISC_SHA256)

    # --- base session key (round-45 procedure, in memory only) -------
    dflags, dhdr_size, _dss, dentries, dsec = disc_unpack.parse_xex_header(disc)
    disc_session = disc_unpack.derive_session_key(disc, dsec)
    print("disc session key derived (16 bytes; never printed or stored)")
    disc_secinfo = disc[dsec:]
    disc_image_size, = struct.unpack(">I", disc_secinfo[4:8])
    print("disc image_size (security info): %#x" % disc_image_size)

    # --- disc image, expanded to its loaded form ----------------------
    if not os.path.exists(disc_image_path):
        print("disc image missing; regenerating it from the disc XEX")
        if not disc_unpack.unpack(disc_xex_path, disc_image_path):
            raise SystemExit("could not regenerate the disc image")
    stored = open(disc_image_path, "rb").read()
    print("disc stored image: %d bytes" % len(stored))
    blocks = parse_basic_blocks(disc, dentries)
    print("disc FFI basic blocks: %s"
          % [(hex(a), hex(b)) for a, b in blocks])
    base_image = expand_basic_image(stored, blocks, disc_image_size)
    check("disc image expands to loaded form %#x" % disc_image_size,
          len(base_image) == disc_image_size)

    # --- TU header: descriptor + FFI ----------------------------------
    flags, hdr_size, _sec_size, entries, secinfo_off = \
        disc_unpack.parse_xex_header(tu)
    print("flags=%#x hdr_size=%#x secinfo=%#x entries=%d"
          % (flags, hdr_size, secinfo_off, len(entries)))
    check("flags are MODULE_PATCH + PATCH_DELTA (0x50)", flags == 0x50,
          "flags=%#x" % flags)
    check("header size is 0x2800", hdr_size == 0x2800)
    desc = parse_delta_descriptor(tu, entries)
    print("delta descriptor at %#x: size=%#x target_ver=%#x "
          "source_ver=%#x" % (desc["offset"], desc["size"],
                              desc["target_version"],
                              desc["source_version"]))
    check("descriptor target version is 0.0.4.1",
          desc["target_version"] == 0x401,
          "value=%#x" % desc["target_version"])
    check("descriptor source version is 0.0.0.1",
          desc["source_version"] == 0x1,
          "value=%#x" % desc["source_version"])
    check("descriptor size_of_target_headers is 0x4000",
          desc["size_of_target_headers"] == 0x4000)
    check("descriptor header copy is the whole base header",
          desc["delta_headers_source_offset"] == 0
          and desc["delta_headers_source_size"] == 0x4000
          and desc["delta_headers_target_offset"] == 0)
    check("descriptor image copy covers the base image",
          desc["delta_image_source_offset"] == 0
          and desc["delta_image_source_size"] == disc_image_size
          and desc["delta_image_target_offset"] == 0,
          "source_size=%#x" % desc["delta_image_source_size"])
    # digest_source is the SHA-1 of the base XEX's RSA signature
    # (security info +0x08, 256 bytes): pins the base to this disc.
    rsa_sig = disc_secinfo[0x08:0x108]
    check("digest_source is SHA-1 of the disc RSA signature",
          hashlib.sha1(rsa_sig).digest() == desc["digest_source"])
    patch_ffi = parse_patch_ffi(tu, entries)
    print("patch FFI: encryption=%d compression=%d window=%#x "
          "first block size=%#x"
          % (patch_ffi["ffi"]["encryption"],
             patch_ffi["ffi"]["compression"],
             patch_ffi["window_size"], patch_ffi["first_block_size"]))
    check("patch FFI compression is 3 (delta)",
          patch_ffi["ffi"]["compression"] == 3)
    check("patch FFI window is 0x8000", patch_ffi["window_size"] == 0x8000)
    sec_size, = struct.unpack(">I", tu[secinfo_off:secinfo_off + 4])
    print("patch security info: offset=%#x size field=%#x (spans to %#x)"
          % (secinfo_off, sec_size, secinfo_off + sec_size))
    check("patch security info holds the +0x150 image-key slot",
          secinfo_off + IMAGE_KEY_OFFSET + 16 <= secinfo_off + sec_size,
          "sec size=%#x" % sec_size)

    # --- header patch --------------------------------------------------
    base_header = bytearray(disc[:dhdr_size])
    target_header_size = desc["size_of_target_headers"]
    if target_header_size > len(base_header):
        base_header.extend(b"\0" * (target_header_size - len(base_header)))
    if desc["delta_headers_source_offset"]:
        src = desc["delta_headers_source_offset"]
        dst = desc["delta_headers_target_offset"]
        size = desc["delta_headers_source_size"]
        base_header[dst:dst + size] = base_header[src:src + size]
    if target_header_size < len(base_header):
        base_header[target_header_size:] = \
            b"\0" * (len(base_header) - target_header_size)
    # The header-patch stream is the descriptor's info region: it
    # ends exactly at the descriptor end (xenia passes the whole
    # descriptor size as the length, but its loop stops at the
    # all-zero record in the padding, so the 0x4C-byte overhang into
    # the image region is never read).
    header_stream = tu[desc["info_offset"]:
                       desc["offset"] + desc["size"]]
    records, _used = apply_delta_records(
        header_stream, base_header, patch_ffi["window_size"])
    print("header patch: %d delta record(s) applied" % records)
    check("header patch is a single record", records == 1)
    pflags, phdr_size, _pss, pentries, psec = disc_unpack.parse_xex_header(
        bytes(base_header))
    print("patched header: flags=%#x hdr_size=%#x entries=%d secinfo=%#x"
          % (pflags, phdr_size, len(pentries), psec))
    check("patched header is XEX2", bytes(base_header[:4]) == b"XEX2")
    check("patched header flags are 0x1 (plain module)", pflags == 0x1,
          "flags=%#x" % pflags)
    check("patched header size is 0x4000", phdr_size == 0x4000)
    patched_secinfo = bytes(base_header[psec:])
    new_image_size, = struct.unpack(">I", patched_secinfo[4:8])
    print("patched image_size (security info): %#x" % new_image_size)
    patched_entry = pentries.get(0x0101, (0, 0))[1]
    print("patched entry point: %#x (disc was 0x82242580, delta %+#x)"
          % (patched_entry, patched_entry - 0x82242580))
    check("patched entry point is inside the image",
          0x82000000 <= patched_entry < 0x82000000 + new_image_size,
          "entry=%#x" % patched_entry)
    check("patched image base is 0x82000000",
          pentries.get(0x0102, (0, 0))[1] == 0x82000000)
    check("patched image is larger than the disc image",
          new_image_size > disc_image_size,
          "%#x -> %#x" % (disc_image_size, new_image_size))

    # --- key chain (xenia ApplyPatch; values never printed) -----------
    patched_aes_key = patched_secinfo[
        IMAGE_KEY_OFFSET:IMAGE_KEY_OFFSET + 16]
    new_base_session = _aes_ecb_decrypt(RETAIL_KEY, patched_aes_key)
    print("new base session key derived (16 bytes; never printed/stored)")
    patch_aes_key = tu[secinfo_off + IMAGE_KEY_OFFSET:
                       secinfo_off + IMAGE_KEY_OFFSET + 16]
    patch_session = _aes_ecb_decrypt(new_base_session, patch_aes_key)
    print("patch session key derived (16 bytes; never printed/stored)")
    test_delta_key = _aes_ecb_decrypt(new_base_session,
                                      desc["image_key_source"])
    key_ok = check("image_key_source decrypts to the disc session key",
                   test_delta_key == disc_session)
    if not key_ok:
        raise ValueError("key chain failed: the header patch or the "
                         "patch image key is wrong")

    # --- decrypt the patch image region --------------------------------
    patch_region = tu[hdr_size:]
    print("patch image region: %#x bytes" % len(patch_region))
    plain = AES.new(patch_session, AES.MODE_CBC, bytes(16)).decrypt(
        patch_region)
    print("decrypted patch image: %#x bytes" % len(plain))
    check("first patch block hashes to the FFI block hash",
          hashlib.sha1(
              plain[:patch_ffi["first_block_size"]]).digest()
          == patch_ffi["first_block_hash"])
    if hashlib.sha1(
            plain[:patch_ffi["first_block_size"]]).digest() != \
            patch_ffi["first_block_hash"]:
        raise ValueError("first patch block hash mismatch: the patch "
                         "session key is wrong")

    # --- block loop: SHA-1 chain + delta apply -------------------------
    image = bytearray(new_image_size)
    image[:len(base_image)] = base_image
    cur_size = patch_ffi["first_block_size"]
    cur_hash = patch_ffi["first_block_hash"]
    pos = 0
    nblocks = 0
    nrecords = 0
    while cur_size:
        if pos + cur_size > len(plain):
            raise ValueError("patch block overruns the decrypted image")
        block_ok = hashlib.sha1(plain[pos:pos + cur_size]).digest() \
            == cur_hash
        check("patch block %d SHA-1 matches" % nblocks, block_ok)
        if not block_ok:
            raise ValueError("patch block %d hash mismatch" % nblocks)
        next_info = plain[pos:pos + 24]
        next_size, = struct.unpack(">I", next_info[:4])
        next_hash = next_info[4:24]
        block_data = plain[pos + 24:pos + cur_size]
        applied, _used = apply_delta_records(
            block_data, image, patch_ffi["window_size"])
        nrecords += applied
        pos += cur_size
        cur_size, cur_hash = next_size, next_hash
        nblocks += 1
    print("patch blocks: %d, delta records applied: %d, stream used: %#x "
          "of %#x" % (nblocks, nrecords, pos, len(plain)))
    check("patch stream fully consumed", pos == len(plain),
          "used=%#x total=%#x" % (pos, len(plain)))

    # --- verify the TU image -------------------------------------------
    print("TU image: %#x bytes" % len(image))
    xex_entry = pentries.get(0x0101, (0, 0))[1]
    ok, sections = disc_unpack.verify_pe(bytes(image), xex_entry)
    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        open(out_path, "wb").write(bytes(image))
        print("wrote %s (SHA-256 %s)"
              % (out_path, hashlib.sha256(bytes(image)).hexdigest()))
    return ok and not FAILURES


def _find_file(*candidates):
    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[0]


def main(argv):
    xexp = argv[1] if len(argv) > 1 else _find_file(
        os.path.join(ROOT, "game_data", "default.xexp"),
        os.path.join(ROOT, "game_data", "extracted-tu", "default.xexp"))
    disc_xex = argv[2] if len(argv) > 2 else _find_file(
        os.path.join(ROOT, "game_data", "default.xex"),
        os.path.join(ROOT, "game_data", "extracted", "default.xex"))
    disc_image = argv[3] if len(argv) > 3 else os.path.join(
        ROOT, "out", "wwe2k17_disc_unpacked.bin")
    out = argv[4] if len(argv) > 4 else os.path.join(
        ROOT, "out", "wwe2k17_tu_unpacked.bin")
    ok = unpack(xexp, disc_xex, disc_image, out)
    print("RESULT: %s" % ("XEXP UNPACK OK" if ok else "XEXP UNPACK FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
