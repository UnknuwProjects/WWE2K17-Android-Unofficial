// Host unit test for the staged entrance-music player (round 61).
//
// What it proves (offline, against the REAL assets/launcher/music_slots.txt):
//   - the slot table loads: 141 proven rows, and the event-only /
//     unknown-no-event rows never resolve as anyone's theme;
//   - the staged folder indexes only valid WAVs for proven triples,
//     with staged ids 6001+ in sorted filename order;
//   - OnFormatted claims exactly the staged triples (and nothing else),
//     the mute hook blanks the name only for a claimed theme, and the
//     stop-dispatcher filter matches the dispatcher's own branch
//     conditions (IsStopCommand, read from the TU image);
//   - the WAV reader accepts the formats it claims (PCM 8/16/24/32-bit
//     int, 32-bit float, WAVE_FORMAT_EXTENSIBLE) and refuses the rest;
//   - shutdown (round 62): Shutdown joins the worker (idempotent, safe
//     when idle, safe twice, a Post after it never restarts the worker),
//     and main returns normally — the run itself is the proof, since
//     the old detached-worker shape hung on return (see the end of
//     main).
// What it cannot prove: real playback — the stub SDL3 below reports
// success and an empty queue, so the worker feeds a song straight
// through to its end. The phone run (an entrance with a staged file)
// is the playback proof.
//
// Build + run (from the staging root, no SDK needed — the stub rex /
// SDL3 headers model the macros and APIs exactly as the repo uses them).
// Compile: g++ -std=c++23 -Wall -Wextra -I tools/test_stubs -I src
//          tools/test_music_player.cpp -o /tmp/test_music_player
// Run:     /tmp/test_music_player .

#include "music_player.h"
#include "music_mute.h"

#include <rex/runtime.h>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <thread>
#include <vector>

namespace fs = std::filesystem;
using namespace wwe2k17::music_player;

// The two originals the hooks call through: no-ops on the host.
extern "C" void __imp__sub_829740B8(rex::PPCContext&, uint64_t) {}
extern "C" void __imp__sub_82475E08(rex::PPCContext&, uint64_t) {}

static int g_checks = 0, g_failures = 0;
#define PROGRESS(msg) \
  do { \
    std::fprintf(stderr, "progress: %s\n", msg); \
    std::fflush(stderr); \
  } while (0)
#define CHECK(cond)                                                                            \
  do {                                                                                         \
    ++g_checks;                                                                                \
    if (!(cond)) {                                                                             \
      ++g_failures;                                                                            \
      std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);                      \
    }                                                                                          \
  } while (0)

// --- WAV fixtures -------------------------------------------------------
static void PutU16(std::vector<uint8_t>& v, uint16_t x) {
  v.push_back(uint8_t(x & 0xFF));
  v.push_back(uint8_t(x >> 8));
}
static void PutU32(std::vector<uint8_t>& v, uint32_t x) {
  v.push_back(uint8_t(x & 0xFF));
  v.push_back(uint8_t(x >> 8));
  v.push_back(uint8_t(x >> 16));
  v.push_back(uint8_t(x >> 24));
}

// A minimal WAV: RIFF + fmt + data. tag 1 = PCM, 3 = float, 0xFFFE =
// WAVE_FORMAT_EXTENSIBLE (subtag 1 = PCM, 3 = float).
static std::vector<uint8_t> MakeWav(uint16_t tag, uint16_t channels, uint32_t rate, uint16_t bits,
                                    const std::vector<uint8_t>& samples, uint16_t subtag = 1) {
  std::vector<uint8_t> v;
  const uint16_t bytes = bits / 8, block = channels * bytes;
  const uint32_t byte_rate = rate * block;
  const bool ext = tag == 0xFFFE;
  const uint32_t fmt_size = ext ? 40 : 16;
  v.insert(v.end(), {'R', 'I', 'F', 'F'});
  PutU32(v, uint32_t(4 + 8 + fmt_size + 8 + samples.size()));
  v.insert(v.end(), {'W', 'A', 'V', 'E'});
  v.insert(v.end(), {'f', 'm', 't', ' '});
  PutU32(v, fmt_size);
  PutU16(v, tag);
  PutU16(v, channels);
  PutU32(v, rate);
  PutU32(v, byte_rate);
  PutU16(v, block);
  PutU16(v, bits);
  if (ext) {
    PutU16(v, 22);
    PutU16(v, bits);
    PutU32(v, 0);
    PutU16(v, subtag);
    for (int i = 0; i < 14; ++i) v.push_back(0);
  }
  v.insert(v.end(), {'d', 'a', 't', 'a'});
  PutU32(v, uint32_t(samples.size()));
  v.insert(v.end(), samples.begin(), samples.end());
  return v;
}

static std::vector<uint8_t> Samples16(std::initializer_list<int16_t> s) {
  std::vector<uint8_t> v;
  for (int16_t x : s) PutU16(v, uint16_t(x));
  return v;
}
static std::vector<uint8_t> SamplesF32(std::initializer_list<float> s) {
  std::vector<uint8_t> v;
  for (float f : s) {
    uint32_t u = 0;
    std::memcpy(&u, &f, 4);
    PutU32(v, u);
  }
  return v;
}
static void WriteFile(const fs::path& p, const std::vector<uint8_t>& v) {
  std::ofstream out(p, std::ios::binary);
  out.write(reinterpret_cast<const char*>(v.data()), std::streamsize(v.size()));
}

int main(int argc, char** argv) {
  const fs::path staging = argc > 1 ? argv[1] : ".";
  const fs::path root = fs::temp_directory_path() / "wwe2k17_music_player_test";
  std::error_code ec;
  fs::remove_all(root, ec);
  const fs::path cache = root / "cache", user = root / "user";
  const fs::path staged_dir = user / "mods" / "music" / "new";
  fs::create_directories(staged_dir);
  fs::create_directories(cache);
  // The real slot table, as the launcher installs it.
  fs::copy_file(staging / "assets" / "launcher" / "music_slots.txt", cache / "music_slots.txt");

  // --- the staged folder (one file per case) ---------------------------
  const std::vector<uint8_t> wav_16 = MakeWav(1, 2, 44100, 16, Samples16({0x4000, -0x4000}));
  WriteFile(staged_dir / "Play_MUS_0343_00_0_0.wav", wav_16);          // BROCK LESNAR, proven
  WriteFile(staged_dir / "Play_MUS_0409_00_0_0.wav",                   // STING '99, proven, 8-bit mono
            MakeWav(1, 1, 22050, 8, {0x80, 0xFF, 0x00}));
  WriteFile(staged_dir / "Play_MUS_0576_09_0_0.wav",                   // FINN BALOR var 9, proven, float
            MakeWav(3, 2, 48000, 32, SamplesF32({0.5f, -0.5f})));
  WriteFile(staged_dir / "Play_MUS_0343_00_0_0.mp3", {'I', 'D', '3'});  // same triple, not a WAV
  WriteFile(staged_dir / "Play_MUS_0100_00_0_0.wav", {'R', 'I', 'F', 'X'});  // proven, bad WAV
  WriteFile(staged_dir / "Play_MUS_0107_01_0_0.wav", wav_16);          // event-only: never a theme
  WriteFile(staged_dir / "Play_MUS_9001_00_0_0.wav", wav_16);          // unknown-no-event: never a theme
  WriteFile(staged_dir / "BROCK.wav", wav_16);                         // wrong stem: ignored

  rex::Runtime::set_test_roots(cache, user);
  wwe2k17_music_player = false;
  PROGRESS("installing");
  Install(user);
  PROGRESS("installed");

  // --- the slot table ----------------------------------------------------
  CHECK(g_slots_proven == 141);
  CHECK(g_slots.count(SlotKey{343, 0, 0}) == 1);
  CHECK(g_slots.count(SlotKey{409, 0, 0}) == 1);
  CHECK(g_slots.count(SlotKey{576, 9, 0}) == 1);
  CHECK(g_slots.count(SlotKey{107, 1, 0}) == 0);   // event-only: not in the allowlist
  CHECK(g_slots.count(SlotKey{9001, 0, 0}) == 0);  // unknown-no-event: not in the allowlist

  // --- the staged index --------------------------------------------------
  CHECK(g_staged.size() == 3);
  CHECK(g_staged.count(SlotKey{343, 0, 0}) == 1);
  CHECK(g_staged.count(SlotKey{409, 0, 0}) == 1);
  CHECK(g_staged.count(SlotKey{576, 9, 0}) == 1);
  CHECK(g_staged.count(SlotKey{100, 0, 0}) == 0);  // a bad WAV never claims its slot
  CHECK(g_staged.count(SlotKey{107, 1, 0}) == 0);  // event-only never claims, even with a file
  CHECK(g_staged.count(SlotKey{9001, 0, 0}) == 0); // unknown-no-event never claims
  CHECK(g_staged.at(SlotKey{343, 0, 0}).staged_id == 6001);  // sorted filename order
  CHECK(g_staged.at(SlotKey{409, 0, 0}).staged_id == 6002);
  CHECK(g_staged.at(SlotKey{576, 9, 0}).staged_id == 6003);

  // --- the trigger -------------------------------------------------------
  PROGRESS("trigger checks");
  CHECK(!OnFormatted(343, 0, 0, "Play_MUS_0343_00_0_0"));  // player off: nothing claimed
  wwe2k17_music_player = true;
  CHECK(OnFormatted(343, 0, 0, "Play_MUS_0343_00_0_0"));
  CHECK(OnFormatted(409, 0, 0, "Play_MUS_0409_00_0_0"));
  CHECK(OnFormatted(576, 9, 0, "Play_MUS_0576_09_0_0"));
  CHECK(OnFormatted(343, 0, 0, "Play_MUS_0343_00_0_0"));   // repeat: claimed, no restart
  CHECK(!OnFormatted(107, 1, 0, "Play_MUS_0107_01_0_0"));  // event-only: the game theme plays
  CHECK(!OnFormatted(9001, 0, 0, "Play_MUS_9001_00_0_0")); // unknown: the game theme plays
  CHECK(!OnFormatted(100, 0, 0, "Play_MUS_0100_00_0_0"));  // bad WAV: the game theme plays
  CHECK(!OnFormatted(999, 0, 0, "Play_MUS_0999_00_0_0"));  // no file staged: the game theme plays

  // --- the mute hook, end to end ----------------------------------------
  PROGRESS("mute hook checks");
  // A claimed theme is blanked; an unclaimed one is not; a non-music
  // template is never touched.
  auto Format = [](uint32_t obj, uint32_t fmt, uint32_t id, uint32_t var, uint32_t mode) {
    rex::PPCContext ctx;
    ctx.r3.u32 = obj;
    ctx.r4.u32 = fmt;
    ctx.r5.u32 = id;
    ctx.r6.u32 = var;
    ctx.r7.u32 = mode;
    rex_hook_sub_829740B8(ctx, 0);
  };
  constexpr uint32_t kObj = 0x1000, kTpl = 0x82059714;
  auto SetGuestString = [](uint32_t addr, const char* s) {
    char* p = bd::mem::at<char>(addr);
    std::strcpy(p, s);
  };
  auto GuestString = [](uint32_t addr) { return std::string(bd::mem::str(addr)); };
  SetGuestString(kObj + 8, "Play_MUS_0343_00_0_0");
  Format(kObj, kTpl, 343, 0, 0);
  CHECK(GuestString(kObj + 8).empty());  // player on: claimed and blanked
  wwe2k17_music_player = false;
  wwe2k17_music_mute = false;
  SetGuestString(kObj + 8, "Play_MUS_0343_00_0_0");
  Format(kObj, kTpl, 343, 0, 0);
  CHECK(GuestString(kObj + 8) == "Play_MUS_0343_00_0_0");  // all off: untouched
  wwe2k17_music_mute = true;
  SetGuestString(kObj + 8, "Play_MUS_0343_00_0_0");
  Format(kObj, kTpl, 343, 0, 0);
  CHECK(GuestString(kObj + 8).empty());  // mute on, player off: blanked
  wwe2k17_music_mute = false;
  SetGuestString(kObj + 8, "%s");
  Format(kObj, 0x82000000, 0, 0, 0);
  CHECK(GuestString(kObj + 8) == "%s");  // another template: untouched

  // --- the stop filter ---------------------------------------------------
  PROGRESS("stop filter checks");
  // The dispatcher's own branch conditions (TU 1.04 PE 0x824952F0):
  // delta 0 -> Stop, delta 100 -> Stop_Short, behind r31 <= 0xCAC88
  // with r31 != 0xCAC88 (GENERATEMUSIC).
  constexpr uint32_t kStopBase = 0x000CAC88;
  CHECK(IsStopCommand(kStopBase - 100, kStopBase - 100));       // delta 0
  CHECK(IsStopCommand(kStopBase - 100, kStopBase - 200));       // delta 100
  CHECK(!IsStopCommand(kStopBase, kStopBase));                  // GENERATEMUSIC
  CHECK(!IsStopCommand(kStopBase + 1, kStopBase + 1));          // above the range
  CHECK(!IsStopCommand(kStopBase - 1, kStopBase - 2));          // delta 1
  CHECK(!IsStopCommand(kStopBase - 100, kStopBase - 150));      // delta 50

  // --- the dispatcher hook, end to end ----------------------------------
  PROGRESS("dispatcher hook checks");
  wwe2k17_music_player = true;
  CHECK(OnFormatted(343, 0, 0, "Play_MUS_0343_00_0_0"));
  CHECK(g_current_valid);
  auto Dispatch = [](uint32_t r31, uint32_t r29) {
    rex::PPCContext ctx;
    ctx.r31.u32 = r31;
    ctx.r29.u32 = r29;
    rex_hook_sub_82475E08(ctx, 0);
  };
  Dispatch(kStopBase - 100, kStopBase - 100);  // delta 0: the song stops
  CHECK(!g_current_valid);
  CHECK(OnFormatted(343, 0, 0, "Play_MUS_0343_00_0_0"));
  Dispatch(kStopBase - 100, kStopBase - 150);  // delta 50: not a stop
  CHECK(g_current_valid);
  Dispatch(kStopBase, kStopBase);              // GENERATEMUSIC: not a stop
  CHECK(g_current_valid);
  Dispatch(kStopBase + 1, kStopBase + 1);      // above the range: not a stop
  CHECK(g_current_valid);

  // --- the stem parser ---------------------------------------------------
  PROGRESS("stem parser checks");
  uint32_t id = 0, var = 0, mode = 0;
  CHECK(detail::ParseStagedStem("Play_MUS_0343_00_0_0", id, var, mode) && id == 343 && var == 0 &&
        mode == 0);
  CHECK(!detail::ParseStagedStem("Play_MUS_343_0_0_0", id, var, mode));   // not zero-padded
  CHECK(!detail::ParseStagedStem("Play_MUS_0343_00_0_1", id, var, mode)); // wrong suffix
  CHECK(!detail::ParseStagedStem("BROCK", id, var, mode));                 // not a theme name

  // --- the WAV reader ----------------------------------------------------
  PROGRESS("WAV reader checks");
  const fs::path wavs = root / "wavs";
  fs::create_directories(wavs);
  detail::WavReader reader;
  std::string err;
  std::vector<int16_t> frames;
  auto Open = [&](const char* name) {
    reader.Close();
    return reader.Open((wavs / name).string(), err);
  };
  WriteFile(wavs / "pcm16.wav", MakeWav(1, 2, 44100, 16, Samples16({0x4000, -0x4000, 0x7FFF, -0x8000})));
  CHECK(Open("pcm16.wav"));
  CHECK(reader.Info().channels == 2 && reader.Info().rate == 44100 && reader.Info().bits == 16);
  CHECK(reader.Info().Frames() == 2);
  CHECK(reader.ReadFrames(frames, 2) == 2);
  CHECK(frames.size() == 4 && frames[0] == 16384 && frames[1] == -16384 && frames[2] == 32767 &&
        frames[3] == -32768);
  WriteFile(wavs / "pcm8.wav", MakeWav(1, 1, 22050, 8, {0x80, 0xFF, 0x00}));
  CHECK(Open("pcm8.wav"));
  CHECK(reader.Info().Frames() == 3);
  CHECK(reader.ReadFrames(frames, 3) == 3);
  CHECK(frames[0] == 0 && frames[1] == 32512 && frames[2] == -32768);
  WriteFile(wavs / "pcm24.wav",
            MakeWav(1, 2, 48000, 24, {0x00, 0x00, 0x40, 0x00, 0x00, 0xC0}));
  CHECK(Open("pcm24.wav"));
  CHECK(reader.Info().Frames() == 1);
  CHECK(reader.ReadFrames(frames, 1) == 1);
  CHECK(frames[0] == 16384 && frames[1] == -16384);
  WriteFile(wavs / "f32.wav", MakeWav(3, 1, 44100, 32, SamplesF32({0.5f, -0.5f, 2.0f})));
  CHECK(Open("f32.wav"));
  CHECK(reader.Info().Frames() == 3);
  CHECK(reader.ReadFrames(frames, 3) == 3);
  CHECK(frames[0] == 16383 && frames[1] == -16383 && frames[2] == 32767);  // 2.0 clamps
  std::vector<uint8_t> s32;
  auto PutS32 = [&](int32_t x) { PutU32(s32, uint32_t(x)); };
  PutS32(0x40000000);
  PutS32(-0x40000000);
  WriteFile(wavs / "pcm32.wav", MakeWav(1, 1, 44100, 32, s32));
  CHECK(Open("pcm32.wav"));
  CHECK(reader.ReadFrames(frames, 2) == 2);
  CHECK(frames[0] == 16384 && frames[1] == -16384);
  WriteFile(wavs / "ext.wav", MakeWav(0xFFFE, 2, 44100, 16, Samples16({0x4000, -0x4000}), 1));
  CHECK(Open("ext.wav"));  // WAVE_FORMAT_EXTENSIBLE, PCM subformat
  CHECK(reader.Info().channels == 2 && reader.Info().bits == 16 && !reader.Info().is_float);
  WriteFile(wavs / "bad.wav", {'R', 'I', 'F', 'X'});
  CHECK(!Open("bad.wav"));  // not a WAV
  std::vector<uint8_t> trunc = MakeWav(1, 1, 44100, 16, Samples16({1, 2, 3, 4}));
  trunc.resize(trunc.size() - 4);  // the header promises 4 samples, the file holds 2
  WriteFile(wavs / "trunc.wav", trunc);
  CHECK(Open("trunc.wav"));
  CHECK(reader.ReadFrames(frames, 4) == 2);  // plays what is there, then ends

  // --- the worker: a posted song runs to its end without hanging --------
  PROGRESS("worker smoke check");
  // (the stub SDL reports an empty queue, so the short song finishes
  // immediately; the wait only proves the thread does not hang.)
  wwe2k17_music_player = true;
  CHECK(OnFormatted(409, 0, 0, "Play_MUS_0409_00_0_0"));
  std::this_thread::sleep_for(std::chrono::milliseconds(500));
  CHECK(ThePlayer().Playing() == -1);

  // --- shutdown (round 62): the worker joins, main returns normally ----
  PROGRESS("shutdown checks");
  // Shutdown while a song may still be starting: Post, then stop at
  // once — the join is bounded by one feed, whatever the worker is
  // doing, and a queued Play never starts at exit.
  CHECK(OnFormatted(576, 9, 0, "Play_MUS_0576_09_0_0"));
  Shutdown();
  CHECK(ThePlayer().Playing() == -1);
  Shutdown();  // twice: still safe
  CHECK(ThePlayer().Playing() == -1);
  // A Post after Shutdown never restarts the worker: the theme is
  // claimed (the mute hook would blank it) but no song starts. At exit
  // no format happens at all, so the claim-then-drop is harmless.
  CHECK(OnFormatted(343, 0, 0, "Play_MUS_0343_00_0_0"));
  CHECK(ThePlayer().Playing() == -1);
  Shutdown();  // once more, after a dropped Post: still safe

  fs::remove_all(root, ec);
  PROGRESS("done, returning");
  // Round 62: main returns normally now. The player worker used to be a
  // detached thread waiting on the static Player's condition variable,
  // and returning destroyed that cv/mutex under the waiter — which
  // blocks process exit on this toolchain (proven by a minimal repro
  // before the fix: a detached thread in cv.wait on a function-local
  // static hangs exit the same way). Shutdown joins the worker, and
  // the Player's destructor calls it, so returning is safe; if the fix
  // regressed, this run would hang and the timeout calling it would
  // kill it.
  if (g_failures == 0) {
    std::printf("test_music_player: %d checks passed\n", g_checks);
    return 0;
  }
  std::fprintf(stderr, "test_music_player: %d of %d checks FAILED\n", g_failures, g_checks);
  return 1;
}
