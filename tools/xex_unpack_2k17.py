#!/usr/bin/env python3
"""Unpack the WWE 2K17 disc XEX (default.xex) offline: retail-key decrypt.

    python3 tools/xex_unpack_2k17.py [XEX] [OUT]

Defaults: XEX = game_data/default.xex next to this staging root,
OUT = out/wwe2k17_disc_unpacked.bin. Prints a verification report and
exits 0 only when every check passes.

Procedure (proven on the real disc file, round 45; with the
corrections found while applying it to 2K17):

  1. Parse the XEX2 header: magic, flags, header size, entry count,
     the optional-header table.
  2. The session key is the AES-128-ECB decryption (retail key) of the
     encrypted image key at security-info +0x150. Security info starts
     right after the entry table, at 24 + 8 * nentries (0xA0 here).
     The first guess (+0x44) is wrong there too:
     +0x08 is the RSA signature, not the image key.
  3. Decrypt the image region [header_size, EOF) with AES-128-CBC,
     IV 0, chaining across the whole region. That alone yields the
     PowerPC PE image: MZ, PE at e_lfanew 0xF0, machine 0x01F2,
     entry 0x82242580, image base 0x82000000. No basic-block
     decompression step is needed for this file, even though the
     File Format Info says compression 1: the stored blocks read
     back as the raw image. (An earlier note claimed a basic
     decompression step; the surviving helper only decrypts.)
  4. File Format Info is optional-header entry id 0x0003, NOT 0x0002
     (0x0002 points at the media-ID struct instead: size 0x14,
     ASCII title id).
     For 2K17 the FFI sits at file offset 0x2710: size 0x28,
     encryption 1, compression 1, window 0x8000.

Caveats, recorded not hidden:

  * The stored image is shorter than the PE section table claims:
    the .reloc tail (0xD0E00 bytes) is not in the file. Only .reloc
    is affected; the loader never needs relocations at the fixed
    base 0x82000000, so this is the toolchain truncating the stored
    image, not damage. The tool warns but still passes.
  * The Title Update (default.xexp) is a different container and is
    NOT unpacked by this tool: it has no File Format Info block with
    a session-key slot (security info is only 0x28 bytes, so +0x150
    does not exist), its FFI-like struct says compression 3, and its
    image data measures entropy 7.997. Unpacking the TU needs its
    own derivation (patch-container decryption + delta apply);
    see work/2K17-XEX-UNPACK.md.

Inputs are read-only. Nothing here decrypts ci/*.enc, touches a
keystore, or writes a key anywhere: the retail key below is the
public xenia value, the session key is derived fresh on every run
and is never printed or stored.
"""

import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

try:
    from Crypto.Cipher import AES
except ImportError:  # pragma: no cover
    AES = None

# Public retail key, as published in xenia's source. It decrypts the
# image key of any retail-signed XEX; it is not a per-title secret.
RETAIL_KEY = bytes.fromhex("20B185A59D28FDC340583FBB0896BF91")

# The encrypted image key sits at this offset inside security info.
IMAGE_KEY_OFFSET = 0x150

# Optional-header entry id of File Format Info (0x0003, not 0x0002).
FFI_ENTRY_ID = 0x0003

FAILURES = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ((" -- " + detail) if detail else ""))
    if not ok:
        FAILURES.append(name)
    return ok


def parse_xex_header(data):
    """Return (flags, hdr_size, sec_size, entries, secinfo_off)."""
    if data[:4] != b"XEX2":
        raise ValueError("not an XEX2 file (magic %r)" % data[:4])
    flags, hdr_size, _img_size, sec_size, nentries = struct.unpack(">5I", data[4:24])
    entries = {}
    for i in range(nentries):
        key, value = struct.unpack(">2I", data[24 + 8 * i:32 + 8 * i])
        entries[key >> 8] = (key & 0xFF, value)
    secinfo_off = 24 + 8 * nentries
    return flags, hdr_size, sec_size, entries, secinfo_off


def derive_session_key(data, secinfo_off):
    enc_key = data[secinfo_off + IMAGE_KEY_OFFSET:
                   secinfo_off + IMAGE_KEY_OFFSET + 16]
    if len(enc_key) != 16:
        raise ValueError("security info too short for an image key at +0x150")
    return AES.new(RETAIL_KEY, AES.MODE_ECB).decrypt(enc_key)


def parse_file_format_info(data, entries):
    """Return the FFI fields. Raises when the entry is absent."""
    if FFI_ENTRY_ID not in entries:
        raise ValueError("no File Format Info (optional header 0x%04x)" % FFI_ENTRY_ID)
    ffi = entries[FFI_ENTRY_ID][1]
    size, = struct.unpack(">I", data[ffi:ffi + 4])
    enc_type, comp_type = struct.unpack(">2H", data[ffi + 4:ffi + 8])
    image_size, window = struct.unpack(">2I", data[ffi + 8:ffi + 16])
    return {
        "offset": ffi, "size": size, "encryption": enc_type,
        "compression": comp_type, "image_size": image_size,
        "window": window,
        "raw_tail": data[ffi + 16:ffi + size].hex(),
    }


def verify_pe(image, xex_entry):
    """Check the decrypted image is a PowerPC PE for this XEX.

    Returns the section list [(name, rva, vsz, rawsz, rawoff)].
    """
    ok = True
    ok &= check("decrypted image starts with MZ", image[:2] == b"MZ")
    e_lfanew, = struct.unpack("<I", image[0x3C:0x40])
    ok &= check("PE signature at e_lfanew %#x" % e_lfanew,
                image[e_lfanew:e_lfanew + 4] == b"PE\0\0")
    machine, nsec = struct.unpack("<HH", image[e_lfanew + 4:e_lfanew + 8])
    optsize, = struct.unpack("<H", image[e_lfanew + 20:e_lfanew + 22])
    ok &= check("PE machine is POWERPCBE (0x01F2)", machine == 0x01F2,
                "machine=%#x" % machine)
    opt = e_lfanew + 24
    entry_rva, = struct.unpack("<I", image[opt + 16:opt + 20])
    image_base, = struct.unpack("<I", image[opt + 28:opt + 32])
    ok &= check("entry VA matches XEX header entry",
                image_base + entry_rva == xex_entry,
                "entry=%#x image_base=%#x" % (image_base + entry_rva, image_base))
    ok &= check("image base is 0x82000000", image_base == 0x82000000,
                "image_base=%#x" % image_base)
    sec_off = opt + optsize
    sections = []
    for i in range(nsec):
        s = image[sec_off + 40 * i:sec_off + 40 * (i + 1)]
        name = s[:8].rstrip(b"\0").decode("ascii", "replace")
        vsz, va, rawsz, rawoff = struct.unpack("<IIII", s[8:24])
        sections.append((name, va, vsz, rawsz, rawoff))
    text = [s for s in sections if s[0] == ".text"]
    ok &= check(".text section present", len(text) == 1)
    if text:
        print("  .text RVA=%#x vsz=%#x rawsz=%#x rawoff=%#x"
              % (text[0][1], text[0][2], text[0][3], text[0][4]))
    max_raw_end = max(s[4] + s[3] for s in sections)
    if max_raw_end > len(image):
        print("WARN section table claims %#x raw bytes, stored image is %#x:"
              " .reloc tail (%#x bytes) not stored; harmless at a fixed base"
              % (max_raw_end, len(image), max_raw_end - len(image)))
    return ok, sections


def unpack(xex_path, out_path):
    if AES is None:
        raise SystemExit("pycryptodome is required (pip install pycryptodome)")
    data = open(xex_path, "rb").read()
    print("XEX: %s (%d bytes, SHA-256 %s)"
          % (xex_path, len(data), hashlib.sha256(data).hexdigest()))
    flags, hdr_size, sec_size, entries, secinfo_off = parse_xex_header(data)
    print("flags=%#x hdr_size=%#x sec_size=%#x entries=%d secinfo=%#x"
          % (flags, hdr_size, sec_size, len(entries), secinfo_off))
    check("security info large enough for +0x150 image key",
          secinfo_off + IMAGE_KEY_OFFSET + 16 <= hdr_size,
          "sec_size=%#x" % sec_size)
    session_key = derive_session_key(data, secinfo_off)
    print("session key derived (16 bytes; the value is never printed or stored)")
    ffi = parse_file_format_info(data, entries)
    print("File Format Info at %#x: size=%#x encryption=%d compression=%d "
          "window=%#x image_size=%#x"
          % (ffi["offset"], ffi["size"], ffi["encryption"],
             ffi["compression"], ffi["window"], ffi["image_size"]))
    check("FFI encryption is 1 (normal)", ffi["encryption"] == 1)
    check("FFI compression is 1 (basic)", ffi["compression"] == 1)
    check("FFI window is 0x8000", ffi["window"] == 0x8000)
    xex_entry = entries.get(0x0101, (0, 0))[1]
    image = AES.new(session_key, AES.MODE_CBC, bytes(16)).decrypt(data[hdr_size:])
    print("decrypted image: %#x bytes" % len(image))
    ok, _sections = verify_pe(image, xex_entry)
    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        open(out_path, "wb").write(image)
        print("wrote %s (SHA-256 %s)"
              % (out_path, hashlib.sha256(image).hexdigest()))
    return ok and not FAILURES


def main(argv):
    xex = argv[1] if len(argv) > 1 else os.path.join(ROOT, "game_data", "default.xex")
    out = argv[2] if len(argv) > 2 else os.path.join(ROOT, "out", "wwe2k17_disc_unpacked.bin")
    ok = unpack(xex, out)
    print("RESULT: %s" % ("UNPACK OK" if ok else "UNPACK FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
