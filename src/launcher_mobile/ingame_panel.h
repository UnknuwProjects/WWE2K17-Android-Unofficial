// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the settings panel inside the game.
//
// A Dear ImGui dialog on the game's own overlay (the perf overlay /
// check banner pattern: a rex::ui::ImGuiDialog, always installed, its
// OnDraw returns at once while closed). The gear button top right in
// the game opens it (TouchOverlay.java's GearButton, over the touch
// controls); while it is open the touch controls hide, so the touches
// reach the game's surface and ImGui instead of the pad. There is no
// menu-touch system in 2K17, so hiding the Java overlay is the whole mechanism.
//
// The panel reads and writes the same file as the launcher
// (launcher_settings.txt, through mobile_settings.h: the same Load,
// Save, ApplyPreset and MatchingPreset - one source of truth, no
// second key list). Every change is saved at once; the launcher is
// not running while the game runs, so nothing else writes the file.
//
// Two kinds of rows, kept apart:
//
//   APPLIES AT ONCE - the game reads the cvar every present or every
//   draw, so SetFlagByName changes it now: 60 fps + auto + the auto
//   wait, the FPS lock, the HUD mode + meters + pin, anisotropy,
//   crowd + crowd density, the ring shadows, depth of field, vsync.
//
//   APPLIES AFTER RESTART - the game reads the value once at start,
//   or the change needs new resources: the render height (the scale
//   is cached once), MSAA (pipeline and target creation), the shadow
//   size, the aspect ratio (the swap chain and the render targets are
//   made from the size at start), the language, the driver, the touch
//   controls (GameActivity reads them at start). The RESTART button
//   (Android only) leaves the restart_play.txt marker and the
//   launcher plays once on its own when the game quits.
//
// What the panel does NOT offer, on purpose (work/2K17-PANEL.md):
// post quality, supersampling and shadow distance are stored in the
// file and passed on the command line, but the renderer never reads
// them, so a row for one would be a control that does nothing; the
// shadow-map pass (wwe12_shadows) has no launcher key yet. The
// presets still write the stored values, so they take effect if the
// renderer ever reads them.
//
// Registration (one line, in wwe2k17_app.h::OnCreateDialogs, beside
// perf_overlay::Install):
//   wwe2k17::ingame_panel::Install(drawer,
//       [this](std::function<void()> f) {
//         app_context().CallInUIThreadDeferred(std::move(f));
//       });
#pragma once

#include <atomic>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <functional>
#include <string>

#include <rex/cvar.h>
#include <rex/logging/macros.h>
#include <rex/ui/imgui_dialog.h>
#include <rex/ui/imgui_drawer.h>

#include <imgui.h>

#include "mobile_settings.h"
#include "perf_overlay.h"

namespace wwe2k17::ingame_panel {

// The open flag (the gear button toggles it from Java) and the
// restart ask (GameActivity polls it four times a second). Inline
// variables: one instance, shared by the panel and the JNI file.
inline std::atomic<bool> g_panel_open{false};
inline std::atomic<bool> g_restart_requested{false};

inline bool PanelIsOpen() { return g_panel_open.load(std::memory_order_acquire); }
inline void RequestToggle() {
  g_panel_open.store(!g_panel_open.load(std::memory_order_acquire),
                     std::memory_order_release);
}
inline void RequestClose() { g_panel_open.store(false, std::memory_order_release); }
// True once per ask: the poller takes it and the flag clears.
inline bool TakeRestartRequested() {
  return g_restart_requested.exchange(false, std::memory_order_acq_rel);
}

// The settings file: the WWE 2K17 folder (GameActivity sets
// WWE2K17_FILES_DIR before the game starts), the file name on its
// own when the variable is missing (the PC build's folder).
inline std::filesystem::path PanelSettingsPath() {
  if (const char* dir = std::getenv("WWE2K17_FILES_DIR"); dir && *dir)
    return std::filesystem::path(dir) / mlauncher::kSettingsFile;
  return std::filesystem::path(mlauncher::kSettingsFile);
}

// The render scale for a height, the same table as the renderer
// (src/native/svr_resources.cpp SvrRenderScale: 360 is half, 480 is
// two thirds, 540 is three quarters, 720 is 1x, 1080 is 1.5x, anything
// else is (height + 360) / 720, clamped to 1x..4x). The panel shows
// the height the slider picks as a scale and a pixel size.
inline double RenderScaleForHeight(int height) {
  switch (height) {
    case 360: return 0.5;
    case 480: return 2.0 / 3.0;
    case 540: return 0.75;
    case 720: return 1.0;
    case 1080: return 1.5;
    default:
      return std::clamp((height + 360) / 720.0, 1.0, 4.0);
  }
}

class Panel final : public rex::ui::ImGuiDialog {
 public:
  explicit Panel(rex::ui::ImGuiDrawer* drawer) : rex::ui::ImGuiDialog(drawer) {}

 protected:
  void OnDraw(ImGuiIO& io) override {
    const bool open = PanelIsOpen();
    if (open && !was_open_) OnOpened();
    if (!open && was_open_) OnClosed();
    was_open_ = open;
    if (!open) return;
    Draw(io);
  }

 private:
  // The game's own look: black, WWE red, gold, sharp corners, all
  // caps (the launcher's style, work/2K17-LAUNCHER-STYLE.md).
  static constexpr ImVec4 kBlack{0.051f, 0.051f, 0.051f, 1.0f};
  static constexpr ImVec4 kRed{0.796f, 0.004f, 0.0f, 1.0f};
  static constexpr ImVec4 kRedHot{0.90f, 0.10f, 0.05f, 1.0f};
  static constexpr ImVec4 kGold{0.941f, 0.631f, 0.0f, 1.0f};
  static constexpr ImVec4 kFrame{0.13f, 0.13f, 0.13f, 1.0f};
  static constexpr ImVec4 kGrey{0.65f, 0.65f, 0.65f, 1.0f};

  // The panel's own language: every user-visible label goes through
  // this, so the panel follows the LANGUAGE setting (the same rule as
  // the launcher's T()). Proper names are never translated.
  const char* T(const char* en, const char* id) const {
    return mlauncher::UiIndonesian(cur_) ? id : en;
  }

  void OnOpened() {
    cur_ = mlauncher::LoadSettings(PanelSettingsPath());
    SyncIndices();
    confirming_restart_ = false;
    // A direct start without the launcher never passed the cheat flags:
    // re-apply the file's values so the panel and the game agree.
    ApplyLive("wwe2k17_cheat_inf_finisher", cur_.cheat_inf_finisher);
    ApplyLive("wwe2k17_cheat_inf_signature", cur_.cheat_inf_signature);
    REXLOG_INFO("[wwe2k17][panel] settings opened");
  }

  void OnClosed() { confirming_restart_ = false; }

  void Save() {
    if (!mlauncher::SaveSettings(PanelSettingsPath(), cur_))
      REXLOG_WARN("[wwe2k17][panel] could not save %s", mlauncher::kSettingsFile);
  }

  // The slider / combo positions for what the file holds.
  void SyncIndices() {
    height_index_ = 4;  // 720p, the default
    for (int i = 0; i < mlauncher::kRenderHeightCount; ++i)
      if (mlauncher::kRenderHeights[i] == cur_.render_height) height_index_ = i;
    lang_index_ = 0;  // auto
    for (int i = 0; i < mlauncher::kLanguageCount; ++i)
      if (cur_.language == mlauncher::kLanguageCodes[i]) lang_index_ = i;
    fps_lock_index_ = 1;  // 30, the middle choice; fixed below
    for (int i = 0; i < mlauncher::kFpsLockCount; ++i)
      if (mlauncher::kFpsLockChoices[i] == cur_.fps_lock) fps_lock_index_ = i;
  }

  // A live row: set the cvar now (the game reads it every present or
  // every draw) and save the file, so the next start agrees.
  void ApplyLive(const char* name, bool v) {
    if (!rex::cvar::SetFlagByName(name, v ? "true" : "false"))
      REXLOG_WARN("[wwe2k17][panel] cvar %s would not take %s", name, v ? "true" : "false");
  }
  void ApplyLive(const char* name, int v) {
    if (!rex::cvar::SetFlagByName(name, std::to_string(v)))
      REXLOG_WARN("[wwe2k17][panel] cvar %s would not take %d", name, v);
  }

  // Depth of field: the launcher's strength (bd_dof_strength) is a
  // stored value the renderer never reads; the switch the renderer
  // does read is wwe12_dof, a bool. Keep the two in step (on = 1.0,
  // off = 0.0) so the preset matching still sees one value.
  void SetDof(bool on) {
    cur_.dof = on;
    cur_.dof_strength = on ? 1.0 : 0.0;
    ApplyLive("wwe12_dof", on);
    Save();
  }

  // A preset: the live rows of it apply at once, the rest wait for a
  // restart (the button's note says so). The preset's strength maps
  // to the depth-of-field switch.
  void ApplyPresetRow(int i) {
    mlauncher::ApplyPreset(cur_, i);
    cur_.dof = cur_.dof_strength > 0.0;
    ApplyLive("wwe2k17_60fps", cur_.fps_60);
    ApplyLive("wwe2k17_60fps_auto", cur_.fps_60_auto);
    ApplyLive("wwe2k17_android_fps_lock", cur_.fps_lock);
    ApplyLive("bd_anisotropy", cur_.anisotropy);
    ApplyLive("wwe12_crowd", cur_.crowd);
    ApplyLive("wwe2k17_shadows", cur_.shadows);
    ApplyLive("wwe12_dof", cur_.dof);
    SyncIndices();
    Save();
  }

#if defined(__ANDROID__)
  // Leave the marker the launcher reads (its existence is the ask,
  // not the content) and let GameActivity's exit poll take it: the
  // launcher plays once on its own when the game quits.
  void RequestRestart() {
    const std::filesystem::path marker =
        PanelSettingsPath().parent_path() / "restart_play.txt";
    std::ofstream out(marker, std::ios::binary | std::ios::trunc);
    if (!out) {
      REXLOG_WARN("[wwe2k17][panel] could not write restart_play.txt");
      return;
    }
    out << "restart\n";
    g_restart_requested.store(true, std::memory_order_release);
    RequestClose();
  }
#endif

  void SectionLive(const char* title) {
    ImGui::Spacing();
    ImGui::TextColored(kGold, "%s", title);
    ImGui::Separator();
  }
  void SectionRestart(const char* title) {
    ImGui::Spacing();
    ImGui::TextColored(kGrey, "%s", title);
    ImGui::Separator();
  }

  void Draw(ImGuiIO& io) {
    const float w = io.DisplaySize.x * 0.72f;
    const float h = io.DisplaySize.y * 0.84f;
    ImGui::PushStyleVar(ImGuiStyleVar_WindowRounding, 0.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 0.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(16, 12));
    ImGui::PushStyleColor(ImGuiCol_WindowBg, kBlack);
    ImGui::PushStyleColor(ImGuiCol_Button, kRed);
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered, kRedHot);
    ImGui::PushStyleColor(ImGuiCol_Header, kRed);
    ImGui::PushStyleColor(ImGuiCol_TabActive, kRed);
    ImGui::PushStyleColor(ImGuiCol_FrameBg, kFrame);
    ImGui::PushStyleColor(ImGuiCol_CheckMark, kGold);
    ImGui::PushStyleColor(ImGuiCol_SliderGrab, kGold);
    ImGui::SetNextWindowPos(ImVec2(io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f),
                            ImGuiCond_Always, ImVec2(0.5f, 0.5f));
    ImGui::SetNextWindowSize(ImVec2(w, h), ImGuiCond_Always);
    const ImGuiWindowFlags flags = ImGuiWindowFlags_NoDecoration |
                                   ImGuiWindowFlags_NoSavedSettings |
                                   ImGuiWindowFlags_NoFocusOnAppearing |
                                   ImGuiWindowFlags_NoNav | ImGuiWindowFlags_NoMove;
    if (!ImGui::Begin("##wwe2k17_settings", nullptr, flags)) {
      ImGui::End();
      ImGui::PopStyleColor(8);
      ImGui::PopStyleVar(3);
      return;
    }
    ImGui::TextColored(kGold, "%s", T("SETTINGS", "PENGATURAN"));
    ImGui::SameLine();
    ImGui::TextDisabled("BY UNKNUWPROJECTS");
    ImGui::Separator();

    const float footer_h = 52.0f;
    if (ImGui::BeginChild("##wwe2k17_settings_body", ImVec2(0, -footer_h), false)) {
      if (ImGui::BeginTabBar("##wwe2k17_settings_tabs", ImGuiTabBarFlags_None)) {
        if (ImGui::BeginTabItem(T("GRAPHICS", "GRAFIS"))) {
          DrawGraphics();
          ImGui::EndTabItem();
        }
        if (ImGui::BeginTabItem(T("DRIVER", "DRIVER"))) {
          DrawDriver();
          ImGui::EndTabItem();
        }
        if (ImGui::BeginTabItem(T("LANGUAGE", "BAHASA"))) {
          DrawLanguage();
          ImGui::EndTabItem();
        }
        if (ImGui::BeginTabItem(T("CONTROLS", "KONTROL"))) {
          DrawControls();
          ImGui::EndTabItem();
        }
        if (ImGui::BeginTabItem(T("PERFORMANCE", "PERFORMA"))) {
          DrawPerformance();
          ImGui::EndTabItem();
        }
        if (ImGui::BeginTabItem(T("CHEATS", "CHEAT"))) {
          DrawCheats();
          ImGui::EndTabItem();
        }
        ImGui::EndTabBar();
      }
    }
    ImGui::EndChild();

    ImGui::Separator();
    if (ImGui::Button(T("CLOSE", "TUTUP"), ImVec2(140, 40))) RequestClose();
#if defined(__ANDROID__)
    ImGui::SameLine();
    if (confirming_restart_) {
      if (ImGui::Button(T("TAP AGAIN TO RESTART", "KETUK LAGI UNTUK RESTART"), ImVec2(280, 40))) RequestRestart();
    } else {
      if (ImGui::Button(T("RESTART", "RESTART"), ImVec2(140, 40))) confirming_restart_ = true;
    }
    if (confirming_restart_)
      ImGui::TextDisabled("%s", T("The game quits and the launcher plays again.", "Game keluar dan launcher memainkannya lagi."));
#else
    ImGui::SameLine();
    ImGui::TextDisabled("%s", T("Restart the game for the restart rows to take effect.", "Restart game agar baris restart berlaku."));
#endif
    ImGui::End();
    ImGui::PopStyleColor(8);
    ImGui::PopStyleVar(3);
  }

  void DrawGraphics() {
    // The preset: the live rows of it apply at once, the rest wait
    // for a restart. CUSTOM when nothing matches.
    const int matched = mlauncher::MatchingPreset(cur_);
    ImGui::TextDisabled("%s", T("PRESET", "PRESET"));
    for (int i = 0; i < mlauncher::kPresetCount; ++i) {
      if (i) ImGui::SameLine();
      const bool active = matched == i;
      if (active) ImGui::PushStyleColor(ImGuiCol_Button, kRedHot);
      if (ImGui::Button(T(mlauncher::kPresets[i].name, mlauncher::kPresets[i].name_id),
                        ImVec2(110, 36)))
        ApplyPresetRow(i);
      if (active) ImGui::PopStyleColor();
    }
    if (matched < 0) {
      ImGui::SameLine();
      ImGui::TextDisabled("%s", T("CUSTOM", "KUSTOM"));
    }

    SectionLive(T("APPLIES AT ONCE", "BERLAKU LANGSUNG"));
    if (ImGui::Checkbox(T("60 FPS scenes", "Scene 60 FPS"), &cur_.fps_60)) {
      ApplyLive("wwe2k17_60fps", cur_.fps_60);
      Save();
    }
    ImGui::TextDisabled("%s", T("Lifts the scenes the 360 locked to 30 up to 60.", "Menaikkan scene yang di 360 dikunci 30 menjadi 60."));
    if (ImGui::Checkbox(T("Drop to 30 when 60 will not hold", "Turun ke 30 kalau 60 tidak bertahan"), &cur_.fps_60_auto)) {
      ApplyLive("wwe2k17_60fps_auto", cur_.fps_60_auto);
      Save();
    }
    if (cur_.fps_60 && cur_.fps_60_auto) {
      if (ImGui::SliderInt(T("Give up after (ms)", "Menyerah setelah (ms)"), &cur_.fps_60_auto_ms, 100, 10000,
                           "%d ms")) {
        ApplyLive("wwe2k17_60fps_auto_ms", cur_.fps_60_auto_ms);
        Save();
      }
      ImGui::TextDisabled("%s", T("Once a scene gives up 60 it stays at 30 for the rest of the run.", "Sekali scene menyerah 60, ia tetap di 30 sampai game berakhir."));
    }
    {
      const char* kLock[] = {T("Off", "Mati"), "30 FPS", "60 FPS"};
      if (ImGui::Combo(T("FPS lock", "Kunci FPS"), &fps_lock_index_, kLock, mlauncher::kFpsLockCount)) {
        cur_.fps_lock = mlauncher::kFpsLockChoices[fps_lock_index_];
        ApplyLive("wwe2k17_android_fps_lock", cur_.fps_lock);
        Save();
      }
      ImGui::TextDisabled("%s", T("Caps the presented rate; it is not a slowdown.", "Membatasi rate yang ditampilkan; bukan perlambatan."));
    }
    {
      const char* kAniso[] = {T("Off", "Mati"), "2x", "4x", "8x", "16x"};
      static constexpr int kAnisoValues[] = {0, 2, 4, 8, 16};
      int current = 0;
      for (int i = 0; i < 5; ++i)
        if (kAnisoValues[i] == cur_.anisotropy) current = i;
      if (ImGui::Combo(T("Anisotropy", "Anisotropi"), &current, kAniso, 5)) {
        cur_.anisotropy = kAnisoValues[current];
        ApplyLive("bd_anisotropy", cur_.anisotropy);
        Save();
      }
    }
    if (ImGui::Checkbox(T("Crowd", "Penonton"), &cur_.crowd)) {
      ApplyLive("wwe12_crowd", cur_.crowd);
      Save();
    }
    if (cur_.crowd) {
      // Crowd density (round 44): thin the far cards instead of
      // emptying the stands. Live: the renderer reads it per draw.
      // Steps of 10; 100 is today's picture.
      int density = cur_.crowd_density;
      if (ImGui::SliderInt(T("Crowd density", "Kepadatan penonton"), &density, 0, 100, "%d%%")) {
        cur_.crowd_density = (std::clamp(density, 0, 100) + 5) / 10 * 10;
        ApplyLive("wwe12_crowd_density", cur_.crowd_density);
        Save();
      }
      ImGui::TextDisabled("%s", T("Thins the far crowd cards; the front rows stay. 100 draws every card.",
                                  "Mengurangi kartu penonton jauh; baris depan tetap. 100 menggambar semua kartu."));
    }
    if (ImGui::Checkbox(T("Shadows", "Bayangan"), &cur_.shadows)) {
      ApplyLive("wwe2k17_shadows", cur_.shadows);
      Save();
    }
    ImGui::TextDisabled("%s", T("The ring mat shadow pass.", "Pass bayangan mat ring."));
    if (ImGui::Checkbox(T("Depth of field", "Depth of field"), &cur_.dof)) SetDof(cur_.dof);
    ImGui::TextDisabled("%s", T("The background blur in entrances and replays.", "Blur latar saat entrance dan replay."));
    if (ImGui::Checkbox(T("VSync", "VSync"), &cur_.vsync)) {
      ApplyLive("bd_vsync", cur_.vsync);
      Save();
    }

    SectionRestart(T("APPLIES AFTER RESTART", "BERLAKU SETELAH RESTART"));
    {
      // The render height, 2K17's own way: the renderer takes a
      // height (svr_render_scale), not a percent. The slider walks
      // the launcher's heights; the label shows the height, the
      // scale and the pixel size it means.
      const int height = mlauncher::kRenderHeights[height_index_];
      std::string label;
      if (height == 0) {
        label = T("AUTO (the phone's height)", "OTOMATIS (tinggi HP)");
      } else {
        const double scale = RenderScaleForHeight(height);
        const int px = int(std::lround(1280 * scale));
        char buf[64];
        std::snprintf(buf, sizeof(buf), "%dp (%.2fx, %dx%d)", height, scale, px, height);
        label = buf;
      }
      if (ImGui::SliderInt(T("Render height", "Tinggi render"), &height_index_, 0,
                           mlauncher::kRenderHeightCount - 1, label.c_str())) {
        cur_.render_height = mlauncher::kRenderHeights[height_index_];
        Save();
      }
      ImGui::TextDisabled("%s", T("The renderer reads the height once at start.", "Renderer membaca tinggi sekali saat mulai."));
    }
    {
      const char* kMsaa[] = {T("Off", "Mati"), "2x", "4x", "8x"};
      static constexpr int kMsaaValues[] = {0, 2, 4, 8};
      int current = 0;
      for (int i = 0; i < 4; ++i)
        if (kMsaaValues[i] == cur_.msaa) current = i;
      if (ImGui::Combo("MSAA", &current, kMsaa, 4)) {
        cur_.msaa = kMsaaValues[current];
        Save();
      }
    }
    {
      static constexpr const char* kShadow[] = {"1024", "2048", "4096", "8192"};
      static constexpr int kShadowValues[] = {1024, 2048, 4096, 8192};
      int current = 2;  // 4096, the default
      for (int i = 0; i < 4; ++i)
        if (kShadowValues[i] == cur_.shadow_dimension) current = i;
      if (ImGui::Combo(T("Shadow size", "Ukuran bayangan"), &current, kShadow, 4)) {
        cur_.shadow_dimension = kShadowValues[current];
        Save();
      }
    }
    {
      const char* kAspect[] = {"16:9", "4:3", "16:10", "Ultrawide",
                                                "Super ultrawide", T("Auto", "Otomatis"), T("Stretch", "Regang")};
      if (ImGui::Combo(T("Aspect ratio", "Rasio aspek"), &cur_.aspect, kAspect, 7)) Save();
    }
    // Auto on a wider-than-16:9 phone still shows 16:9 with bars:
    // the widescreen verdict is unarmed (no proven mode word yet),
    // so nothing fills the window. See work/2K17-WIDESCREEN.md.
    // Shown only for Auto, and it waits for a restart like the row
    // above it (the swap chain is made at start).
    if (cur_.aspect == 5)  // Auto (mobile_settings.h)
      ImGui::TextDisabled("%s", T("Auto keeps 16:9 with bars on a wider phone for now; the widescreen fill is not ready yet.",
                                  "Otomatis masih memakai 16:9 dengan bar hitam di HP yang lebih lebar; pengisi layar lebarnya belum siap."));
    ImGui::TextDisabled("%s", T("Post quality, supersampling and shadow distance are stored but the renderer does not read them yet, so the panel does not offer them.",
                        "Kualitas post, supersampling dan jarak bayangan tersimpan tapi renderer belum membacanya, jadi panel tidak menawarkannya."));
  }

  void DrawDriver() {
    ImGui::TextDisabled("%s", T("DRIVER", "DRIVER"));
    ImGui::TextWrapped(T("Now running: %s", "Yang berjalan: %s"), wwe2k17::perf_overlay::DriverShortName().c_str());
    ImGui::TextWrapped(T("Chosen: %s", "Dipilih: %s"),
                       cur_.driver.empty() ? T("the phone's driver", "driver bawaan HP") : cur_.driver.c_str());
    ImGui::Spacing();
    if (cur_.driver.empty()) {
      ImGui::TextDisabled("%s", T("Already on the phone's driver.", "Sudah memakai driver bawaan HP."));
    } else {
      if (ImGui::Button(T("USE THE PHONE'S DRIVER", "PAKAI DRIVER HP"), ImVec2(280, 40))) {
        cur_.driver.clear();
        Save();
      }
    }
    ImGui::TextDisabled("%s", T("Driver packs are picked in the launcher (DRIVER). A change needs a restart.", "Paket driver dipilih di launcher (DRIVER). Perubahan butuh restart."));
  }

  void DrawLanguage() {
    ImGui::TextDisabled("%s", T("LANGUAGE", "BAHASA"));
    // The row's own names follow the panel's language, like every
    // other label (kLanguageNamesId is mobile_settings.h's).
    const char* lang_names[mlauncher::kLanguageCount];
    for (int i = 0; i < mlauncher::kLanguageCount; ++i)
      lang_names[i] = cur_.language == "id" ? mlauncher::kLanguageNamesId[i]
                                            : mlauncher::kLanguageNames[i];
    if (ImGui::Combo(T("Language", "Bahasa"), &lang_index_, lang_names,
                     mlauncher::kLanguageCount)) {
      cur_.language = mlauncher::kLanguageCodes[lang_index_];
      Save();
    }
    ImGui::TextDisabled("%s", T("Indonesian is the host's sixth language: the game loads its English table and the launcher's Indonesian payload answers in its place. The other five are the game's own tables.",
                        "Bahasa Indonesia adalah bahasa keenam dari host: game memuat tabel Inggrisnya dan payload Indonesia launcher menjawab menggantikannya. Lima bahasa lainnya adalah tabel bawaan game."));
    ImGui::TextDisabled("%s", T("Takes effect at the next start.", "Berlaku saat mulai berikutnya."));
  }

  void DrawControls() {
    ImGui::TextDisabled("%s", T("TOUCH CONTROLS", "KONTROL SENTUH"));
    const char* kMode[] = {T("Automatic", "Otomatis"), T("Always", "Selalu"), T("Off", "Mati")};
    if (ImGui::Combo(T("Touch controls", "Kontrol sentuh"), &cur_.touch_mode, kMode, 3)) Save();
    ImGui::TextDisabled("%s", T("Automatic hides them while a controller is connected.", "Otomatis menyembunyikannya saat controller tersambung."));
    if (ImGui::SliderInt(T("Size", "Ukuran"), &cur_.touch_size, 50, 150, "%d%%")) Save();
    if (ImGui::SliderInt(T("Opacity", "Opasitas"), &cur_.touch_opacity, 20, 100, "%d%%")) Save();
    if (ImGui::Checkbox(T("Vibrate on press", "Getar saat ditekan"), &cur_.touch_vibrate)) Save();
    ImGui::TextDisabled("%s", T("Takes effect at the next PLAY. The layout itself is edited in the launcher (TOUCH).",
                        "Berlaku saat PLAY berikutnya. Layout-nya sendiri diedit di launcher (SENTUH)."));
  }

  void DrawPerformance() {
    ImGui::TextDisabled("%s", T("PERFORMANCE OVERLAY", "OVERLAY PERFORMA"));
    const char* kMode[] = {T("OFF", "MATI"), T("LIGHT", "RINGAN"), T("VERBOSE", "DETAIL")};
    if (ImGui::Combo(T("Overlay", "Overlay"), &cur_.perf_overlay, kMode, 3)) {
      ApplyLive("wwe2k17_perf_overlay", cur_.perf_overlay);
      Save();
    }
    ImGui::TextDisabled("%s", T("LIGHT is the numbers only; VERBOSE adds the frame-time graph.", "RINGAN hanya angka; DETAIL menambah grafik frame time."));
    auto meter = [&](const char* label, int bit) {
      bool on = (cur_.perf_meters & bit) != 0;
      if (ImGui::Checkbox(label, &on)) {
        cur_.perf_meters =
            on ? (cur_.perf_meters | bit) : (cur_.perf_meters & ~bit);
        ApplyLive("wwe2k17_perf_meters", cur_.perf_meters);
        Save();
      }
    };
    meter("FPS", wwe2k17::perf_overlay::kPerfMeterFps);
    meter("Frame time", wwe2k17::perf_overlay::kPerfMeterFrameMs);
    meter("GPU / driver", wwe2k17::perf_overlay::kPerfMeterGpuDriver);
    meter(T("GPU time", "Waktu GPU"), wwe2k17::perf_overlay::kPerfMeterGpuMs);
    ImGui::TextDisabled("%s", T("GPU time shows -- until the renderer reports it.", "Waktu GPU menampilkan -- sampai renderer melaporkannya."));
    meter("CPU", wwe2k17::perf_overlay::kPerfMeterCpu);
    meter("RAM", wwe2k17::perf_overlay::kPerfMeterRam);
    meter(T("Power", "Daya"), wwe2k17::perf_overlay::kPerfMeterPower);
    meter(T("CPU temperature", "Suhu CPU"), wwe2k17::perf_overlay::kPerfMeterCpuTemp);
    meter(T("Battery temperature", "Suhu baterai"), wwe2k17::perf_overlay::kPerfMeterBatteryTemp);
    if (ImGui::Checkbox(T("Pin the bar (locked: it cannot be touched)", "Sematkan bar (terkunci: tidak bisa disentuh)"),
                        &cur_.perf_pinned)) {
      ApplyLive("wwe2k17_perf_pinned", cur_.perf_pinned ? 1 : 0);
      Save();
    }
    ImGui::TextDisabled("%s", T("Unpinned, drag the bar itself; its place is saved when the drag ends.", "Kalau tidak disematkan, seret barnya sendiri; posisinya disimpan saat seretan selesai."));
  }

  void DrawCheats() {
    ImGui::TextDisabled("%s", T("CHEATS", "CHEAT"));
    // Live, no restart: the momentum tick reads the cvars every frame
    // (src/cheats_tick.h). Only in a match: the tick only fires while
    // the game updates momentum.
    SectionLive(T("APPLIES AT ONCE", "BERLAKU LANGSUNG"));
    if (ImGui::Checkbox(T("Infinite Finisher", "Finisher Tak Terbatas"), &cur_.cheat_inf_finisher)) {
      ApplyLive("wwe2k17_cheat_inf_finisher", cur_.cheat_inf_finisher);
      Save();
    }
    ImGui::TextDisabled("%s", T("Your finisher stock stays full (3), so a finisher is always stored. It still needs its opening in the match.",
                                "Stok finisher kamu tetap penuh (3), jadi finisher selalu tersimpan. Finisher tetap butuh momen yang tepat di pertandingan."));
    if (ImGui::Checkbox(T("Infinite Signature", "Signature Tak Terbatas"), &cur_.cheat_inf_signature)) {
      ApplyLive("wwe2k17_cheat_inf_signature", cur_.cheat_inf_signature);
      Save();
    }
    ImGui::TextDisabled("%s", T("Your momentum meter stays full, so your signature is always ready.",
                                "Meter momentum kamu tetap penuh, jadi signature selalu siap."));
    ImGui::TextDisabled("%s", T("Applies at once — no restart. Only in a match: a win with a cheat on may still count in Universe and career saves.",
                                "Langsung berlaku — tanpa restart. Hanya saat bertanding: kemenangan dengan cheat aktif mungkin tetap tercatat di save Universe dan karier."));
    // The honest limit, in one line: no human-vs-CPU flag was proven
    // (round 59), so until the phone trace names it the CPU's meter
    // fills too. Team matches refuse both cheats (one shared stock and
    // meter per team).
    ImGui::TextDisabled("%s", T("For now the CPU fills too — the human-player filter is not proven yet. Team matches turn both cheats off.",
                                "Untuk sekarang CPU ikut terisi — filter pemain manusia belum terbukti. Laga tim menonaktifkan kedua cheat."));
    ImGui::Spacing();
    ImGui::TextDisabled("%s", T("AUTO REVERSE", "BALIK OTOMATIS"));
    ImGui::TextDisabled("%s", T("Being traced, not a toggle yet: the reversal probe logs each reversal window to the logs zip. Forcing a reversal ships only after the trace proves the path on a phone.",
                                "Sedang dilacak, belum jadi toggle: probe reversal mencatat tiap jendela reversal ke zip log. Memaksa reversal baru dikirim setelah lacakannya terbukti di HP."));
  }

  mlauncher::Settings cur_;
  int height_index_ = 4;    // 720p in kRenderHeights
  int lang_index_ = 0;      // auto in kLanguageCodes
  int fps_lock_index_ = 2;  // 60 in kFpsLockChoices
  bool confirming_restart_ = false;
  bool was_open_ = false;
};

// The app's UI setup (OnCreateDialogs, beside perf_overlay::Install):
// always installed; when closed its OnDraw returns at once.
inline void Install(rex::ui::ImGuiDrawer* drawer,
                    std::function<void(std::function<void()>)> post_ui) {
  if (!drawer || !post_ui) return;
  post_ui([drawer] {
    static Panel* panel = nullptr;  // for the whole run (the drawer outlives the game)
    if (!panel) panel = new Panel(drawer);
  });
}

}  // namespace wwe2k17::ingame_panel

