// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the launcher's settings.
//
// Only cvars proven to exist in 2K17 are stored here (see
// work/2K17-CVAR-MAP.md). Anything else is not a setting until its 2K17
// side is written. The panel items with no 2K17 counterpart (film
// grain, the step-rate lock, the driver-pack flag, the mod cvars) are
// deliberately absent: the panel must not show a control the game cannot
// honour. (The FPS HUD flags used to be on that list; the game side was
// written in round 7, so they are settings now.)
//
// Storage is a plain key=value file (launcher_settings.txt in the files
// folder): no JSON dependency, and the file stays readable by hand.
// GameArgs turns the settings into the --name=value arguments the game
// reads at start (GameActivity appends --user_data_root, --cache_root,
// --wwe2k17_photo_dir and the driver folders itself).
//
// APPLIES AT ONCE vs RESTART: every setting below is read at game start,
// so a change takes effect at the next PLAY. Whether bd_anisotropy is
// re-read live was not checked
// against reblue, so the launcher treats it as restart-required too
// until a device run proves otherwise. Nothing here claims a live apply.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "presets.h"

namespace mlauncher {

namespace fs = std::filesystem;

struct Settings {
  // Graphics (proven cvars; defaults are the game's own: Medium tier of
  // src/reblue/gpu/settings.h kPresets, wwe2k17_60fps true, bd_vsync true,
  // bd_dof_strength 1.0, bd_aspect_ratio Auto).
  int render_height = 720;  // svr_render_scale: 0 = auto, else the draw height
  int super_sampling = 1;   // bd_supersampling
  int msaa = 4;             // bd_msaa
  int anisotropy = 16;      // bd_anisotropy
  int shadow_dimension = 4096;  // bd_shadow_dimension
  double shadow_distance = 2.0;  // bd_shadow_distance
  int post_quality = 1;     // bd_post_quality: 0 Low, 1 Medium, 2 High
  bool shadows = true;      // wwe2k17_shadows
  double dof_strength = 1.0;  // bd_dof_strength (0 = off) - stored and
                              // passed on, but the renderer never reads
                              // it; dof below is the switch it does read
  bool dof = true;            // wwe12_dof: depth of field on/off (the
                              // background blur in entrances and replays).
                              // Kept in step with dof_strength (on = 1.0,
                              // off = 0.0) so the preset matching sees one
                              // value; the in-game panel owns this key.
  bool crowd = true;        // wwe12_crowd (on/off; the density below
                              // thins the cards instead of emptying the stands)
  int crowd_density = 100;  // wwe12_crowd_density: percent of the crowd
                              // cards drawn (0-100, steps of 10); 100 =
                              // every card, as today. The front rows (3D
                              // people) are never thinned.
  int aspect = 5;           // bd_aspect_ratio: 0 16:9, 1 4:3, 2 16:10,
                            // 3 Ultrawide, 4 SuperUltrawide, 5 Auto, 6 Stretch.
                            // Auto is the phone's fill mode: on a window
                            // wider than 16:9 the verdict
                            // (src/native/wwe2k17_widescreen.h) stretches
                            // menu frames to fill it, and matches go Hor+
                            // once the camera hook lands (today they keep
                            // their 16:9 bars). The fixed ratios are the
                            // player's explicit choice and never fill;
                            // Stretch fills with stretch everywhere,
                            // matches included. See work/2K17-WIDESCREEN.md.
  bool vsync = true;        // bd_vsync
  // 60 fps scenes (wwe2k17_60fps / wwe2k17_60fps_auto): lift the scenes
  // the 360 locked to 30 up to 60, falling back to 30 when 60 cannot
  // hold. There is no 120 Hz mode in 2K17.
  bool fps_60 = true;
  bool fps_60_auto = true;
  // How long a scene must miss 60 fps before it gives up and drops to
  // 30 (wwe2k17_60fps_auto_ms, milliseconds). The launcher does not
  // offer it; the in-game panel does.
  int fps_60_auto_ms = 2000;
  // FPS lock (launcher-side target, 0 = off, else 30 / 60): the
  // game-side lock layer (android/wwe2k17_fps_lock.cpp) enforces it
  // from --wwe2k17_android_fps_lock, passed in GameArgs below.
  int fps_lock = 60;
  // The custom Vulkan driver: an installed pack's folder name under
  // DriversDir() (empty = the phone's own driver). The game-side
  // driver layer (android/wwe2k17_android_driver.h) takes the
  // library name from that folder's wwe2k17_driver.json; the
  // arguments are built by DriverArgs() below, not here. No pack is
  // recommended until it is tested against reblue.
  std::string driver;
  // Language (bd_language): "auto", one of the five languages in
  // string_360.pac, or "id" (Indonesian, the host-served sixth
  // language: GameArgs passes --bd_language=en for it, so the game
  // loads its English table, and --wwe2k17_indonesian=true, so the
  // host answers the payload's Indonesian in its place — see
  // src/indonesian_strings.h). TODO: the exact code strings the game
  // accepts were not read from the game (only the five tables were
  // mapped); the first phone run must prove "en" really loads the
  // English table for the Indonesian hook to patch.
  std::string language = "auto";
  // Touch controls: mode 0 = automatic (shown unless a controller is
  // connected), 1 = always, 2 = off (TouchOverlay.MODE_*; the game's
  // activity reads them as EXTRA_TOUCH). Size and opacity in percent;
  // the layout itself lives in touch_layout.txt, edited on the
  // launcher's TOUCH page (TouchEditActivity), not here.
  int touch_mode = 0;
  int touch_size = 100;
  int touch_opacity = 70;
  bool touch_vibrate = false;
  // The performance overlay (FPS HUD, src/perf_overlay.h): 0 off, 1 light
  // (the numbers only), 2 verbose (a plate with the frame-time graph).
  // perf_meters is one bit per meter (the bits are src/perf_overlay.h's
  // kPerfMeter*, mirrored in mobile_main.cpp: the launcher cannot include
  // the game's header); perf_pinned locks the bar where it is; perf_x /
  // perf_y is the bar's top-left in display pixels (-1 = the top-left
  // default). The game writes perf_x / perf_y back when a drag ends.
  int perf_overlay = 0;
  int perf_meters = 511;  // all nine meters on
  bool perf_pinned = true;
  int perf_x = -1;
  int perf_y = -1;
  bool check_updates = true;  // ask GitHub for a newer release at start
  // Cheats (src/cheats_tick.h): the in-game panel's CHEATS tab flips
  // these live through the wwe2k17_cheat_* cvars; GameArgs passes them
  // at start. Both default off. Auto Reverse has no key: it is a probe
  // only in round 59 (wwe2k17_cheat_reverse_probe, cvar only, no
  // toggle), so there is nothing to store for it yet.
  bool cheat_inf_finisher = false;
  bool cheat_inf_signature = false;
};

inline const char* kSettingsFile = "launcher_settings.txt";

// The languages the launcher and the in-game panel offer: the five
// tables in string_360.pac, plus auto, plus "id" (Indonesian, the
// host-served sixth language). Shared so the two cannot drift apart
// (the panel includes this header). The names come in two sets: the
// English names and the Indonesian names, so the language row itself
// follows the launcher's language (kLanguageNamesId is what the row
// shows when the launcher runs in Indonesian).
inline constexpr const char* kLanguageCodes[] = {"auto", "en", "it", "fr", "de", "es", "id"};
inline constexpr const char* kLanguageNames[] = {"Auto",     "English", "Italian", "French",
                                                 "German",   "Spanish", "Indonesian"};
inline constexpr const char* kLanguageNamesId[] = {
    "Otomatis", "Inggris", "Italia", "Prancis", "Jerman", "Spanyol", "Bahasa Indonesia"};
inline constexpr int kLanguageCount =
    int(sizeof(kLanguageCodes) / sizeof(kLanguageCodes[0]));

// True when the launcher's own UI runs in Indonesian (the language
// setting is "id"): every label in the launcher and the in-game panel
// picks its Indonesian version then.
inline bool UiIndonesian(const Settings& s) { return s.language == "id"; }

// The preset the settings match, or -1 for CUSTOM.
inline int MatchingPreset(const Settings& s) {
  for (int i = 0; i < kPresetCount; ++i) {
    const Preset& p = kPresets[i];
    if (s.render_height == p.render_height && s.super_sampling == p.super_sampling &&
        s.msaa == p.msaa && s.anisotropy == p.anisotropy &&
        s.shadow_dimension == p.shadow_dimension &&
        std::fabs(s.shadow_distance - p.shadow_distance) < 0.01 &&
        s.post_quality == p.post_quality && s.shadows == p.shadows &&
        std::fabs(s.dof_strength - p.dof_strength) < 0.01 &&
        s.dof == (p.dof_strength > 0.0) && s.crowd == p.crowd &&
        s.fps_60 == p.fps_60 && s.fps_60_auto == p.fps_60_auto &&
        s.fps_lock == p.fps_lock)
      return i;
  }
  return -1;
}

inline void ApplyPreset(Settings& s, int i) {
  if (i < 0 || i >= kPresetCount) return;
  const Preset& p = kPresets[i];
  s.render_height = p.render_height;
  s.super_sampling = p.super_sampling;
  s.msaa = p.msaa;
  s.anisotropy = p.anisotropy;
  s.shadow_dimension = p.shadow_dimension;
  s.shadow_distance = p.shadow_distance;
  s.post_quality = p.post_quality;
  s.shadows = p.shadows;
  s.dof_strength = p.dof_strength;
  s.dof = p.dof_strength > 0.0;  // the preset's strength is a bool in the game
  s.crowd = p.crowd;
  s.fps_60 = p.fps_60;
  s.fps_60_auto = p.fps_60_auto;
  s.fps_lock = p.fps_lock;
}

inline Settings LoadSettings(const fs::path& p) {
  Settings s;
  std::ifstream in(p);
  if (!in) return s;
  std::string line;
  auto get = [&](const std::string& key, std::string& out) {
    // (a second pass per key: the file is a dozen lines; keep it simple)
    in.clear();
    in.seekg(0);
    while (std::getline(in, line)) {
      const size_t eq = line.find('=');
      if (eq == std::string::npos || line.substr(0, eq) != key) continue;
      out = line.substr(eq + 1);
      return true;
    }
    return false;
  };
  std::string v;
  auto geti = [&](const char* key, int& dst) {
    if (get(key, v)) {
      try {
        dst = std::stoi(v);
      } catch (...) {
      }
    }
  };
  auto getb = [&](const char* key, bool& dst) {
    if (get(key, v)) dst = (v == "1" || v == "true");
  };
  auto getd = [&](const char* key, double& dst) {
    if (get(key, v)) {
      try {
        dst = std::stod(v);
      } catch (...) {
      }
    }
  };
  geti("render_height", s.render_height);
  geti("super_sampling", s.super_sampling);
  geti("msaa", s.msaa);
  geti("anisotropy", s.anisotropy);
  geti("shadow_dimension", s.shadow_dimension);
  getd("shadow_distance", s.shadow_distance);
  geti("post_quality", s.post_quality);
  getb("shadows", s.shadows);
  getd("dof_strength", s.dof_strength);
  if (get("dof", v))
    s.dof = (v == "1" || v == "true");
  else
    s.dof = s.dof_strength > 0.0;  // a file from before the dof key
  getb("crowd", s.crowd);
  geti("crowd_density", s.crowd_density);
  geti("aspect", s.aspect);
  getb("vsync", s.vsync);
  getb("fps_60", s.fps_60);
  getb("fps_60_auto", s.fps_60_auto);
  geti("fps_60_auto_ms", s.fps_60_auto_ms);
  geti("fps_lock", s.fps_lock);
  if (get("driver", v)) s.driver = v;
  if (get("language", v) && !v.empty()) s.language = v;
  geti("touch_mode", s.touch_mode);
  geti("touch_size", s.touch_size);
  geti("touch_opacity", s.touch_opacity);
  getb("touch_vibrate", s.touch_vibrate);
  geti("perf_overlay", s.perf_overlay);
  geti("perf_meters", s.perf_meters);
  getb("perf_pinned", s.perf_pinned);
  geti("perf_x", s.perf_x);
  geti("perf_y", s.perf_y);
  getb("check_updates", s.check_updates);
  getb("cheat_inf_finisher", s.cheat_inf_finisher);
  getb("cheat_inf_signature", s.cheat_inf_signature);
  // Clamp what the UI can write out of range (a hand-edited file).
  s.render_height = std::clamp(s.render_height, 0, 2880);
  s.anisotropy = std::clamp(s.anisotropy, 0, 16);
  s.aspect = std::clamp(s.aspect, 0, 6);
  s.post_quality = std::clamp(s.post_quality, 0, 2);
  s.fps_60_auto_ms = std::clamp(s.fps_60_auto_ms, 100, 10000);
  // Steps of 10; a hand-edited value between
  // steps rounds to the nearest one.
  s.crowd_density = (std::clamp(s.crowd_density, 0, 100) + 5) / 10 * 10;
  s.fps_lock = (s.fps_lock == 0 || s.fps_lock == 30 || s.fps_lock == 60) ? s.fps_lock : 0;
  s.touch_mode = std::clamp(s.touch_mode, 0, 2);
  s.touch_size = std::clamp(s.touch_size, 50, 150);
  s.touch_opacity = std::clamp(s.touch_opacity, 20, 100);
  s.perf_overlay = std::clamp(s.perf_overlay, 0, 2);
  s.perf_meters = std::clamp(s.perf_meters, 0, 511);
  s.perf_x = std::clamp(s.perf_x, -1, 10000);
  s.perf_y = std::clamp(s.perf_y, -1, 10000);
  return s;
}

inline bool SaveSettings(const fs::path& p, const Settings& s) {
  std::ofstream out(p);
  if (!out) return false;
  out << "render_height=" << s.render_height << "\n"
      << "super_sampling=" << s.super_sampling << "\n"
      << "msaa=" << s.msaa << "\n"
      << "anisotropy=" << s.anisotropy << "\n"
      << "shadow_dimension=" << s.shadow_dimension << "\n"
      << "shadow_distance=" << s.shadow_distance << "\n"
      << "post_quality=" << s.post_quality << "\n"
      << "shadows=" << (s.shadows ? 1 : 0) << "\n"
      << "dof_strength=" << s.dof_strength << "\n"
      << "dof=" << (s.dof ? 1 : 0) << "\n"
      << "crowd=" << (s.crowd ? 1 : 0) << "\n"
      << "crowd_density=" << s.crowd_density << "\n"
      << "aspect=" << s.aspect << "\n"
      << "vsync=" << (s.vsync ? 1 : 0) << "\n"
      << "fps_60=" << (s.fps_60 ? 1 : 0) << "\n"
      << "fps_60_auto=" << (s.fps_60_auto ? 1 : 0) << "\n"
      << "fps_60_auto_ms=" << s.fps_60_auto_ms << "\n"
      << "fps_lock=" << s.fps_lock << "\n"
      << "driver=" << s.driver << "\n"
      << "language=" << s.language << "\n"
      << "touch_mode=" << s.touch_mode << "\n"
      << "touch_size=" << s.touch_size << "\n"
      << "touch_opacity=" << s.touch_opacity << "\n"
      << "touch_vibrate=" << (s.touch_vibrate ? 1 : 0) << "\n"
      << "perf_overlay=" << s.perf_overlay << "\n"
      << "perf_meters=" << s.perf_meters << "\n"
      << "perf_pinned=" << (s.perf_pinned ? 1 : 0) << "\n"
      << "perf_x=" << s.perf_x << "\n"
      << "perf_y=" << s.perf_y << "\n"
      << "check_updates=" << (s.check_updates ? 1 : 0) << "\n"
      << "cheat_inf_finisher=" << (s.cheat_inf_finisher ? 1 : 0) << "\n"
      << "cheat_inf_signature=" << (s.cheat_inf_signature ? 1 : 0) << "\n";
  return bool(out);
}

// The game's command line for these settings. GameActivity appends the
// folders (--user_data_root, --cache_root, --wwe2k17_photo_dir) and the
// driver folders itself; the caller adds the "@GAME_FD@" game-file
// argument where the picked game file goes.
inline std::vector<std::string> GameArgs(const Settings& s) {
  std::vector<std::string> args;
  auto boolean = [](const char* name, bool v) {
    return std::string("--") + name + "=" + (v ? "true" : "false");
  };
  args.push_back("--svr_render_scale=" + std::to_string(s.render_height));
  args.push_back("--bd_supersampling=" + std::to_string(s.super_sampling));
  args.push_back("--bd_msaa=" + std::to_string(s.msaa));
  args.push_back("--bd_anisotropy=" + std::to_string(s.anisotropy));
  args.push_back("--bd_shadow_dimension=" + std::to_string(s.shadow_dimension));
  {
    std::ostringstream ss;
    ss << s.shadow_distance;
    args.push_back("--bd_shadow_distance=" + ss.str());
  }
  args.push_back("--bd_post_quality=" + std::to_string(s.post_quality));
  args.push_back(boolean("wwe2k17_shadows", s.shadows));
  {
    std::ostringstream ss;
    ss << s.dof_strength;
    args.push_back("--bd_dof_strength=" + ss.str());
  }
  // The depth-of-field switch the renderer actually reads (wwe12_dof,
  // per draw). bd_dof_strength above is stored but unread; it stays
  // passed on so an old file still loads the same way.
  args.push_back(boolean("wwe12_dof", s.dof));
  args.push_back(boolean("wwe12_crowd", s.crowd));
  // Crowd density (round 44): percent of the crowd cards drawn; the
  // renderer reads it per draw, so the panel can change it live.
  args.push_back("--wwe12_crowd_density=" + std::to_string(s.crowd_density));
  args.push_back("--bd_aspect_ratio=" + std::to_string(s.aspect));
  args.push_back(boolean("bd_vsync", s.vsync));
  args.push_back(boolean("wwe2k17_60fps", s.fps_60));
  args.push_back(boolean("wwe2k17_60fps_auto", s.fps_60_auto));
  args.push_back("--wwe2k17_60fps_auto_ms=" + std::to_string(s.fps_60_auto_ms));
  // The FPS lock target the game-side layer enforces
  // (android/wwe2k17_fps_lock.cpp: 0 = off, 30, 60).
  args.push_back("--wwe2k17_android_fps_lock=" + std::to_string(s.fps_lock));
  // The performance overlay (src/perf_overlay.h: 0 off, 1 light, 2
  // verbose; the per-meter bits; pinned; the bar's position).
  args.push_back("--wwe2k17_perf_overlay=" + std::to_string(s.perf_overlay));
  args.push_back("--wwe2k17_perf_meters=" + std::to_string(s.perf_meters));
  args.push_back(boolean("wwe2k17_perf_pinned", s.perf_pinned));
  args.push_back("--wwe2k17_perf_x=" + std::to_string(s.perf_x));
  args.push_back("--wwe2k17_perf_y=" + std::to_string(s.perf_y));
  // Cheats (src/cheats_tick.h): the toggles the panel flips live.
  // Auto Reverse is probe-only and has no flag here.
  args.push_back(boolean("wwe2k17_cheat_inf_finisher", s.cheat_inf_finisher));
  args.push_back(boolean("wwe2k17_cheat_inf_signature", s.cheat_inf_signature));
  // Indonesian ("id") is not a game language: the game loads its
  // English table for it, and the host answers the payload's
  // Indonesian in place (src/indonesian_strings.h). Every other code
  // passes through as the game's language, and the hook stays off.
  if (s.language == "id") {
    args.push_back("--bd_language=en");
    args.push_back(boolean("wwe2k17_indonesian", true));
  } else {
    args.push_back("--bd_language=" + s.language);
    args.push_back(boolean("wwe2k17_indonesian", false));
  }
  return args;
}

// The custom driver's library name, from the installed pack's
// wwe2k17_driver.json (DriverImport.java writes it). Empty when the
// folder has no info file or names no library: the game then uses the
// phone's driver instead of guessing.
inline std::string DriverLibrary(const fs::path& folder) {
  std::ifstream in(folder / "wwe2k17_driver.json");
  if (!in) return {};
  const std::string json((std::istreambuf_iterator<char>(in)),
                         std::istreambuf_iterator<char>());
  const std::string key = "\"library\"";
  const size_t at = json.find(key);
  if (at == std::string::npos) return {};
  const size_t open = json.find('"', at + key.size());
  if (open == std::string::npos) return {};
  const size_t close = json.find('"', open + 1);
  if (close == std::string::npos) return {};
  std::string name = json.substr(open + 1, close - open - 1);
  // A library name is a plain file name: no path, no funny characters.
  if (name.empty() || name.find('/') != std::string::npos ||
      name.find('\\') != std::string::npos)
    return {};
  return name;
}

// The game's command line for a chosen driver (android/
// wwe2k17_android_driver.h). drivers_dir is platform::DriversDir();
// driver_folder is Settings::driver (empty = the phone's driver);
// trial_path is the trial file the launcher writes before PLAY
// (empty = no trial). GameActivity adds the library folder and the
// writable folder itself.
inline std::vector<std::string> DriverArgs(const fs::path& drivers_dir,
                                           const std::string& driver_folder,
                                           const fs::path& trial_path) {
  // A path as UTF-8 (the same conversion as mobile_platform.h's U8(),
  // kept local so this header stays usable on its own).
  auto u8 = [](const fs::path& p) {
    const std::u8string s = p.u8string();
    return std::string(s.begin(), s.end());
  };
  std::vector<std::string> args;
  if (driver_folder.empty()) return args;
  const std::string library = DriverLibrary(drivers_dir / driver_folder);
  if (library.empty()) return args;  // no info, no guess: phone's driver
  args.push_back("--wwe2k17_android_driver=" + library);
  args.push_back("--wwe2k17_android_driver_dir=" + u8(drivers_dir / driver_folder) + "/");
  if (!trial_path.empty())
    args.push_back("--wwe2k17_android_driver_trial=" + u8(trial_path));
  return args;
}

}  // namespace mlauncher
