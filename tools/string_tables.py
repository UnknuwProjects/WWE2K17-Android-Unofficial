#!/usr/bin/env python3
"""Walk a decompressed 2K17 pac (HSPC -> SHDC -> ZLIB leaves) and report
the string tables inside it.

    python3 tools/string_tables.py UNPACKED.bin [--dump DIR]

The input is the output of tools/xctd_unpack.py (read-only here). Each
leaf is unwrapped (ZLIB, then BPE if present) and scanned for string
tables: header (0, count), then count entries of (offset, length, id),
then NUL-terminated UTF-8 text — the format tools/list_strings.py
documents for the tables as the game hands them over at runtime.

Written fresh in Python for the WWE 2K17 Android port. The container
layouts (HSPC index at 0x800, SHDC child table at u32@0x1C times the
u32@0x0C offset unit, ZLIB wrapper)
were learned from tools/pac_extract.py in this repo — studied, not
run: this file is a new implementation, and every layout field it
reads was re-checked against the decompressed string_360.pac before
it was trusted (see work/2K17-XCTD-RESULT.md).

--dump DIR writes each unwrapped leaf as DIR/<child>_<entry>.bin
(game data, keep DIR outside the repo).
"""

import argparse
import os
import struct
import sys
import zlib


def bpe_expand(src, expected, big):
    """Gage BPE expansion, after the game's own decoder."""
    out = bytearray()
    pos = 0
    n = len(src)
    left = list(range(256))
    right = [0] * 256
    while pos < n and len(out) < expected:
        for c in range(256):
            left[c] = c
        c = 0
        while True:
            count = src[pos]
            pos += 1
            if count > 127:
                c += count - 127
                count = 0
            if c == 256:
                break
            for _ in range(count + 1):
                left[c] = src[pos]
                pos += 1
                if left[c] != c:
                    right[c] = src[pos]
                    pos += 1
                c += 1
            if c == 256:
                break
        size = ((src[pos] << 8) | src[pos + 1]) if big else (src[pos] | (src[pos + 1] << 8))
        pos += 2
        stack = []
        for _ in range(size):
            stack.append(src[pos])
            pos += 1
            while stack:
                b = stack.pop()
                if left[b] == b:
                    out.append(b)
                    if len(out) > expected:
                        raise ValueError("overflow")
                else:
                    if len(stack) > 512:
                        raise ValueError("cycle")
                    stack.append(right[b])
                    stack.append(left[b])
    return bytes(out)


def unwrap(data):
    """Unwrap BPE / ZLIB layers (up to 4 rounds). Returns (bytes, layers)."""
    layers = []
    for _ in range(4):
        if data[:4] == b"BPE " and len(data) >= 16:
            _ver, packed, unpacked = struct.unpack_from("<III", data, 4)
            src = data[16:16 + packed]
            done = None
            for big in (False, True):
                try:
                    out = bpe_expand(src, unpacked, big)
                except (IndexError, ValueError):
                    continue
                if len(out) == unpacked:
                    done = out
                    break
            if done is None:
                break
            data = done
            layers.append("bpe")
            continue
        if data[:4] == b"ZLIB":
            done = None
            for off in (0x10, 0xC, 0x8):
                try:
                    done = zlib.decompress(data[off:])
                    break
                except zlib.error:
                    continue
            if done is None:
                break
            data = done
            layers.append("zlib")
            continue
        break
    return data, layers


def hspc_children(d):
    """(hash, bytes) of each HSPC child."""
    idx_bytes = struct.unpack_from("<I", d, 0x18)[0]
    count = struct.unpack_from("<I", d, 0x38)[0]
    loc_base = (0x800 + idx_bytes + 0x7FF) & ~0x7FF
    for i in range(count):
        h, _z, loff, _m = struct.unpack_from("<QIIi", d, 0x800 + 20 * i)
        sector, size256, _fl = struct.unpack_from("<III", d, loc_base + loff)
        off = sector * 0x800
        yield h, d[off:off + size256 * 0x100]


def shdc_children(d):
    """(id, bytes) of each SHDC child.

    Same layout as tools/pac_extract.py:shdc_children — keep the two
    in step. Header (all u32 little-endian): +0x0c offset unit U
    (a power of two: 1, 16, 64, 2048 seen), +0x1c entry-table offset
    in units, +0x20 entry-table size (16 * count), +0x38 entry
    count. Each entry is (id, offset, size, 0). The table offset is
    the +0x1c value times the unit — reading +0x1c as a byte offset
    is only right when U == 1, and mis-slices every multi-entry
    SHDC with U == 2048. A malformed container raises ValueError.
    """
    if len(d) < 0x40:
        raise ValueError("SHDC container too short: %d bytes" % len(d))
    if d[:4] != b"SHDC":
        raise ValueError("not an SHDC container (head %r)" % d[:4])
    unit = struct.unpack_from("<I", d, 0x0C)[0]
    tab_off = struct.unpack_from("<I", d, 0x1C)[0]
    tab_size = struct.unpack_from("<I", d, 0x20)[0]
    count = struct.unpack_from("<I", d, 0x38)[0]
    if unit == 0 or unit & (unit - 1):
        raise ValueError(
            "SHDC offset unit %d is not a power of two" % unit)
    if tab_size != 16 * count:
        raise ValueError(
            "SHDC table size %d disagrees with entry count %d"
            % (tab_size, count))
    table = tab_off * unit
    if table < 0x40:
        raise ValueError(
            "SHDC entry table at 0x%x overlaps the header" % table)
    if table + tab_size > len(d):
        raise ValueError(
            "SHDC entry table at 0x%x runs past the end (%d bytes)"
            % (table, len(d)))
    for i in range(count):
        cid, off, size, _ = struct.unpack_from("<IIII", d, table + 16 * i)
        if size and (off > len(d) or size > len(d) - off):
            raise ValueError(
                "SHDC entry id=%#x offset 0x%x size %d runs past the end "
                "(%d bytes)" % (cid, off, size, len(d)))
        yield cid, d[off:off + size]


def parse_table(data, off):
    """One string table at `off`, or None. See the module docstring."""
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
    for eo, ln, _sid in entries:
        chunk = data[eo:eo + ln]
        if b"\x00" in chunk:
            chunk = chunk.split(b"\x00")[0]
        try:
            chunk.decode("utf-8")
        except UnicodeDecodeError:
            return None
    return {"offset": off, "count": count, "entries": entries}


def scan_tables(data):
    """Every valid string table in `data` (validated by full parse)."""
    found = []
    off = 0
    while off + 8 <= len(data):
        t = parse_table(data, off)
        if t is not None:
            found.append(t)
            off = off + 8 + t["count"] * 12
            continue
        off += 4
    return found


def entry_text(data, entry):
    eo, ln, _sid = entry
    return data[eo:eo + ln].split(b"\x00")[0].decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("unpacked", help="decompressed pac (output of xctd_unpack.py)")
    ap.add_argument("--dump", default=None, help="write unwrapped leaves under DIR")
    a = ap.parse_args()
    with open(a.unpacked, "rb") as f:
        data = f.read()
    if data[:4] != b"HSPC":
        print("not an HSPC container (head %r)" % data[:4], file=sys.stderr)
        return 1
    for ci, (h, child) in enumerate(hspc_children(data)):
        print("HSPC child %d: hash=%016x size=%d head=%r"
              % (ci, h, len(child), child[:4]))
        if child[:4] == b"SHDC":
            for cid, leaf in shdc_children(child):
                raw, layers = unwrap(leaf)
                print("  SHDC entry id=%#010x raw=%d bytes layers=%s -> %d bytes head=%r"
                      % (cid, len(leaf), layers or ["none"], len(raw), raw[:16]))
                if a.dump:
                    out = os.path.join(a.dump, "child%d_%08x.bin" % (ci, cid))
                    os.makedirs(a.dump, exist_ok=True)
                    with open(out, "wb") as f:
                        f.write(raw)
                    print("    dumped to %s" % out)
                tables = scan_tables(raw)
                print("    string tables: %d" % len(tables))
                for t in tables:
                    print("      table at 0x%06x: %d strings" % (t["offset"], t["count"]))
                    for e in t["entries"][:5]:
                        print("        id %6d  %r" % (e[2], entry_text(raw, e)))
        else:
            print("  (not SHDC: %r)" % child[:32])
    return 0


if __name__ == "__main__":
    sys.exit(main())
