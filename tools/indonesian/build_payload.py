# Copyright (c) 2026 UnknuwProjects
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the Indonesian translation payload the launcher installs from.

Reads the working CSV (tools/indonesian/indonesian-p40-en.csv: columns id, English,
Indonesian, en_bytes) and writes a small binary payload holding only the
translated strings (id -> Indonesian text). The launcher ships the payload
as an APK asset (assets/launcher/indonesian_strings.bin) and installs it
into the cache folder before PLAY; the game reads it straight from that
file (src/indonesian_strings.h), so no game data is shipped or downloaded
and no string.pac is ever repacked - the ISO is only ever read.

Format (little-endian; the reader is src/indonesian_strings.h):
    magic "INDOSTR1", u32 version (1), u32 count,
    count records (u32 id, u32 offset, u32 length into the blob),
    the blob: the texts back to back, UTF-8, no terminators.
Records are sorted by id, so the same CSV always builds the same file.
Empty Indonesian text means "not translated" and is left out (the hook
falls back to English for that id). A NUL inside a text is a hard error:
the game reads these as C strings, so one would silently cut the text
short.

Standard library only. Usage:
    python3 build_payload.py --csv tools/indonesian/indonesian-p40-en.csv \\
        --output assets/launcher/indonesian_strings.bin
"""

import argparse
import csv
import struct
import sys

MAGIC = b"INDOSTR1"
VERSION = 1


def read_csv(path):
    """id -> Indonesian text, leaving out the ids with no translation."""
    translations = {}
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or "id" not in reader.fieldnames \
                or "Indonesian" not in reader.fieldnames:
            raise ValueError("CSV %r needs columns 'id' and 'Indonesian'" % path)
        for row in reader:
            text = row["Indonesian"]
            if text is None or text == "":
                continue
            if "\x00" in text:
                raise ValueError("CSV %r: id %r holds a NUL byte" % (path, row["id"]))
            try:
                text_id = int(row["id"])
            except ValueError:
                raise ValueError("CSV %r: bad id %r" % (path, row["id"]))
            if not 0 <= text_id <= 0xFFFFFFFF:
                raise ValueError("CSV %r: id %d out of range" % (path, text_id))
            if text_id in translations:
                raise ValueError("CSV %r: duplicate id %d" % (path, text_id))
            translations[text_id] = text
    return translations


def build_payload(translations):
    """The payload bytes for id -> text (sorted by id, so builds are stable)."""
    items = sorted(translations.items())
    blob = bytearray()
    records = bytearray()
    for text_id, text in items:
        data = text.encode("utf-8")
        records += struct.pack("<III", text_id, len(blob), len(data))
        blob += data
    out = bytearray()
    out += MAGIC
    out += struct.pack("<II", VERSION, len(items))
    out += records
    out += blob
    return bytes(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv", default="tools/indonesian/indonesian-p40-en.csv",
                        help="working CSV (id, English, Indonesian, en_bytes)")
    parser.add_argument("--output", default="assets/launcher/indonesian_strings.bin",
                        help="payload file to write")
    args = parser.parse_args(argv)
    if args.csv == args.output:
        print("refusing to overwrite the CSV", file=sys.stderr)
        return 2
    try:
        translations = read_csv(args.csv)
    except (OSError, ValueError, UnicodeDecodeError) as e:
        print("build_payload: %s" % e, file=sys.stderr)
        return 2
    payload = build_payload(translations)
    with open(args.output, "wb") as f:
        f.write(payload)
    print("%d Indonesian strings -> %s (%d bytes)" % (len(translations), args.output, len(payload)))
    if not translations:
        print("warning: no translations in the CSV, so the payload is empty; "
              "the launcher will play in English until it holds real text", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
