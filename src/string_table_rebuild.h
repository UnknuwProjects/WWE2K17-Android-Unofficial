// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// wwe2k17 - Slot growth for the Indonesian string tables (round 26).
//
// The problem: the host substitutes Indonesian texts into the game's
// decompressed string tables in place (exit_menu.cpp's ZlibDecompress
// hook), so a translation longer than its slot stays English. The
// 447 ids that stay English for exactly that reason are mostly 1
// byte over, and their total deficit is only 919 bytes -- while the
// table's own translations shrink its text area by 65,125 bytes
// (see work/2K17-SLOT-GROWTH.md for the measurement). So the table
// can be rebuilt in place, in the same guest buffer: same directory
// size, same entry order, same ids, texts rewritten back-to-back,
// the tail zeroed. No new allocation, no caller redirect, no change
// to what the game reads the table as.
//
// The rebuild is all-or-nothing and never raises: any precondition
// failure (bad header, an entry outside the buffer, a total that
// does not fit the text area) leaves the buffer exactly as it was
// and returns false, so the caller falls back to the old in-place
// substitution. The algorithm is the exact mirror of
// tools/indonesian/slot_growth_harness.py, which proves it offline
// on the reconstructed p40 table (all four modes + three negative
// controls pass; the harness is the proof, this header is the port).
//
// Deliberately NOT done here: deduplication. Sharing one slot
// between duplicate texts would free another ~120,000 bytes, but
// the shipped tables never share an offset, and the repack already
// fits with 64,206 bytes to spare -- so v1 keeps every entry on its
// own slot, exactly like the source data. Dedupe stays a documented
// option for a later language, not a risk taken now.
#pragma once

#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace wwe2k17::string_table_rebuild {

// The resolver answers an Indonesian text for an id, or nullptr
// (the hook passes indonesian_strings::Lookup). An empty or
// NUL-carrying answer counts as "no translation", like a miss.
using Resolver = const std::string* (*)(uint32_t id);

struct Result {
  bool rebuilt = false;       // false = use the fit-only fallback
  uint32_t count = 0;         // strings in the table
  uint32_t substituted = 0;   // ids answered from the payload
  uint32_t grown = 0;         // ... whose text is longer than the old slot
  uint32_t old_text_bytes = 0;  // text area before the rebuild
  uint32_t new_text_bytes = 0;  // text area after the rebuild
  uint32_t tail_bytes = 0;      // zeroed bytes after the last entry
  const char* why_not = nullptr;  // set when rebuilt == false
};

namespace detail {
inline uint32_t LoadLe32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) |
         (uint32_t(p[3]) << 24);
}
inline void StoreLe32(uint8_t* p, uint32_t v) {
  p[0] = uint8_t(v), p[1] = uint8_t(v >> 8), p[2] = uint8_t(v >> 16),
  p[3] = uint8_t(v >> 24);
}
}  // namespace detail

// Rebuilds the string table at p (dst_cap bytes) in place. `resolve`
// supplies the Indonesian text per id; entries it does not answer
// keep the text they already have (including the EXIT patch, which
// runs before this call). Returns false with the buffer untouched
// when any precondition fails.
inline bool Rebuild(uint8_t* p, uint32_t dst_cap, Resolver resolve, Result& out) {
  out = Result{};
  if (p == nullptr || dst_cap < 20) {
    out.why_not = "buffer too small for a table";
    return false;
  }
  if (detail::LoadLe32(p) != 0) {
    out.why_not = "header word 0 is not 0";
    return false;
  }
  const uint32_t count = detail::LoadLe32(p + 4);
  if (count < 1 || count > 50000) {
    out.why_not = "count out of range";
    return false;
  }
  const uint64_t table_end = 8ull + uint64_t(count) * 12ull;
  if (table_end > dst_cap) {
    out.why_not = "entry table past the buffer";
    return false;
  }
  if (detail::LoadLe32(p + 8) != uint32_t(table_end)) {
    out.why_not = "first entry is not at the end of the entry table";
    return false;
  }
  // Snapshot the whole text area before any write: a grown text can
  // overwrite bytes the next entry still needs to be read from.
  const std::vector<uint8_t> text(p + table_end, p + dst_cap);
  const uint64_t area_size = uint64_t(dst_cap) - table_end;
  // Strict pre-validation of every entry. A single bad entry refuses
  // the whole rebuild (the caller falls back); nothing is written.
  for (uint32_t i = 0; i < count; ++i) {
    const uint8_t* entry = p + 8 + i * 12;
    const uint32_t offset = detail::LoadLe32(entry + 0);
    const uint32_t length = detail::LoadLe32(entry + 4);
    if (offset < table_end || uint64_t(offset) + length > dst_cap || length < 1) {
      out.why_not = "an entry lies outside the buffer";
      return false;
    }
    if (text[offset - table_end + length - 1] != 0) {
      out.why_not = "an entry does not end in NUL";
      return false;
    }
  }
  // Resolve every final text first; nothing is written yet.
  // (final text, old slot length) per entry, in entry order.
  std::vector<std::pair<const uint8_t*, uint32_t>> finals;
  finals.reserve(count);
  std::vector<uint32_t> final_len;
  final_len.reserve(count);
  uint64_t total_new = 0;
  for (uint32_t i = 0; i < count; ++i) {
    const uint8_t* entry = p + 8 + i * 12;
    const uint32_t offset = detail::LoadLe32(entry + 0);
    const uint32_t length = detail::LoadLe32(entry + 4);
    const uint32_t id = detail::LoadLe32(entry + 8);
    const std::string* t = resolve != nullptr ? resolve(id) : nullptr;
    const uint8_t* data = nullptr;
    uint32_t len = 0;
    if (t != nullptr && !t->empty() &&
        t->find('\0') == std::string::npos) {
      data = reinterpret_cast<const uint8_t*>(t->data());
      len = uint32_t(t->size());
      ++out.substituted;
      if (uint64_t(len) + 1 > length) ++out.grown;
    } else {
      // Keep the current bytes (length counts the NUL).
      data = text.data() + (offset - table_end);
      len = length - 1;
    }
    // The pointer into `text` stays valid: the snapshot outlives the
    // loop, and the write phase below runs after it. (A pointer into
    // the payload string is likewise alive: Lookup's map owns it.)
    finals.emplace_back(data, len);
    final_len.push_back(len);
    total_new += uint64_t(len) + 1;
  }
  if (total_new > area_size) {
    out.why_not = "the new text does not fit the text area";
    return false;
  }
  // Commit: texts back-to-back from table_end, then the directory,
  // then the tail zeroed. The directory is rewritten last, so an
  // entry never points at a half-written text.
  uint32_t w = uint32_t(table_end);
  for (uint32_t i = 0; i < count; ++i) {
    const uint8_t* data = finals[i].first;
    const uint32_t len = final_len[i];
    // Overlap-safe by construction: the read side is the snapshot
    // (or the payload), never the buffer being written. The one
    // exception is an entry that keeps its own bytes -- but those
    // come from `text`, the snapshot, not from p.
    std::memcpy(p + w, data, len);
    p[w + len] = 0;
    w += len + 1;
  }
  // Directory pass: same order as the write phase, recomputing the
  // offsets the texts now sit at. (w is reset: the write phase left
  // it at the end of the text area.)
  w = uint32_t(table_end);
  for (uint32_t i = 0; i < count; ++i) {
    uint8_t* entry = p + 8 + i * 12;
    detail::StoreLe32(entry + 0, w);
    detail::StoreLe32(entry + 4, final_len[i] + 1);
    w += final_len[i] + 1;
  }
  const uint32_t tail = dst_cap - w;
  std::memset(p + w, 0, tail);
  out.rebuilt = true;
  out.count = count;
  out.old_text_bytes = uint32_t(area_size);
  out.new_text_bytes = uint32_t(total_new);
  out.tail_bytes = tail;
  return true;
}

}  // namespace wwe2k17::string_table_rebuild
