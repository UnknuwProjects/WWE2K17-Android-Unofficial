# Glossary — WWE 2K17 Indonesian translation

**Status:** Single source of truth for all translators. If a term is here, use this form
everywhere. If it is not here, decide from the rules below and keep it consistent
within your chunk; report new recurring terms back to the coordinator.

**Voice:** professional, natural game-developer Indonesian. Imperative without a
pronoun where possible ("Tekan ...", "Pilih ..."). When a pronoun is needed, use
"kamu" (never "Anda" — too formal for a game). Never stiff, formulaic, or
machine-sounding. Preserve the source's case pattern (ALL CAPS stays ALL CAPS).

**Keep-original (never translate):** names of people/places, move/finisher names
(Rock Bottom, Tombstone, Chokeslam, Attitude Adjustment, Sweet Chin Music,
People's Elbow, Spear, ...), match/event/mode names (WrestleMania, Royal Rumble,
Hell in a Cell, TLC, Elimination Chamber, SummerSlam, Survivor Series,
Money in the Bank, Extreme Rules, ...), arena/brand names (Raw, SmackDown, NXT,
ECW, WCW, WWE, Hall of Fame, ...), wrestling terms (Superstar, Diva, Pin,
Pinfall, Submission, Tag, Entrance, ...), and terms that would be inaccurate
translated. Inside translated sentences, these stay in English exactly as the
other languages do. Preserve verbatim: button glyph codes (U+E000–U+E166),
newlines, format tokens (%s, %d, %2d, %3d, %%).

**New scope rule (user 2026-12-05):** translate ordinary text EVEN IF the other
languages left it in English — Indonesian must be MORE complete than the other
languages. Only the keep-original list above may stay English.

## The fit rule (slot growth — the hook rebuilds the table in place)

**Superseded (round 26–27): the old in-place rule below no longer applies.**
The hook rebuilds the p40 string table in place at load
(`src/string_table_rebuild.h`, Design C): it snapshots the text area,
resolves every entry's final text, and repacks back-to-back, rewriting
the (offset, length) directory. So the Indonesian text MAY exceed its
old slot. Keep it natural and concise — target at most **+7 bytes** over
`en_bytes` (the measured maximum in the final fill) — and never use a
needlessly long rendering. The only hard limit is the whole text area:
**715,755 bytes**. The final text is 651,626 bytes (spare 64,129), so
there is ample room, but the budget is shared: one runaway string
costs the whole table. If NO sensible Indonesian rendering exists at
all, leave the Indonesian column EMPTY and report the id — but that
has not happened for any of the 20,309 strings. Do NOT copy the
English into the Indonesian column for ordinary words. Copy the
English verbatim ONLY when the English itself is the correct display
by rule (a name, a kept term, an abbreviation such as 1P, Lvl, COM,
or a symbol such as ????? / :).

The old rule, kept for the record (batches 1–11 translated under it):
the Indonesian text had to fit its slot
(`len(Indonesian UTF-8 bytes) + 1 <= en_bytes`), a longer text stayed
English in the game, and strings with no fitting rendering were left
EMPTY for a later slot-growth step. That step is now done, and all 447
left-empty strings were filled in round 27. The short-slot table below
is a historical record of the slot-forced choices made under the old
rule — most still stand as concise forms; the round-27 merge fixed
the ones that were pure truncations or verbatim copies (INTENS →
INTENSITAS, TIME LIMIT → BATAS WAKTU, 3/4/5/6-MAN → N ORANG in
match-type count lists, TIER RISING STAR → TIER BINTANG BARU).

## Fixed terms (EN → Indonesian)

| English | Indonesian | Notes |
|---|---|---|
| Match | Pertandingan | "Match Type" → "Jenis Pertandingan" |
| Champion (standalone label) | Juara | |
| Championship (standalone) | Kejuaraan | Inside a championship NAME, keep the whole name English |
| Title (championship) | Gelar | "Title Match" → "Pertandingan Gelar" |
| Win / Won | Menang | "Won the match" → "Memenangi pertandingan" |
| Victory | Kemenangan | |
| Opponent | Lawan | |
| Select | Pilih | |
| Press | Tekan | |
| Save | Simpan | |
| Continue | Lanjutkan | |
| Delete | Hapus | |
| Edit | Ubah | |
| Change | Ubah | "Ganti" only when it means swap (e.g. attire) |
| Create | Buat | |
| Custom | Kustom | |
| Design | Desain | |
| Logo | Logo | |
| Attack (verb) | Serang | noun: Serangan |
| Move (noun, wrestling) | Gerakan | specific move NAMES stay English |
| Move (verb) | Bergerak | "Move towards" → "Bergerak ke arah" |
| Entrance | Entrance | keep (wrestling term) |
| Attire | Kostum | |
| Referee | Wasit | |
| Pin / Pinfall | Pin / Pinfall | keep (wrestling terms) |
| Submission | Submission | keep |
| Tag (Team) | Tag | keep; "Tag Team" → "Tag Team" |
| Team | Tim | |
| Arena | Arena | keep |
| Stage | Panggung | |
| Ring | Ring | keep |
| Universe | Universe | keep ("WWE Universe") |
| Rivalry | Rivalitas | |
| Objectives | Objektif | |
| Historical | Bersejarah | |
| Years | Tahun | "30 Years of WrestleMania" → "30 Tahun WrestleMania" |
| First / Second | Pertama / Kedua | |
| Show | Acara | TV show; "Show" as verb → "Tampilkan" |
| Special | Spesial | |
| Please | Silakan | drop it if the sentence reads better without it |
| Complete (verb) | Selesaikan | adjective: "Selesai" |
| Cannot | Tidak bisa | |
| Sure | Yakin | "Are you sure?" → "Yakin?" |
| Back | Kembali | |
| Next | Berikutnya | button: "Berikutnya" |
| New | Baru | |
| All | Semua | |
| Yes / No | Ya / Tidak | BUT see the short-slot table below — "NO" has no fitting rendering |
| On / Off (toggle) | Aktif / Nonaktif | |
| Downloadable | Unduhan | "Downloadable content" → "Konten Unduhan" |
| Download (verb) | Unduh | |
| Content | Konten | |
| Data | Data | |
| Manager | Manajer | |
| Commentary | Komentar | |
| Elimination | Eliminasi | |
| Count (noun) | Hitungan | verb: "Hitung" |
| Superstar(s) | Superstar | keep (wrestling term) |
| Diva(s) | Diva | keep (wrestling term) |
| Legend(s) | Legenda | category label, ordinary word |
| Zoom | Zoom | keep (standard in Indonesian UIs) |
| Auto | Otomatis | |
| Panorama | Panorama | |
| Over the Top Rope | Lewat Tali Atas | descriptive rule label |
| Pin and Give Up | Pin dan Menyerah | |
| Give Up (standalone) | Menyerah | never "Membara" — a mistranslation of "UP" |
| Triple Threat | Triple Threat | keep as a match type, never "Ancaman" |
| Set Up Ladder | Pasang Tangga | instruction, not a name |
| Turn It Up! | Naikkan! | catchphrase |
| 2 Out of 3 Falls | 2 dari 3 Fall | |
| Taunt | Ejekan | "Wake-Up Taunts" → "Ejekan Bangun" |
| Finisher / Finishing Move | Finisher | keep as term; "Finishing Move icon" → "ikon Finisher" |
| Signature (move) | Signature | keep as term; lowercase "signature" as a prose adjective translates ("his signature move" → "gerakan khasnya") |
| Dive (move) | Dive | keep when it is a move; generic verb → "Melompat" |
| Grapple | Grapple | keep (wrestling term) |
| Irish Whip | Irish Whip | keep (move name) |
| Turnbuckle | Turnbuckle | keep (wrestling term) |
| Apron | Apron | keep (wrestling term) |
| Ropes | Tali ring | "the ropes" → "tali ring" |
| Corner | Sudut | "corner" of the ring → "Sudut" |
| Crowd | Penonton | |
| Belt | Sabuk | championship belt → "Sabuk" |
| Story / Career | Cerita / Karier | "Story mode" → "Mode Cerita" |
| Mode | Mode | keep |

## Short-slot decisions (2K17 p40 table — the long forms do not fit these slots)

Decided from the franchise glossary, re-checked against THIS table's
`en_bytes`. When a slot is this short, use the form here, not the long form.

| English (slot) | Indonesian | Why |
|---|---|---|
| NO (3 bytes) | — leave EMPTY, report the id | No Indonesian word for "no" fits 2 bytes + NUL ("TIDAK" is 6) |
| NONE (5 bytes) | — leave EMPTY, report the id | "TIDAK ADA" is 10 bytes; nothing sensible fits 4 |
| USER (5 bytes) | USER (copy verbatim) | "PENGGUNA" is 8 bytes; USER is standard in Indonesian UIs |
| LOCKED (7 bytes) | KUNCI | "TERKUNCI" is 9 bytes and does not fit |
| OVERALL (8 bytes) | TOTAL | "KESELURUHAN" is 12 bytes and does not fit (overall rating) |
| NOW LOADING (12 bytes) | MEMUAT | "SEDANG MEMUAT" is 14 bytes and does not fit |
| PRESS ANY BUTTON (18 bytes) | TEKAN TOMBOL | "TEKAN TOMBOL APA SAJA" is 21 bytes and does not fit |
| Press START button (19 bytes) | Tekan tombol START | fits exactly (18 + NUL) |
| Lvl %d | Lvl %d (copy verbatim) | "Level %d" does not fit; Lvl is used in Indonesian UIs too |
| 1P – 6P, COM | copy verbatim | player indicators / computer abbreviation |
| ?????, : | copy verbatim | symbols, not words |
| BOO | BOO (copy verbatim) | crowd chant, not a word to translate |
| Female / Male | Wanita / Pria | fits; MALE → PRIA, FEMALE → WANITA |
| SUPERSTAR (MALE/FEMALE/M/F/M) | SUPERSTAR (PRIA/WANITA/P/W/P) | keep SUPERSTAR, translate the parenthetical |
| EMPTY | — leave EMPTY, report the id | "KOSONG" is 7 bytes and does NOT fit the 6-byte slot (glossary was wrong here — fixed after batch 1, id 5) |
| RANDOM | ACAK | fits |
| VACANT | KOSONG | fits |
| SELECTED | TERPILIH | fits exactly (8 + NUL) |
| DEFAULT | BAWAAN | fits |
| DOWNLOAD | UNDUH | fits |
| CHARISMA / STRENGTH / DURABILITY / ADRENALINE / TECHNICAL | KARISMA / KEKUATAN / DAYA TAHAN / ADRENALIN / TEKNIS | attribute names, all fit |
| HARDCORE / BRAWLER | keep | wrestling style terms |
| Music Tracks | Lagu | fits |
| PARKING LOT | PARKIR | "TEMPAT PARKIR" (14 bytes) does not fit the 12-byte slot |

## New terms confirmed from batch 1 (coordinator-approved)

| English | Indonesian | Notes |
|---|---|---|
| SECURITY GUARD | SATPAM | PENJAGA KEAMANAN does not fit; consistent across all slices |
| WWE CREW | KRU WWE | Indonesian word order ("KRU WWE 1", not "WWE KRU 1") |
| ACCOMPLICE | KOMPLOTAN | generic role label |
| LADY ACCOMPLICE | REKAN WANITA | generic role label, like ACCOMPLICE — not a character name |
| REFEREE AWA | WASIT AWA | |
| RING ANNOUNCER AWA | ANNOUNCER RING AWA | ANNOUNCER kept as loanword in role labels |
| WOMEN SUPERSTARS | SUPERSTAR WANITA | word order flipped to Indonesian |
| FREE AGENT | AGEN BEBAS | roster status |
| LEGENDS | LEGENDA | |
| FICTIONAL | FIKSIONAL | country-list option |
| MISCELLANEOUS | LAIN-LAIN | country-list option |
| ANOTHER TIME | WAKTU LAIN | time descriptor in the city list, not a place |
| THE BRONZE AGE / THE COPPER AGE | ZAMAN PERUNGGU / ZAMAN TEMBAGA | era-label pattern: "THE X AGE" → "ZAMAN X" |
| LOADING | MEMUAT | follows NOW LOADING → MEMUAT |
| SPEED (stat) | LAJU | KECEPATAN does not fit |
| INFINITE | ABADI | short rendering for an unlimited option |
| VALET | VALET (keep) | PENDAMPING does not fit the 6-byte slot |
| ANNOUNCER | ANNOUNCER (keep) | loanword in staff-role labels |
| MOVE-SET MAN | MOVE-SET MAN (keep) | role label, meaning ambiguous |
| SEASON PASS | SEASON PASS (keep) | DLC product name |
| RESILIENCY | KETAHANAN | ability |
| DIRTY PIN | PIN KOTOR | ability |
| LEVERAGE PIN | PIN UNGKIT | ability |
| RING ESCAPE | KELUAR RING | ability |
| OUTSIDE DIVE | DIVE LUAR | ability |
| GRAPPLE DEFENSE | TAHAN GRAPPLE | ability |
| health (in tutorial text) | HP | standard gaming abbreviation |
| damage (in tutorial text) | damage (keep) | standard gaming loanword in Indonesian |
| Weight classes | KELAS BULU / PENJELAJAH / BERAT RINGAN / KELAS BERAT / KELAS SUPER BERAT / KELAS ULTRA BERAT | "KELAS PENJELAJAH" does not fit its slot, so PENJELAJAH alone; "KELAS BERAT RINGAN" likewise shortened to BERAT RINGAN |
| Backstage room labels (LOCKER ROOM, GM ROOM, BLACK/WHITE/GREEN ROOM, HALLWAY ...) | keep verbatim | place/scene labels, per the name rule — even where a translation would fit |
| Fictional hometowns (THE EDGE OF REALITY, EVERY MAN'S NIGHTMARE, PARTS UNKNOWN, ...) | keep verbatim | hometown names, per the name rule |

## New terms confirmed from batch 2 (coordinator-approved)

**"Are you sure...?" pattern:** "Yakin mau ..." (not "Yakin ingin ..."),
negative: "Yakin tidak mau ..." — matches the batch's dominant "Mau" pattern
("Mau membuat ...?", "Mau lanjutkan?"). Decided resolving 3 same-English
conflicts (ids 29452/29457/30182, 30128/30646).

**Descriptive ability names translate** (batch-1 precedent: DIRTY PIN →
PIN KOTOR, OUTSIDE DIVE → DIVE LUAR). Kept as ability names only when they
are loanwords / proper names with no natural short Indonesian: Comeback,
Hammer Throw, Alternate Attire.

| English | Indonesian | Notes |
|---|---|---|
| THE X AGE | ZAMAN X | IRON → ZAMAN BESI, MACHINE → ZAMAN MESIN, STONE → ZAMAN BATU |
| THE MIDDLE AGES | ZAMAN TENGAH | short form; ABAD PERTENGAHAN does not fit |
| THE PAST | DULU | short form; MASA LALU does not fit |
| WHEREVER HE/SHE WANTS | SEMAU DIA | gender-neutral Indonesian |
| THE WILD WEST | BARAT LIAR | |
| THE RENAISSANCE | RENAISANS | |
| THE SHANG DYNASTY | DINASTI SHANG | pattern: DYNASTY → DINASTI + name |
| THE OLD COUNTRY | NEGERI ASAL | |
| NO PLACE IN PARTICULAR | TANPA TEMPAT KHUSUS | |
| THE NEAREST NIGHTCLUB | KLUB MALAM TERDEKAT | |
| THE NORTH/SOUTH/WEST SIDE | SISI UTARA/SELATAN/BARAT | |
| SEASONAL RESIDENCES | KEDIAMAN MUSIMAN | |
| THE LAND OF THE RISING SUN | NEGERI MATAHARI TERBIT | descriptive nickname of Japan |
| OVER THE TOP ROPE | LEWAT TALI ATAS | also inside match names |
| 2 OUT OF 3 FALLS | 2 DARI 3 FALL | |
| PIN AND GIVE UP | PIN & MENYERAH | short form; full "PIN DAN MENYERAH" when it fits |
| MANAGER | MANAJER | |
| MATCHES (generic label, short slot) | LAGA | "Pertandingan" does not fit |
| TITLE MATCH | LAGA GELAR | short form of "Pertandingan Gelar" |
| TOURNAMENT | TURNAMEN / Turnamen | case follows English |
| MINUTE (time parameter) | MENIT | |
| TIME LIMIT | BATAS WAKTU | |
| WIN CONDITION | SYARAT MENANG | prose "win condition" → "kondisi menang" |
| MATCH RULES | Aturan Pertandingan | short form "ATURAN MAIN" for tight slots |
| FIRED UP (ability) | SEMANGAT | |
| MOVE THIEF (ability) | CURI MOVE | |
| SPRINGBOARD DIVE (ability) | DIVE SPRINGBOARD | matches OUTSIDE DIVE → DIVE LUAR |
| EVASIVE DODGE | HINDARAN | ability |
| LOCK PICK | PEMBOBOL | ability |
| TAUNT THIEF | CURI EJEKAN | ability |
| FAN FAVORITE | FAVORIT FANS | ability |
| REFEREE SHIELD | PERISAI WASIT | ability |
| OBJECT SPECIALIST | SPESIALIS OBJEK | ability |
| PULL-BACK ATTACKS | SERANGAN TARIK | ability |
| Reversal | Balik | NOT a keep term — IT "Risposta", FR "Contres", ES "Inversión" all translate it; checker list fixed this round |
| save data | data simpanan | never "data save" |
| Save successful. | Tersimpan. | |
| OPP. (move-condition label) | LAWAN | |
| GROUNDED | JATUH (short) / TERBARING (fits) | |
| STUNNED | PUSING | |
| REBOUNDING | PANTUL | |
| FACE (verb) | HADAPI | |
| Offense (stat label) | SERANG | short label; "Serangan" does not fit |
| Arm Power | DAYA ARM (label) / Daya Lengan (prose) | |
| Leg Power | DAYA KAKI | |
| Chain Wrestling | Gulat Rantai | |
| Strike/Grapple/Aerial Reversal | BALIK PUKULAN / BALIK GRAPPLE / BALIK UDARA | |
| Movement Speed | LAJU GERAK | |
| Strike Speed | LAJU SERANG | |
| Aerial Range | JARAK UDARA | |
| Agility | LINCAH | |
| Stamina/Damage Recovery | PULIH STAMINA / PULIH DAMAGE | |
| Abilities | KEMAMPUAN | |
| Mic Performance | PERFORMA MIC | |
| Crowd Types | Tipe Penonton | |
| ALPHABET / SYMBOL / SPACE | HURUF / SIMBOL / SPASI | keyboard labels; CAPS/SHIFT/ENTER/BACK verbatim |
| SLEDGEHAMMER | PALU GODAM | |
| KENDO STICK | STIK KENDO | |
| BASEBALL BAT | BAT BISBOL | |
| ALLIES | SEKUTU | |
| INTERFERENCE | INTERFERENSI | loanword |
| TYPE | TIPE | |
| ROPE BREAK | TALI PUTUS | |
| SUBTITLES | SUBTITEL | |
| WEIGHT DETECTION | DETEKSI BERAT | |
| KICK OUT SYSTEM | SISTEM KICKOUT | |
| FLAMING TABLE | MEJA API | |
| CLIMB OUT OF THE CAGE | PANJAT KELUAR CAGE | |
| POSTMATCH REPLAY | ULANGAN PASCA | |
| ESCAPE THROUGH DOOR | KELUAR LEWAT PINTU | |
| PIN ONLY / SUBMISSION ONLY | PIN SAJA / SUBMISSION SAJA | |
| Strike (control list) | Pukulan | |
| STANDARD RING / INFERNO RING | RING STANDAR / RING INFERNO | |
| Enemy (Universe/Rivals role) | Musuh | |
| custom Superstar | Superstar kustom | |
| created content | konten buatan | |
| save slot | slot simpan | |
| review / rating | ulasan / penilaian | |
| inappropriate language | bahasa tak pantas | |
| ripped music | musik rip | |
| vote | memberi suara (verb) / Voting (noun) | |
| parental control | kontrol orang tua | |
| pyrotechnics | piroteknik | |
| Public / Private (settings) | Publik / Privat | |
| brand (Logo context) | merek | |
| Venue Size / Stage Design / Stage Panel | Ukuran Venue / Desain Panggung / Panel Panggung | |
| Major Show / Minor Show | Acara Utama / Acara Minor | |
| Hit Point Ratio | Rasio Hit Point | |
| disband (team) | membubarkan tim | |
| vacant championship / vacate | Kejuaraan kosong / mengosongkan Kejuaraan | |
| storage device | perangkat penyimpanan | |
| Trophies | Trophy (kept) | |
| Installing / Updating | Instal / Update | |
| unlocked story | cerita yang terbuka | |
| Tag Partner | Partner Tag | |
| Women Superstar | Superstar Wanita | |
| GAUGE | GAUGE (kept, UI term) | |
| CAMERA CUTS | CUT KAMERA | |
| TARGETING INDICATORS | INDIKATOR TARGET | |
| BRIGHTNESS | KECERAHAN | |
| UNLOCKABLES / UNLOCK EVERYTHING / UNLOCKING RATE | BUKA KUNCI / BUKA SEMUA KUNCI / LAJU UNLOCK | |
| NEW ITEM UNLOCKED! | ITEM BARU TERBUKA! | |
| PROGRESS | PROGRES | |
| STRIKE POWER / STRIKE DEFENSE | DAYA SERANG / TAHAN SERANG | |
| RECOVERY (stat) | PULIH | |
| TOUGHNESS | TANGGUH | |
| ATTRIBUTES | ATRIBUT | |
| FACE OPP. / BEHIND OPP. | MENGHADAP / DI BELAKANG | |
| Insufficient free space | Ruang kosong tidak cukup | short form: Ruang kosong kurang |

**Short-slot decisions from batch 2 (leave EMPTY, report the id):** NO
MANAGER family (TANPA MANAJER does not fit; "MGR" rejected as
non-standard); STEEL CAGE ... PIN & GIVE UP (1 byte over; "PASRAH"
rejected — wrong nuance for "give up"); ON/OFF in 2–3 byte slots
(AKTIF/NONAKTIF do not fit); LOW/HIGH/NEW/ALL/JUMP in 3–4 byte slots;
GIVE UP in a 7-byte slot (MENYERAH is 8); MAX (MAKS does not fit 3);
EASY/HARD/LEGEND/SLOW/FAST (each 1 byte over); RULES (ATURAN 6 > 5);
TIME LIMIT in a 10-byte slot (BATAS WAKTU is 11); TONIGHT (MALAM INI
9 > 7); NONE (per batch 1). Country names stay verbatim even when a
translation would fit (THE FORMER SOVIET UNION, THE UNITED KINGDOM,
THE UNITED STATES OF AMERICA); place nicknames stay verbatim too
(SIN CITY, THE PORT CITY).

## Names in batch 1

- Wrestler / announcer / staff names (JOHN CENA, Renee Young, PAUL HEYMAN, ...):
  keep verbatim, including case. Nicknames inside quotes stay too
  (JERRY "THE KING" LAWLER).
- Twitter handles (@KaneWWE, ...): keep verbatim.
- City / country / place names (ROME, TOKYO, BELO HORIZONTE, THE AMAZON,
  DEATH VALLEY, ...): keep verbatim. Descriptive era labels that are
  ordinary words (THE FUTURE → MASA DEPAN) translate; a decade label
  (THE 80'S, THE 50'S) keeps its form — do not invent "ERA 80-AN"
  unless the slot clearly means a decade label, and then report it.
- Event names (WRESTLEMANIA 32, BAD BLOOD, ...): keep verbatim.
- Stable / team names (SOCIAL OUTCASTS, ...): keep verbatim — they are
  proper names of groups.
- "SPANISH ANNOUNCER 1" → keep "SPANISH" as the language name inside
  the role label? No: it is a staff-role label, translate the role and
  keep the language name: "ANNOUNCER" → "ANNOUNCER" is a job title the
  other languages keep as a loanword in this table — keep the whole
  label verbatim and report it if unsure. When in doubt, keep verbatim
  and report the id rather than guessing a translation.

## New terms confirmed from batch 3

- Match labels: ONE ON ONE / TWO ON TWO / ... → "N LAWAN N" (digits,
  not words, to fit); ELIMINATION in match-type labels → ELIMINASI
  (ELIMINASI TAG, ELIMINASI NORMAL TAG, ELIMINASI TORNADO TAG);
  FALLS COUNT ANYWHERE → FALL DI MANA SAJA; TABLES / LADDERS /
  CHAIRS → MEJA / TANGGA / KURSI; CUSTOM SUPERSTARS → SUPERSTAR
  KUSTOM; SPECIAL REFEREE → WASIT SPESIAL; SPECIAL REFEREE MATCH →
  LAGA WASIT SPESIAL; MATCH (short label) → LAGA; MATCH RULES →
  ATURAN MAIN; MATCH PACE → TEMPO LAGA; MATCH INFORMATION →
  INFORMASI LAGA; TARGET SETTINGS → SETEL TARGET; SETTING(S) in
  tight slots → SETEL (not PENGATURAN).
- COUNT OUT stays verbatim (a match-outcome type, like PINFALL and
  RING OUT — "TERHITUNG" was tried and rejected as unnatural).
- CATCH FINISHERS / CATAPULT CATCH FINISHERS keep the plural -S
  (the singular form was a merge error, fixed in batch 3).
- SINGLE → SINGEL; STORY (5-byte slot) → KISAH; SPECIALTY → SPESIAL.
- CONTINUE → LANJUT; REMATCH stays verbatim (loanword — "ULANG"
  reads as replay); REPLAY → ULANG; PAUSED → JEDA (not DIJEDA);
  SAVE MANAGER → ATUR SIMPAN (KELOLA SIMPAN is 1 byte over its
  13-byte slot); TIME LIMIT stays verbatim (BATAS WAKTU is 1 byte
  over its 11-byte slot).
- STRIKE in a 6-byte slot → PUKUL; CLIMB (label) → NAIK (PANJAT
  only when it fits); ENTER / EXIT RING → MASUK / KELUAR (RING
  dropped to fit); GRAB → REBUT; FORCE TAG → PAKSA TAG; REQUEST
  TAG → MINTA TAG; PARTNER SWAP → GANTI PARTNER; WEDGING LADDER →
  GANJAL TANGGA; DROP LADDER → LEPAS TANGGA (tutorial text — the
  short label slot stays empty, 1 byte over); CEILING (Hell in a
  Cell) → ATAP; DOOR ESCAPE → KABUR LEWAT PINTU (long slot) /
  LEWAT PINTU (tight slot).
- Audio sliders: VOICE → SUARA, SOUND → BUNYI (both would be SUARA
  — the collision was fixed in the batch 3 merge).
- DAMAGE stays a loanword in option labels (KERUSAKAN does not fit);
  ARM / LEG stay in DAMAGE ARM / DAMAGE LEG (LENGAN / KAKI do not
  fit — precedent: DAYA ARM). LIMB stays in system names.
- HEALTH GAUGE → GAUGE HP; WINNER / WINNERS → JUARA (PEMENANG does
  not fit); TITLE HOLDER(S) → PEMEGANG / PARA PEMEGANG; ROSTER →
  DAFTAR; CHEER → SORAK; CROWD REACTION → REAKSI FANS.
- Editor tools: DROPPER → PIPET; UNDO → URUNG, REDO → ULANG
  (URUNGKAN / ULANGI do not fit); DISPLAY GRID → TAMPIL GRID (GRID
  alone in the tightest slots); TOGGLE WINDOW → GANTI JENDELA.
- MY [glyph] → KU [glyph]; ON / OFF stay ON / OFF in tight toggle
  slots (AKTIF / NONAKTIF do not fit); GENDER stays verbatim
  (loanword); AUTO stays verbatim.
- "Are you sure you want to quit the match?" → "Yakin mau keluar
  dari pertandingan?"; "Please don't turn off your Xbox 360
  console." → "Jangan matikan konsol Xbox 360 kamu." (with "kamu").
- Short-slot empties added in batch 3: BACK / EXIT / HELP / MOVE /
  COPY / PASTE / SAVE / ADD in 3–5 byte slots; HEAD / BODY / ARMS
  in 4-byte slots (only LEGS → KAKI fits); JUMP; ordinal suffixes
  %dth / %dst / %dnd / %drd (no Indonesian equivalent in that
  format — leave empty); NEW CHAMPION CROWNED stays empty even
  though its plural fits (JUARA BARU DINOBATKAN is 1 byte over
  the singular's 21-byte slot — a slot-forced asymmetry, not an
  oversight); "Never give up!" → "Tak menyerah" (Jangan menyerah
  is 1 byte over).
- Lesson from the batch 3 merge: one translator's file lost ALL
  button glyphs in writing (37 rows — the glyphs came back as
  spaces). The coordinator restored them from the source; the
  checker catches glyph loss, but translators must verify glyphs
  survive the write. Same for newline counts (33009 gained one)
  and keep-terms (38122 dropped "Superstar").

## New terms confirmed from batch 4

- PYRO family ("PYRO <location> NN"): RAMP PYRO →
  PYRO RAMP, RING PYRO → PYRO RING, CORNER PYRO → PYRO SUDUT,
  STAGE PYRO → PYRO STAGE (STAGE kept as a loanword here — "PYRO
  PANGGUNG" does not fit the 14-byte slot). PYRO is the loanword
  ("PIRO" is not a word, "PIROTEKNIK" does not fit). LIGHTING NN →
  CAHAYA NN (PENCAHAYAAN does not fit).
- Championship editor: PLATE → PLAT, STRAP → TALI, RELIEF → TIMBUL,
  SHADE → CORAK, HISTORY → RIWAYAT, BACKGROUNDS → LATAR, FLAGS →
  FLAG (loanword), LAYER(S) → LAPIS (UBAH LAPIS, ATUR LAPISAN),
  PART → PART (loanword in tight slots: UBAH PART, PART BARU,
  HAPUS PART — BAGIAN does not fit), SHORT NAME → SINGKATAN,
  NAMEPLATE → PLAT NAMA, PROP → PROP (loanword, 4-byte slot).
- Title fragments (ids 40204–40290) stay verbatim: they are pieces
  of championship names, and translating a fragment would make a
  mixed name ("Dunia Heavyweight Championship"). This includes
  Female/Male inside fragments — the gender labels elsewhere are
  still Wanita/Pria. Same split for "Women Superstars" (label →
  Superstar Wanita; name fragment → verbatim) and FAN FAVORITE
  (ability → FAVORIT FANS; nickname in the 43301–43319 block →
  verbatim). These are context splits, not conflicts — do not
  "fix" them into one form.
- WITH → & in preset entrance names (tight slots; DENGAN never
  fits): RUSEV WITH LANA → RUSEV & LANA.
- GENERIC → GENERIK, Indonesian word order (JUARA GENERIK, TAG
  GENERIK). CHAMPION → JUARA in compound labels (THE ROCK
  CHAMPION → ... JUARA). YES! / NO! chants stay verbatim (like BOO).
- MOTION → GERAK (GERAKAN does not fit); LIGHT (fixture) → LAMPU,
  LIGHTING → CAHAYA — deliberately different: LIGHT is the lamp,
  LIGHTING is the lighting. FACE → MUKA (WAJAH does not fit);
  BOTH X → "2 X" (digit pattern, like "N LAWAN N").
- SKILL → SKILL (loanword; KEMAMPUAN does not fit the slots).
  SLAM → SLAM (loanword; BANTING does not fit the 5-byte slot).
- BREAKING POINT stays (system name — IT/ES/DE all keep it and
  only translate Submission): SUBMISSION BREAKING POINT, IT/ES
  word order. TAG TEAM MOVES stays verbatim in its 15-byte slot
  ("GERAKAN TAG TEAM" does not fit; "GERAKAN TAG" would drop the
  kept term).
- RUNNING → LARI (not BERLARI); RUNNING STRIKES → PUKULAN LARI.
  LADDER → TANGGA everywhere (7 earlier verbatim ids fixed in
  the batch 4 merge). TABLE → MEJA everywhere (5 earlier verbatim
  ids fixed). SUPERSTARS → SUPERSTAR, FINISHERS → FINISHER
  (singular category labels, batch 3 rule). PREVIEW → LIHAT.
  STEP ON APRON → NAIK KE APRON. IRISH WHIP REBOUND → PANTUL
  IRISH WHIP. TREE OF WOE GRAPPLE → GRAPPLE TREE OF WOE
  (head-first, like GRAPPLE TANGGA). ULTIMATE CONTROL → KONTROL
  MAKSIMAL. GROUND → LANTAI (UI ground is a floor; TANAH is soil).
- Slot-forced collision, noted not fixed: HELP ON / HELP OFF both
  → BANTUAN (39402/39403 — the ON/OFF distinction does not fit
  either slot).
- Uncertain, flag for a phone check: LOGO SCARING → LOGO SERAM
  (translator's reading of "scaring" as scary); the LIGHT vs
  LIGHTING split (LAMPU vs CAHAYA).
- Short-slot empties added in batch 4 (158 ids, mostly 3–7 byte
  editor labels): NONE ×6, STAGE ×6, HEAD ×6, MOVE ×4, ARMS ×4,
  BODY ×4, SHAPE ×4, EMPTY ×3, COPY ×3, ON/OFF ×3, NEW ×2, plus
  the FRENCH/IRISH PATRIOT, EVIL WOMAN, ISLANDER, STARS/LEGEND
  numbered variants, RED/ROSE SEPIA smoke labels, and the
  Create-a-Superstar body-part labels (LONG, BONY, HIGH, THIN,
  LOW, SHORT, WIDE, AGE, EARS, HEAD, JAW, LENGTH, OPACITY, NECK,
  NOSE, SKIN, WAIST, TATTOO BACK, GOATEE, GLASSES, HORNS, HANDS).
  They stay English via fallback until a slot-growth step exists.

## New terms confirmed from batch 5

- Attire editor: ATTIRE N → KOSTUM N; RING ATTIRE → KOSTUM RING;
  ENTRANCE ATTIRE → KOSTUM ENTRANCE; SUPERSTAR THREADS → KOSTUM
  SUPERSTAR (menu label, not a preset name); CROWD SIGNS → SPANDUK;
  FIRST NAME → NAMA DEPAN; LAST NAME → MARGA; PRESENTATION NAME →
  NAMA TAMPILAN; HORIZONTAL → MENDATAR; SCALING DOWN/UP →
  PERKECIL/PERBESAR; SELECT A PART TO EDIT → PILIH BAGIAN DIUBAH;
  COLOR PICKER → PILIH WARNA; SELECT A SLOT → PILIH SLOT; SAMPLE
  COLORS → WARNA CONTOH; PREVIOUS COLORS → WARNA SEBELUM; REMOVE
  PARTS → HAPUS BAGIAN (BAGIAN when it fits; PART only in tight
  slots, batch 4 rule).
- Body / clothing: FACE PAINT → CAT MUKA (FACE → MUKA, batch 4);
  MAKEUP → RIASAN; EYE MAKEUP → RIAS MATA; BRASSIERE → BRA; SKIN
  COLOR → KULIT (WARNA KULIT 1 byte over); HEADWEAR → TOPI; MARKS
  & SCARS → TANDA & LUKA; TRUNKS → CELANA; TRUNKS & UNDERWEAR →
  CELANA DALAM; UNDERWEAR → DALAMAN; T-SHIRT → KAOS; JACKET →
  JAKET; SHIRT → KEMEJA when it fits, BAJU in tight slots; TOWEL
  → HANDUK (where it fits); SHORTS/SLACKS → CELANA; SWEAT PANTS →
  SWEATPANTS (loanword, keeps it apart from CELANA); LEGGINGS →
  LEGGING (loanword); TIGHTS → TIGHTS (loanword — CELANA would
  collide with SHORTS/SLACKS/TIGHTS all reading CELANA);
  LOWER BODY → BAWAH (BADAN BAWAH does not fit; BAWAH keeps the
  distinction from UPPER BODY → BADAN ATAS).
- Pads / tape: KNEE BRACE → DEKER; KNEE PADS → PAD LUTUT where
  it fits (PAD LUTUT 1, DESAIN PAD LUTUT N); KNEE PAD (singular,
  tight slots) → BANTALAN — a slot-forced split, not a conflict.
  ELBOW PAD(S) → PAD SIKU (batch 2 pattern). ANKLE TAPE → TAPE
  ANKLE (partial English, slot-forced — PERGELANGAN does not fit;
  keeps the ankle/foot distinction from FOOT TAPE → TAPE KAKI).
- Loanwords kept because the Indonesian does not fit: MASK (TOPENG
  does not fit the 5-byte slot); PANTS (CELANA does not fit the
  6-byte slot); ROBE in 5–7 byte slots (JUBAH does not fit) —
  ROBE → JUBAH where it fits (HEADBAND DESIGN 2 & ROBE); SHORT,
  JEWELRY, HEADPIECE (PENDEK / PERHIASAN / HIASAN KEPALA do not
  fit); BOW TIE in DESAIN BOW TIE 1 (DASI KUPU does not fit; bare
  BOW TIE stays empty — DASI alone would be wrong); BOOT in
  SARUNG BOOT; ARM GAUNTLETS → SARUNG LENGAN; COPY as a loanword
  in COPY KOSTUM / COPY SUPERSTAR (SALIN is 1 byte over).
- Nickname fragments stay verbatim (batch 4 title-fragment
  precedent extended to the Create-a-Superstar nickname list,
  ids 47000–47112 and 47238–47362): DIRTY, GENERAL, PSYCHO,
  TECHNICAL, THE FUTURE as fragments; AWESOME / CHAMP as
  surnames in the surname block; NORTH / RAZOR / SPIKE / RIP as
  names in the name list. These are context splits, not conflicts
  — the same English as an ordinary label still translates
  (DIRTY → KOTOR, TECHNICAL → TEKNIS, THE FUTURE → MASA DEPAN).
  Same for title fragments: Female/Male, FAN FAVORITE (nickname
  block), Women Superstars.
- Slot-forced collisions, noted not fixed: CELANA for SHORTS,
  SLACKS (and BOTTOMS, batch 4); JAS for SPORTS COAT and SUIT;
  KACAMATA for SUN GLASSES and SUNGLASSES; SYAL for both MUFFLER
  and SCARF (they are synonyms in English too, so this one is
  harmless); KNEE PAD / KNEE PADS both → BANTALAN in the tight
  singular slots; SOCK/SOCKS → KAOS (KAOS KAKI does not fit
  either slot — genuinely ambiguous with shirt, flag for a phone
  check); SHOE LACES → TALI (SEPATU dropped to fit); WRIST →
  TANGAN in TAPE TANGAN (PERGELANGAN does not fit); MOVE [glyph]
  → ALIH (GESER/PINDAH do not fit — ALIH is unusual, flag for a
  phone check); ARM SLEEVE DESIGN 3 → DESAIN LENGAN 3 (DESAIN
  LENGAN BAJU 3 is 1 byte over, unlike DESIGN 1's slot).
- Short-slot empties added in batch 5 (35 ids): NONE ×3 (45615,
  45940, 47858), EMPTY ×2, NOSE, EARS, JAW, NECK, NEW, EDIT, BASE,
  HEAD, BODY ×2, COPY ×2, MOVE LAYER, ARMS, CRANIUM, MOVE, BOW TIE,
  HAND TAPE (+ DESIGN 1), HAT, HEADDRESS, HORNS, SHOES ×3,
  TIE, TOWEL, GLASSES, KEY RING, MEDAL. They stay English via
  fallback until a slot-growth step exists.

## New terms confirmed from batch 6

- **ABILITY is NOT SKILL.** The game has two different systems:
  "Abilities" (KEMAMPUAN when it fits) and "Skills" (Assigned
  Skills). Batch 6 first rendered ABILITY 1–5 / ABILITY SETTING as
  SKILL 1–5 / SETEL SKILL — the coordinator reverted all six ids
  (50111–50115, 50121) to ABILITY 1–5 / SETELAN ABILITY, matching
  batch 3 (35702/35703, 35751–35755) and the SETELAN X pattern
  (BRAND SETTING → SETELAN MEREK). The batch-4 SKILL precedent
  applies to the English word SKILL only.
- **DRAFT is a keep term** (checker KEEP_TERMS): UNIVERSE DRAFT →
  DRAFT UNIVERSE — the "DRAF" rendering (49491) failed the checker
  and was fixed. Same family: "Tag Team" must survive in prose —
  49645/49657 first wrote "tim tag" and failed; fixed to "Tag Team"
  ("Kejuaraan yang dipegang Tag Team. ...", "Buat Tag Team untuk
  memperebutkan emas Tag Team" — trailing period dropped to fit
  exactly, 48/48). ADD SUPERSTAR → "+ SUPERSTAR" (TAMBAH
  SUPERSTAR does not fit its 14-byte slot; "+" is the standard UI
  add mark and keeps the keep-term).
- **Titles / contenders:** #1 CONTENDER'S MATCH → #1 LAGA
  PENANTANG (batch-2 id 23041 fixed to match); CONTENDER →
  PENANTANG; #N CONTENDER OF X TITLE → #N PENANTANG GELAR X;
  TOP / MIDDLE / LOW OF X TITLE RANKING → ATAS / TENGAH / BAWAH
  RANKING GELAR X (ATAS uniform — PUNCAK fits World/Singles/Tag
  Team but not the Women slot); SINGLES (title category) → SINGEL;
  WOMEN'S (title category) → WANITA; WOMEN'S CHAMPIONSHIP as a
  category label → KEJUARAAN WANITA (49516/49517 — neighbours are
  all labels: CUSTOM LOGO, ACTIVE, VACATE TITLE); WORLD CHAMPION
  → JUARA DUNIA; WOMEN'S CHAMPION as a category → JUARA WANITA.
- **Calendar:** JANUARY PEKAN %d pattern (comma dropped, WEEK →
  PEKAN); AGUSTUS → AGU in the tight month slot; day abbreviations
  MIN / SEN / SEL / RAB / KAM / JUM / SAB; full days RABU / KAMIS /
  SABTU; months JANUARI / FEBRUARI / MARET / MEI / JUNI / JULI /
  OKTOBER / DESEMBER (APRIL / SEPTEMBER / NOVEMBER identical);
  PEKAN for WEEK in tight slots, MINGGU when it fits.
- **Universe labels:** MEMBER → ANGGOTA (ANGG. tight); TEAM LIST
  → LIST TIM (DAFTAR TIM 1 byte over; batch-4 id 43231 fixed to
  match); SETTINGS → SETELAN when it fits, SETEL only in tight
  slots (49510 fixed to SETELAN); RANKINGS → RANKING (loanword,
  PERINGKAT does not fit); RANK → RANK; PTS → PTS; CROWD REACTION
  → REAKSI FANS; CHEER → SORAK; RIVAL → RIVAL (loanword in RIVAL
  LVL N); ALLY / ENEMY OF %s → SEKUTU %s / MUSUH %s; TAG PARTNER
  OF %s → PARTNER TAG %s; DRAW → SERI; ORIGINAL → ASLI (Original
  No.NN → Asli No.NN); RESET → RESET (loanword — 26240 fixed from
  ULANG to match 49154/50570/51320); LATEST NEWS → BERITA BARU;
  UNREAD NEWS → BERITA (BERITA BARU for both would make the two
  menu items indistinguishable — a slot-forced distinction);
  PAST RIVALRIES → RIVALITAS LALU (15 bytes, exact fit — the
  batch-6 translator miscounted it as 1 over; fixed).
- **Slot-forced splits (documented, not conflicts):** NOW
  SIMULATING → LAGI SIMULASI in the 15-byte slot vs SEDANG
  SIMULASI in longer slots; VS vs LAWAN in handicap labels (VS
  only where LAWAN is 1 byte over); KNEE PAD singular → BANTALAN
  (batch 5) vs PAD LUTUT; CLUE UNLOCKED: → PETUNJUK BUKA: (CLUE
  → PETUNJUK in long slots); SUMMARY → RINGKAS (RINGKASAN does
  not fit).
- **Dialogue (Universe story prompts):** "Turn on him." →
  "Khianati dia"; "Walk away." → "Beranjak." (not "Pergi.");
  "Throw the chair back!" → "Lempar balik kursi!"; "Attack him
  with the chair." → "Serang dia dengan kursi." (not "pakai");
  "Celebrate the win." → "Rayakan menang."; "%s has joined %s."
  → "%s bergabung %s." (not "gabung"); "What should I do?" →
  "Apa kulakukan?"; "How should I react?" → "Bagaimana reaksiku?"
- **Body / attire:** BUFF (body type) → OTOT (KEKAR does not fit
  the 5-byte slot); KILT → KILT, TANK TOP → TANK TOP (loanwords);
  KICK PADS → PAD KAKI (PAD LUTUT / PAD SIKU pattern); ATTIRE
  TEMPLATE N → TEMPLATE KOSTUM N.
- **New context splits (batch 6):** GREEN as a surname (48095)
  stays verbatim vs color label HIJAU (41506); SHADE as a surname
  (48368) vs CORAK (editor labels); SHARP as a surname (48370) vs
  TAJAM (45462); SUPERSTARS as a show name (49752/49852, in the
  RAW / SMACKDOWN / NXT list) vs category label SUPERSTAR;
  Women Superstars as a show name (50198, in the event list:
  WrestleMania 15, Sunday Night Heat, Velocity, D-X; 12674, in the
  show list: WWE Classics On Demand, WWE Vintage Collection, Alumni,
  nWo; 40210, in the division list: Continental, Cruiserweight, Deep
  South, Dragon, Eastern, ECW) vs label Superstar Wanita (11003, in
  the category list: SUPERSTARS, Superstars, WOMEN SUPERSTARS);
  batch 8 reverted 12674 to verbatim to match its show-name
  neighbours. ENDURANCE + NO MAN'S LAND as PPV theme names
  (49773/49776, in the HELL IN A CELL / SURVIVOR SERIES / TLC /
  BREAKING POINT list) — verbatim; MENTIONED (48238) is a
  surname-list entry (alphabetical position between MCKAY and
  MERCEDES) — verbatim.
- Short-slot empties added in batch 6 (46 ids): FAT / LEAN / SLIM
  / SHORT / TALL (body types, 48603–48614), SAVE (48621), SKIP
  CATEGORY / NEXT MATCH / NEWS / New Stable / Upset Victory
  (49001–49069), AUGUST / YEAR (49377/49396), LAST WEEK / EMPTY
  ×2 / WEEK 1–4 / "%s won." ×2 / Ally (49421–49550), EMPTY / ON /
  OFF ×2 / NONE ×2 / WINS / TIME / BEST / ADD (49590–49693),
  NONE ×2 (49834/49838), ADDED / NEXT SHOW (49952/50100), MINOR
  SHOW / WIN / LOSE (50404–50431), WON / LOST / NONE
  (51290–51351), ANY / CLUE / PLAYED (51709–51768). They stay
  English via fallback until a slot-growth step exists.

## New terms confirmed from batch 7

- **Story-title headers use "VS."** (uniform, source-uniform,
  shortest). LAWAN stays in prose and in "N LAWAN N" labels
  (batch-3 rule: "2 VS. 2" → "2 LAWAN 2"). The 6 slice-4 rows
  that had "VS" without the dot took the dot in the merge (the
  dot fits everywhere except where the slot is 1 byte short —
  none left after the merge).
- **Story-title pattern (Universe, ids 51771–53934):** Beginning /
  Middle / Ending → Awal / Tengah / Akhir; Women's Champion →
  Juara Wanita; Tag Champions → Juara Tag; Singles Champion →
  Juara Singel (also in prose — slice 15's "Juara Singles"
  reverted); World Champion → Juara Dunia; #1 Contender /
  Challenger → #1 Penantang / Penantang; Enemy / Ally → Musuh /
  Sekutu; Rubber Match → Laga Penentu (translated, both slices
  agreed — it is a descriptive match type, not an event name);
  Rematch → kept verbatim; (Superstars) → (Superstar);
  (Women Superstars) → (Superstar Wanita).
- **Theme words:** Comradery → KEAKRABAN (titles) / persahabatan
  (prose — "kebersamaan" unified into it where it fits);
  Brawling → PERKELAHIAN; Trash Talk → Cemoohan (Ejekan stays
  Taunt — the 6 "Ejekan dan cemoohan" rows translate BOTH words,
  do not collapse them); Cheap Shots → Pukulan Curang; sucker
  punch → pukulan licik; Provoked → TERPROVOKASI; Antagonized →
  Dimusuhi; Payback (theme) → verbatim (PPV name, precedent id
  13663); Distraction → Gangguan; Resentment → Kebencian (Dendam
  stays grudge); Clashing Egos → Bentrok Ego; Even the Odds →
  Samakan Peluang; Numbers Game → Unggul Jumlah; Dirty Fighting
  → Tarung Kotor; Change of Heart → Berubah Hati; competitor
  (prose) → kompetitor; competitive rivalry → rivalitas
  kompetitif; mind games → permainan pikiran; Desperation →
  KEPUTUSASAAN; Tensions → KETEGANGAN; Nemesis → Musuh Bebuyutan;
  Sudden Defense → PERTAHANAN MENDADAK; Outclassed / Outmatched
  → Kalah Kelas (documented collision — the two English words
  mean the same thing here); Animosity → Permusuhan; Turning
  Point → Titik Balik; Aggression → Agresi; Sportsmanship →
  Sportivitas; cheap shot / underhanded / devious → licik;
  hot-headed → pemarah; respectable → terhormat; determined →
  gigih; volatile (tag team) → labil, (match) → meledak-ledak
  (context split); desperate → nekat; comradery in prose →
  persahabatan; feud → perseteruan; title match → laga gelar;
  championship match → laga kejuaraan; non-title match → laga
  non-gelar; championship gold → emas kejuaraan; "settle the
  score" → menyelesaikan urusan (prose; the batch-7 pair
  53302/53310 kept "menuntaskan skor" — same-English, resolved
  to the slice-11 form, flag for a later uniformity pass).
- **Slot-forced splits (verified byte by byte, not conflicts):**
  TEGANG (52226/52229/52232/52235, 1 byte over for KETEGANGAN);
  TAWURAN (52075/52094/52666/52672, 1–3 bytes over for
  PERKELAHIAN); Terpancing (52183/52186, 1 byte over for
  Terprovokasi); Pesaing (53132/53139, 1–2 bytes over for
  Kompetitor); Competitors → PESERTA in the tight title slots
  (KOMPETITOR does not fit); "1 WEEK" → empty (1 PEKAN 1 byte
  over); ALLY A/B → empty (SEKUTU A/B 2 bytes over).
- **STORY (label):** KISAH in 6-byte slots (CERITA does not fit),
  CERITA where it fits ("KATEGORI CERITA", "KOLEKSI CERITA",
  "LIST KISAH" follows the batch-6 "LIST TIM" pattern).
- **Empties added in batch 7 (22 ids):** 51777 SECRET, 51805
  NOTE:, 51817 SWAP, 51832 SURVIVOR SERIES RIVALRY (1 byte
  over), 51839 NEW, 51846–51849 SUPERSTAR WANITA1–4 (no-space
  rendering emptied — worse than the English fallback), 51871/
  51872 ON/OFF, 51882 ALL, 51903 ADD (see below), 51905 BACK
  with glyph, 51922 HELP with glyph, 51940 NEW, 51962 1 WEEK,
  51965 NONE, 51970–51973 ALLY A/B. They stay English via
  fallback until a slot-growth step exists.
- **51903 '\ue013 ADD' → '\ue013 +'** is a case-pattern hard
  failure (no caps letters left) — the "+" form is the batch-6
  precedent ("ADD SUPERSTAR" → "+ SUPERSTAR"), but with the
  whole string being ADD the checker flags it and "TAMBAH" does
  not fit the 8-byte slot. The id is empty; the button shows
  "ADD" in English.
- **Flag for a phone check:** 52691 Team-Up → Gabung (was the
  non-standard "TIM-UP", same length, coordinator's call);
  52738 "Rising Star Debut" → "DEBUT RISING STAR" (verbatim kept
  — "BINTANG BARU" does not fit the 18-byte slot); 52967 "The
  Women Superstars" verbatim (treated as an opposing-group name
  in "AJ Lee VS. The Women Superstars"); 52984 "John Cena VS.
  The Future of the WWE" → "John Cena VS. Masa Depan WWE"
  (translated per THE FUTURE → MASA DEPAN — if it is a stable
  name it should be verbatim); Brawling → Tawuran nuance in the
  4 forced rows (TAWURAN reads "street brawl", PERKELAHIAN is
  more neutral); 53792 source typo "tag time" rendered as Tag
  Team (translator's reading of the intent); 53683/53684 "rival
  tag team" word order ("tim Tag Team rival" vs "rival Tag Team
  mereka" — both kept, flag for uniformity); 53259 English is
  itself confused (contender and challenger are the same person).

## New terms confirmed from batch 8

- **N-MAN rule (match labels):** N ORANG where it fits — "6 ORANG
  TAG ELIMINASI", "4/6 ORANG BATTLE ROYAL LEWAT TALI ATAS", "4/6
  ORANG LEWAT TALI ATAS", "ELIMINASI TAG 6 ORANG" (fits exactly in
  the 22-byte slot). Where ORANG does not fit, the count flips to
  the end and MAN is kept: "ROYAL RUMBLE 10/20/30/40-MAN", "HELL
  IN A CELL 6-MAN", "TAG TEAM 6-MAN", "TAG NORMAL 6-MAN". Where
  the flip does not apply, MAN is kept in place: "6-MAN TANGGA",
  "LAGA 3-MAN" / "LAGA 4-MAN" ("LAGA 3 ORANG" is 1 byte over).
- **Match-label words translate inside labels** (unification of the
  131 same-English conflicts the merge found — batches 1–6 had
  left these labels verbatim, batch 8 translated them): TABLE →
  MEJA, LADDER → TANGGA, SPECIAL REFEREE → WASIT SPESIAL, FALLS
  COUNT ANYWHERE → FALL DI MANA SAJA, MATCH → LAGA ("FATAL 4-WAY
  MATCH" → "LAGA FATAL 4-WAY", "TRIPLE THREAT MATCH" → "LAGA
  TRIPLE THREAT", "I QUIT MATCH" → "LAGA I QUIT", "INFERNO
  MATCH" → "LAGA INFERNO", "GAUNTLET MATCH" → "LAGA GAUNTLET",
  "NORMAL MATCH" → "LAGA NORMAL", "NORMAL TAG" → "TAG NORMAL"),
  ONE/TWO/THREE ON → N LAWAN N, HANDICAP N ON → HANDICAP N LAWAN
  N. VS. only where LAWAN is 1 byte over: "HANDICAP 1 VS. TAG",
  "HANDICAP 1 VS. TRIO", "WASIT SPESIAL 1 VS. 1 ..." (all SPECIAL
  REFEREE 1 ON 1 forms). "EXTREME RULES MATCH TORNADO TAG" →
  "EXTREME RULES LAGA TORNADO TAG" (LAGA moves inside — the slot
  only allows the front position for EXTREME RULES).
- **STEEL CAGE stays verbatim** (match-type name like HELL IN A
  CELL; 14/18 bare occurrences and 3/4 TORNADO TAG kept it).
  "STEEL CAGE SINGLE PIN AND GIVE UP" → "STEEL CAGE SINGEL PIN &
  MENYERAH" (only the descriptive tail translates).
- **NO HOLDS BARRED stays verbatim** — all four other languages
  keep it (IT/FR/DE/ES lookup, batch 8).
- **PRESTIGE stays verbatim** (system name; batch-7 decision
  stands — IT/ES translate it, FR/DE keep it, 2–2 split).
- **"Streak" is NOT a keep term** (removed from the checker in
  batch 8, same precedent as "Reversal" in batch 2): it only ever
  appears as the trait label "COLD/HOT STREAK" (ids 54304/54313),
  and all four other languages translate that trait (IT "STREAK
  DI SCONFITTE" / "STREAK DI VITTORIE", FR "SERIE NOIRE" /
  "BELLE LANCEE", DE "SCHLECHTER LAUF" / "GUTER LAUF", ES "MALA
  RACHA" / "RACHA"). Indonesian: COLD STREAK → LAGI KALAH, HOT
  STREAK → MENANG (the streak nuance is dropped — slot-forced).
- **Short labels:** LEADERBOARDS → PERINGKAT (LEADERBOARD →
  PERINGKAT too); RANKED MATCH → LAGA RANKED; FAIR FIGHT → DUEL
  ADIL; MOVE-SETS → MOVE-SET (singularized, like FINISHERS →
  FINISHER, LOGOS → LOGO, ARENAS → ARENA); ENTRANCE MOVIE → FILM
  ENTRANCE; RATING → NILAI; MY INFO → INFOKU; REPORT AS
  INAPPROPRIATE → LAPOR TAK PANTAS; WEEKLY MATCH RANKING → RANK
  LAGA MINGGUAN (MINGGUAN is the adjective for WEEKLY; RANK is the
  established short form); WHAT'S HOT → TERPOPULER; NORMAL
  standalone → verbatim; OFFICE STAGE BRAWL → verbatim (BRAWL is
  kept in every occurrence); ICON SETTING → SETELAN IKON (fits
  exactly in the 13-byte slot); ESCAPE THROUGH DOOR (CAGE MATCH
  ONLY) → KELUAR LEWAT PINTU (HANYA LAGA CAGE); DANGEROUS ATTACK
  → SERANGAN GANAS (consistent with DANGEROUS ASSAULT →
  PENYERANGAN GANAS); NEW TAG TEAM → verbatim ("TAG TEAM BARU"
  is 1 byte over the 13-byte slot).
- **w/MANAGER → +MANAJER** (batch-6 "+" precedent): "TAG TEAM
  +MANAJER VS. +MANAJER", "SINGEL +MANAJER VS. +MANAJER", "TAG
  VS. TAG + MANAJER"; "TAG w/MANAGER VS. TAG w/MANAGER" →
  "TAG+MANAJER VS. TAG+MANAJER" (no-space form, slot-forced);
  "TAG TEAM w/MANAGER" → "TAG TEAM & MANAJER" (the "&" form the
  slice-12 translator chose — both "&" and "+" fit the 18-byte
  slot; "&" reads as "with" here).
- **"2 ON 2" → "2 VS 2"** (dot dropped — slot-forced, 7-byte
  slot; the batch-7 "VS." rule stands everywhere the dot fits).
- **Damage levels:** LIGHT / MODERATE / CRITICAL → RINGAN /
  SEDANG / KRITIS; OVERALL → TOTAL. **Injury labels:** MINOR /
  MAJOR / CRITICAL → KECIL / BESAR / KRITIS; LUKA in labels
  (CEDERA is 1 byte over) vs CEDERA in prose — slot-forced
  split. **Trait labels:** CONQUEROR → PENAKLUK, DISTRACTED →
  TERALIHKAN, FOCUSED → FOKUS, MOMENTUM → MOMENTUM.
- **TRAINEE → MAGANG** (PEMAGANG is 1 byte over).
- **Prose-pair unifications (batch 8 vs earlier batches):** "After
  a hard road to recovery, %s has returned!" → "Setelah pemulihan
  panjang, %s kembali!"; "%s has won a Money in the Bank Match"
  → the "memenangi" form; "%s has been injured..." → the batch-6
  form ending "Apakah ini akhir kariernya?"; "Reviews are not
  posted immediately..." → "Ulasan tidak langsung dipasang.
  Butuh beberapa menit sebelum ulasanmu tampil di game.";
  "The match is ready..." → "Pertandingan siap. Dimulai dalam
  %d detik."; "IF A SUPERSTAR SCORES A PINFALL OR" → "JIKA
  SUPERSTAR RAIH PINFALL ATAU"; "2 SUPERSTARS START IN THE RING
  AND EVERY" → "2 SUPERSTAR MULAI DI RING DAN SETIAP"; "WHOEVER
  IS THE CHAMPION AT THE END OF" → "SIAPA PUN JUARANYA DI AKHIR";
  "CREATE YOUR OWN REVIEW" → "BUAT ULASANMU SENDIRI"; "The new
  World Champion tries to make an example..." → the 53936 form
  ("memberi pelajaran pada mantan juara... rematch kejuaraan
  mereka" — KEJUARAAN per glossary, not GELAR).
- **New context splits (batch 8):** NO ENTRY — 59680 TAK ADA
  (lobby UI neighbours: PRESS, PLAYER INFO, READY, REPORT
  CONTENT) vs 59700 KOSONG (move-label neighbours: CUSTOM
  SUPERSTAR, SUBMISSION, STRIKE/GRAPPLE DEFENSE); ICON — 45040
  verbatim (name list neighbours: GRIME, THE HARDCORE ICON, HERO,
  HOOLIGAN, JESSICA, JESTER) vs 59131 IKON (career rank).
- **Empties added in batch 8 (100 ids):** 59009–59011, 59030,
  59033, 59090–59091, 59107, 59113, 59125, 59132, 59204–59205,
  59208–59209, 59217, 59226, 59253, 59292, 59313, 59333, 59336,
  59345, 59545, 59568–59569, 59595, 59626–59627, 59638, 59641,
  59648, 59658–59659, 59664–59665, 59755, 59827, 59861, 59865,
  59869–59870, 59881, 59931, 59951, 59971–59973, 59990–59992,
  59994–59996, 59998, 60044–60045, 60049, 60060, 60065, 60071,
  60092, 60098, 60100, 60125, 60182, 60203, 60218, 60703, 60707,
  60716, 60735, 63008, 63014, 63059, 63064, 63071–63072, 63075–
  63076, 63078, 63097, 63107, 63164–63165, 63171–63174, 63186,
  63190–63191, 63270–63272, 63325, 63375, 66008, 66016, 66056.
  They stay English via fallback until a slot-growth step exists.
- **Flags for a phone check:** 54067 "the Women Superstars" →
  "Superstar Wanita" (category reading; 52967's same phrase was
  flagged in batch 7 as possibly a group name — still unresolved);
  54313 HOT STREAK → MENANG drops the streak nuance
  (slot-forced); 54078 drops "put them down" / "openly" to fit;
  54001 source typo "dangeorus exchange" translated as written /
  intended; 54052/54055 source inconsistency (Dummy_SS vs Del Rio
  for the same person); 53683/53684 "rival tag team" word order
  still open from batch 7.

## New terms confirmed from batch 9

Batch 9 is almost entirely Universe story titles + story prose
(ids 66365–68972). Translated by 16 translators in parallel
(125-row slices from the start — no output-cap failures). The
merge applied **149 coordinator fixes** (full-cell replacements,
each fit-verified by byte count before applying) and resolved
**40 same-English conflicts to 0**; the 18 remaining conflicts
are the documented context splits (17 from batch 8 + REBELLION,
new this round).

- **Story-title patterns:** CHAMPION'S STATEMENT → PERNYATAAN
  JUARA; NEW CHAMPION'S STATEMENT → PERNYATAAN JUARA BARU;
  #1 CONTENDER'S STATEMENT → PERNYATAAN #1 PENANTANG; CHAMPION'S
  RETORT → BALASAN JUARA; THE CHALLENGER MAKES A STATEMENT →
  PERNYATAAN PENANTANG; CHAMPIONSHIP STAREDOWN → SALING TATAP
  JUARA; CHAMPIONSHIP BRAWL → TAWURAN KEJUARAAN; BRAWL BETWEEN
  RIVALS → TAWURAN ANTAR RIVAL; BRAWL BEFORE WRESTLEMANIA →
  TAWURAN PRA-WRESTLEMANIA; BREAKDOWN IN THE RING → RIBUT DI
  RING; UNSETTLED SCORE → BELUM TUNTAS; RIDING THE MOMENTUM →
  MOMENTUM BERLANJUT; RINGSIDE SUPPORT → DUKUNGAN DI RING;
  SHOCKING BETRAYAL → KHIANAT KEJUT; FALLING OUT → BERSELISIH;
  TAKING AN OPPORTUNITY → AMBIL KESEMPATAN; TOUGH COMPETITION →
  PERSAINGAN KETAT; SHOW OF RESPECT → UNJUK HORMAT; SHOW OF
  DISRESPECT → UNJUK TAK HORMAT; FRUSTRATING LOSS → KALAH
  FRUSTRASI; MAKING AN IMPACT → BERDAMPAK BESAR; DYSFUNCTIONAL
  TEAM → TIM DISFUNGSIONAL; DYSFUNCTIONALITY → DISFUNGSI (noun
  header — TIDAK BERFUNGSI also fits, the noun form was chosen);
  MEDICAL UPDATE → UPDATE MEDIS; INJURY REPORT → LAPORAN LUKA
  (LUKA per the batch-8 label rule); CHAMPION/CONTENDER INJURED
  → JUARA/PENANTANG CEDERA; OUT OF ACTION → TIDAK BERAKSI.
- **RISING TENSIONS → KETEGANGAN NAIK** (exact fit in the
  16-byte slot — 10 ids that had bare KETEGANGAN were unified
  to it in the merge; TEGANG stays the batch-7 slot-forced form
  for "Tensions" only).
- **TITLE RETAINED → GELAR BERTAHAN** (exact fit); TAG TITLES
  RETAINED → GELAR TAG BERTAHAN; TITLE MATCH → LAGA GELAR;
  UPCOMING TITLE MATCH → LAGA GELAR MENDATANG; UPCOMING TITLE
  REMATCH → REMATCH GELAR SEGERA (REMATCH stays verbatim per
  batch 3 — the slice-07 "LAGA ULANG GELAR" form was reverted).
- **NEW #1 CONTENDER → #1 PENANTANG.** "#1 PENANTANG BARU" is
  17 chars + NUL = 18 > the 17-byte slot — the slice-04
  translator miscounted it as fitting and left 66880/66882
  empty; the merge filled them with "#1 PENANTANG" to match
  the other six batch-9 ids. The bare "#1 CONTENDER" is also
  "#1 PENANTANG", so the NEW distinction is lost in the label
  — slot-forced, not a choice.
- **CHEAP SHOT (title) → LICIK** (batch-7 glossary form);
  prose "cheap shot" → "pukulan licik". Two ids the slice-02
  translator left empty (66652/66654) were filled with LICIK
  in the merge (5+1 = 6 ≤ 11).
- **MIND GAMES / HEAD GAMES (title, 11-byte slot) → TIPU
  DAYA;** prose keeps "permainan pikiran" (batch 7).
- **NUMBERS GAME → UNGGUL JUMLAH** (theme form, batch 7)
  where it fits; **UNGGUL ANGKA** in the 13-byte label slots
  (the slice-02 "LEBIH BANYAK" paraphrase was unified away —
  it loses the numbers nuance).
- **"settle the score" → "menyelesaikan urusan"** (batch-7
  glossary form); "menuntaskan skor" survives only in
  53302/53310 (slot-forced: 233/236 bytes, +4 would overflow);
  the slice-12 "tuntaskan skor" (68565/68567) was unified to
  the glossary form (142/176 — room to spare).
- **REST IN PEACE → ISTIRAHATLAH** (12+1 = 13 ≤ 14 — the
  slice-04 verbatim keep of 67000 was fixed in the merge;
  "ISTIRAHAT TENANG" is 16 and does not fit).
- **"title reign" → "masa juara"; "championship gold" →
  "emas kejuaraan"; "call out (the champion)" → "menantang
  (juara)"; "title match" → "laga gelar"; "championship
  match" → "laga kejuaraan"; "non-title match" → "laga
  non-gelar"; "Tag Team" must survive in prose** — three
  batch-9 rows wrote "laga tag" and were fixed to "laga Tag
  Team" (67125, 68029 — the latter an exact fit, 80/80 —
  68085; batch-6 precedent).
- **BRAWL — the big decision this round, proven from the
  other languages' p40 tables (same precedent as "Reversal"
  in batch 2 and "Streak" in batch 8): BRAWL is a kept term
  ONLY inside match-type names** — BACKSTAGE BRAWL, ARENA
  BRAWL, OFFICE STAGE BRAWL (all four languages keep it
  there; FR writes "BRAWL (ARENE)" / "BRAWL (BUREAU)"), and
  our CSV already keeps it in every match-type id. **In
  Universe story titles and prose it is an ordinary
  descriptive word that all four translate** (IT "RISSA",
  FR "RIXE" / "BAGARRE", DE "KEILEREI", ES "PELEA" /
  "REYERTA") — Indonesian renders it **TAWURAN**. The
  checker no longer enforces BRAWL at all (it cannot tell a
  match-type name from a story title). **WRESTLEMANIA BRAWL
  stays verbatim** — "TAWURAN WRESTLEMANIA" is 21 > the
  19-byte slot, no fitting rendering exists. **BRAWLER**
  (style label, id 68) stays verbatim; **THE BRAWLER**
  (nickname, id 77241, not yet translated) stays verbatim.
- **CLASH OF CHAMPIONS stays verbatim** (PPV name, batch-7
  PAYBACK precedent) even as a story title (68704/68706).
- **REBELLION — new context split:** 13131 is a PPV name
  (neighbours: BREAKING POINT, BRAGGING RIGHTS, FATAL 4-WAY,
  CAPITOL PUNISHMENT, ONE NIGHT ONLY, CAPITAL CARNAGE,
  INSURREXTION, GLOBAL WARNING, FASTLANE) → verbatim;
  68088 is a Universe story title → BERONTAK.
- **Empties added in batch 9 (1 id):** 68100 FACTION WAR
  (PERANG FAKSI 12 > the 11-byte slot). It stays English via
  fallback until a slot-growth step exists. (Four more
  empties the translators left — 66652/66654 CHEAP SHOT,
  66880/66882 NEW #1 CONTENDER — were filled in the merge;
  see above.)
- **Kept verbatim (nicknames / character terms):** "the
  Deadman", "Phenom" (Undertaker nicknames); "buzzard"
  (Bray Wyatt character term, 67961/68125); "chokeslam"
  (move name); "ringside" as a loanword in prose.
- **Source typos translated as intended, not literally:**
  "proving to be the be the superior champion", "woth",
  "hiim", "wiling", "distracton", "in our out of the ring",
  "several reason", "continue show why", "struck at the
  Deadman at of desperation", "started off with an exchange
  of words broke out into fighting".
- **Flags for a phone check:** 67930 PIPE BOMBSHELL verbatim
  (promo-reference title — "BOM PIPA" would lose the
  reference); 67008 REST IN PEACE → ISTIRAHATLAH
  (catchphrase reading); 53683/53684 "rival tag team" word
  order still open from batch 7; 68565 "settle the score"
  form (now unified, see above); 68984/68986 BACKSTAGE BRAWL
  as a story title (batch 10: "TAWURAN" alone fits the
  16-byte slot but drops "backstage" — decide then);
  68988/68990 BRAWL IN THE RING (batch 10: "TAWURAN DI RING"
  fits the 18-byte slot).

## New terms confirmed from batch 10

Batch 10 is mostly Universe story prose/titles (ids 68973–69100),
Showcase mode labels + objectives (73007–73196), entrance theme
song titles (72000–72438), nickname fragments (77000–77436), and
Create-a-Superstar first/surname lists (78000–79358). Translated by
16 translators in parallel (125-row slices from the start — no
output-cap failures). The merge applied 1 coordinator fix (73035,
see below) and resolved 0 new conflicts; the 20 same-English
conflicts found are all the documented context splits (17 from
batch 8 + REBELLION + the BRAWL split).

- **Entrance theme song titles stay verbatim** (licensed work
  titles, like event/stable names — translating them would
  misidentify the track in the entrance/music picker). The blocks
  are title/name pairs (72000–72438, three slices). Non-English
  titles (Olé Olé, Also Sprach Zarathustra, Ave Satanus, Рев на
  лъвът, Lucha Lucha, Realeza) stay too — uniform verbatim is the
  only coherent treatment. Context splits this creates (documented,
  not conflicts): Turn It Up (song title verbatim vs the catchphrase
  "Turn It Up!" → "Naikkan!"); Rebellion (song title verbatim, PPV
  name verbatim, story title → BERONTAK); The Future (song title
  verbatim, ordinary label → MASA DEPAN, nickname fragment
  verbatim); The Rising Sun (song title verbatim — a different
  string from THE LAND OF THE RISING SUN → NEGERI MATAHARI
  TERBIT); Rest In Peace (Undertaker theme verbatim vs the story
  title 67000 → ISTIRAHATLAH). Source typos inside titles stay
  verbatim: 72172 "Rule Brittania" (for Britannia), 72383 "TYE
  DiLLENGER" (capitalisation).
- **BRAWL in story titles (batch-9 decision, applied here):**
  BACKSTAGE BRAWL → TAWURAN (68984/68986, 16-byte slot —
  "TAWURAN BACKSTAGE" does not fit, so "backstage" drops;
  slot-forced, anticipated in batch 9); BRAWL IN THE RING →
  TAWURAN DI RING (68988/68990, fits the 18-byte slot).
- **Story titles:** MAKING AN IMPACT → BERDAMPAK BESAR;
  AGGRESSIVE VICTORY → KEMENANGAN AGRESIF (exact fit, 19/19);
  FRUSTRATING LOSS → KALAH FRUSTRASI (batch-9 form).
- **SINGLES MATCH FOR X CHAMPIONSHIP → "LAGA SINGEL UNTUK X
  CHAMPIONSHIP"** — the championship NAME stays whole English
  per the glossary rule (73036 UNITED STATES, 73039 WWE, 73040
  WWE WOMEN'S). The merge fixed 73035 (WORLD HEAVYWEIGHT) from
  the slice's fully-translated "LAGA SINGEL UNTUK KEJUARAAN DUNIA
  KELAS BERAT" to "LAGA SINGEL UNTUK WORLD HEAVYWEIGHT
  CHAMPIONSHIP" — an exact fit (49/49) and consistent with its
  three siblings.
- **Showcase labels:** OPTIONS → OPSI (with glyph, precedent
  32860); EVENT → ACARA; LOCATION → LOKASI; MATCH TYPE → JENIS
  LAGA; CLEARED OBJECTIVES BONUS → BONUS OBJEKTIF SELESAI; BONUS
  AWARDED / AWARDED BONUS → BONUS DIDAPAT; CLEARED → SELESAI;
  Match Stipulation → SYARAT LAGA; Chapter → Bab; Objectives
  Checklist → DAFTAR OBJEKTIF; Objective Failed → OBJEKTIF GAGAL;
  Try Again → COBA LAGI; Replay Information → INFORMASI ULANGAN;
  Congratulations! → SELAMAT!; Objective Bonus → Bonus Objektif;
  Pause Menu → Menu Jeda.
- **Showcase objectives (prose):** Damage (objective) → "Lukai"
  ("Serang" does not fit the 14–18 byte slots — "Lukai Ric Flair."
  / "Lukai Big Show." are exact fits); Strike (objective) →
  "Pukulan" ("Pukulan berdiri", "Pukulan Kuat", "Pukulan Lari" —
  batch-4 precedent); **Unlockable in prose stays a loanword**
  (system term, like Finisher/Signature/Gauge — the label form
  stays BUKA KUNCI per batch 2); "As X," in three tiers by slot:
  "Sebagai X," where it fits, "Jadi X," where "Sebagai" does not,
  bare "X," where neither does; "lawan berdiri" vs "lawan yang
  berdiri" (short form only in tight slots); "pakai" vs "dengan"
  (pakai only where the slot forces it, exact fits at 73141/73186).
  barricade → barikade; floor → lantai; on the mat → "terbaring
  di ring"; on the rebound → "saat dia memantul"; ringside stays
  a loanword (batch-9 precedent); Top Rope Superplex stays whole
  (move name) but Top Rope Diving Attack → "Dive Tali Atas".
- **Tutorial text (73189–73196):** translated in full; glyphs
  taken straight from the source per row and verified to survive.
- **Nickname fragments / name lists:** everything verbatim per the
  batch-5 rule (77000–77436 fragments incl. TECHNICAL, THE FUTURE,
  THE BRAWLER, THE HARDCORE ICON; 78000–79358 first names and
  surnames incl. single-letter initials and ordinary words in name
  position — GREEN, SHARP, MAY, HEART, KING, KNIGHT, LANE, JADE,
  JET, KID, GAUGE, HERO, COOK, DALLAS, FOX, FROST — all documented
  context splits). **77393 THE VILLIAN is a source typo for
  VILLAIN, kept verbatim** — fixing it would duplicate 77392 THE
  VILLAIN and erase a distinct slot.
- **WRESTLEMANIA (DREAM MATCH) stays verbatim (73027 label,
  73096 prose reference — both agree):** "Dream Match" is treated
  as a Showcase concept name. Flag for a phone check — the
  alternative "WRESTLEMANIA (LAGA IMPIAN)" fits the 27-byte slot
  (26 ≤ 27) if the concept is meant to translate.
- **Empties added in batch 10 (2 ids):** 73012 NO BONUS (TANPA
  BONUS 11 > the 8-byte slot) and 73052 QUIT (KELUAR 7 > the
  4-byte slot; precedent: EXIT empty in a 5-byte slot, batch 3).
  They stay English via fallback until a slot-growth step exists.

## New terms confirmed from batch 11 (FINAL round)

Batch 11 finished the table: the last 309 new strings (ids 79359–79667,
all Create-a-Superstar surnames, verbatim per the name rule) plus a
one-by-one review of all 536 empties left by batches 1–10. **69 of the
536 empties were filled**; 467 stay empty (see below). Translated by 8
translators in parallel (3 new-string slices + 5 empty-review slices,
103–108 rows each). The coordinator merge applied 8 uniformity fixes,
resolved 8 new same-English conflicts to 0, and decided 5 translator
flags. Final: **19,862 / 20,309 filled (97.8%)**, checker 0 hard
failures, fit rate 100% (19,862/19,862), case-pattern mismatches 0,
payload 19,862 records / 860,783 bytes, round-trip 0 mismatches.

- **ON/OFF — final rule (resolves the batch 2 vs batch 3 conflict).**
  Batch 2 said "leave EMPTY", batch 3 said "stay ON / OFF in tight
  toggle slots", and the table had split 7 verbatim vs 19 empty. The
  coordinator ruled for verbatim: ON/OFF are standard UI abbreviations
  in Indonesian (like 1P, COM — the fit rule's own verbatim-copy
  case), the display in game is identical to the English fallback
  either way, and AKTIF/NONAKTIF never fits a 3/4-byte slot. All 26
  ON/OFF ids are now verbatim and uniform. This supersedes batch 2.
- **EXIT — final rule (batch 11, under the old fit rule): stays EMPTY
  in 5-byte slots.** KELUAR (6+1=7) does not fit, and EXIT is an
  ordinary word with a proper Indonesian rendering, not a standard
  abbreviation — so it is not a verbatim copy by rule. Ids 32036/32140
  (verbatim from an earlier batch) were reverted to empty for
  uniformity. 5 EXIT ids stay empty. **Re-decided in round 27, see
  below: all 5 → KELUAR once slot growth exists.**
- **SKIP KATEGORI** (49001, exact fit 14/14): the SKIP loanword
  precedent extends from 32680 SKIP SONG → SKIP LAGU to a Universe
  nav-menu label — SKIP is the same loanword in both contexts.
- **UPSET VICTORY → MENANG KEJUT** (66008/66056, 13/14): the batch-9
  precedent UPSETTING WIN (67608) → MENANG KEJUT, already used for
  49069 Upset Victory → Menang Kejut (Title Case preserved).
- **MOVE (bare, editor command) → ALIH — confirmed, not just glyph.**
  Batch 5 set it for MOVE [glyph]; batch 6's id 48619 already had it
  for bare MOVE, and batch 11 applied it to 44043/45292/40016/41082/
  45947 plus MOVE [glyph] → ALIH KURSOR (141, exact fit 16/16, glyph
  preserved) and CAMERA MOVE / Move camera → ALIH KAMERA / Alih
  kamera (32101/32676). **MOVE in camera/replay context (38644) is
  NOT ALIH** — it stays empty (GESER does not fit either).
- **NO MANAGER family finally filled** via the 59273 precedent
  ("NORMAL TANPA MANAJER VS MANAJER", exact fit 32/32): 59091/63078
  (SINGEL form), 59931 (NORMAL form), 63271 ("TANPA MANAJER VS
  MANAJER", VS. dot dropped to fit), 63272 ("+MANAJER VS. +MANAJER",
  the batch-8 "+" form where it fits).
- **N-MAN flip harmonization (8 older ids fixed in the merge):**
  22752/22770 15/25-MAN ROYAL RUMBLE, 22034 4-MAN BATTLE ROYAL,
  22720 6-MAN BATTLE ROYAL, 22726 6-MAN TORNADO TAG, 23300 HELL IN A
  CELL 6 MAN, 22852 SINGLE STEEL CAGE → SINGEL STEEL CAGE, 23414
  w/MANAGER VS. w/MANAGER → +MANAJER VS. +MANAJER (batch-8 rule).
  All flips fit their original slots exactly.
- **Rejected / undecided (stay empty, do not force):** 63107 ALL
  PLAYERS ASSIGNED — "SEMUA PEMAIN DITUGAS" fits exactly (21/21)
  but DITUGAS is non-standard (correct DITUGASKAN is 3 bytes over);
  Taunt → "Ejek" (noun→verb change, no precedent); SET LIST (42612)
  — meaning uncertain in the CREATE VIDEO context, "LIST SET" /
  "SETLIST" not decided; FREE (38821, camera context) — "BEBAS"
  does not fit, verbatim FREE as a camera loanword not decided;
  SHAPE (45582 + siblings 45519/45533/45554) — no fitting form
  decided; 45582's candidate word was never named by its reviewer.
- **New terms:** LOAD STORY → MUAT KISAH (36007); GAUGE OFF ONLY →
  GAUGE OFF SAJA (38557, matches 26244); STAGE SMOKE BLUE/WHITE →
  ASAP STAGE BIRU/PUTIH (41530/41532, STAGE as loanword per the PYRO
  STAGE precedent — RED stays empty, MERAH 1 byte over); NO EXITING
  → TAK KELUAR (26128, TAK- compression pattern); HEAD DAMAGE →
  DAMAGE HEAD (33021, follows the DAMAGE ARM/LEG block pattern);
  ADD MANAGER → + MANAJER (32148, batch-6 "+" precedent); PIN AND
  GIVE UP → PIN & MENYERAH (26108, batch-2 short form); FLAGS →
  FLAG, MASKS → MASK (44038/45275/45337, batch-4/5 loanword +
  singularization); RING OUT → verbatim (26109/38536, outcome type
  per batch 3, matching 59642); WIN RATIO → RASIO WIN (59217/59865,
  precedent 49682); NEW STABLE → GRUP BARU (66016, precedent 50614);
  UPLOADS → UPLOAD (loanword singularization); LADDER TRIPLE THREAT
  → TANGGA TRIPLE THREAT; SINGLE STEEL CAGE → SINGEL STEEL CAGE.
- **Checker fix (batch 11):** `--require-complete` no longer counts
  the 4,989 whitespace-only placeholder rows (no English text, nothing
  to translate) as failures — it used to report 5,436 failures for 447
  real empties. It now reports exactly the real remaining empties
  (447, exit 1) while the plain check stays 0 hard failures, exit 0.

## New terms confirmed from the final fill (round 27)

Round 27 filled the last 447 one by one (4 translators in parallel,
112/112/112/111 rows each, 0 left empty) under the new growth rule:
Indonesian may exceed the old slot, target at most +7 bytes over
`en_bytes`. The coordinator merge resolved 5 same-English conflicts
inside the 447 to 0 and applied 10 uniformity fixes to older rows.
Final: **20,309 / 20,309 filled (100%)**, checker
`--require-complete` 0 hard failures (exit 0), harness all modes pass
(mode A real finals: 651,626 bytes in the 715,755-byte area, spare
64,129; all 20,309 substituted), payload 20,309 records /
870,026 bytes, round-trip 0 mismatches. Real translations 11,026
(rows whose Indonesian differs from English); 9,283 identical to
English (names/terms/abbreviations/symbols, correct by rule).

- **EXIT — RE-DECIDED: all 5 ids → KELUAR.** The batch-11 rule
  (stays EMPTY in 5-byte slots) was written under the old fit rule;
  slot growth makes KELUAR (+2 over the 5-byte slot) fit, so the
  empty rule is retired. Ids 32036/32140/32215/38603/41027 are
  KELUAR, and 73052 QUIT → KELUAR as well (the batch-10 empty,
  "precedent: EXIT empty" — that precedent is gone). The batch-11
  reasoning about EXIT not being a standard abbreviation still
  stands; it just no longer forces an empty, because growth
  removes the fit constraint.
- **WINS — final rule: KEMENANGAN (noun stat label).** All 5 WINS ids
  (35811/49677/59226/59755/59861) are KEMENANGAN, unified in the
  round-27 merge (35811 was MENANG, following the "JUMLAH MENANG"
  phrase at 35833 — but 35833 is a different string, "NUMBER OF
  WINS WITH ALL PARTS AT CRITICAL", not the WINS label). WIN/WON
  as a verb stays Menang (fixed terms above); WINS as a count label
  is a noun, like Victory → Kemenangan.
- **BOTH — final rule: KEDUANYA.** Both win-condition blocks
  (26129, 38596: SUBMISSION ONLY / NO EXITING / BOTH) are KEDUANYA,
  unified in the round-27 merge (38596 was KEDUA). KEDUA alone reads
  as "second"; KEDUANYA is the natural standalone "both".
- **WALL — final rule: DINDING.** Both arena/stage lists (41064,
  44211) are DINDING, unified in the round-27 merge (44211 was
  TEMBOK). DINDING is the generic word for a wall; TEMBOK is a
  masonry wall and does not fit a stage panel.
- **TIME LIMIT — final rule: BATAS WAKTU.** Id 38576 was verbatim
  under the old fit rule (1 byte over its 11-byte slot); fixed in
  the round-27 merge to match 26226 and the glossary fixed term.
- **INTENSITY — final rule: INTENSITAS.** Id 37210 was INTENS (a
  truncation under the old fit rule); fixed in the round-27 merge
  to match 35781.
- **Bare N-MAN in match-type count lists → N ORANG.** Ids
  59023–59026 were verbatim under the old fit rule; fixed in the
  round-27 merge to 3/4/5/6 ORANG, matching the 59204/59205/
  59208/59209 and 63014/63071/63072/63097 family (same "ONE ON ONE
  / TWO ON TWO" list shape). Bare N-MAN in match-type NAME lists
  stays verbatim (22650/22670/22700/22008/35021 — same list as
  "LAGA 3-MAN" / "6-MAN TANGGA", batch-8 rule).
- **RISING STAR TIERS → TIER BINTANG BARU (59842).** Follows the
  TIER X family (TIER SUPERSTAR, TIER JUARA, TIER LEGENDA) and the
  round-27 RISING STAR → BINTANG BARU (59030). Fits exactly
  (18/18).
- **SHAPE → BENTUK in the body/face part editor** (45519/45533/
  45554/45582) — context split vs WUJUD (37272, a logo-drawing
  tool). Precedent: BODY MORPHING → BENTUK BADAN (45652).
- **MAT → MATRAS for arena parts** (44071/44150) — context split
  vs MAT verbatim in name lists (47119/77144).
- **BACK (body part) → PUNGGUNG (45517)** — context split vs
  KEMBALI (menu buttons 32137/32214/32714) and BACK verbatim
  (keyboard label 27883, neighbours SHIFT/ENTER/SPACE).
- **WOMEN (label) → WANITA (180)** — context split vs WOMEN
  verbatim as a championship-name fragment (39012, neighbours
  ECW/WCW WORLD HEAVYWEIGHT, NXT WOMEN'S).
- **MOVE in camera/replay context → GESER (38644)** — context split
  vs ALIH (editor command, batch 11 confirmed). Batch 11 left
  38644 empty because GESER did not fit; growth makes it fit.
- **FREE (camera) → BEBAS (38821)** — decided in round 27
  (neighbours are camera angles; 32105 FREE CAMERA → KAMERA
  BEBAS). Context split vs Free (price/status) → Gratis
  (60203/60218, precedent 60205 "paket unduh gratis").
- **SET LIST → LIST SET (42612, CREATE VIDEO block).** Decided in
  round 27 on the LIST-loanword pattern of the block; meaning
  still flagged for a phone check (see below).
- **FAT / LEAN / SLIM → GEMUK / RAMPING / LANGSING (48603–48605).**
  Body-type list; LEAN = ramping, SLIM = langsing, deliberately
  distinct. Note: GEMUK collides with PLUMP → GEMUK (45464) —
  a slot-forced collision recorded here, not a mistake.
- **Ordinals: %dth / %dst / %dnd / %drd → ke-%d (lowercase, all
  four suffixes one form); 1ST / 2ND / 3RD / 4TH → KE-1..KE-4.**
  Indonesian has one ordinal form; precedent GRUP KE-1..KE-5
  (44011–44015).
- **STAGE (label) → PANGGUNG (41016/43088)** — context split vs
  STAGE DISPLAY → LAYAR STAGE (compound loanword, 41062 FILM
  PANGGUNG is the display label).
- **WITH → DENGAN / Dengan** (incl. 43232 "WITH " → "DENGAN ",
  trailing space preserved — it is part of a composed phrase).
- **WRIST LOCK → KUNCI PERGELANGAN (+7), WAIST LOCK → KUNCI
  PINGGANG (43275/43276).** DROP → JATUHKAN (43046, verb form
  parallel to PUNCH → PUKUL; flagged for a phone check).
- **63107 ALL PLAYERS ASSIGNED → SEMUA PEMAIN DITUGASKAN.**
  Rejects the batch-11 "DITUGAS" compromise: the standard word
  DITUGASKAN fits with growth, so there is no reason to use the
  non-standard short form.
- **RISING STAR (label tier) → BINTANG BARU (59030).**
- **New terms, misc:** SKIP UP/DOWN → LEWATI ATAS / LEWATI BAWAH;
  HUE → RONA; TAP/HOLD → KETUK/TAHAN; AGE → USIA; OPACITY →
  OPASITAS; HAND TAPE → TAPE TANGAN; BOW TIE → DASI KUPU; FIST →
  KEPALAN; CRANIUM → TENGKORAK; HEADDRESS → HIASAN KEPALA; GOATEE
  → JENGGOT; AUGUST → AGUSTUS (full month name; AGU stays the
  short-month form where the slot demands it); ISLANDER → ORANG
  PULAU; ROSE SEPIA → SEPIA MAWAR (pattern ORANGE SEPIA → SEPIA
  ORANYE); SWAP → TUKAR; WWE TERMS → ISTILAH WWE; NO/5/10/20
  COUNT → TANPA HITUNGAN / 5 HITUNGAN / 10 HITUNGAN / 20 HITUNGAN;
  RING OUT COUNT → HITUNGAN RING OUT; TIME LIMIT (26226) →
  BATAS WAKTU (glossary fixed term, not verbatim like 38576 was).
- **Real deficit profile of the 447 (measured, round 27):**
  {-1: 1, 0: 5, 1: 181, 2: 105, 3: 92, 4: 16, 5: 33, 6: 11,
  7: 3} — net +982 bytes, max +7. Only 6 of the 447 fit their
  old slot; growth fills the other 441. (Round 26 estimated 30
  at deficit <= 0 — the translators' real words run longer than
  the estimate. The harness profile and its control-3 expectation
  were updated to the real numbers: profile total 982, control 3
  expects 441, not 417.)
- **Phone-check flags carried from round 27:** 42612 SET LIST
  (meaning in CREATE VIDEO context); 43046 DROP → JATUHKAN;
  38887/39262 WITH (phrase composition unknown); 49685 BEST →
  TERBAIK (thin context); 54067/52967 "the Women Superstars"
  (category vs group name); 53683/53684 word order ("rival tag
  team"); 77393 THE VILLIAN (source typo, kept verbatim —
  batch-10 decision stands).

## The 447 that stay empty (final) — CLOSED in round 27

All 447 were filled in round 27; **0 remain empty**. The list below
is kept as the historical record of what the last round had to fill.
Full list: `work/batch11_remaining_empty.csv`. Profile: 254 distinct
English strings, 310 single-word, 15 with button glyphs, slots mostly
3–7 bytes (311 of 447). The largest groups: NONE ×28, EMPTY ×15,
NEW ×13, ALL ×10, COPY ×9, HEAD ×9, BODY ×8, ARMS ×7, HIGH ×6,
STAGE ×6, LOW ×5, EXIT ×5, WINS ×5. The dominant pattern was a
correct rendering exactly 1 byte over its slot — which is why the
round-26 estimate put 30 of them at deficit <= 0; the real
translations run longer (only 6 at deficit <= 0, net +982 bytes),
and slot growth is what clears them. No empty was left for lack of
review: every one was checked against the final glossary in batch 11
and translated one by one in round 27.
