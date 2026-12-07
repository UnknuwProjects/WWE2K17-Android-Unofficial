// wwe2k17 - entrance music mute + probe (round 58).
//
// The game builds its entrance-theme Wwise event name from a template,
// "Play_MUS_%04d_%02d_%01d_0", in the music builder (work/2K17-MUSIC-MODS.md
// §2). The builder calls the formatter sub_8299E350 (TU 1.04 PE 0x829AB750,
// flat 0x8299E350) with r3 = the music object, r4 = the template, r5 = the
// music id [obj+4], r6 = the variation [obj+0x58], r7 = the mode [obj+0x5c];
// the formatted name lands at [obj+8] and is posted from there. The
// formatter is a plain sprintf wrapper (0x80-byte stack buffer, copy at
// most 0x7F to [obj+8]), called from 10 sites — the other 9 pass other
// templates ("%s" among them), so the hook filters on r4.
//
// What is proven and what is not, stated plainly:
// - Proven from the TU image (tools/match_music_tu_2k17.py verify 15/15):
//   the template string at 0x82059714 (its ONLY lis+use site in the whole
//   image is the builder continuation 0x829A79E0, loading r4 for the
//   formatter call at 0x829A79E8 with id/var/mode from [obj+4]/[obj+0x58]/
//   [obj+0x5c]); the formatter at TU PE 0x829AB750 with 10 direct bl
//   callers; the poster sub_82955478 with exactly 2 callers, both in the
//   builder. The template address is a .rdata address (shift 0), so its PE
//   VA is also its flat VA — and, being a guest address as encoded in
//   guest instructions, it is the VA the hook compares against at runtime
//   (round 57 §6).
// - Proven from the banks (tools/sweep_music_events_2k17.py, 233 hits):
//   the template names real events — 218 in the music bank 0xe85dda21 —
//   and the game posts names with no bank event harmlessly
//   (Play_Stop_Entrance_Music has no event in any of the 12 packages, yet
//   the game posts it). Blanking [obj+8] therefore posts the hash of the
//   empty string, which matches no event: silence, not a crash.
// - NOT proven: that the formatter's body seals. It is INTERIOR +0x50
//   into flat entry 0x8299E300 (size 0x60), not in a gap — but its body
//   [0x829AB750, 0x829AB7D4) crosses the entry's end (entry ends +0x60).
//   Interior entries seal at link time when their bodies fit the entry;
//   this spanning shape is
//   unproven until the first codegen run. If the link fails on
//   __imp__sub_8299E350, that shape is the first suspect.
//
// Behaviour: the hook always calls the original first, so the other 9
// formatter call sites behave exactly as today. It reads the formatted
// name only when r4 is the music template. --wwe2k17_music_probe logs
// each music event with its id/variation/mode triple (the slot-map data
// the next round needs), deduplicated on consecutive repeats like the
// probe. --wwe2k17_music_mute blanks [obj+8] (one NUL at the first
// byte, the game's own "do not play" path) so the theme never posts.
// Round 61: the staged-music player (src/music_player.h) claims a
// theme the same way — OnFormatted() returns true when a staged WAV is
// indexed for the triple, and the name is blanked for it too, so the
// staged file replaces the game's theme instead of doubling it.
// Nothing else about the game's audio changes: the "Play_<name>" poster
// calls and the stop events are untouched, and the mute covers only
// Play_MUS_* names.
//
// No Install() is needed: the hook registers at load through
// REX_HOOK_RAW, and the cvars gate it. The only wiring is the #include
// in src/wwe2k17_app.h next to video_redirect.h.
//
// Include from exactly one .cpp (src/main.cpp, via src/wwe2k17_app.h):
// the REX_HOOK_RAW line below registers the hook once.

#pragma once

#include <rex/cvar.h>
#include <rex/hook.h>
#include <rex/logging.h>
#include <rex/ppc.h>

#include "music_player.h"  // round 61: the staged-music player claims a theme here (OnFormatted)

#include "reblue/core/memory_helpers.h"

#include <cstdint>
#include <mutex>
#include <string>

REXCVAR_DEFINE_BOOL(wwe2k17_music_mute, false, "WWE2K17",
                    "Entrance music mute (src/music_mute.h): when on, the music event name the builder formats "
                    "from the Play_MUS_%04d_%02d_%01d_0 template is blanked before it is posted, so no entrance "
                    "theme plays. Off by default: the mute is for staged replacement music (the host player is a "
                    "later round), and the game's own themes play normally until then.");
REXCVAR_DEFINE_BOOL(wwe2k17_music_probe, false, "WWE2K17",
                    "Music event probe (src/music_mute.h): log every Play_MUS_* event name the builder formats, "
                    "with its music id / variation / mode triple. Off by default.");

namespace wwe2k17::music_mute {

// The Play_MUS_%04d_%02d_%01d_0 template, TU 1.04 PE VA (.rdata: shift 0,
// so this is also the flat VA, and the guest VA the hook compares at runtime).
inline constexpr uint32_t kMusicTemplate = 0x82059714;
// The formatted name lands at [object+8] (formatter: addi r3, r31, 8, copy at most 0x7F).
inline constexpr uint32_t kNameOffset = 8;

}  // namespace wwe2k17::music_mute

REX_EXTERN(__imp__sub_8299E350);

REX_HOOK_RAW(sub_8299E350) {
  using namespace wwe2k17::music_mute;
  const uint32_t obj = ctx.r3.u32;
  const uint32_t fmt = ctx.r4.u32;
  // Captured before the original call: the formatter may clobber them, and the probe logs the triple.
  const uint32_t id = ctx.r5.u32, var = ctx.r6.u32, mode = ctx.r7.u32;
  __imp__sub_8299E350(ctx, base);
  (void)base;  // the hook reads through bd::mem::str / bd::mem::at, not the raw base pointer.
  if (!obj || fmt != kMusicTemplate) return;  // any other template: behave exactly as today.
  // Copy the name first: muting blanks the guest string below, and the logs below must print
  // the name that was formatted, not the empty string left behind.
  const std::string name = bd::mem::str(obj + kNameOffset);
  const bool probe = REXCVAR_GET(wwe2k17_music_probe);
  const bool mute = REXCVAR_GET(wwe2k17_music_mute);
  // The staged-music player (src/music_player.h, round 61): when it
  // claims this theme — a staged WAV is indexed for the triple — it
  // plays the file, and this hook blanks the game's name for it,
  // exactly as the mute does. A miss leaves the game's theme alone.
  // Computed before the early return: claiming posts the play command.
  const bool player_claims = wwe2k17::music_player::OnFormatted(id, var, mode, name);
  if (!probe && !mute && !player_claims) return;
  if (player_claims || mute) {
    // Blank the name where the builder left it, on EVERY format: the formatter rewrites [obj+8]
    // each call, so skipping a repeat would let the theme play on its second build. The poster
    // then posts the hash of the empty string, which matches no Wwise event (the stop events
    // prove an unmatched post is harmless).
    char* p = bd::mem::at<char>(obj + kNameOffset);
    if (p) *p = '\0';
  }
  // Logging only is deduplicated: the builder can run again for the same theme, and the logs zip
  // is how the next round reads the slot map — repeats of the same triple add nothing.
  static std::mutex mutex;
  static std::string last;
  const std::string key =
      name + "|" + std::to_string(id) + "|" + std::to_string(var) + "|" + std::to_string(mode);
  {
    std::lock_guard<std::mutex> lock(mutex);
    if (key == last) return;
    last = key;
  }
  if (probe) {
    REXLOG_INFO("[wwe2k17][music] event '{}' (id {}, var {}, mode {})", name, id, var, mode);
  }
  if (mute) {
    REXLOG_INFO("[wwe2k17][music] muted '{}' (id {}, var {}, mode {})", name, id, var, mode);
  }
  if (player_claims && probe) {
    REXLOG_INFO("[wwe2k17][music] replaced '{}' (id {}, var {}, mode {})", name, id, var, mode);
  }
}
