// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the graphics presets and the FPS lock.
//
// Pure (no includes beyond the standard library).
//
// The quality numbers come from the game's own preset bundle
// (src/reblue/gpu/settings.h kPresets), not from another port's tuning:
//   Low    superSampling 1, msaa 0, anisotropy 16, shadow 1024 / 1.0,
//          post Low, reflection Low
//   Medium superSampling 1, msaa 4, anisotropy 16, shadow 4096 / 2.0,
//          post Medium, reflection Medium
//   High   superSampling 2, msaa 4, anisotropy 16, shadow 4096 / 2.0,
//          post High, reflection High
//   Ultra  superSampling 2, msaa 8, anisotropy 16, shadow 8192 / 4.0,
//          post High, reflection High
// The launcher offers LOW / MEDIUM / HIGH (Ultra is the game's own tier,
// not a phone preset: its 8192 shadow map costs real VRAM and fill).
// Anisotropy is 16 in every tier of the game's bundle, so the presets do
// not vary it; the slider can still set it (bd_anisotropy), and the value
// is written as-is.
//
// PRESETS: LOW / MEDIUM / HIGH write the full graphics config at once
// (the sliders then show it; the player can still tweak after, and the
// row shows CUSTOM when the settings no longer match a preset).
//   LOW     the "potato" phone: 480p, no shadows, no depth of field,
//           crowd off, the classic 30 fps scenes, locked to 30 FPS.
//   MEDIUM  the usual look: 720p, all effects on, crowd on, 60 FPS
//           everywhere with the automatic fall back to 30, locked to
//           60 FPS.
//   HIGH    for stronger phones: 1080p, supersampling 2x, all effects on,
//           crowd on, 60 FPS everywhere, locked to 60 FPS.
//
// FPS LOCK: 2K17 has no step-rate cvar, so
// the lock here is a target the game-side lock layer reads (see
// mobile_settings.h): 30 means "hold the classic 30 fps scenes and cap
// matches at 30", 60 means "hold 60". Until that layer is written the
// lock is stored in the settings file and the preset still writes the
// 60 fps cvars it can drive (wwe2k17_60fps, wwe2k17_60fps_auto). A lock
// of 60 with the classic 30 fps scenes keeps those scenes at 30 and
// runs the matches at 60. There is no 120 FPS mode in 2K17: the game has
// no 120 Hz path, so the lock offers 30 and 60 only.
//
// The numbers are starting points, not measurements: the renderer is
// reblue, so the preset values must be re-measured
// on a phone (Mali-G68 MC4 first) before the 1.0.0 release.
#pragma once

namespace mlauncher {

// One preset: every field it writes.
struct Preset {
  const char* name;
  const char* note;
  // The Indonesian name and note, shown when the launcher runs in
  // Indonesian (mobile_main.cpp picks name_id / note_id then).
  const char* name_id;
  const char* note_id;
  int render_height;  // svr_render_scale: 0 = auto, else the draw height
  int super_sampling;  // bd_supersampling
  int msaa;            // bd_msaa
  int anisotropy;      // bd_anisotropy
  int shadow_dimension;  // bd_shadow_dimension
  double shadow_distance;  // bd_shadow_distance
  int post_quality;  // bd_post_quality: 0 Low, 1 Medium, 2 High (game's enum order)
  bool shadows;      // wwe2k17_shadows
  double dof_strength;  // bd_dof_strength (0 = off)
  bool crowd;        // wwe12_crowd (on/off). The density slider
                     // (crowd_density in mobile_settings.h, round 44)
                     // thins the cards instead; presets do not set it.
  bool fps_60;       // wwe2k17_60fps: lift the 30 fps scenes to 60
  bool fps_60_auto;  // wwe2k17_60fps_auto: fall back to 30 when 60 cannot hold
  int fps_lock;      // 0 = off, else 30 / 60 (the lock layer's target)
};

inline constexpr Preset kPresets[] = {
    {"LOW",
     "For weaker phones: the lightest settings, locked to 30 FPS.",
     "RENDAH",
     "Untuk HP yang lebih lemah: pengaturan paling ringan, dikunci 30 FPS.",
     480, 1, 0, 16, 1024, 1.0, 0, false, 0.0, false, false, true, 30},
    {"MEDIUM",
     "The usual look: 720p, all effects on, locked to 60 FPS.",
     "SEDANG",
     "Tampilan biasa: 720p, semua efek menyala, dikunci 60 FPS.",
     720, 1, 4, 16, 4096, 2.0, 1, true, 1.0, true, true, true, 60},
    {"HIGH",
     "For stronger phones: 1080p, supersampling 2x, locked to 60 FPS.",
     "TINGGI",
     "Untuk HP yang lebih kuat: 1080p, supersampling 2x, dikunci 60 FPS.",
     1080, 2, 4, 16, 4096, 2.0, 2, true, 1.0, true, true, true, 60},
};
inline constexpr int kPresetCount =
    int(sizeof(kPresets) / sizeof(kPresets[0]));

// The FPS LOCK choices: 0 = off (the 60 fps cvars decide), else the cap.
inline constexpr int kFpsLockChoices[] = {0, 30, 60};
inline constexpr int kFpsLockCount =
    int(sizeof(kFpsLockChoices) / sizeof(kFpsLockChoices[0]));

// The render heights the slider offers (svr_render_scale takes a height,
// or 0 for auto from the window height).
inline constexpr int kRenderHeights[] = {0, 360, 480, 540, 720, 1080, 1440, 2160, 2880};
inline constexpr int kRenderHeightCount =
    int(sizeof(kRenderHeights) / sizeof(kRenderHeights[0]));

}  // namespace mlauncher
