# Copyright (c) 2026 UnknuwProjects
# SPDX-License-Identifier: GPL-3.0-or-later
"""Machine-check the Indonesian translation CSV (tools/indonesian/indonesian-p40-en.csv).

Checks the TU p40 English table's working CSV: columns id, English,
Indonesian, en_bytes (en_bytes is the table's own length field: UTF-8
bytes + 1 for the NUL). Standard library only.

Hard checks (exit 1 on any failure) - only for rows that HAVE an
Indonesian text, so a half-translated batch still checks clean:
  1. The id is unique and in range; en_bytes matches the English text
     (the CSV itself is intact).
  2. No NUL inside the Indonesian text (the game reads C strings).
  3. Private-use glyph codes (U+E000-U+F8FF, the button icons) are
     identical to the source row.
  4. The count of real newlines is identical to the source row.
  5. Format tokens are intact: %s, %d, %2d, %3d, %% (same multiset).
  6. Keep-original terms that appear in the English source appear
     verbatim in the Indonesian text (names of people/places, event/
     match/mode names, brands, wrestling terms).
  7. Whitespace-only source rows are copied verbatim.

Reports (exit 0, listed for human review):
  - Rows not yet translated (empty Indonesian): the batch progress,
    not a failure - use --require-complete to fail on those instead.
  - Rows whose Indonesian text is too long for its slot: the hook
    substitutes in place (src/indonesian_strings.h), so a longer text
    stays English in the game until it is shortened. Fit rate per
    batch is the number to watch.
  - Rows whose Indonesian text is identical to the English source.
  - Rows containing common English words (leftover-English scan).
  - Rows whose case pattern differs from the source (ALL CAPS source
    but mixed-case Indonesian).

Usage:
    python3 check_translation.py [--csv FILE] [--require-complete]
Defaults are the repo's tools/indonesian/indonesian-p40-en.csv.
"""

import argparse
import csv
import re
import sys
import unicodedata

GLYPH = re.compile(r"[\ue000-\uf8ff]")
# %s, %d, %2d, %3d and the escaped percent %% (one token each).
TOK = re.compile(r"%[sd]|%\d+[sd]|%%")
EN_WORDS = re.compile(
    r"\b(the|and|of|to|in|is|are|was|were|you|your|he|she|it|they|this|that|"
    r"with|for|from|have|has|will|would|can|could|not|when|where|what|how|"
    r"why|who|all|any|more|most|other|some|such|only|own|same|than|too|"
    r"very|just|but|if|then|there|here|now|out|up|down|over|under|again|"
    r"once|into|your|his|her|their|our|my|we|us|them|him|be|been|being|do|"
    r"does|did|an|a|on|at|by|as|or|so|no|yes)\b",
    re.IGNORECASE,
)

# Terms that must survive verbatim when the English source has them.
# Names, events, brands, wrestling terms, and standard loanwords.
# "Reversal" is deliberately NOT here: the other languages translate it
# (IT "Risposta", FR "Contres", ES "Inversion"), so it is an ordinary
# descriptive word, not a kept term — Indonesian renders it "Balik"
# ("Strike Reversal" -> "BALIK PUKULAN"). Only DE keeps it as a loanword
# compound ("Schlag-Reversal"). Decided in batch 2, ids 28436-28441.
# "Streak" is deliberately NOT here either: it only ever appears as the
# trait label "COLD/HOT STREAK" (ids 54304/54313), and all four other
# languages translate that trait (IT "STREAK DI SCONFITTE" /
# "STREAK DI VITTORIE", FR "SERIE NOIRE" / "BELLE LANCEE", DE
# "SCHLECHTER LAUF" / "GUTER LAUF", ES "MALA RACHA" / "RACHA"), so it is
# an ordinary descriptive word, not a kept term — Indonesian renders it
# "LAGI KALAH" / "MENANG". Decided in batch 8.
# "BRAWL" is deliberately NOT here either — with a context split. In
# match-type names (BACKSTAGE BRAWL, ARENA BRAWL, OFFICE STAGE BRAWL)
# all four other languages keep it (FR writes "BRAWL (ARENE)" /
# "BRAWL (BUREAU)"), and our CSV keeps it there too — but in Universe
# story titles and prose all four translate it (IT "RISSA", FR "RIXE" /
# "BAGARRE", DE "KEILEREI", ES "PELEA" / "REYERTA"), so there it is an
# ordinary descriptive word: Indonesian renders it "TAWURAN"
# ("BRAWL BETWEEN RIVALS" -> "TAWURAN ANTAR RIVAL", "CHAMPIONSHIP
# BRAWL" -> "TAWURAN KEJUARAAN"). The glossary documents the split;
# the checker cannot tell a match-type name from a story title, so it
# does not enforce BRAWL at all. Decided in batch 9.
KEEP_TERMS = [
    "WrestleMania", "Royal Rumble", "SummerSlam", "Survivor Series",
    "Money in the Bank", "Hell in a Cell", "Elimination Chamber",
    "King of the Ring", "TLC", "Extreme Rules", "No Way Out",
    "Night of Champions", "Over the Limit", "Fatal 4-Way",
    "Triple Threat", "First Blood", "Iron Man", "Last Man Standing",
    "Tables, Ladders & Chairs", "Bragging Rights", "Breaking Point",
    "Judgment Day", "Backlash", "Unforgiven", "Vengeance", "Armageddon",
    "One Night Stand", "Cyber Sunday", "Taboo Tuesday", "New Year's Revolution",
    "The Bash", "Capitol Punishment", "Clash of the Champions",
    "Saturday Night's Main Event", "Tribute to the Troops",
    "Raw", "SmackDown", "NXT", "ECW", "WCW", "WWE", "WWF",
    "John Cena", "Undertaker", "Rock", "Triple H",
    "Stone Cold", "Shawn Michaels", "Bret Hart", "Hulk Hogan",
    "Andre the Giant", "Randy Savage", "Ric Flair", "Edge",
    "Kane", "Big Show", "Batista", "Rey Mysterio",
    "Finisher", "Signature", "Superstar", "Diva", "Pinfall",
    "Submission", "Entrance", "Grapple", "Turnbuckle",
    "Apron", "Hall of Fame", "Universe",
    "Tag Team", "Street Fight", "Hardcore", "Lumberjack", "Battle Royal",
    "Inferno", "Screwjob", "Run-in", "Swerve",
    "Draft", "Promo", "Hype", "Tron",
]

# Terms that are also ordinary words: only their capitalised form counts.
CASE_SENSITIVE_TERMS = {
    "Edge", "Big Show", "Vengeance", "Entrance",
    "Rock", "Undertaker", "Breaking Point", "Signature",
}

# Full phrases whose words are kept names, so the leftover-English scan does
# not flag the "THE" in "THE ROCK" or the "A" in "CREATE-A-SUPERSTAR".
LEFTOVER_PHRASES = KEEP_TERMS + [
    "The Rock", "The Undertaker", "The Deadman", "The American Dream",
    "The Game", "The Heartbreak Kid", "The Nature Boy",
    "The Million Dollar Man", "The Hitman", "The Big Red Machine",
    "The Animal", "The Viper", "The Legend Killer", "The Rated-R Superstar",
    "The Celtic Warrior", "The Best in the World", "The Shield",
    "D-Generation X", "The Brothers of Destruction", "The Rockers",
    "The Hart Foundation", "The Nation of Domination", "The Corporation",
    "The Ministry of Darkness", "The Four Horsemen", "The nWo",
    "The Outsiders", "The Dudley Boyz", "The Hardy Boyz",
    "Create-A-Story", "Create-A-Logo", "Create-A-Superstar",
    "Create-A-Finisher", "Create-A-Entrance", "Create-A-Arena",
    "Ring Out", "Count Out", "Time Out", "Tag In",
    "Superstar of the Decade", "Once in a Lifetime",
    "The End of an Era", "Show of Shows", "The Showcase of the Immortals",
    "The Big Show", "The Ultimate Warrior", "The Miz", "The Macho Man",
    "Macho Man", "The Dragon", "The Hit Man", "The Brain", "The Weasel",
    "The Million Dollar Dream", "The Hulkster",
    "The Demon of Death Valley", "The Excellence of Execution",
    "The King of Kings", "The Motor City", "The Giant", "The Superstar",
    "The Great Khali", "The Dominator", "The Gold Standard", "The Guru",
    "The Olympian", "The Outlaw", "The Painted Warrior", "The Perfect One",
    "The Star", "The Vampire", "The Whole Show", "The First Lady",
    "The Man's Man", "Raise the Roof", "The Hooligans", "The Funky Trio",
    "The Rocking Duo", "King of Extreme", "Partners in Cryme",
    "Brothers of Destruction", "Too Cool", "Drop Down", "Leapfrog",
    "Zoom In", "One Night Only", "Over the Edge", "Grapple Tree of Woe",
    "Daniel Bryan Yes", "The Extreme Luchadore", "The Showstopper",
    "Heavyweight Champion of the World", "City of Angels",
    "University of Georgia", "University of Minnesota",
    "Tale of the Tape", "Hulking Up", "Build-Up",
    "If You Smell", "In Your Face",
    "Granddaddy of Them All", "Grandest Stage of Them All",
    "Edit All Groups", "Brawl-4-All",
    "The Mega Powers", "Title for Title",
    "Showcase of the Immortals", "District of Columbia",
    "Tree of Woe", "Twist of Fate", "Walls of Jericho",
    "Match of the Year", "Doctor of Thuganomics", "Dr. of Thuganomics",
    "30 Years of WrestleMania", "One on One",
    "Everyone has a price, for the Million Dollar Man",
    "The Warrior", "The Prince of Darkness", "End of an Era",
    "No Disqualification", "Team Bring It", "Bring It",
    "pound for pound", "My Time Is Now", "Clothesline from Hell",
    "King of Kings", "No Holds Barred", "Best of Series",
]


def _strip_accents(s):
    """Fold accented letters to plain ASCII (André -> Andre)."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def _term_present(term, text):
    """True when the keep term occurs in the text (word-boundary aware)."""
    term_n, text_n = _strip_accents(term), _strip_accents(text)
    if term in CASE_SENSITIVE_TERMS:
        forms = {term_n, term_n.upper()}
        return any(re.search(r"\b" + re.escape(f) + r"\b", text_n) for f in forms)
    return re.search(r"\b" + re.escape(term_n) + r"\b", text_n, re.IGNORECASE) is not None


def _keep_term_lost(en, ind):
    """Keep terms present in en but missing from ind."""
    return [t for t in KEEP_TERMS if _term_present(t, en) and not _term_present(t, ind)]


def _word_inside_keep_term(m, ind):
    """True when the matched English word sits inside a keep term in ind."""
    word = m.group(0)
    if m.start() > 0 and ind[m.start() - 1] == "-":
        return True
    if m.end() < len(ind) and ind[m.end()] == "-":
        return True
    norm = _strip_accents(ind).upper()
    w = _strip_accents(word).upper()
    return any(
        t.upper() in norm and w in _strip_accents(t).upper().split()
        for t in LEFTOVER_PHRASES
    )


def check_csv(path, require_complete):
    rows = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    failures = []
    untranslated = 0
    translated = 0
    too_long = []
    identical = []
    leftover = []
    case_bad = []
    seen = set()
    for r in rows:
        rid, en, ind = r["id"], r["English"], r["Indonesian"]
        try:
            text_id = int(rid)
        except ValueError:
            failures.append((rid, "bad id"))
            continue
        if text_id in seen:
            failures.append((rid, "duplicate id"))
        seen.add(text_id)
        if not 0 <= text_id <= 0xFFFFFFFF:
            failures.append((rid, "id out of range"))
        # The CSV's own length field must match the English text.
        try:
            if int(r["en_bytes"]) != len(en.encode("utf-8")) + 1:
                failures.append((rid, "en_bytes does not match the English text"))
        except (KeyError, ValueError):
            failures.append((rid, "bad en_bytes"))
        src_empty = not en.strip()
        if not src_empty and not ind:
            untranslated += 1
            if require_complete:
                failures.append((rid, "empty Indonesian"))
            continue
        if src_empty:
            # A whitespace-only source (a single-space placeholder row)
            # with no translation yet is just untranslated; once it is
            # filled in, the whitespace must be copied verbatim.
            # It never counts toward --require-complete: there is no
            # text to translate (batch 11: the flag used to report
            # 4,989 such rows as failures alongside the real ones).
            if ind == "":
                untranslated += 1
                continue
            if ind != en:
                failures.append((rid, "whitespace source not copied verbatim: %r" % ind))
            continue
        # Reached the checks: a real English text with an Indonesian one.
        translated += 1
        if "\x00" in ind:
            failures.append((rid, "Indonesian text holds a NUL byte"))
        if GLYPH.findall(ind) != GLYPH.findall(en):
            failures.append((rid, "glyph codes differ from source"))
        if ind.count("\n") != en.count("\n"):
            failures.append((rid, "newline count differs from source"))
        if sorted(TOK.findall(ind)) != sorted(TOK.findall(en)):
            failures.append((rid, "format tokens differ from source"))
        for term in _keep_term_lost(en, ind):
            failures.append((rid, "keep term lost: %r" % term))
        # The hook's fit rule: bytes + NUL within the English slot.
        if len(ind.encode("utf-8")) + 1 > len(en.encode("utf-8")) + 1:
            too_long.append((rid, len(en.encode("utf-8")) + 1,
                             len(ind.encode("utf-8")) + 1, ind[:60]))
        if ind == en:
            identical.append((rid, en))
        for m in EN_WORDS.finditer(ind):
            if len(m.group(0)) == 1:
                continue  # a lone letter is a grade or part of a kept name
            if not _word_inside_keep_term(m, ind):
                leftover.append((rid, m.group(0), ind[:80]))
        en_caps = en.isupper() and any(c.isalpha() for c in en)
        ind_caps = ind.isupper() and any(c.isalpha() for c in ind)
        if en_caps and not ind_caps:
            case_bad.append((rid, en[:60], ind[:60]))
    return rows, failures, untranslated, translated, too_long, identical, leftover, case_bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="tools/indonesian/indonesian-p40-en.csv")
    ap.add_argument("--require-complete", action="store_true",
                    help="fail on rows with no Indonesian text yet")
    args = ap.parse_args()
    rows, failures, untranslated, translated, too_long, identical, leftover, case_bad = \
        check_csv(args.csv, args.require_complete)
    non_empty = sum(1 for r in rows if r["English"].strip())
    print("== p40: %s (%d rows, %d non-empty)" % (args.csv, len(rows), non_empty))
    print("   translated: %d / %d (%.1f%%)" % (translated, non_empty,
          100.0 * translated / non_empty if non_empty else 0))
    print("   hard failures: %d" % len(failures))
    for rid, why in failures[:40]:
        print("     %s: %s" % (rid, why))
    if len(failures) > 40:
        print("     ... and %d more" % (len(failures) - 40))
    print("   too long for their slot (stay English in the game): %d" % len(too_long))
    for rid, en_len, id_len, ctx in too_long[:20]:
        print("     %s: EN slot %d, ID %d: %r" % (rid, en_len, id_len, ctx))
    if len(too_long) > 20:
        print("     ... and %d more" % (len(too_long) - 20))
    if translated:
        fit = translated - len(too_long)
        print("   fit rate of translated rows: %d / %d (%.1f%%)" % (fit, translated,
              100.0 * fit / translated))
    print("   identical to English: %d" % len(identical))
    print("   leftover-English word hits: %d" % len(leftover))
    for rid, word, ctx in leftover[:40]:
        print("     %s: word %r in %r" % (rid, word, ctx))
    if len(leftover) > 40:
        print("     ... and %d more" % (len(leftover) - 40))
    print("   case-pattern mismatches: %d" % len(case_bad))
    for rid, en, ind in case_bad[:20]:
        print("     %s: EN=%r ID=%r" % (rid, en, ind))
    if len(case_bad) > 20:
        print("     ... and %d more" % (len(case_bad) - 20))
    print("TOTAL hard failures: %d" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
