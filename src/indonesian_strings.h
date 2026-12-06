// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// wwe2k17 - Indonesian text: the host-served sixth language.
//
// Why a host table, and why the English table underneath: the game only
// knows five languages (EN, IT, FR, DE, ES — the five HSPC children of
// pac/string_360.pac and its TU overlay string_p40_360.pac). There is no
// empty language slot to fill (see work/2K17-XCTD-RESULT.md), and no XCTD
// encoder exists anywhere, so the pac cannot be repacked with a sixth
// table. Instead the launcher picks Indonesian as a host language: it
// passes --bd_language=en (so the game loads its English table) and
// --wwe2k17_indonesian=true, and the host answers Indonesian for the ids
// it has — right in the decompressed table, in exit_menu.cpp's
// ZlibDecompress hook, before the game reads it. Everything the hook
// does not answer stays English, and only the strings the hook answers
// come back Indonesian.
//
// The table itself lives in a small payload file the launcher installs
// from the APK's assets into the cache folder before PLAY
// (assets/launcher/indonesian_strings.bin, built by
// tools/indonesian/build_payload.py from the p40 string table):
// only our own translations, no game data, so it works from a disc
// image too — the ISO is only ever read, never modified, and no repack
// of any pac is needed. The payload format is INDOSTR1
// (magic "INDOSTR1", u32 version 1, u32 count, count records
// of (u32 id, u32 offset, u32 length into the blob), then the blob:
// the texts back to back, UTF-8, no terminators, records sorted by id).
// A missing payload, a damaged one, or an id the payload does not have
// is not an error — it just means "no Indonesian string for this id"
// and the game's English stands.
//
// One hard limit, from the hook itself: the substitution happens
// in place, in the slot the game's table already has for the id. An
// Indonesian text longer than its slot (bytes + NUL) cannot be written
// there, so it stays English and is counted (see the hook's log line).
// That is why tools/indonesian/check_translation.py reports the fit
// rate of every batch, and why the per-string audit keeps translations
// short where the English is short. Round 26 added the way past it:
// src/string_table_rebuild.h rebuilds the whole table in place, in
// the same guest buffer, so a longer translation grows its slot
// (wwe2k17_indonesian_slot_growth, on by default; off falls back to
// the fit-only substitution above). The payload itself is unchanged
// -- it still answers one text per id, and the rebuild decides where
// that text lands.
//
// The table is loaded once, lazily, on the first Indonesian lookup (a
// mutex guards the load; the hook runs on guest threads).
#pragma once

#include <rex/cvar.h>
#include <rex/logging/macros.h>
#include <rex/runtime.h>

#include <atomic>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <string>
#include <vector>

namespace wwe2k17::indonesian_strings {

// The launcher's language code for Indonesian (mobile_settings.h
// kLanguageCodes): the game itself never sees it, the host does.
inline constexpr const char* kLanguageCode = "id";

// The payload file's name in the cache folder (saves/cache, the game's
// --cache_root), installed by the launcher from the APK's assets.
inline constexpr const char* kPayloadFile = "indonesian_strings.bin";

// True when the launcher asked for Indonesian this run
// (--wwe2k17_indonesian=true, set by GameArgs for language "id").
// Read fresh each call: the value is fixed at start, but the cvar is
// the one source of truth, not a copy of it.
inline bool Enabled() {
  return rex::cvar::GetFlagByName("wwe2k17_indonesian") == "true";
}

inline std::mutex g_load_mutex;
inline bool g_loaded = false;
inline std::map<uint32_t, std::string> g_strings;  // id -> Indonesian text (UTF-8)

// Where the payload lives: the cache folder, with the same fallback as
// the shader seed (src/native/wwe2k17_shader_cache.cpp). Empty when no
// cache folder is known at all.
inline std::filesystem::path PayloadPath() {
  if (auto* rt = rex::Runtime::instance()) {
    std::filesystem::path root = rt->cache_root();
    if (!root.empty()) return root / kPayloadFile;
    root = rt->user_data_root();
    if (!root.empty()) return root / "cache" / kPayloadFile;
  }
  return {};
}

// The payload's header and records, little-endian (the same layout
// tools/indonesian/build_payload.py writes).
inline uint32_t LoadLe32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) |
         (uint32_t(p[3]) << 24);
}

// Loads the payload once. Never fails startup: anything missing or
// damaged leaves the table (partly) empty, and lookups fall through
// to the game's English.
inline void Load() {
  std::lock_guard<std::mutex> lock(g_load_mutex);
  if (g_loaded) return;
  g_loaded = true;
  // One line per run: the language the game actually started with. If
  // this is not Indonesian, the hook is off by design and every later
  // line is English - the first thing to check in a report, before the
  // table.
  REXLOG_INFO("[wwe2k17][indonesian] enabled={} (true = Indonesian)",
              Enabled() ? "true" : "false");
  if (!Enabled()) return;
  const std::filesystem::path path = PayloadPath();
  if (path.empty()) {
    REXLOG_WARN("[wwe2k17][indonesian] no cache folder known (the game started "
                "without --cache_root): no Indonesian strings");
    return;
  }
  std::ifstream in(path, std::ios::binary);
  if (!in) {
    REXLOG_WARN("[wwe2k17][indonesian] no payload at {} (the launcher installs "
                "indonesian_strings.bin from the APK before PLAY): no Indonesian "
                "strings",
                path.string());
    return;
  }
  std::vector<uint8_t> raw((std::istreambuf_iterator<char>(in)),
                           std::istreambuf_iterator<char>());
  if (raw.size() < 16 || std::memcmp(raw.data(), "INDOSTR1", 8) != 0) {
    REXLOG_WARN("[wwe2k17][indonesian] {} is not an INDOSTR1 payload: no Indonesian "
                "strings",
                path.string());
    return;
  }
  const uint32_t version = LoadLe32(raw.data() + 8);
  const uint32_t count = LoadLe32(raw.data() + 12);
  if (version != 1) {
    REXLOG_WARN("[wwe2k17][indonesian] payload version {} (want 1): no Indonesian "
                "strings",
                version);
    return;
  }
  if (count > 200000 || 16ull + 12ull * count > raw.size()) {
    REXLOG_WARN("[wwe2k17][indonesian] payload claims {} strings: no Indonesian "
                "strings",
                count);
    return;
  }
  const size_t blob = 16 + 12ull * size_t(count);
  size_t skipped = 0;
  for (uint32_t i = 0; i < count; ++i) {
    const uint8_t* rec = raw.data() + 16 + 12 * size_t(i);
    const uint32_t id = LoadLe32(rec), off = LoadLe32(rec + 4), len = LoadLe32(rec + 8);
    if (uint64_t(blob) + off + len > raw.size() || len == 0) {
      ++skipped;
      continue;
    }
    const char* text = reinterpret_cast<const char*>(raw.data() + blob + off);
    if (std::memchr(text, '\0', len) != nullptr) {
      ++skipped;  // a NUL inside a text would cut it short: never serve one
      continue;
    }
    if (g_strings.count(id)) {
      ++skipped;  // first hit wins, like the game's own tables
      continue;
    }
    g_strings.emplace(id, std::string(text, len));
  }
  if (skipped)
    REXLOG_WARN("[wwe2k17][indonesian] {} payload records skipped (outside the file, "
                "a NUL, or a duplicate id)",
                skipped);
  REXLOG_INFO("[wwe2k17][indonesian] {} Indonesian strings loaded from {}",
              g_strings.size(), path.string());
}

// The Indonesian text for `id`, or nullptr when the table has none (no
// payload, or an id not translated yet): the caller falls through to the
// game's own answer.
inline const std::string* Lookup(uint32_t id) {
  Load();
  auto it = g_strings.find(id);
  // One line per run: the first lookup proves the hook is being called
  // at all, and whether the table has the id - a miss here with a full
  // table means the game is not using the hook's answer.
  static std::atomic<bool> logged{false};
  if (!logged.exchange(true, std::memory_order_relaxed))
    REXLOG_INFO("[wwe2k17][indonesian] first lookup id {}: {}", id,
                it == g_strings.end() ? "miss (English)" : "hit");
  return it == g_strings.end() ? nullptr : &it->second;
}

}  // namespace wwe2k17::indonesian_strings
