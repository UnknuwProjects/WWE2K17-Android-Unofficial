// wwe2k17 - the host SDL3 player for staged entrance music (round 61).
//
// The game builds its entrance-theme Wwise event name from a template,
// "Play_MUS_%04d_%02d_%01d_0", in the music builder, formats it through
// sub_829740B8 (TU 1.04 PE 0x829AB750, flat 0x8299E350) and posts it
// (work/2K17-MUSIC-MODS.md §5/P5). The mute hook (src/music_mute.h)
// already blanks that name. This header is the other half: when the
// player has staged a replacement song for the theme being formatted,
// it plays the staged file from the host side instead — one worker
// thread, a second SDL3 audio stream on the same default device, WAV
// chunks fed about
// a second ahead), adapted, not copied.
//
// How a staged song binds to a theme (the rule the MODS page states):
//   - The game formats a stock triple (id, var, mode). The player
//     only replaces triples in the proven allowlist:
//     work/music_slots.txt, status "proven" (141 rows). The 67
//     event-only rows (a real bank event with no MEMU row — owner
//     unknown offline) and the 19 unknown-no-event rows never resolve
//     as anyone's theme, even if a file is staged for them.
//   - The staged file is <mods>/music/new/Play_MUS_<id>_<var>_<mode>_0.wav
//     — the formatted event name plus ".wav", exactly. No other name
//     binds, and no other extension plays (see the WAV paragraph).
//   - The file is claimed only when its WAV header parses at index
//     time. A staged file that is not a WAV, or a WAV the reader
//     refuses, never claims its slot: the game's own theme plays
//     instead, and the log says why. Nothing about a bad file can
//     silence a theme.
//   - Staged ids (6001 + ordinal in sorted filename order) are the
//     player's own bookkeeping — for logs and the play command —
//     The game never formats a 6001+ id; the
//     range is proven safe because the full sweep over id 0..9999
//     finds no stock event in 6000-6999 (round 60).
//
// What the player does, and when:
//   - OnFormatted(id, var, mode, name), called from the mute hook on
//     the game thread right after the formatter runs: a map lookup
//     only (no file I/O on the game thread — the staged folder is
//     indexed once at Install). A hit posts Play to the worker and
//     returns true, so the mute hook blanks the game's theme; a miss
//     returns false and the game's theme plays untouched. A repeat
//     format of the triple already playing does not restart the song.
//   - The stop dispatcher (sub_82475E08, TU 1.04 PE 0x824952F0, flat
//     0x82487EF0) posts Play_Stop_Entrance_Music / ..._Short through
//     a vtable call when the entrance ends. This header hooks it and
//     stops the player when its filter says the stop blocks ran.
//     The filter is the dispatcher's own branch condition, read
//     from its body: (r31 - r29) == 0 reaches the Stop block
//     (0x82495368) and == 100 reaches the Stop_Short block
//     (0x8249531c), and both sit behind r31 <= 0x000CAC88 with
//     r31 != 0x000CAC88 (the GENERATEMUSIC case, 0x824953b4).
//     IsStopCommand() is that filter as a pure function, so the
//     unit test calls it directly.
//   - A new theme also stops the old song first, and
//     a song that reaches its end stops by itself: the player never
//     loops. A staged song that is still playing when its entrance
//     ends is stopped by the dispatcher hook above.
//
// What is proven and what is not, stated plainly:
// - Proven: the formatter hook point and the mute (round 58); the
//   slot map and the staged range (round 60); the stop dispatcher's
//   two stop blocks and their branch conditions (round 61, read
//   from the TU image — the Stop / Stop_Short strings have exactly
//   one lis+use site each, both in the dispatcher, and "G_MUS"
//   has three, all there); the WAV reader's formats (PCM 8/16/24/32-bit
//   integer and 32-bit float, WAVE_FORMAT_EXTENSIBLE, 1-8 channels,
//   8-384 kHz); the SDL3 stream shape (a second SDL3 stream on the
//   default device mixes with the game's own audio — its game target
//   links no SDL3 at all,
//   the symbols resolve because SDL's Java activity loads
//   libmain.so into a process where SDL3 is already loaded, and
//   this repo's game code already calls SDL video functions the
//   same way, e.g. src/reblue/platform/fatal_dialog.cpp).
// - NOT proven: that the dispatcher filter never fires on a
//   non-stop command. The dispatcher is entered with cr6 already
//   set by its (vtable) caller, and its head branches on cr6 to
//   continuations in the following .pdata entries
//   (0x824954B4 / 0x82495504) before the r31 tests the filter
//   replicates. The hook cannot read cr6 — no hook context in
//   this repo exposes it — so a command handled by a continuation
//   whose (r31 - r29) happens to be 0 or 100 would stop the song
//   early. The failure mode is bounded (the staged song stops,
//   nothing crashes, the game keeps playing) and the probe log
//   records every dispatcher entry (r31, r29, delta) so the first
//   phone run proves or refutes the filter. The dispatcher entry
//   itself is a .pdata START (0x824952F0, size 0x188), but its
//   body reaches into the following entries — the same spanning
//   shape as the round-58 formatter and the round-59 tick, so
//   sealing it is unproven until the first codegen run. If the
//   link fails on __imp__sub_82475E08, that shape is the first
//   suspect.
// - NOT proven: playback itself. No audio can be proven offline
//   in this VM — the phone run (an entrance with a staged file,
//   plus the [wwe2k17][music] log lines) is the proof. The
//   lookup, the slot table, the WAV headers and the stop filter
//   are all unit-tested on the host (tools/test_music_player.cpp).
// - NOT implemented, on purpose: the jukebox soundtrack (the 13
//   songs have no Play_MUS_* event at all — the mechanism is
//   unproven); MP3 / M4A / FLAC / OGG / any other staged format
//   (the launcher stages files as-is and this repo has no decoder
//   for them — this repo has no platform decoder to normalise them
//   to WAV, so WAV is the only
//   format the player can honestly play); files added while the
//   game runs (the staged folder is indexed once at Install, like
//   the texture packs — a restart picks new files up).
// - Shutdown (round 62): the worker thread is joined, never detached.
//   Player::Shutdown() signals stop, wakes the condition variable and
//   joins the worker; the Player's destructor calls it, so a clean
//   process exit is safe — the destructor runs before the mutex /
//   condition variable members are destroyed, with no waiter left.
//   Shutdown is idempotent, safe when the worker never started, and
//   safe to call twice; a Post after Shutdown is dropped, never
//   restarting the worker. There is no explicit call site in the app:
//   no exit hook point is visible in this repo (the SDK owns main and
//   its ReXApp virtuals are not vendored here), and the ordered exit
//   path that IS visible — bd::RequestShutdown, src/reblue/core/
//   shutdown.cpp — ends in TerminateProcessNow, which never runs
//   destructors, so a stage there would change nothing and would
//   break the engine/game layering (no bd:: file includes a game
//   header). The destructor covers exactly the path that hung. The
//   host test proves it (tools/test_music_player.cpp): the worker
//   starts, Shutdown joins it, main returns normally.
//   Residual: the stream teardown runs on the worker during exit; if
//   the SDK quits SDL before static destruction on a clean exit, that
//   ordering is unproven (the SDK is not vendored here) — but the only
//   exit paths visible in this repo end in a hard terminate that never
//   runs destructors, so the destructor path is the host-test path and
//   the PC clean-exit path, if the SDK ever takes one.
//
// Cvars (all default off except volume): wwe2k17_music_player
// (the master switch — off is exactly today's behaviour),
// wwe2k17_music_volume (INT32 percent, 0-100, default 100 —
// an INT32 because no float/double DEFINE precedent exists in
// this repo; read when a song starts).
//
// No Install() is needed for the hooks: they register at load
// through REX_HOOK_RAW and the cvars gate them. Install() only
// loads the slot table and indexes the staged folder; call it
// from OnPostSetup (src/wwe2k17_app.h), next to
// video_redirect::Install.
//
// Include from exactly one .cpp (src/main.cpp, via src/wwe2k17_app.h):
// the REX_HOOK_RAW line below registers the hook once. No platform
// guard: SDL3 is available in the game build on both platforms
// (src/reblue/platform/fatal_dialog.cpp includes <SDL3/SDL.h>
// unconditionally), and the host unit test provides a stub SDL3.

#pragma once

#include <rex/cvar.h>
#include <rex/hook.h>
#include <rex/logging.h>
#include <rex/ppc.h>
#include <rex/ppc/context.h>
#include <rex/runtime.h>

#include <SDL3/SDL.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <filesystem>
#include <fstream>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <tuple>
#include <utility>
#include <vector>

REXCVAR_DEFINE_BOOL(wwe2k17_music_player, false, "WWE2K17",
                    "Staged entrance music (src/music_player.h): when on, a staged WAV file named after the "
                    "formatted Play_MUS_* event plays instead of the game's own entrance theme. Off by default.");
REXCVAR_DEFINE_INT32(wwe2k17_music_volume, 100, "WWE2K17",
                     "Staged entrance music volume, percent 0-100 (src/music_player.h): read when a song starts.");

// The music probe cvar (defined in src/music_mute.h): the player's
// miss and dispatcher-entry logs share the mute hook's probe, so one
// switch covers the whole [wwe2k17][music] log stream.
REXCVAR_DECLARE(bool, wwe2k17_music_probe);

namespace wwe2k17::music_player {

// The slot table's file name in the cache folder, installed by the
// launcher from the APK's assets — the same delivery as the
// Indonesian payload (assets/launcher/music_slots.txt — the slot list,
// and the source of truth for what the player reads at start).
inline constexpr const char* kSlotsFile = "music_slots.txt";
// The staged-song id base (round 38 design, proven safe round 60).
inline constexpr uint32_t kStagedBaseId = 6001;
// The staged file for a theme is the formatted event name + ".wav".
inline constexpr const char* kStagedSuffix = ".wav";

// Where the slot table lives: the cache folder, with the same fallback
// as the Indonesian payload (src/indonesian_strings.h). Empty when no
// cache folder is known at all.
inline std::filesystem::path SlotsPath() {
  if (auto* rt = rex::Runtime::instance()) {
    std::filesystem::path root = rt->cache_root();
    if (!root.empty()) return root / kSlotsFile;
    root = rt->user_data_root();
    if (!root.empty()) return root / "cache" / kSlotsFile;
  }
  return {};
}

namespace detail {

// --- A streaming WAV reader -------------------------------------------
// Any PCM WAV (8 / 16 / 24 / 32-bit integer, 32-bit float, also
// WAVE_FORMAT_EXTENSIBLE), read in chunks and handed out as
// interleaved signed 16-bit. Only the header is needed to claim a
// slot at index time; the samples are read when the song plays.
struct WavInfo {
  uint16_t channels = 0, bits = 0;
  uint32_t rate = 0;
  uint64_t data_bytes = 0;
  bool is_float = false;
  uint64_t Frames() const {
    return channels && bits ? data_bytes / (uint64_t(channels) * (bits / 8)) : 0;
  }
};

inline uint16_t WavU16(const uint8_t* p) {
  return uint16_t(p[0]) | (uint16_t(p[1]) << 8);
}
inline uint32_t WavU32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) |
         (uint32_t(p[3]) << 24);
}
inline std::string LowerAscii(std::string s) {
  for (char& c : s)
    if (c >= 'A' && c <= 'Z') c = char(c - 'A' + 'a');
  return s;
}

class WavReader {
 public:
  const WavInfo& Info() const { return info_; }

  bool Open(const std::string& path_utf8, std::string& err) {
    Close();
    f_ = std::fopen(path_utf8.c_str(), "rb");
    if (!f_) return Fail(err, "cannot open the file");
    uint8_t head[12];
    if (std::fread(head, 1, 12, f_) != 12 || std::memcmp(head, "RIFF", 4) != 0 ||
        std::memcmp(head + 8, "WAVE", 4) != 0)
      return Fail(err, "not a WAV file (no RIFF/WAVE header)");
    bool have_fmt = false;
    for (;;) {
      uint8_t ch[8];
      if (std::fread(ch, 1, 8, f_) != 8)
        return Fail(err, have_fmt ? "no sound data in the WAV" : "no format chunk in the WAV");
      const uint32_t size = WavU32(ch + 4);
      if (std::memcmp(ch, "fmt ", 4) == 0) {
        uint8_t b[40];
        const uint32_t take = std::min<uint32_t>(size, uint32_t(sizeof(b)));
        if (std::fread(b, 1, take, f_) != take) return Fail(err, "short format chunk");
        if (size > take && std::fseek(f_, long(size - take), SEEK_CUR) != 0)
          return Fail(err, "short format chunk");
        uint16_t tag = WavU16(b);
        info_.channels = WavU16(b + 2), info_.rate = WavU32(b + 4),
        info_.bits = WavU16(b + 14);
        if (tag == 0xFFFE && size >= 26) tag = WavU16(b + 24);  // WAVE_FORMAT_EXTENSIBLE
        if (tag != 1 && tag != 3)
          return Fail(err, "only PCM / float WAV is supported (format " + std::to_string(tag) + ")");
        info_.is_float = tag == 3;
        have_fmt = true;
      } else if (std::memcmp(ch, "data", 4) == 0) {
        if (!have_fmt) return Fail(err, "data before the format chunk");
        info_.data_bytes = size;
        data_start_ = std::ftell(f_);
        break;
      } else {
        if (std::fseek(f_, long(size + (size & 1)), SEEK_CUR) != 0)
          return Fail(err, "short chunk");
      }
    }
    if (info_.channels < 1 || info_.channels > 8) return Fail(err, "unsupported channel count");
    if (info_.rate < 8000 || info_.rate > 384000) return Fail(err, "unsupported sample rate");
    const bool ok_bits =
        info_.is_float ? info_.bits == 32 : (info_.bits == 8 || info_.bits == 16 || info_.bits == 24 || info_.bits == 32);
    if (!ok_bits) return Fail(err, "unsupported sample size (" + std::to_string(info_.bits) + " bit)");
    if (info_.Frames() == 0) return Fail(err, "the WAV holds no sound");
    return true;
  }

  bool AtEnd() const { return done_ >= info_.Frames(); }

  // Interleaved int16, up to max_frames frames (0 at the end, or on a
  // truncated file — the end either way).
  size_t ReadFrames(std::vector<int16_t>& out, size_t max_frames) {
    if (!f_ || done_ >= info_.Frames()) {
      out.clear();
      return 0;
    }
    const size_t bytes_per = info_.bits / 8, frame = bytes_per * info_.channels;
    const size_t want = size_t(std::min<uint64_t>(max_frames, info_.Frames() - done_));
    std::vector<uint8_t> raw(want * frame);
    if (std::fseek(f_, long(data_start_ + done_ * frame), SEEK_SET) != 0) {
      out.clear();
      return 0;
    }
    const size_t got_bytes = std::fread(raw.data(), 1, raw.size(), f_);
    const size_t got = got_bytes / frame;
    out.resize(got * info_.channels);
    const uint8_t* p = raw.data();
    for (size_t i = 0; i < got * info_.channels; ++i, p += bytes_per) out[i] = Convert(p);
    done_ += got;
    if (got < want) done_ = info_.Frames();  // a truncated file: the end
    return got;
  }

  void Close() {
    if (f_) std::fclose(f_);
    f_ = nullptr;
    info_ = WavInfo{};
    data_start_ = 0;
    done_ = 0;
  }

 private:
  bool Fail(std::string& err, const std::string& why) {
    err = why;
    Close();
    return false;
  }
  int16_t Convert(const uint8_t* p) const {
    switch (info_.bits) {
      case 8: return int16_t((int(p[0]) - 128) << 8);
      case 16: {
        const int16_t v = int16_t(WavU16(p));
        return v;
      }
      case 24: {
        int32_t v = int32_t(p[0]) | (int32_t(p[1]) << 8) | (int32_t(p[2]) << 16);
        if (v & 0x800000) v -= 0x1000000;
        return int16_t(v >> 8);
      }
      case 32: {
        if (info_.is_float) {
          float f = 0;
          std::memcpy(&f, p, 4);
          if (f > 1.0f) f = 1.0f;
          if (f < -1.0f) f = -1.0f;
          return int16_t(f * 32767.0f);
        }
        return int16_t(int32_t(WavU32(p)) >> 16);
      }
    }
    return 0;
  }
  std::FILE* f_ = nullptr;
  WavInfo info_;
  long data_start_ = 0;
  uint64_t done_ = 0;
};

// Strict stem parse: "Play_MUS_<id:4>_<var:2>_<mode:1>_0", the formatted
// event name itself. Anything else is not a staged theme, whatever its
// extension is.
inline bool ParseStagedStem(const std::string& stem, uint32_t& id, uint32_t& var, uint32_t& mode) {
  // "Play_MUS_" (9) + id (4) + "_" + var (2) + "_" + mode (1) + "_0" (2) = 20 chars.
  if (stem.size() != 20 || stem.compare(0, 9, "Play_MUS_") != 0 || stem[13] != '_' ||
      stem[16] != '_' || stem[18] != '_' || stem[19] != '0')
    return false;
  auto digits = [&stem](size_t at, size_t n, uint32_t& out) {
    out = 0;
    for (size_t i = 0; i < n; ++i) {
      const char c = stem[at + i];
      if (c < '0' || c > '9') return false;
      out = out * 10 + uint32_t(c - '0');
    }
    return true;
  };
  return digits(9, 4, id) && digits(14, 2, var) && digits(17, 1, mode);
}

}  // namespace detail

// --- The slot table (assets/launcher/music_slots.txt) ----------------
// A proven row is (music_id, var, mode) with status "proven" — the
// MEMU row, the bank event, the media and the duration all agree.
// Every other status is an explicit refusal: event-only (a real bank
// event with no MEMU row, owner unknown) and unknown-no-event (a
// MEMU row with no Play_MUS_* event at all) never resolve as a theme.
using SlotKey = std::tuple<uint32_t, uint32_t, uint32_t>;  // (id, var, mode)

inline std::map<SlotKey, std::string> g_slots;  // key -> wrestler | theme
inline std::mutex g_slots_mutex;
inline bool g_slots_loaded = false;
inline size_t g_slots_proven = 0;

// Loads the slot table once. Never fails startup: a missing or damaged
// file leaves the allowlist empty, so every theme plays stock.
inline void LoadSlots(const std::filesystem::path& path) {
  std::lock_guard<std::mutex> lock(g_slots_mutex);
  if (g_slots_loaded) return;
  g_slots_loaded = true;
  std::ifstream in(path);
  if (!in) {
    REXLOG_WARN("[wwe2k17][music] no slot table at {} (the launcher installs music_slots.txt from the APK "
                "before PLAY): staged songs stay off",
                path.string());
    return;
  }
  size_t rows = 0, proven = 0, refused = 0;
  std::string line;
  while (std::getline(in, line)) {
    if (line.empty() || line[0] == '#') continue;
    ++rows;
    // Columns: key, music_id, var, mode, char_id, event_hash, media_id,
    // duration_s, status, name | theme (tab-separated; the name may
    // hold spaces, '|' and any UTF-8 the game prints).
    std::vector<std::string> col;
    size_t at = 0;
    for (;;) {
      const size_t tab = line.find('\t', at);
      if (tab == std::string::npos) {
        col.push_back(line.substr(at));
        break;
      }
      col.push_back(line.substr(at, tab - at));
      at = tab + 1;
    }
    if (col.size() < 10) {
      ++refused;
      continue;
    }
    auto num = [](const std::string& s, uint32_t& out) {
      if (s.empty()) return false;
      uint32_t v = 0;
      for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + uint32_t(c - '0');
      }
      out = v;
      return true;
    };
    uint32_t id = 0, var = 0, mode = 0;
    if (!num(col[1], id) || !num(col[2], var) || !num(col[3], mode)) {
      ++refused;
      continue;
    }
    if (col[8] != "proven") {
      ++refused;  // event-only and unknown-no-event: never a theme
      continue;
    }
    if (!g_slots.emplace(SlotKey{id, var, mode}, col[9]).second) ++refused;  // a duplicate triple
    ++proven;
  }
  g_slots_proven = proven;
  REXLOG_INFO("[wwe2k17][music] slot table: {} proven slots ({} rows read, {} refused)", proven, rows, refused);
}

// --- The staged folder -----------------------------------------------
// One staged song per proven triple, claimed only when its WAV header
// parses at index time. Indexed once, at Install — files added while
// the game runs need a restart, like the texture packs.
struct Staged {
  std::filesystem::path file;
  uint32_t staged_id = 0;  // 6001 + ordinal in sorted filename order
};

inline std::map<SlotKey, Staged> g_staged;
inline std::mutex g_staged_mutex;

inline void IndexStaged(const std::filesystem::path& dir) {
  std::lock_guard<std::mutex> lock(g_staged_mutex);
  std::error_code ec;
  if (!std::filesystem::is_directory(dir, ec)) {
    REXLOG_INFO("[wwe2k17][music] no staged music folder at {}: staged songs stay off", dir.string());
    return;
  }
  std::vector<std::filesystem::path> files;
  for (const auto& e : std::filesystem::directory_iterator(dir, ec))
    if (e.is_regular_file(ec)) files.push_back(e.path());
  std::sort(files.begin(), files.end());
  size_t claimed = 0, skipped = 0;
  uint32_t next_id = kStagedBaseId;
  for (const auto& f : files) {
    std::string stem = f.stem().string();
    std::string ext = detail::LowerAscii(f.extension().string());
    uint32_t id = 0, var = 0, mode = 0;
    if (!detail::ParseStagedStem(stem, id, var, mode)) {
      ++skipped;  // not named after a theme: not a staged theme
      continue;
    }
    const SlotKey key{id, var, mode};
    {
      std::lock_guard<std::mutex> slock(g_slots_mutex);
      if (g_slots.find(key) == g_slots.end()) {
        ++skipped;  // an event-only or unknown triple: never anyone's theme
        REXLOG_WARN("[wwe2k17][music] {} is staged for a theme no wrestler owns ({} {} {}): ignored",
                    f.filename().string(), id, var, mode);
        continue;
      }
    }
    if (ext != kStagedSuffix) {
      ++skipped;  // WAV only: the player has no decoder for this format
      REXLOG_WARN("[wwe2k17][music] {} is not a WAV file: the player has no decoder for it, the game's "
                  "theme plays instead",
                  f.filename().string());
      continue;
    }
    detail::WavReader reader;
    std::string err;
    if (!reader.Open(f.string(), err)) {
      ++skipped;  // a bad WAV never claims its slot: the game's theme plays
      REXLOG_WARN("[wwe2k17][music] {} is not a playable WAV ({}): the game's theme plays instead",
                  f.filename().string(), err);
      continue;
    }
    if (!g_staged.emplace(key, Staged{f, next_id}).second) {
      ++skipped;  // a duplicate triple: the first file (sorted) wins
      continue;
    }
    ++claimed;
    ++next_id;
  }
  REXLOG_INFO("[wwe2k17][music] staged: {} song(s) indexed ({} skipped) under {}", claimed, skipped, dir.string());
}

// --- The player ------------------------------------------------------
class Player {
 public:
  // volume: 0..1, read when a song starts.
  explicit Player(std::function<float()> volume) : volume_(std::move(volume)) {}

  // The worker thread is joined here, never detached: the Player is a
  // function-local static (ThePlayer), so its destructor runs on a clean
  // process exit — and destroying the mutex / condition variable under a
  // waiter deadlocks exit on this toolchain (round 61). Joining first
  // makes a clean exit safe; the hard-terminate paths
  // (TerminateProcessNow / std::_Exit) never reach this code at all.
  ~Player() { Shutdown(); }

  int Playing() const { return playing_pub_.load(); }

  // Stops the worker and joins it. Idempotent and safe to call when the
  // worker never started (no song was ever posted) or when no song is
  // playing: then there is no thread to join and this returns at once.
  // Safe to call twice, and safe from the Player's destructor. A Post
  // after Shutdown is dropped, never restarting the worker.
  void Shutdown() {
    {
      std::lock_guard lock(m_);
      if (!started_ || shutdown_called_) return;
      shutdown_called_ = true;
      stop_ = true;
    }
    cv_.notify_all();
    if (worker_.joinable()) worker_.join();
  }

  void Post(int id, std::filesystem::path file) {
    {
      std::lock_guard lock(m_);
      if (shutdown_called_) return;  // exiting: never restart the worker
      if (!started_) {
        started_ = true;
        worker_ = std::thread([this] { Run(); });
      }
      q_.push_back({id, std::move(file)});
    }
    cv_.notify_one();
  }

 private:
  struct Cmd {
    int id = -1;  // < 0: stop
    std::filesystem::path file;
  };

  void Teardown() {
    if (stream_) {
      SDL_DestroyAudioStream(stream_);  // closes its logical device; the game's own stream is untouched
      stream_ = nullptr;
      REXLOG_INFO("[wwe2k17][music] staged theme {} stopped", playing_);
    }
    reader_.Close();
    playing_ = -1;
    playing_pub_ = -1;
  }

  void Start(const Cmd& c) {
    if (!SDL_InitSubSystem(SDL_INIT_AUDIO)) {  // (counted: the game's audio already holds one)
      REXLOG_WARN("[wwe2k17][music] SDL audio could not start ({}): the game's theme stays muted",
                  SDL_GetError());
      return;
    }
    std::string err;
    if (!reader_.Open(c.file.string(), err)) {
      REXLOG_WARN("[wwe2k17][music] could not play {} ({}): the game's theme stays muted", c.file.string(), err);
      return;
    }
    const detail::WavInfo& w = reader_.Info();
    SDL_AudioSpec spec = {};
    spec.format = SDL_AUDIO_S16;
    spec.channels = int(w.channels);
    spec.freq = int(w.rate);
    stream_ = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &spec, nullptr, nullptr);
    if (!stream_) {
      REXLOG_WARN("[wwe2k17][music] could not open an audio stream ({}): the game's theme stays muted",
                  SDL_GetError());
      reader_.Close();
      return;
    }
    SDL_SetAudioStreamGain(stream_, std::clamp(volume_(), 0.0f, 1.0f));
    bytes_per_sec_ = size_t(w.rate) * w.channels * 2;
    flushed_ = false;
    playing_ = c.id;
    playing_pub_ = c.id;
    Feed();  // about a second ahead before the device starts, so it never starts on an empty queue
    SDL_ResumeAudioStreamDevice(stream_);
    REXLOG_INFO("[wwe2k17][music] staged theme {} playing: {} ({} Hz, {} ch, {} s)", c.id, c.file.string(), w.rate,
                w.channels, w.Frames() / (w.rate ? w.rate : 1));
  }

  // Keep about a second queued; at the end of the file flush the stream so the resampler's tail comes out.
  void Feed() {
    const size_t want = bytes_per_sec_;
    while (!flushed_ && size_t(SDL_GetAudioStreamQueued(stream_)) < want) {
      if (reader_.ReadFrames(chunk_, 8192) == 0) {
        SDL_FlushAudioStream(stream_);
        flushed_ = true;
        break;
      }
      if (!SDL_PutAudioStreamData(stream_, chunk_.data(), int(chunk_.size() * sizeof(int16_t)))) {
        REXLOG_WARN("[wwe2k17][music] audio stream write failed ({}): theme {} ends", SDL_GetError(), playing_);
        flushed_ = true;
        break;
      }
    }
  }

  void Run() {
    for (;;) {
      Cmd c;
      bool have = false;
      bool stop = false;
      {
        std::unique_lock lock(m_);
        if (q_.empty() && !stop_) {
          if (stream_)
            cv_.wait_for(lock, std::chrono::milliseconds(25),
                         [this] { return !q_.empty() || stop_; });
          else
            cv_.wait(lock, [this] { return !q_.empty() || stop_; });
        }
        stop = stop_;
        if (!q_.empty()) {
          c = std::move(q_.front());
          q_.pop_front();
          have = true;
        }
      }
      if (stop) {
        // A queued Play never starts at exit, and a playing song stops
        // here, on the worker — then the thread returns and the join in
        // Shutdown completes. The queue is left as-is: the process is
        // exiting and nothing consumes it again.
        Teardown();
        return;
      }
      if (have) {
        Teardown();
        if (c.id >= 0) Start(c);
        continue;
      }
      if (!stream_) continue;
      Feed();
      if (flushed_ && SDL_GetAudioStreamQueued(stream_) == 0 && SDL_GetAudioStreamAvailable(stream_) == 0) {
        REXLOG_INFO("[wwe2k17][music] staged theme {} finished", playing_);
        SDL_DestroyAudioStream(stream_);
        stream_ = nullptr;
        reader_.Close();
        playing_ = -1;
        playing_pub_ = -1;
      }
    }
  }

  std::function<float()> volume_;
  std::atomic<int> playing_pub_{-1};
  std::mutex m_;
  std::condition_variable cv_;
  std::deque<Cmd> q_;
  std::thread worker_;  // joined by Shutdown, never detached
  bool started_ = false;
  bool stop_ = false;  // set by Shutdown; the worker exits on it
  bool shutdown_called_ = false;  // Shutdown runs once; Post refuses after it
  // worker-thread state
  SDL_AudioStream* stream_ = nullptr;
  detail::WavReader reader_;
  std::vector<int16_t> chunk_;
  size_t bytes_per_sec_ = 0;
  bool flushed_ = false;
  int playing_ = -1;
};

inline Player& ThePlayer() {
  static Player player([] {
    const int32_t pct = std::clamp(REXCVAR_GET(wwe2k17_music_volume), 0, 100);
    return float(pct) / 100.0f;
  });
  return player;
}

// Stops the player from the outside (the host test, or a future exit
// hook): joins the worker, idempotent, safe when nothing ever played.
// The Player's destructor calls this too, so a clean process exit is
// safe even with no explicit call — see the header comment.
inline void Shutdown() { ThePlayer().Shutdown(); }

// The triple the player is currently playing (or -1), for the
// formatter hook's dedupe: a repeat format of the same theme does
// not restart the song.
inline std::mutex g_current_mutex;
inline SlotKey g_current{0, 0, 0};
inline bool g_current_valid = false;

// --- The trigger (called from the mute hook, game thread) ------------
// A map lookup only — no file I/O here. Returns true when the player
// claims this theme (the caller blanks the game's name); false when
// the game's theme plays untouched.
inline bool OnFormatted(uint32_t id, uint32_t var, uint32_t mode, const std::string& name) {
  if (!REXCVAR_GET(wwe2k17_music_player)) return false;
  const SlotKey key{id, var, mode};
  Staged staged;
  {
    std::lock_guard<std::mutex> lock(g_staged_mutex);
    const auto it = g_staged.find(key);
    if (it == g_staged.end()) {
      // No staged song for this theme — but only the probe says so,
      // once per theme: every entrance would spam it otherwise.
      static std::mutex m;
      static std::string last;
      const std::string k = name;
      std::lock_guard<std::mutex> lk(m);
      if (REXCVAR_GET(wwe2k17_music_probe) && k != last) {
        last = k;
        REXLOG_INFO("[wwe2k17][music] no staged song for '{}' (id {}, var {}, mode {}): the game's theme plays",
                    name, id, var, mode);
      }
      return false;
    }
    staged = it->second;
  }
  {
    std::lock_guard<std::mutex> lock(g_current_mutex);
    if (g_current_valid && g_current == key) return true;  // already playing: blank, do not restart
    g_current = key;
    g_current_valid = true;
  }
  ThePlayer().Post(int(staged.staged_id), staged.file);
  return true;
}

// --- The stop signal --------------------------------------------------
// The stop dispatcher's own branch condition (TU 1.04 PE 0x824952F0,
// flat 0x82487EF0; see the header comment): (r31 - r29) == 0 reaches
// the Stop block, == 100 reaches the Stop_Short block, and both sit
// behind r31 <= 0x000CAC88 with r31 != 0x000CAC88 (the GENERATEMUSIC
// case). A pure function so the unit test calls it directly.
// Residual, stated in the header comment: the dispatcher is entered
// with cr6 already set by its caller, and its head branches on cr6
// to continuations this filter cannot see.
inline bool IsStopCommand(uint32_t r31, uint32_t r29) {
  if (r31 > 0x000CAC88 || r31 == 0x000CAC88) return false;
  const uint32_t delta = r31 - r29;
  return delta == 0 || delta == 100;
}

// Stops the player from the dispatcher hook. The queue push is the
// only thing that happens on the game thread; the worker tears the
// stream down.
inline void PostStop() {
  {
    std::lock_guard<std::mutex> lock(g_current_mutex);
    g_current_valid = false;
  }
  ThePlayer().Post(-1, {});
}

// --- Install ----------------------------------------------------------
// Loads the slot table and indexes the staged folder once. Never
// fails startup: a missing table or folder just leaves the player
// with nothing to play, and every theme plays stock.
inline void Install(const std::filesystem::path& user_data_root) {
  LoadSlots(SlotsPath());
  IndexStaged(user_data_root / "mods" / "music" / "new");
  REXLOG_INFO("[wwe2k17][music] player installed (wwe2k17_music_player={})", REXCVAR_GET(wwe2k17_music_player)
                                                                                  ? "true"
                                                                                  : "false");
}

}  // namespace wwe2k17::music_player

// The stop dispatcher hook: the game posts Play_Stop_Entrance_Music /
// ..._Short through this function (TU 1.04 PE 0x824952F0, flat
// 0x82487EF0; config-listed). The original runs first, always; the
// player only stops when the filter says a stop block ran. The probe
// logs every entry (r31, r29, delta) so the first phone run proves
// or refutes the filter — see the header comment for the cr6 caveat.
REX_EXTERN(__imp__sub_82475E08);

REX_HOOK_RAW(sub_82475E08) {
  using namespace wwe2k17::music_player;
  __imp__sub_82475E08(ctx, base);
  (void)base;
  if (!REXCVAR_GET(wwe2k17_music_player)) return;
  const uint32_t r31 = ctx.r31.u32, r29 = ctx.r29.u32;
  if (REXCVAR_GET(wwe2k17_music_probe)) {
    static std::mutex mutex;
    static std::pair<uint32_t, uint32_t> last{0, 0};
    std::lock_guard<std::mutex> lock(mutex);
    if (last != std::pair<uint32_t, uint32_t>{r31, r29}) {
      last = {r31, r29};
      REXLOG_INFO("[wwe2k17][music] stop dispatcher: r31 0x{:08X} r29 0x{:08X} delta {} (stop when 0 or 100)",
                  r31, r29, r31 - r29);
    }
  }
  if (IsStopCommand(r31, r29)) {
    REXLOG_INFO("[wwe2k17][music] stop event: staged theme stops (r31 0x{:08X})", r31);
    PostStop();
  }
}
