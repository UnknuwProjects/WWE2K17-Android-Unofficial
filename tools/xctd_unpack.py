#!/usr/bin/env python3
"""Unpack an XCTD-compressed pac (first word 0x0FF512ED) the way the game does.

    python3 tools/xctd_unpack.py IN.pac OUT.bin [--tables] [--blocks N]

- The input is read-only; the output goes where the caller says (game data,
  never in the repo).
- A file that is not XCTD is copied as is. A stored XCTD file (block count
  0) yields the bytes after its 16-byte header.

Written fresh in Python for the WWE 2K17 Android port. The algorithm
follows the reference implementation in tools/wm30/pac.py,
src/xctd_file.h, src/native_lzx.h and src/assets/xctd_ranged.h, and
the game's own chunk loop as documented there —
studied, not copied: this file is a new implementation in another
language, and every layout assumption it makes was re-checked against
the 2K17 file before it was trusted (see work/2K17-XCTD-RESULT.md).

Container layout (big-endian header, verified on 2K17 string_360.pac):
+0x00 magic 0x0FF512ED, +0x0C flags: bits 0-3 window 1 << (n + 15),
bits 6-21 block count (0 = stored, data at +16), bits 22-23 width
index (20 or 32 bits); from +0x10 an MSB-first table of each block's
uncompressed size; the blocks follow the table
(((count x width + 31) / 32 + 4) x 4 bytes in). A block is a run of
chunks (big-endian u16 length + data), one chunk per 32 KB of output
(a zero first length = stored block). A block never starts in the last
few bytes before a 64 KB boundary of the file: zeros fill them and the
block starts on the boundary.

LZX stream (per block, fresh state): 16-bit little-endian words, most
significant bit first. First block header starts with one E8 bit
(must be 0), then a 3-bit type (1 verbatim, 2 aligned, 3
uncompressed) and a 24-bit size. Verbatim / aligned blocks carry a
pretree-coded main tree (256 literal + 8 x slots symbols) and a
pretree-coded length tree (249 symbols); lengths are deltas against
the previous block's lengths, mod 17, with run codes 17/18/19.
Matches use the LZX position slots with R0/R1/R2 repeat offsets.
"""

import argparse
import struct
import sys

# Error codes, kept parallel to the reference decoder for comparability.
K_OK = 0
K_BAD_WINDOW = 1
K_STORED_SHORT = 2
K_CHUNK_MISSING = 3
K_CHUNK_OVERRUN = 4
K_E8 = 5
K_BLOCK_TYPE = 6
K_TREE = 7
K_SYMBOL = 8
K_OFFSET = 9
K_OVERRUN = 10
K_UNCOMPRESSED_SHORT = 11
K_HEADER_INPUT = 12

ERROR_NAMES = {
    K_OK: "ok", K_BAD_WINDOW: "bad window", K_STORED_SHORT: "stored block short",
    K_CHUNK_MISSING: "chunk missing", K_CHUNK_OVERRUN: "chunk overrun",
    K_E8: "E8 translation flag set", K_BLOCK_TYPE: "bad block type",
    K_TREE: "bad Huffman tree", K_SYMBOL: "undefined symbol",
    K_OFFSET: "match before block start", K_OVERRUN: "symbol crosses frame end",
    K_UNCOMPRESSED_SHORT: "uncompressed block short",
    K_HEADER_INPUT: "header past input",
}

MAX_SLOTS = 50  # 2 MB window
MAX_MAIN = 256 + 8 * MAX_SLOTS
LEN_SYMS = 249
MASK64 = (1 << 64) - 1


def _position_base():
    table = [0] * (MAX_SLOTS + 1)
    base = 0
    for i in range(MAX_SLOTS + 1):
        table[i] = base
        extra = 0 if i < 4 else min((i - 2) // 2, 17)
        base += 1 << extra
    return table


PBASE = _position_base()


def _extra_bits(slot):
    return 0 if slot < 4 else min((slot - 2) // 2, 17)


def slots_for_window(window):
    """Number of position slots for a window (0 = unsupported)."""
    if window < (1 << 15) or window > (1 << 21) or (window & (window - 1)) != 0:
        return 0
    base = 4
    slot = 4
    while base < window:
        base += 1 << _extra_bits(slot)
        slot += 1
    return slot


class Bits:
    """Bit reader: 16-bit little-endian words, MSB first, over [base, lim).

    Words at or past lim read as zero; the buffer must stay readable a few
    bytes past lim (the caller pads it). Mirrors the game's reader, whose
    end flag is what GameEof() reports.
    """

    __slots__ = ("data", "base", "p", "lim", "buf", "cnt")

    def __init__(self, data, start, lim):
        self.data = data
        self.base = start
        self.p = start
        self.lim = lim
        self.buf = 0
        self.cnt = 0
        self.refill()

    def refill(self):
        while self.cnt <= 48:
            w = 0
            if self.p < self.lim and self.p + 1 < len(self.data):
                w = self.data[self.p] | (self.data[self.p + 1] << 8)
            self.p += 2
            self.buf |= w << (48 - self.cnt)
            self.cnt += 16
            self.buf &= MASK64

    def peek(self, n):
        return self.buf >> (64 - n)

    def skip(self, n):
        self.buf = (self.buf << n) & MASK64
        self.cnt -= n

    def read(self, n):
        if n == 0:
            return 0
        v = self.peek(n)
        self.skip(n)
        return v

    def need(self, n):
        if self.cnt < n:
            self.refill()

    def bitpos(self):
        return (self.p - self.base) * 8 - self.cnt

    def game_ptr(self):
        return self.base + 2 * (self.bitpos() // 16 + 2)

    def game_eof(self):
        return self.game_ptr() - 2 >= self.lim


class Huff:
    """Canonical Huffman table, MSB-first codes up to 16 bits."""

    __slots__ = ("nsyms", "kfast", "fast", "first", "count", "offs",
                 "sorted", "max_len")

    def __init__(self, nsyms, kfast):
        self.nsyms = nsyms
        self.kfast = kfast
        self.fast = [0] * (1 << kfast)
        self.first = [0] * 18
        self.count = [0] * 18
        self.offs = [0] * 18
        self.sorted = [0] * nsyms
        self.max_len = 0

    def build(self, lens):
        n = len(lens)
        count = [0] * 18
        for l in lens:
            if l > 16:
                return False
            count[l] += 1
        count[0] = 0
        left = 1
        max_len = 0
        for l in range(1, 17):
            left <<= 1
            left -= count[l]
            if left < 0:
                return False
            if count[l]:
                max_len = l
        self.max_len = max_len
        code = 0
        idx = 0
        first = [0] * 18
        offs = [0] * 18
        for l in range(1, 17):
            first[l] = code
            offs[l] = idx
            idx += count[l]
            code = (code + count[l]) << 1
        self.first = first
        self.offs = offs
        self.count = count
        fast = [0] * (1 << self.kfast)
        nxt = first[:]
        fill = offs[:]
        for s in range(n):
            l = lens[s]
            if not l:
                continue
            c = nxt[l]
            nxt[l] += 1
            self.sorted[fill[l]] = s
            fill[l] += 1
            if l <= self.kfast:
                start = c << (self.kfast - l)
                span = 1 << (self.kfast - l)
                e = (s << 5) | l
                for j in range(span):
                    fast[start + j] = e
        self.fast = fast
        return True

    def decode(self, br):
        """Needs br.cnt >= 16. Returns the symbol or -1."""
        e = self.fast[br.peek(self.kfast)]
        if e:
            br.skip(e & 31)
            return e >> 5
        v = br.peek(16)
        for l in range(self.kfast + 1, self.max_len + 1):
            c = v >> (16 - l)
            i = c - self.first[l]
            if c >= self.first[l] and i < self.count[l]:
                br.skip(l)
                return self.sorted[self.offs[l] + i]
        return -1


class State:
    """Scratch state, reused across blocks (about 10 KB)."""

    def __init__(self, main_syms):
        self.main_len = [0] * main_syms
        self.len_len = [0] * LEN_SYMS
        self.main = Huff(main_syms, 11)
        self.len = Huff(LEN_SYMS, 10)
        self.aligned = Huff(8, 7)
        self.pre = Huff(20, 8)


def read_lens(br, arr, base, n, eof):
    """Pretree + n lengths into arr[base:base+n], deltas against the
    previous lengths (copied first), mod 17. eof is a one-element list
    acting as the sticky end flag. Returns False on a bad tree."""
    prev = arr[base:base + n]
    pl = []
    for _ in range(20):
        br.need(4)
        pl.append(br.read(4))
    if eof[0] or br.game_eof():
        eof[0] = True
        return False
    # The reference decoder keeps its own pre table in State and rebuilds
    # it on every call; build a fresh one here (same table, same result).
    pre = Huff(20, 8)
    if not pre.build(pl):
        return False
    x = 0
    while x < n:
        br.need(32)
        z = pre.decode(br)
        if z < 0:
            return False
        if z == 17 or z == 18:
            run = br.read(4) + 4 if z == 17 else br.read(5) + 20
            if x + run >= n:
                run = n - x
            for i in range(run):
                arr[base + x + i] = 0
            x += run
        elif z == 19:
            run = br.read(1) + 4
            if x + run >= n:
                run = n - x
            br.need(16)
            z2 = pre.decode(br)
            if z2 < 0:
                return False
            v = prev[x] - z2 + 17
            if v >= 17:
                v -= 17
            for i in range(run):
                arr[base + x + i] = v
            x += run
        else:
            v = prev[x] - z + 17
            if v >= 17:
                v -= 17
            arr[base + x] = v
            x += 1
    if br.game_eof():
        eof[0] = True
        return False
    return True


def decode_block(data, in_len, total, window, out, st, limit=0):
    """Decode one XCTD block of `total` bytes into out[0..total+8).

    data holds the block's compressed bytes (padded with zeros past
    in_len; the decoder may read a few bytes past a chunk). out must
    have room for total + 8 bytes. Returns
    (error, produced, frames, block_headers); produced counts whole
    frames only, and on error it is the bytes decoded so far.
    """
    if limit == 0 or limit > total:
        limit = total
    slots = slots_for_window(window)
    if not slots:
        return (K_BAD_WINDOW, 0, 0, 0)
    if in_len >= 2 and data[0] == 0 and data[1] == 0:
        if in_len < 2 + total:
            return (K_STORED_SHORT, 0, 0, 0)
        out[0:total] = data[2:2 + total]
        return (K_OK, total, 0, 0)
    main_syms = 256 + 8 * slots
    st.main_len = [0] * main_syms
    st.len_len = [0] * LEN_SYMS
    r0 = r1 = r2 = 1
    first_header = True
    need_header = True
    eof = [False]
    typ = 0
    block_left = 0
    rp = 0  # raw pointer (index) while an uncompressed block runs
    chunk_lim = 0
    br = None
    frames = 0
    blocks = 0
    pos = 0
    ip = 0
    while pos < limit:
        if ip + 2 > in_len:
            return (K_CHUNK_MISSING, pos, frames, blocks)
        clen = (data[ip] << 8) | data[ip + 1]
        if clen == 0:
            return (K_CHUNK_MISSING, pos, frames, blocks)
        ip += 2
        if clen > in_len - ip:
            return (K_CHUNK_OVERRUN, pos, frames, blocks)
        chunk = ip
        chunk_lim = chunk + clen + 4
        ip += clen
        frames += 1
        if typ == 3:
            rp = chunk
        else:
            br = Bits(data, chunk, chunk_lim)
        frame_left = total - pos if total - pos < 32768 else 32768

        while frame_left > 0:
            if need_header:
                if first_header:
                    first_header = False
                    br.need(1)
                    if br.read(1):
                        return (K_E8, pos, frames, blocks)
                if typ == 3:
                    typ = 0
                    if rp + 4 > chunk_lim:
                        return (K_HEADER_INPUT, pos, frames, blocks)
                    br = Bits(data, rp, chunk_lim)
                br.need(27)
                typ = br.read(3)
                block_left = (br.read(8) << 16) | (br.read(8) << 8) | br.read(8)
                blocks += 1
                if typ == 2:
                    al = []
                    for _ in range(8):
                        br.need(3)
                        al.append(br.read(3))
                    if not st.aligned.build(al):
                        return (K_TREE, pos, frames, blocks)
                if typ == 1 or typ == 2:
                    if (not read_lens(br, st.main_len, 0, 256, eof)
                            or not read_lens(br, st.main_len, 256, 8 * slots, eof)
                            or not st.main.build(st.main_len)
                            or not read_lens(br, st.len_len, 0, LEN_SYMS, eof)
                            or not st.len.build(st.len_len)):
                        return (K_TREE, pos, frames, blocks)
                elif typ == 3:
                    q = br.game_ptr() - 2
                    if q + 4 >= chunk_lim or q + 12 > in_len:
                        return (K_HEADER_INPUT, pos, frames, blocks)
                    r0 = (data[q] | (data[q + 1] << 8) | (data[q + 2] << 16)
                          | (data[q + 3] << 24))
                    r1 = (data[q + 4] | (data[q + 5] << 8) | (data[q + 6] << 16)
                          | (data[q + 7] << 24))
                    r2 = (data[q + 8] | (data[q + 9] << 8) | (data[q + 10] << 16)
                          | (data[q + 11] << 24))
                    rp = q + 12
                else:
                    return (K_BLOCK_TYPE, pos, frames, blocks)
                need_header = False

            while block_left > 0 and frame_left > 0:
                n = block_left if block_left < frame_left else frame_left
                if typ == 3:
                    if rp + n > chunk_lim or rp + n > in_len:
                        return (K_UNCOMPRESSED_SHORT, pos, frames, blocks)
                    out[pos:pos + n] = data[rp:rp + n]
                    rp += n
                    pos += n
                else:
                    o = pos
                    oend = pos + n
                    aligned = typ == 2
                    main_decode = st.main.decode
                    len_decode = st.len.decode
                    aligned_decode = st.aligned.decode
                    while o < oend:
                        br.need(48)
                        sym = main_decode(br)
                        if sym < 256:
                            if sym < 0:
                                return (K_SYMBOL, pos, frames, blocks)
                            out[o] = sym
                            o += 1
                            continue
                        m = sym - 256
                        mlen = (m & 7) + 2
                        if (m & 7) == 7:
                            ls = len_decode(br)
                            if ls < 0:
                                return (K_SYMBOL, pos, frames, blocks)
                            mlen += ls
                        slot = m >> 3
                        if slot == 0:
                            off = r0
                        elif slot == 1:
                            off = r1
                            r1 = r0
                            r0 = off
                        elif slot == 2:
                            off = r2
                            r2 = r0
                            r0 = off
                        else:
                            extra = _extra_bits(slot)
                            br.need(32)
                            if aligned and extra >= 3:
                                v = br.read(extra - 3) << 3
                                br.need(16)
                                a = aligned_decode(br)
                                if a < 0:
                                    return (K_SYMBOL, pos, frames, blocks)
                                v += a
                                off = PBASE[slot] + v - 2
                            else:
                                off = PBASE[slot] + br.read(extra) - 2
                            r2 = r1
                            r1 = r0
                            r0 = off
                        if mlen > oend - o:
                            return (K_OVERRUN, pos, frames, blocks)
                        if off > o or off == 0:
                            return (K_OFFSET, pos, frames, blocks)
                        if off >= mlen:
                            out[o:o + mlen] = out[o - off:o - off + mlen]
                        else:
                            seg = bytes(out[o - off:o])
                            out[o:o + mlen] = (seg * (mlen // off + 1))[:mlen]
                        o += mlen
                    pos += n
                block_left -= n
                frame_left -= n
            if block_left == 0:
                need_header = True
    if pos < limit:
        return (K_CHUNK_MISSING, pos, frames, blocks)
    return (K_OK, pos, frames, blocks)


def _be32(data, off):
    return (data[off] << 24) | (data[off + 1] << 16) | (data[off + 2] << 8) | data[off + 3]


def _block_end(data, size, start, total):
    """Compressed end of the block starting at `start` (chunk walk only),
    or None if the walk runs past the file. A zero first chunk length
    means a stored block."""
    if start + 2 > size:
        return None
    if data[start] == 0 and data[start + 1] == 0:
        end = start + 2 + total
        return end if end <= size else None
    end = start
    done = 0
    while done < total:
        if end + 2 > size:
            return None
        clen = (data[end] << 8) | data[end + 1]
        if clen == 0:
            return None
        end += 2 + clen
        if end > size:
            return None
        done += 32768
    return end


def unpack(data, max_blocks=None):
    """Whole-file unpack. Returns (out_bytes, info).

    info holds the header fields, the per-block decode results, and
    whether the block walk ended exactly at the file size. Raises
    ValueError on a malformed container (before any block is decoded).
    """
    info = {"xctd": False}
    if len(data) < 16 or _be32(data, 0) != 0x0FF512ED:
        return bytes(data), info
    info["xctd"] = True
    size = len(data)
    flags = _be32(data, 12)
    window = 1 << ((flags & 15) + 15)
    count = (flags >> 6) & 0xFFFF
    width = 20 if ((flags >> 22) & 3) == 0 else 32
    info.update({"flags": flags, "window": window, "count": count,
                 "width": width})
    if count == 0:
        info["stored"] = True
        return bytes(data[16:]), info
    table_end = ((count * width + 31) // 32 + 4) * 4
    if table_end > size:
        raise ValueError("XCTD block table runs past the file")
    sizes = []
    for i in range(count):
        v = 0
        for b in range(width):
            bit = i * width + b
            v = (v << 1) | ((data[16 + bit // 8] >> (7 - bit % 8)) & 1)
        if v > (64 << 20):
            raise ValueError("XCTD block %d claims %d bytes" % (i, v))
        sizes.append(v)
    info["sizes"] = sizes
    info["table_end"] = table_end
    if max_blocks is not None:
        count = min(count, max_blocks)
    slots = slots_for_window(window)
    if not slots:
        raise ValueError("unsupported LZX window %d" % window)
    st = State(256 + 8 * slots)
    out = bytearray()
    blocks = []
    ip = table_end
    for i in range(count):
        total = sizes[i]
        gap = (0x10000 - ip % 0x10000) % 0x10000
        zeros = (gap > 0 and gap < 256 and ip + gap <= size
                 and all(b == 0 for b in data[ip:ip + gap]))
        starts = [ip + gap, ip] if zeros else [ip]
        done = None
        for s in starts:
            end = _block_end(data, size, s, total)
            if end is None:
                continue
            blk = bytearray(total + 8)
            err, produced, frames, hdrs = decode_block(
                bytes(data[s:end]) + bytes(64), end - s, total, window,
                blk, st)
            if err == K_OK and produced >= total:
                done = (s, end, err, produced, frames, hdrs, bytes(blk[:total]))
                break
            done = (s, end, err, produced, frames, hdrs, None)
            if zeros:
                continue  # try the other start before giving up
            break
        if done is None or done[6] is None:
            s, end, err, produced, frames, hdrs, _ = done or (ip, ip, -1, 0, 0, 0, None)
            blocks.append({"index": i, "start": s, "end": end, "size": total,
                           "error": err, "error_name": ERROR_NAMES.get(err, "?"),
                           "produced": produced, "frames": frames,
                           "headers": hdrs})
            info["blocks"] = blocks
            info["walk_end"] = ip
            raise ValueError("XCTD block %d: %s (produced %d of %d)"
                             % (i, ERROR_NAMES.get(err, "?"), produced, total))
        s, end, err, produced, frames, hdrs, payload = done
        out += payload
        blocks.append({"index": i, "start": s, "end": end, "size": total,
                       "error": K_OK, "error_name": "ok", "produced": produced,
                       "frames": frames, "headers": hdrs,
                       "gap": (s - ip) if s != ip else 0})
        ip = end
    info["blocks"] = blocks
    info["walk_end"] = ip
    info["walk_exact"] = (ip == size)
    return bytes(out), info


def parse_table(data, off):
    """Parse one string table at `off` (header (0, count), then count
    entries of (offset, length, id), then NUL-terminated UTF-8 text).
    Returns a dict, or None if the bytes do not form a valid table."""
    if off + 8 > len(data):
        return None
    zero, count = struct.unpack_from("<II", data, off)
    if zero != 0 or not 0 < count < 200000:
        return None
    if off + 8 + count * 12 > len(data):
        return None
    entries = []
    for i in range(count):
        eo, ln, sid = struct.unpack_from("<III", data, off + 8 + i * 12)
        if ln == 0 or eo + ln > len(data):
            return None
        entries.append((eo, ln, sid))
    # The text must decode as UTF-8 (full pass over the entry bytes).
    for eo, ln, sid in entries:
        chunk = data[eo:eo + ln]
        if b"\x00" in chunk:
            chunk = chunk.split(b"\x00")[0]
        try:
            chunk.decode("utf-8")
        except UnicodeDecodeError:
            return None
    return {"offset": off, "count": count, "entries": entries,
            "text_start": off + 8 + count * 12}


def scan_tables(data):
    """Find every string table in the decompressed bytes. A table header
    is (0, count) followed by a fitting entry table; candidates are
    validated by parsing the whole table. Returns a list of dicts."""
    found = []
    off = 0
    # Tables are expected to sit back to back, but scan every 4 bytes so
    # a container header or padding in front of a table does not hide it.
    while off + 8 <= len(data):
        t = parse_table(data, off)
        if t is not None:
            found.append(t)
            # Skip past this table's entry block; the text that follows
            # cannot hold another header until the next table starts.
            off = t["text_start"]
            continue
        off += 4
    return found


def table_strings(data, table, limit=5):
    """(id, text) pairs for the first `limit` entries of a table."""
    out = []
    for eo, ln, sid in table["entries"][:limit]:
        raw = data[eo:eo + ln].split(b"\x00")[0]
        out.append((sid, raw.decode("utf-8", "replace")))
    return out


def main():
    ap = argparse.ArgumentParser(
        description="Unpack an XCTD-compressed pac the way the game does.")
    ap.add_argument("pac", help="input pac (read-only)")
    ap.add_argument("out", help="output file (decompressed bytes)")
    ap.add_argument("--tables", action="store_true",
                    help="also scan the output for string tables and report them")
    ap.add_argument("--blocks", type=int, default=None,
                    help="decode only the first N blocks (smoke test)")
    a = ap.parse_args()

    with open(a.pac, "rb") as f:
        raw = f.read()
    try:
        data, info = unpack(raw, max_blocks=a.blocks)
    except ValueError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    with open(a.out, "wb") as f:
        f.write(data)
    if not info["xctd"]:
        print("plain file (not XCTD): copied %d bytes" % len(data))
        return 0
    print("xctd: window=%d count=%d width=%d table_end=%d"
          % (info["window"], info["count"], info["width"], info["table_end"]))
    for b in info["blocks"]:
        print("  block %2d: start=%7d end=%7d gap=%3d size=%7d "
              "frames=%2d headers=%2d -> %s"
              % (b["index"], b["start"], b["end"], b.get("gap", 0),
                 b["size"], b["frames"], b["headers"], b["error_name"]))
    print("unpacked %d bytes; block walk ends at %d of %d (%s)"
          % (len(data), info["walk_end"], len(raw),
             "exact" if info.get("walk_exact") else "MISMATCH"))
    if a.tables:
        tables = scan_tables(data)
        print("string tables found: %d" % len(tables))
        for t in tables:
            print("  table at 0x%06x: %d strings, text at 0x%06x"
                  % (t["offset"], t["count"], t["text_start"]))
            for sid, text in table_strings(data, t):
                print("      id %6d  %r" % (sid, text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
