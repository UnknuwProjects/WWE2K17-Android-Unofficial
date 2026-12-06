// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// wwe2k17 - widescreen Hor+ verdict and menu stretch (round 28).
//
// Written new for this game's renderer (re:Blue): on a phone wider than
// 16:9, a match renders full width
// with a wider view (Hor+: more on the sides, same height, no stretch)
// while menus stretch to fill the window instead of keeping black bars.
// That is the player's own choice (menu FULL WITH STRETCH, match
// Hor+), applied here.
//
// How the two halves split across the code:
//
//   Menu stretch (this file + gpu/present.cpp): the verdict below runs
//   once per presented frame and sets Video::PresentFill. The present
//   pass stretches the 16:9 frame to the window on menu frames and fits
//   it on match frames. The flag defaults to off, so until the verdict
//   is armed the picture is exactly today's (16:9 with bars under Auto).
//
//   Match Hor+ (NOT in this file yet): the match needs the guest's own
//   cameras to see wider, and re:Blue never touches the guest's
//   projection: the scene surfaces are the game's 1280x720, the
//   backbuffer follows the fit rect, and Settings::FOVTanScale has no
//   caller. Widening the fit rect alone would stretch the picture, not
//   widen the view. The camera hook (bdCameraInit or the projection
//   constant upload) and the crowd screen-test hooks are XBE work.
//   Nothing here pretends they exist.
//
// The verdict itself: the in-game sequence word (seq 9) is polled
// every frame, because polling every 15th frame
// snapped the picture from bars to full width a quarter second into a
// match. This verdict polls every frame too, for the same reason: one
// checked guest-word read per present, and it only writes the flag
// when the answer changes.
//
// The verdict is UNARMED until the 2K17 mode word is found: kVerdictArmed
// is false, so OnPresent reads no guest memory at all and the game
// behaves exactly as before. Flip it to true only with the address and
// the in-game value, both proven on the device (a wrong address fails
// safe to "fit", never to a stretched match, because the read falls
// back to the in-game value). The search is work/2K17-WIDESCREEN.md
// "Finding the mode word".
//
// Only Auto fills: the fixed ratios are the player's explicit choice,
// Stretch already fills the window on its own, and a screen no wider
// than 16:9 has no bars to remove (stretching there would distort a
// taller picture vertically, which has no 2K17 equivalent yet).
#pragma once

#include <atomic>
#include <cstdint>

#include <rex/cvar.h>
#include <rex/logging.h>

#include "core/memory_helpers.h"  // bd::mem::try_load: checked guest read
#include "gpu/device.h"           // bd::gpu::Video::SetPresentFill
#include "gpu/settings.h"         // bd::gpu::AspectMode, Settings::AspectRatio

namespace wwe2k17::widescreen {

// The guest word that says the game is in a match. NOT FOUND YET: the
// verdict stays unarmed (kVerdictArmed false) until the address and the
// in-game value are both proven on the device. See
// work/2K17-WIDESCREEN.md "Finding the mode word".
inline constexpr u32 kModeAddress = 0;  // TODO: the 2K17 mode word
inline constexpr u32 kModeInGame = 0;   // TODO: its in-match value
inline constexpr bool kVerdictArmed = false;

// True while the present pass stretches the frame (menu frames under
// Auto on a wider-than-16:9 window). Read by the present pass through
// Video::PresentFill; this is the same value, for logging and tests.
inline std::atomic<bool> g_fill_now{false};
inline bool FillNow() { return g_fill_now.load(std::memory_order_relaxed); }

// The centered 16:9 box inside a w x h picture: full height and the
// game's width on a wider picture, full width and the game's height on
// a taller one, the whole picture at 16:9. Pure, so the future
// menu-touch mapping and any HUD hit test can share it.
//
// Touch today needs no mapping: the pad buttons are Android views in
// screen space and the ImGui panel and overlay are window-space, so
// none of them moves with the frame. But any mapping that turns a
// screen pixel into a game coordinate (a menu-touch system, like
// PixelToUi) MUST go through this box, never the full window:
// in fill mode the game's 16:9 menu lives in this box and the pixels
// outside it are stretched frame, not game.
inline void CenterBox16x9(u32 w, u32 h, u32& x, u32& y, u32& box_w,
                          u32& box_h) {
  x = 0;
  y = 0;
  box_w = w;
  box_h = h;
  if (!w || !h) return;
  // Wider than 16:9: pillarbox. Narrower: letterbox. Integer compare,
  // so a 16:9 window is the whole picture exactly.
  if (u64(w) * 9u > u64(h) * 16u) {
    box_w = u32((u64(h) * 16u + 8u) / 9u);
    x = (w - box_w) / 2;
  } else if (u64(w) * 9u < u64(h) * 16u) {
    box_h = u32((u64(w) * 9u + 8u) / 16u);
    y = (h - box_h) / 2;
  }
}

// Once per presented frame, from Wwe2k17OnGuestPresent
// (src/native/wwe2k17_native_stubs.cpp: the native Swap hook funnels
// through SvrOnFrame there). One checked guest-word read; the flag is
// written only when the answer changes.
inline void OnPresent() {
  // The verdict is unarmed: read nothing, keep the picture as today.
  // (Logged once, so the phone log shows the stretch is off by design
  // rather than by a silent failure.)
  static bool s_unarmed_logged = false;
  if (!kVerdictArmed) {
    if (!s_unarmed_logged) {
      s_unarmed_logged = true;
      REXLOG_INFO("[widescreen] verdict unarmed (no 2K17 mode word yet): "
                  "menus keep their 16:9 bars under Auto");
    }
    return;
  }
  // Only Auto fills, and only on a window wider than 16:9. Anything
  // else leaves the flag off (a live aspect change away from Auto
  // clears a fill set earlier).
  const bool fill_mode =
      static_cast<bd::gpu::AspectMode>(
          bd::gpu::Settings::Get().AspectRatio()) == bd::gpu::AspectMode::Auto;
  const u32 swap_w = bd::gpu::Video::OutputWidth();
  const u32 swap_h = bd::gpu::Video::OutputHeight();
  const bool wider = swap_w && swap_h && u64(swap_w) * 9u > u64(swap_h) * 16u;
  if (!fill_mode || !wider) {
    if (g_fill_now.exchange(false, std::memory_order_relaxed)) {
      bd::gpu::Video::SetPresentFill(false);
      REXLOG_INFO("[widescreen] fill off (aspect is not Auto, or the "
                  "window is not wider than 16:9)");
    }
    return;
  }
  // A failed read falls back to the in-game value, so a stale address
  // fails safe to "fit" (bars) and never stretches a match.
  const u32 mode =
      bd::mem::try_load<u32>(kModeAddress, kModeInGame);
  const bool in_game = mode == kModeInGame;
  const bool fill = !in_game;  // menus stretch, matches fit (Hor+ later)
  if (fill == g_fill_now.load(std::memory_order_relaxed)) return;
  g_fill_now.store(fill, std::memory_order_relaxed);
  bd::gpu::Video::SetPresentFill(fill);
  REXLOG_INFO("[widescreen] {}", fill ? "menu: stretching the 16:9 frame to "
                                        "fill the window"
                                      : "match: fitting the frame");
}

}  // namespace wwe2k17::widescreen
