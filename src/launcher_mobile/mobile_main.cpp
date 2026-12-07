// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the native launcher (SDL3 + ImGui).
//
// The shell follows the GeneralsZH-Android-Port launcher
// (UnknuwProjects/GeneralsZH-Android-Port, SetupActivity): an app
// bar on top (overline, title, a trailing action), a scrolling
// column of cards, and a five-tab bottom bar — HOME, GRAPHICS,
// TOUCH, MODS, MORE. The look is WWE, not Generals: black
// #0D0D0D, WWE red #CB0100, gold #F0A100, bold condensed ALL CAPS
// labels, sharp corners, red rules instead of white lines — the
// same palette as the sibling port, so the two ports feel like one
// family without sharing a line of art.
//
// The tab bar holds five tabs, so the old eight pages are grouped,
// not cut: GAME FILES is a card on HOME (where Generals puts its
// game-folder card), DLC is a section of MODS, and SAVES plus
// LOGS & UPDATES are cards on MORE (Generals' Tools + Help, merged).
// Every function the old pages had is still here; see
// work/2K17-LAUNCHER-STYLE.md for the full map.
//
// The port's name is on the main screen: "BY UNKNUWPROJECTS" under
// the hero title, and again in the footer and the ABOUT card. The upstream PC port's
// author is credited in README.md and the docs, not in this
// launcher — this launcher was built new for this port.
//
// What this launcher does NOT do yet (marked TODO where it matters):
// - The game-side mod readers: DLC installs from the inbox (that
//   part works), and texture packs are read from the MODS page
//   (round 31), but the game has no music /
//   logo / video / superstar reader yet (see mods.h and
//   work/2K17-MODS.md). The MODS tab says so per category.
// (Round 4 closed the Java gaps: PLAY, update download / install,
// driver download, game alive / kill, quit - the launcher starts
// the game now. Round 5 added the touch overlay and its edit
// screen. Round 6 added the MODS page and the mod pickers. Round 7
// added the FPS HUD controls. Round 8 installs the seed files
// (shader_seed.bin + the two pipeline seeds) from the APK's assets
// into saves/cache/ before PLAY.)
//
// The launcher's App shape: settle-frame drawing, the event model,
// this game's pages, settings and Java contract.
#include <SDL3/SDL.h>
#include <imgui.h>
#include <imgui_impl_sdl3.h>
#include <imgui_impl_sdlrenderer3.h>

#include <algorithm>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "driver_feed.h"
#include "mobile_platform.h"
#include "mobile_settings.h"
#include "mods.h"
#include "seed_files.h"
#include "update_check.h"

#ifndef WWE2K17_LAUNCHER_VERSION
#define WWE2K17_LAUNCHER_VERSION "1.0.0-dev"
#endif

namespace fs = std::filesystem;
using namespace mlauncher;
using namespace mlauncher::platform;

namespace {

const char* kRepo = "UnknuwProjects/WWE2K17-Android-Unofficial";
const char* kGameAddressFile = "game_address.txt";
const char* kRestartMarker = "restart_play.txt";
const char* kDriverTrialFile = "driver_trial";  // written before PLAY with a custom driver; the game deletes it
const char* kBootTrialFile = "boot_trial";  // written before every PLAY; GameActivity deletes it on a clean quit

// --- the look -------------------------------------------------------

void ApplyStyle() {
  ImGuiStyle& s = ImGui::GetStyle();
  s.WindowRounding = 0.0f;
  s.FrameRounding = 0.0f;
  s.GrabRounding = 0.0f;
  s.ScrollbarRounding = 0.0f;
  s.ChildRounding = 0.0f;
  s.PopupRounding = 0.0f;
  s.TabRounding = 0.0f;
  s.WindowBorderSize = 1.0f;
  s.FrameBorderSize = 1.0f;
  s.ItemSpacing = ImVec2(10, 8);
  s.FramePadding = ImVec2(12, 8);
  ImVec4* c = s.Colors;
  const ImVec4 black(0.05f, 0.05f, 0.05f, 1.0f);
  const ImVec4 dark(0.10f, 0.10f, 0.10f, 1.0f);
  const ImVec4 red(0.80f, 0.00f, 0.00f, 1.0f);   // WWE red #CB0100
  const ImVec4 gold(0.94f, 0.63f, 0.00f, 1.0f);  // gold #F0A100
  const ImVec4 white(0.93f, 0.93f, 0.93f, 1.0f);
  const ImVec4 grey(0.55f, 0.55f, 0.55f, 1.0f);
  c[ImGuiCol_WindowBg] = black;
  c[ImGuiCol_ChildBg] = dark;
  c[ImGuiCol_PopupBg] = dark;
  c[ImGuiCol_Border] = ImVec4(0.25f, 0.25f, 0.25f, 1.0f);
  c[ImGuiCol_Text] = white;
  c[ImGuiCol_TextDisabled] = grey;
  c[ImGuiCol_Button] = dark;
  c[ImGuiCol_ButtonHovered] = red;
  c[ImGuiCol_ButtonActive] = ImVec4(0.60f, 0.00f, 0.00f, 1.0f);
  c[ImGuiCol_Header] = red;
  c[ImGuiCol_HeaderHovered] = ImVec4(0.90f, 0.10f, 0.10f, 1.0f);
  c[ImGuiCol_HeaderActive] = ImVec4(0.60f, 0.00f, 0.00f, 1.0f);
  c[ImGuiCol_FrameBg] = ImVec4(0.16f, 0.16f, 0.16f, 1.0f);
  c[ImGuiCol_FrameBgHovered] = ImVec4(0.22f, 0.22f, 0.22f, 1.0f);
  c[ImGuiCol_FrameBgActive] = ImVec4(0.28f, 0.28f, 0.28f, 1.0f);
  c[ImGuiCol_SliderGrab] = gold;
  c[ImGuiCol_SliderGrabActive] = gold;
  c[ImGuiCol_CheckMark] = gold;
  c[ImGuiCol_TitleBg] = black;
  c[ImGuiCol_TitleBgActive] = black;
  c[ImGuiCol_TitleBgCollapsed] = black;
  c[ImGuiCol_ScrollbarBg] = black;
  c[ImGuiCol_ScrollbarGrab] = ImVec4(0.30f, 0.30f, 0.30f, 1.0f);
}

// --- small helpers --------------------------------------------------

std::string ReadFile(const fs::path& p) {
  std::ifstream in(p, std::ios::binary);
  if (!in) return {};
  return std::string(std::istreambuf_iterator<char>(in),
                     std::istreambuf_iterator<char>());
}

bool WriteFile(const fs::path& p, const std::string& s) {
  std::error_code ec;
  fs::create_directories(p.parent_path(), ec);
  std::ofstream out(p, std::ios::binary | std::ios::trunc);
  if (!out) return false;
  out << s;
  return bool(out);
}

std::string HumanSize(long long bytes) {
  if (bytes < 1024) return std::to_string(bytes) + " B";
  if (bytes < 1024 * 1024)
    return std::to_string(bytes / 1024) + " KB";
  return std::to_string(bytes / (1024 * 1024)) + " MB";
}

std::vector<fs::path> ListFiles(const fs::path& dir) {
  std::vector<fs::path> out;
  std::error_code ec;
  if (!fs::is_directory(dir, ec)) return out;
  for (const auto& e : fs::directory_iterator(dir, ec))
    if (e.is_regular_file(ec)) out.push_back(e.path());
  std::sort(out.begin(), out.end());
  return out;
}

// The folders under a directory (installed drivers are folders, not
// files - ListFiles would never see them).
std::vector<fs::path> ListDirs(const fs::path& dir) {
  std::vector<fs::path> out;
  std::error_code ec;
  if (!fs::is_directory(dir, ec)) return out;
  for (const auto& e : fs::directory_iterator(dir, ec))
    if (e.is_directory(ec)) out.push_back(e.path());
  std::sort(out.begin(), out.end());
  return out;
}

// --- the first log lines --------------------------------------------
// A run that dies in SDL_Init / window / renderer / ImGui setup never
// reaches App::Init, so without these there is no file log at all —
// only logcat. Best effort only: a folder that cannot be made or
// written must never stop the launcher from starting, so every step
// here swallows its errors and never throws.

// Where the log goes this early: the files folder, the same one
// App::Init uses (platform::FilesDir() asks LauncherActivity for it
// over JNI; SDL's bindings are set up before SDL_main runs —
// nativeSetupJNI in SDL_android.c — so this works before SDL_Init).
// The game process's WWE2K17_FILES_DIR is next, then the default
// folder (UserFolder.defaultDir(): 0/WWE2K17, the folder that also
// holds game/ with the game data).
fs::path EarlyLogDir() {
  fs::path dir = platform::FilesDir();
  if (!dir.empty()) return dir;
  if (const char* env = std::getenv("WWE2K17_FILES_DIR"); env && *env)
    return fs::path(env);
  return fs::path("/storage/emulated/0/WWE2K17");
}

// Wall-clock time for the entry line, so a reader can tell a fresh
// log from a stale one without trusting the file's date.
std::string EarlyTimestamp() {
  const std::time_t now = std::time(nullptr);
  if (now == static_cast<std::time_t>(-1)) return {};
  const std::tm* tm = std::localtime(&now);
  if (!tm) return {};
  char buf[32];
  if (std::strftime(buf, sizeof(buf), "%Y-%m-%d %H:%M:%S", tm) == 0) return {};
  return buf;
}

// One line to logs/launcher.log (append, flushed at once so a crash
// right after cannot swallow it), plus the same line to logcat through
// SDL_Log (tag SDL/APP): native stderr never reaches logcat in a
// production build, so the file used to be the only witness. Never
// throws, never returns a value to check.
void EarlyLog(const char* fmt, ...) {
  char buf[1024];
  va_list args;
  va_start(args, fmt);
  std::vsnprintf(buf, sizeof(buf), fmt, args);
  va_end(args);
  SDL_Log("launcher: %s", buf);
  const std::string line = std::string(buf) + "\n";
  try {
    std::error_code ec;
    const fs::path dir = EarlyLogDir();
    fs::create_directories(dir / "logs", ec);
    if (ec) return;
    std::ofstream out(dir / "logs" / "launcher.log", std::ios::app);
    if (out) {
      out << line;
      out.flush();
    }
  } catch (...) {
    // A log line is never worth crashing the launcher over.
  }
}

}  // namespace

// --- the app --------------------------------------------------------

class App {
 public:
  // Five tabs, the Generals launcher's count: HOME, GRAPHICS, TOUCH,
  // MODS, MORE. The old pages did not go away, they moved — GAME
  // FILES is a card on HOME, DLC is a section of MODS, SAVES and
  // LOGS & UPDATES are cards on MORE (see work/2K17-LAUNCHER-STYLE.md).
  enum Page { kHome, kGraphics, kTouch, kMods, kMore };

  // The launcher's own language: every user-visible label goes through
  // this, so the launcher follows the LANGUAGE setting (the same rule as
  // the in-game panel's T()). Proper names (WWE 2K17, UnknuwProjects,
  // the game folder) are never translated, and neither are file names.
  const char* T(const char* en, const char* id) const {
    return UiIndonesian(settings_) ? id : en;
  }
  // The files folder's state (UserFolder.java's state(): "unasked",
  // "default", "shared", "moving", "lost") in the launcher's language:
  // the Java side hands back the code, the launcher names it.
  const char* FolderState(const std::string& state) const {
    if (!UiIndonesian(settings_)) return state.c_str();
    if (state == "unasked") return "belum dipilih";
    if (state == "default") return "bawaan";
    if (state == "shared") return "folder pilihan";
    if (state == "moving") return "sedang pindah";
    if (state == "lost") return "hilang";
    return state.c_str();
  }
  // The bottom bar's page names, through T() like every other label.
  const char* PageName(Page page) const {
    switch (page) {
      case Page::kHome: return T("HOME", "BERANDA");
      case Page::kGraphics: return T("GRAPHICS", "GRAFIS");
      case Page::kTouch: return T("TOUCH", "SENTUH");
      case Page::kMods: return T("MODS", "MOD");
      case Page::kMore: return T("MORE", "LAINNYA");
    }
    return "";
  }

  // The game's DLC inbox: the save folder's dlc_inbox. The game
  // installs each pack there once at start (src/wwe2k17_app.h
  // InstallDlcInbox), so the DLC page copies picked packs into this
  // folder, not the launcher's own dlc folder (nothing reads that).
  fs::path DlcInbox() const {
    return user_folder_.saves / "dlc_inbox";
  }

  // The cache folder: the game's --cache_root (saves/cache), where the seed files live.
  fs::path CacheDir() const { return user_folder_.saves / "cache"; }

  // Reads one file from the APK's assets (SDL reads bare names from assets on Android; the
  // base-path fallback is the PC test build's exe folder). Empty = this build has none.
  std::vector<uint8_t> LoadAsset(const char* name) {
    size_t n = 0;
    void* bytes = SDL_LoadFile(name, &n);
    if (!bytes)
      if (const char* base = SDL_GetBasePath())
        bytes = SDL_LoadFile((std::string(base) + name).c_str(), &n);
    std::vector<uint8_t> out;
    if (bytes) {
      const auto* p = static_cast<const uint8_t*>(bytes);
      out.assign(p, p + n);
      SDL_free(bytes);
    }
    return out;
  }

  // Installs the seed files from the APK's assets into the cache folder, at start and before
  // PLAY (a new APK brings a new seed, and the tag check picks it up). The shader seed is the
  // one that matters: without it the game picture stays black, so a missing one leaves a note
  // on HOME instead of failing quietly.
  void EnsureSeedFiles() {
    if (user_folder_.saves.empty())
      return;
    const fs::path cache = CacheDir();
    std::string note;
    const std::vector<uint8_t> shader = LoadAsset(seed_files::kShaderSeedAsset);
    if (shader.empty()) {
      shader_seed_note_ = T("Shader seed not in this build: the game picture stays black.", "Build ini tidak membawa shader seed: gambar game tetap hitam.");
      Log("seed files: %s not in this build", seed_files::kShaderSeedAsset);
    } else {
      const auto r = seed_files::InstallShaderSeed(shader.data(), shader.size(), cache, note);
      Log("seed files: %s", note.c_str());
      shader_seed_note_ =
          r == seed_files::InstallResult::kWriteFailed
              ? T("Shader seed could not be installed: the game picture stays black.", "Shader seed tidak bisa dipasang: gambar game tetap hitam.")
              : "";
    }
    const std::pair<const char*, const char*> seeds[] = {
        {seed_files::kPipelinesSeedAsset, seed_files::kPipelinesSeedFile},
        {seed_files::kDeclSeedAsset, seed_files::kDeclSeedFile},
    };
    for (const auto& [asset_name, file_name] : seeds) {
      const std::vector<uint8_t> asset = LoadAsset(asset_name);
      if (asset.empty()) {
        Log("seed files: %s not in this build (first starts stutter more)", asset_name);
        continue;
      }
      seed_files::InstallIfDifferent(asset.data(), asset.size(), cache, file_name, note);
      Log("seed files: %s", note.c_str());
    }
    // The Indonesian payload: same install, from the APK's assets.
    // A missing one is not an error (no translations in this build
    // yet) — the game just plays in English, and the LANGUAGE card
    // says so when the language is "id".
    const std::vector<uint8_t> payload = LoadAsset(seed_files::kIndonesianAsset);
    if (payload.empty()) {
      indonesian_payload_ = false;
      Log("seed files: %s not in this build (the game plays in English)",
          seed_files::kIndonesianAsset);
    } else {
      const auto r = seed_files::InstallIndonesianPayload(payload.data(), payload.size(),
                                                          cache, note);
      indonesian_payload_ = r != seed_files::InstallResult::kWriteFailed;
      Log("seed files: %s", note.c_str());
    }
    // The music slot table: same install, from the APK's assets.
    // A missing one is not an error — the staged-music player just
    // has no allowlist, so every theme plays stock (src/music_player.h).
    const std::vector<uint8_t> slots = LoadAsset(seed_files::kMusicSlotsAsset);
    if (slots.empty()) {
      Log("seed files: %s not in this build (staged entrance music stays off)",
          seed_files::kMusicSlotsAsset);
    } else {
      seed_files::InstallMusicSlots(slots.data(), slots.size(), cache, note);
      Log("seed files: %s", note.c_str());
    }
  }

  void Init() {
    platform::Init(0, nullptr);
    files_dir_ = platform::FilesDir();
    std::error_code ec;
    fs::create_directories(files_dir_ / "logs", ec);
    fs::create_directories(files_dir_ / "saves", ec);
    settings_ = LoadSettings(files_dir_ / kSettingsFile);
    user_folder_ = GetUserFolder();
    // The mods folders (under the player's files folder) and the
    // pickers' staging folders (under the files folder), plus the
    // DLC inbox. Creating them here keeps the MODS and DLC pages
    // from having to check for them on every draw.
    for (const fs::path& d :
         {mods::TexturesDir(user_folder_.root), mods::MusicDir(user_folder_.root),
          mods::LogosDir(user_folder_.root), mods::VideosDir(user_folder_.root)})
      fs::create_directories(d, ec);
    if (!user_folder_.saves.empty()) fs::create_directories(DlcInbox(), ec);
    for (const mods::Kind k :
         {mods::Kind::kTextures, mods::Kind::kMusic, mods::Kind::kLogos,
          mods::Kind::kVideos})
      fs::create_directories(mods::StagingDir(files_dir_, k), ec);
    EnsureSeedFiles();
    game_address_ = ReadFile(files_dir_ / kGameAddressFile);
    if (!game_address_.empty() &&
        game_address_.back() == '\n')
      game_address_.pop_back();
    if (settings_.check_updates) CheckForUpdate(WWE2K17_LAUNCHER_VERSION);
    // The in-game panel's RESTART button left this marker: the player
    // asked to come back and play again, so play once without asking.
    if (fs::exists(files_dir_ / kRestartMarker, ec)) {
      fs::remove(files_dir_ / kRestartMarker, ec);
      restart_play_ = true;
    }
    RefreshInstalledDrivers();
    // A driver trial file still here means the last run with a custom
    // driver never drew 600 frames: back to the phone's driver. (A
    // quit in the first 10 seconds leaves it too - conservative by
    // design: the player picks the
    // driver again.)
    if (fs::exists(files_dir_ / kDriverTrialFile, ec)) {
      fs::remove(files_dir_ / kDriverTrialFile, ec);
      if (!settings_.driver.empty()) {
        Log("driver trial left: %s never got going, back to the phone's driver",
            settings_.driver.c_str());
        settings_.driver.clear();
        Save();
        status_ = T("The last driver did not start: back to the phone's driver.", "Driver terakhir tidak jalan: kembali ke driver bawaan HP.");
      }
    }
    // The boot trial still here means the last game run never quit
    // cleanly: GameActivity deletes it on every clean exit, so the
    // game died after PLAY or Android killed it. The driver case
    // already reverted above; this one is only a note, with what
    // that run was (the marker's content: driver, DLC waiting).
    if (fs::exists(files_dir_ / kBootTrialFile, ec)) {
      std::string trial = ReadFile(files_dir_ / kBootTrialFile);
      fs::remove(files_dir_ / kBootTrialFile, ec);
      if (!trial.empty() && trial.back() == '\n') trial.pop_back();
      Log("boot trial left (%s): the last game run never quit cleanly",
          trial.empty() ? "?" : trial.c_str());
      status_ = T("The last game run ended without a clean quit.", "Game terakhir berakhir tanpa keluar bersih.");
    }
    // A chosen driver whose folder is gone (deleted) is no choice.
    if (!settings_.driver.empty() &&
        !fs::is_directory(DriversDir() / settings_.driver, ec)) {
      Log("driver %s is gone: back to the phone's driver", settings_.driver.c_str());
      settings_.driver.clear();
      Save();
    }
    Log("launcher %s on %s, files in %s", WWE2K17_LAUNCHER_VERSION,
        platform::Name(), U8(files_dir_).c_str());
  }

  void Log(const char* fmt, ...) {
    char buf[1024];
    va_list args;
    va_start(args, fmt);
    std::vsnprintf(buf, sizeof(buf), fmt, args);
    va_end(args);
    const std::string line = std::string(buf) + "\n";
    std::fprintf(stderr, "launcher: %s", line.c_str());
    std::error_code ec;
    fs::create_directories(files_dir_ / "logs", ec);
    std::ofstream out(files_dir_ / "logs" / "launcher.log",
                      std::ios::app);
    if (out) out << line;
  }

  void Save() {
    if (!SaveSettings(files_dir_ / kSettingsFile, settings_))
      status_ = T("Could not save the settings.", "Pengaturan tidak bisa disimpan.");
  }

  // Read the settings file again. The game writes the performance
  // overlay's bar position back to it when a drag ends, and this
  // launcher holds its own copy in memory: without a re-read, the next
  // Save() would overwrite the dragged position with the stale one.
  // Called when the launcher comes back to the front (the game ended).
  void ReloadSettings() {
    settings_ = LoadSettings(files_dir_ / kSettingsFile);
  }

  void Play() {
    if (game_address_.empty()) {
      // GAME FILES is a card on HOME now, so there is nowhere else to send the player.
      status_ = T("Pick your game file first (GAME FILES on HOME).", "Pilih file game dulu (FILE GAME di BERANDA).");
      page_ = kHome;
      return;
    }
    // A new APK may carry a new seed: re-check before the game starts (a tag compare, cheap).
    EnsureSeedFiles();
    std::vector<std::string> args = GameArgs(settings_);
    args.push_back("--game_data_root=@GAME_FD@");
    // A custom driver: its trial file goes before PLAY (the game
    // deletes it after 600 drawn frames), and the driver arguments
    // with it. No trial when the pack has no library to name: the
    // phone's driver runs instead.
    if (!settings_.driver.empty() &&
        !DriverLibrary(DriversDir() / settings_.driver).empty()) {
      const fs::path trial = files_dir_ / kDriverTrialFile;
      if (WriteFile(trial, settings_.driver + "\n")) {
        const std::vector<std::string> driver_args =
            DriverArgs(DriversDir(), settings_.driver, trial);
        args.insert(args.end(), driver_args.begin(), driver_args.end());
      }
    }
    // The boot trial: GameActivity deletes this file when the player
    // quits cleanly, so a file still here at the next start means the
    // game never got to quit (android/.../GameActivity.java). Its
    // content names the suspects at this PLAY: the driver in use, and
    // how many DLC packs are waiting in the inbox. The driver has its
    // own trial file above (the game deletes it after 600 frames);
    // this one covers the run itself, whatever the driver.
    const fs::path boot_trial = files_dir_ / kBootTrialFile;
    const std::string boot_context =
        "driver=" + (settings_.driver.empty() ? std::string("phone")
                                              : settings_.driver) +
        " dlc_pending=" + std::to_string(ListFiles(DlcInbox()).size());
    if (WriteFile(boot_trial, boot_context + "\n"))
      args.push_back("--wwe2k17_boot_trial=" + U8(boot_trial));
    platform::TouchChoice touch;
    touch.mode = settings_.touch_mode;
    touch.size = settings_.touch_size;
    touch.opacity = settings_.touch_opacity;
    touch.vibrate = settings_.touch_vibrate;
    Save();
    platform::StartGame(args, game_address_, touch);
  }

  void OnEvent(const Event& e) {
    switch (e.kind) {
      case Event::kGamePicked:
        if (e.ok) {
          game_address_ = e.a;
          WriteFile(files_dir_ / kGameAddressFile, game_address_ + "\n");
          const std::string path = OpenGameFile(game_address_);
          status_ = path.empty()
                        ? T("Picked, but the game file cannot be opened.", "Sudah dipilih, tapi file game tidak bisa dibuka.")
                        : T("Game file picked.", "File game dipilih.");
          Log("game file: %s -> %s", game_address_.c_str(),
              path.empty() ? "(cannot open)" : path.c_str());
        } else {
          status_ = T("No game file picked.", "Tidak ada file game yang dipilih.");
        }
        break;
      case Event::kDlcAdded:
        status_ = e.ok ? (e.a.empty() ? T("DLC added.", "DLC ditambahkan.") : e.a)
                       : (e.a.empty() ? T("No DLC picked.", "Tidak ada DLC yang dipilih.") : e.a);
        break;
      case Event::kSavesExported:
      case Event::kSavesImported:
        status_ = e.a.empty() ? (e.ok ? T("Done.", "Selesai.") : T("Cancelled.", "Dibatalkan."))
                              : e.a;
        break;
      case Event::kSongsAdded:
        InstallModKind(mods::Kind::kMusic, e);
        break;
      case Event::kLogosPicked:
        InstallModKind(mods::Kind::kLogos, e);
        break;
      case Event::kVideoPicked:
        InstallModKind(mods::Kind::kVideos, e);
        break;
      case Event::kTexturesPicked:
        InstallModKind(mods::Kind::kTextures, e);
        break;
      case Event::kUpdate:
        if (e.ok && e.update.has) {
          update_ = e.update;
          if (launcher::IsNewer(update_.version, WWE2K17_LAUNCHER_VERSION)) {
            status_ = "Update " + update_.version + T(" is available.", " tersedia.");
            Log("update available: %s", update_.version.c_str());
          } else {
            status_ = std::string(T("You are up to date (", "Sudah versi terbaru (")) + WWE2K17_LAUNCHER_VERSION + ").";
          }
        } else {
          status_ = T("Could not check for updates (HTTP ", "Tidak bisa memeriksa update (HTTP ") + e.b + ").";
        }
        update_checked_ = true;
        break;
      case Event::kBack:
        if (page_ == kHome)
          platform::Quit();
        else
          page_ = kHome;
        break;
      case Event::kMessage:
        status_ = e.a;
        break;
      case Event::kDriverImported:
        status_ = e.a.empty() ? (e.ok ? T("Driver imported.", "Driver diimpor.") : T("Not imported.", "Tidak diimpor."))
                              : e.a;
        if (e.ok) RefreshInstalledDrivers();
        break;
      case Event::kUpdateProgress:
        status_ = T("Downloading update: ", "Mengunduh update: ") + e.a;
        break;
      case Event::kUpdateDownloaded:
        update_downloaded_ = e.ok;
        status_ = e.ok ? T("Update downloaded. Install it from MORE.", "Update terunduh. Pasang dari LAINNYA.")
                       : (e.a.empty() ? T("Download failed.", "Unduhan gagal.") : e.a);
        break;
      case Event::kTextEntered:
        if (e.ok) status_ = T("Got it: ", "Dicatat: ") + e.a;
        break;
      case Event::kUserFolder:
        user_folder_ = GetUserFolder();
        status_ = e.a.empty() ? (e.ok ? T("Files folder changed.", "Folder file berubah.") : T("Cancelled.", "Dibatalkan."))
                              : e.a;
        break;
      case Event::kDriverFeed:
        FeedArrived(e);
        break;
    }
  }

  void FeedArrived(const Event& e) {
    if (!e.ok) {
      status_ = T("Could not fetch the driver feed (HTTP ", "Tidak bisa mengambil katalog driver (HTTP ") + e.b + ").";
      feed_fetching_ = false;
      return;
    }
    std::vector<driver_feed::Offer> installed;
    for (const fs::path& d : ListDirs(DriversDir())) {
      driver_feed::Offer o;
      o.name = d.filename().string();
      o.driver_name = d.filename().string();
      installed.push_back(o);
    }
    const std::vector<driver_feed::Offer> fresh =
        driver_feed::FilterInstalled(e.offers, installed);
    feed_offers_.insert(feed_offers_.end(), fresh.begin(), fresh.end());
    ++feed_index_;
    if (feed_index_ < driver_feed::kFeedSourceCount) {
      platform::FetchDriverFeed(driver_feed::kFeedSources[feed_index_].url);
    } else {
      feed_fetching_ = false;
      status_ = feed_offers_.empty()
                    ? T("No driver packs offered (all are installed already).", "Tidak ada paket driver yang ditawarkan (semuanya sudah terpasang).")
                    : T("Driver feed loaded.", "Katalog driver dimuat.");
    }
  }

  void FetchFeed() {
    feed_offers_.clear();
    feed_index_ = 0;
    feed_fetching_ = true;
    platform::FetchDriverFeed(driver_feed::kFeedSources[0].url);
  }

  // The installed driver packs: the folder names under DriversDir().
  void RefreshInstalledDrivers() {
    installed_drivers_.clear();
    for (const fs::path& d : ListDirs(DriversDir()))
      installed_drivers_.push_back(d.filename().string());
  }

  // --- the shell (Generals' shape, WWE's look) ----------------------
  //
  // App bar on top, a scrolling column of cards, a five-tab bottom
  // bar. The column is centred and at most 760 wide, the same in
  // portrait and landscape —
  // this launcher rotates (fullUser), so no side is special.

  void DrawAppBar() {
    // Generals' app bar: a muted overline, a large bold title, a
    // trailing action pinned to the end edge (here LOGS, the way
    // Generals pins View Logs there).
    ImGui::TextDisabled("%s", T("UNOFFICIAL ANDROID PORT", "PORT ANDROID TIDAK RESMI"));
    ImGui::SameLine();
    const float bw = 80.0f;
    ImGui::SetCursorPosX(ImGui::GetCursorPosX() +
                         ImGui::GetContentRegionAvail().x - bw);
    if (ImGui::Button(T("LOGS", "LOG"), ImVec2(bw, 0))) page_ = kMore;
    ImGui::SetWindowFontScale(1.6f);
    ImGui::Text("%s", PageName(page_));
    ImGui::SetWindowFontScale(1.0f);
    // The red rule under the bar: this game's plates end in red
    // rules, not white lines.
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const ImVec2 p = ImGui::GetCursorScreenPos();
    dl->AddLine(p, ImVec2(p.x + ImGui::GetContentRegionAvail().x, p.y),
                IM_COL32(203, 1, 0, 255), 2.0f);
    ImGui::Spacing();
  }

  void DrawBottomNav(float h) {
    // The five tabs, left to right in every language (Generals pins
    // its bar to LTR for the same reason). The open tab is a red
    // fill; the rest are the dark button.
    static constexpr Page kPages[] = {kHome, kGraphics, kTouch, kMods, kMore};
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const ImVec2 p = ImGui::GetCursorScreenPos();
    dl->AddLine(p, ImVec2(p.x + ImGui::GetContentRegionAvail().x, p.y),
                IM_COL32(203, 1, 0, 255), 2.0f);
    const float w = ImGui::GetContentRegionAvail().x / 5.0f;
    for (int i = 0; i < 5; ++i) {
      if (i) ImGui::SameLine(0, 0);
      const bool active = page_ == kPages[i];
      if (active)
        ImGui::PushStyleColor(ImGuiCol_Button, ImVec4(0.80f, 0.00f, 0.00f, 1.0f));
      if (ImGui::Button(PageName(kPages[i]), ImVec2(w, h))) page_ = kPages[i];
      if (active) ImGui::PopStyleColor();
    }
  }

  // A Generals card: a bordered child that sizes to its content,
  // centred in the column. The page functions put one section per
  // card (the old pages' bodies are the sections now).
  void CardBegin(const char* id) {
    const float avail = ImGui::GetContentRegionAvail().x;
    const float w = std::min(avail, 760.0f);
    ImGui::SetCursorPosX(ImGui::GetCursorPosX() + (avail - w) / 2.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(14, 10));
    ImGui::BeginChild(id, ImVec2(w, 0),
                      ImGuiChildFlags_Borders | ImGuiChildFlags_AutoResizeY);
  }
  void CardEnd() {
    ImGui::EndChild();
    ImGui::PopStyleVar();
    ImGui::Spacing();
  }

  // A Generals card header: the section name in the accent colour,
  // with an optional value pinned to the end edge. ImGui has no bold
  // font here, so the header is gold ALL CAPS instead.
  void SectionHeader(const char* title, const char* value) {
    ImGui::PushStyleColor(ImGuiCol_Text, ImVec4(0.94f, 0.63f, 0.00f, 1.0f));
    ImGui::Text("%s", title);
    ImGui::PopStyleColor();
    if (value && *value) {
      ImGui::SameLine();
      const float vw = ImGui::CalcTextSize(value).x;
      ImGui::SetCursorPosX(ImGui::GetCursorPosX() +
                           ImGui::GetContentRegionAvail().x - vw);
      ImGui::TextDisabled("%s", value);
    }
  }

  // A Generals list row: label left, value dim, chevron right; the
  // whole row is one button. The hover tint is the only feedback
  // (the row is not a toggle, so nothing stays selected).
  bool ListRow(const char* label, const std::string& value) {
    const float h = 44.0f;
    const float w = ImGui::GetContentRegionAvail().x;
    const ImVec2 at = ImGui::GetCursorScreenPos();
    const std::string id = std::string("##row-") + label;
    const bool pressed = ImGui::InvisibleButton(id.c_str(), ImVec2(w, h));
    if (ImGui::IsItemHovered()) {
      ImDrawList* dl = ImGui::GetWindowDrawList();
      dl->AddRectFilled(at, ImVec2(at.x + w, at.y + h),
                        IM_COL32(255, 255, 255, 16));
    }
    const float line = ImGui::GetTextLineHeight();
    ImGui::SetCursorScreenPos(ImVec2(at.x + 4.0f, at.y + (h - line) / 2.0f));
    ImGui::Text("%s", label);
    const std::string right = value.empty() ? ">" : value + "  >";
    const float rw = ImGui::CalcTextSize(right.c_str()).x;
    ImGui::SetCursorScreenPos(
        ImVec2(at.x + w - rw - 4.0f, at.y + (h - line) / 2.0f));
    ImGui::TextDisabled("%s", right.c_str());
    ImGui::SetCursorScreenPos(ImVec2(at.x, at.y + h));
    return pressed;
  }

  // Centred text (the hero and the footer); the disabled form is
  // the dim version of the same line.
  void CenterText(const char* s) {
    const float w = ImGui::CalcTextSize(s).x;
    ImGui::SetCursorPosX(ImGui::GetCursorPosX() +
                         (ImGui::GetContentRegionAvail().x - w) / 2.0f);
    ImGui::Text("%s", s);
  }
  void CenterTextDisabled(const char* s) {
    const float w = ImGui::CalcTextSize(s).x;
    ImGui::SetCursorPosX(ImGui::GetCursorPosX() +
                         (ImGui::GetContentRegionAvail().x - w) / 2.0f);
    ImGui::TextDisabled("%s", s);
  }

  void Draw() {
    const ImGuiViewport* vp = ImGui::GetMainViewport();
    ImGui::SetNextWindowPos(vp->Pos);
    ImGui::SetNextWindowSize(vp->Size);
    ImGui::Begin("WWE 2K17", nullptr,
                 ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize |
                     ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoCollapse);
    DrawAppBar();
    const float nav_h = 56.0f;
    const float status_h = status_.empty() ? 0.0f : 26.0f;
    const float content_h = ImGui::GetContentRegionAvail().y - nav_h - status_h;
    ImGui::BeginChild("content", ImVec2(0, content_h), false);
    switch (page_) {
      case kHome: DrawHome(); break;
      case kGraphics: DrawGraphics(); break;
      case kTouch: DrawTouch(); break;
      case kMods: DrawMods(); break;
      case kMore: DrawMore(); break;
    }
    ImGui::Spacing();
    ImGui::EndChild();
    if (!status_.empty()) {
      ImGui::TextWrapped("%s", status_.c_str());
    }
    DrawBottomNav(nav_h);
    ImGui::End();
  }

  // --- pages ----------------------------------------------------------

  void DrawHome() {
    // The hero: the title, the byline ("BY UNKNUWPROJECTS" under
    // the logo), PLAY, and the game
    // files' state — the one thing this screen exists to do, first
    // (Generals' rule: nothing stands between the player and Play).
    // The old SETTINGS button beside PLAY is gone: GRAPHICS is a tab
    // now, one tap away at the bottom.
    ImGui::Spacing();
    ImGui::SetWindowFontScale(2.2f);
    CenterText("WWE 2K17");
    ImGui::SetWindowFontScale(1.0f);
    CenterTextDisabled("BY UNKNUWPROJECTS");
    CenterTextDisabled(T("UNOFFICIAL ANDROID PORT", "PORT ANDROID TIDAK RESMI"));
    ImGui::Spacing();
    ImGui::PushStyleColor(ImGuiCol_Button, ImVec4(0.80f, 0.00f, 0.00f, 1.0f));
    if (ImGui::Button("PLAY", ImVec2(-1, 64))) Play();
    ImGui::PopStyleColor();
    ImGui::Spacing();
    if (game_address_.empty()) {
      ImGui::PushStyleColor(ImGuiCol_Text, ImVec4(1.0f, 0.35f, 0.30f, 1.0f));
      CenterText(T("Choose your game files to play", "Pilih file game untuk bermain"));
      ImGui::PopStyleColor();
    } else {
      CenterTextDisabled(
          (T("Game file: ", "File game: ") + fs::path(game_address_).filename().string())
              .c_str());
    }
    ImGui::Spacing();
    DrawGameFilesCard();
    // The mods row (Generals keeps a mods row on Home): what is
    // installed, and what is still waiting in the DLC inbox.
    {
      CardBegin("##home-mods");
      size_t installed = 0;
      for (const mods::Kind k : {mods::Kind::kTextures, mods::Kind::kMusic,
                                 mods::Kind::kLogos, mods::Kind::kVideos})
        installed += mods::ListKind(user_folder_.root, k).size();
      const size_t waiting = ListFiles(DlcInbox()).size();
      std::string summary;
      if (installed == 0 && waiting == 0) summary = T("No mods yet", "Belum ada mod");
      if (installed > 0)
        summary = std::to_string(installed) +
                  (settings_.language == "id"
                       ? " mod"  // Indonesian has no plural "s"
                       : (installed == 1 ? " mod" : " mods"));
      if (waiting > 0)
        summary += (summary.empty() ? "" : ", ") + std::to_string(waiting) +
                   T(" DLC waiting", " DLC menunggu");
      if (ListRow(T("MODS", "MOD"), summary)) page_ = kMods;
      CardEnd();
    }
    if (!shader_seed_note_.empty())
      ImGui::TextWrapped("%s", shader_seed_note_.c_str());
    if (update_.has &&
        launcher::IsNewer(update_.version, WWE2K17_LAUNCHER_VERSION)) {
      if (ListRow("UPDATE", update_.version)) page_ = kMore;
    } else if (update_checked_) {
      CenterTextDisabled(T("You are up to date.", "Sudah versi terbaru."));
    }
    // The footer: the port's name on the main screen, with the
    // version (Generals puts the version chip on Help instead; this
    // port's name belongs here, on the screen the player opens).
    ImGui::Spacing();
    CenterTextDisabled(T("WWE 2K17 - Unofficial Android port by UnknuwProjects", "WWE 2K17 - Port Android tidak resmi oleh UnknuwProjects"));
    CenterTextDisabled((std::string(T("Version ", "Versi ")) + WWE2K17_LAUNCHER_VERSION).c_str());
  }

  // GAME FILES is a card on HOME now (where Generals puts its
  // game-folder card), not a page of its own. Same contents.
  void DrawGameFilesCard() {
    CardBegin("##home-gamefiles");
    SectionHeader(T("GAME FILES", "FILE GAME"), nullptr);
    ImGui::TextWrapped(T("Game file: %s", "File game: %s"),
                       game_address_.empty() ? T("(none picked)", "(belum dipilih)")
                                             : game_address_.c_str());
    if (ImGui::Button(T("PICK GAME FILE", "PILIH FILE GAME"))) platform::PickGameFile();
    ImGui::Spacing();
    ImGui::Text("%s", T("YOUR FILES", "FILE KAMU"));
    ImGui::TextWrapped(T("State: %s", "Status: %s"), FolderState(user_folder_.state));
    ImGui::TextWrapped("Folder: %s", U8(user_folder_.root).c_str());
    ImGui::TextWrapped(T("Saves: %s", "Save: %s"), U8(user_folder_.saves).c_str());
    if (ImGui::Button(T("USE THE WWE2K17 FOLDER", "PAKAI FOLDER WWE2K17")))
      platform::ChangeUserFolder("default");
    ImGui::SameLine();
    if (ImGui::Button(T("PICK ANOTHER FOLDER", "PILIH FOLDER LAIN")))
      platform::ChangeUserFolder("pick");
    ImGui::Spacing();
    ImGui::TextWrapped(T("The WWE 2K17 folder is %s. Picking another folder moves your files there.",
                       "Folder WWE 2K17 adalah %s. Memilih folder lain memindahkan file kamu ke sana."),
                       user_folder_.offered.c_str());
    CardEnd();
  }

  void DrawGraphics() {
    CardBegin("##graphics-preset");
    SectionHeader("PRESET", nullptr);
    const int match = MatchingPreset(settings_);
    for (int i = 0; i < kPresetCount; ++i) {
      if (i) ImGui::SameLine();
      const bool active = match == i;
      if (active) ImGui::PushStyleColor(ImGuiCol_Button, ImVec4(0.80f, 0.00f, 0.00f, 1.0f));
      if (ImGui::Button(T(kPresets[i].name, kPresets[i].name_id), ImVec2(120, 40))) {
        ApplyPreset(settings_, i);
        Save();
      }
      if (active) ImGui::PopStyleColor();
    }
    if (match < 0) {
      ImGui::SameLine();
      ImGui::TextDisabled("%s", T("CUSTOM", "KUSTOM"));
    }
    if (match >= 0) ImGui::TextWrapped("%s", T(kPresets[match].note, kPresets[match].note_id));
    CardEnd();
    CardBegin("##graphics-render");
    SectionHeader("RENDER", nullptr);
    // Render height (svr_render_scale): 0 = auto, else the draw height.
    {
      const char* items[] = {T("Auto", "Otomatis"), "360p", "480p", "540p", "720p",
                             "1080p", "1440p", "2160p", "2880p"};
      int current = 0;
      for (int i = 0; i < kRenderHeightCount; ++i)
        if (kRenderHeights[i] == settings_.render_height) current = i;
      if (ImGui::Combo(T("Render height", "Tinggi render"), &current, items, kRenderHeightCount)) {
        settings_.render_height = kRenderHeights[current];
        Save();
      }
    }
    if (ImGui::SliderInt("Supersampling", &settings_.super_sampling, 1, 2))
      Save();
    {
      const int msaa_values[] = {0, 2, 4, 8};
      int current = 0;
      for (int i = 0; i < 4; ++i)
        if (msaa_values[i] == settings_.msaa) current = i;
      const char* items[] = {T("Off", "Mati"), "2x", "4x", "8x"};
      if (ImGui::Combo("MSAA", &current, items, 4)) {
        settings_.msaa = msaa_values[current];
        Save();
      }
    }
    {
      const int aniso_values[] = {0, 2, 4, 8, 16};
      int current = 0;
      for (int i = 0; i < 5; ++i)
        if (aniso_values[i] == settings_.anisotropy) current = i;
      const char* items[] = {"Off", "2x", "4x", "8x", "16x"};
      if (ImGui::Combo(T("Anisotropic filtering", "Filter anisotropik"), &current, items, 5)) {
        settings_.anisotropy = aniso_values[current];
        Save();
      }
    }
    {
      const int shadow_values[] = {1024, 2048, 4096, 8192};
      int current = 0;
      for (int i = 0; i < 4; ++i)
        if (shadow_values[i] == settings_.shadow_dimension) current = i;
      const char* items[] = {"1024", "2048", "4096", "8192"};
      if (ImGui::Combo(T("Shadow map size", "Ukuran shadow map"), &current, items, 4)) {
        settings_.shadow_dimension = shadow_values[current];
        Save();
      }
    }
    {
      // Dear ImGui has no double slider helper; the typed generic is
      // SliderScalar with ImGuiDataType_Double, which keeps the
      // setting a double end to end (--bd_shadow_distance).
      const double shadow_min = 0.5;
      const double shadow_max = 4.0;
      if (ImGui::SliderScalar(T("Shadow distance", "Jarak bayangan"),
                              ImGuiDataType_Double, &settings_.shadow_distance,
                              &shadow_min, &shadow_max, "%.1f"))
        Save();
    }
    {
      const char* items[] = {T("Low", "Rendah"), T("Medium", "Sedang"), T("High", "Tinggi")};
      int current = settings_.post_quality;
      if (ImGui::Combo(T("Post quality", "Kualitas efek"), &current, items, 3)) {
        settings_.post_quality = current;
        Save();
      }
    }
    if (ImGui::Checkbox(T("Shadows", "Bayangan"), &settings_.shadows)) Save();
    // Depth of field is an on/off switch in the game (wwe12_dof, read
    // per draw); the old strength slider wrote bd_dof_strength, a
    // value the renderer never reads. Keep the stored strength in
    // step so the preset matching still sees one value.
    if (ImGui::Checkbox("Depth of field", &settings_.dof)) {
      settings_.dof_strength = settings_.dof ? 1.0 : 0.0;
      Save();
    }
    ImGui::TextDisabled("%s", T("The background blur in entrances and replays.", "Blur latar saat entrance dan replay."));
    if (ImGui::Checkbox(T("Crowd", "Penonton"), &settings_.crowd)) Save();
    if (settings_.crowd) {
      // Crowd density (round 44): thin the far cards instead of
      // emptying the stands. Steps of 10; 100 is today's picture.
      int density = settings_.crowd_density;
      if (ImGui::SliderInt(T("Crowd density", "Kepadatan penonton"), &density, 0, 100, "%d%%")) {
        settings_.crowd_density = (std::clamp(density, 0, 100) + 5) / 10 * 10;
        Save();
      }
      ImGui::TextDisabled("%s", T("Thins the far crowd cards; the front rows stay. 100 draws every card.",
                                  "Mengurangi kartu penonton jauh; baris depan tetap. 100 menggambar semua kartu."));
    }
    {
      const char* items[] = {"16:9", "4:3", "16:10", "Ultrawide",
                             "Super ultrawide", T("Auto", "Otomatis"), T("Stretch", "Regang")};
      int current = settings_.aspect;
      if (ImGui::Combo(T("Aspect ratio", "Rasio aspek"), &current, items, 7)) {
        settings_.aspect = current;
        Save();
      }
    }
    // Auto on a wider-than-16:9 phone still shows 16:9 with bars:
    // the widescreen verdict is unarmed (no proven mode word yet),
    // so nothing fills the window. See work/2K17-WIDESCREEN.md.
    // Shown only for Auto: the note describes Auto, and under any
    // other choice it would mislead.
    if (settings_.aspect == 5)  // Auto (mobile_settings.h)
      ImGui::TextDisabled("%s", T("Auto keeps 16:9 with bars on a wider phone for now; the widescreen fill is not ready yet.",
                                  "Otomatis masih memakai 16:9 dengan bar hitam di HP yang lebih lebar; pengisi layar lebarnya belum siap."));
    if (ImGui::Checkbox("VSync", &settings_.vsync)) Save();
    CardEnd();
    CardBegin("##graphics-framerate");
    SectionHeader("FRAME RATE", nullptr);
    if (ImGui::Checkbox(T("60 FPS scenes", "Scene 60 FPS"), &settings_.fps_60)) Save();
    ImGui::SameLine();
    ImGui::TextDisabled("%s", T("lifts the 30 fps scenes to 60", "menaikkan scene 30 fps ke 60"));
    if (ImGui::Checkbox(T("Fall back to 30 when 60 cannot hold", "Turun ke 30 kalau 60 tidak bertahan"),
                        &settings_.fps_60_auto))
      Save();
    {
      const char* items[] = {T("Off", "Mati"), "30 FPS", "60 FPS"};
      int current = settings_.fps_lock == 0 ? 0 : (settings_.fps_lock == 30 ? 1 : 2);
      if (ImGui::Combo(T("FPS lock", "Kunci FPS"), &current, items, 3)) {
        settings_.fps_lock = kFpsLockChoices[current];
        Save();
      }
    }
    CardEnd();
    CardBegin("##graphics-language");
    SectionHeader(T("LANGUAGE", "BAHASA"), nullptr);
    {
      // The row's own names follow the launcher's language (the
      // Indonesian names when it runs in Indonesian), like every
      // other label: kLanguageNamesId is mobile_settings.h's.
      const char* names[kLanguageCount];
      for (int i = 0; i < kLanguageCount; ++i)
        names[i] = settings_.language == "id" ? kLanguageNamesId[i] : kLanguageNames[i];
      int current = 0;
      for (int i = 0; i < kLanguageCount; ++i)
        if (settings_.language == kLanguageCodes[i]) current = i;
      if (ImGui::Combo(T("Language", "Bahasa"), &current, names, kLanguageCount)) {
        settings_.language = kLanguageCodes[current];
        Save();
      }
      ImGui::TextDisabled("%s", T("Indonesian is the host's sixth language: the game loads its "
                                  "English table and the launcher's Indonesian payload answers "
                                  "in its place. The other five are the game's own tables.",
                                  "Bahasa Indonesia adalah bahasa keenam dari host: game memuat "
                                  "tabel Inggrisnya dan payload Indonesia launcher menjawab "
                                  "menggantikannya. Lima bahasa lainnya adalah tabel bawaan game."));
      if (settings_.language == "id")
        ImGui::TextDisabled("%s", indonesian_payload_
                                     ? T("Indonesian payload installed: the game will play in "
                                         "Indonesian.",
                                         "Payload Bahasa Indonesia terpasang: game akan berbahasa "
                                         "Indonesia.")
                                     : T("This build has no Indonesian payload yet, so the game "
                                         "plays in English.",
                                         "Build ini belum membawa payload Bahasa Indonesia, jadi "
                                         "game berbahasa Inggris."));
    }
    CardEnd();
    ImGui::Spacing();
    ImGui::TextWrapped("%s", T("Every setting here takes effect at the next PLAY.", "Semua pengaturan di sini berlaku saat PLAY berikutnya."));
  }

  void DrawTouch() {
    CardBegin("##touch-show");
    SectionHeader(T("TOUCH CONTROLS", "KONTROL SENTUH"), nullptr);
    ImGui::TextWrapped("%s", T("The buttons are drawn over the game and reach it as a gamepad. Automatic shows them unless a controller is connected; Always keeps them on screen; Off hides them.",
                       "Tombol digambar di atas game dan sampai ke game sebagai gamepad. Otomatis menampilkannya kecuali ada controller tersambung; Selalu membuatnya tetap di layar; Mati menyembunyikannya."));
    const char* modes[] = {T("Automatic", "Otomatis"), T("Always", "Selalu"), T("Off", "Mati")};
    int mode = settings_.touch_mode;
    if (ImGui::Combo(T("Show", "Tampilkan"), &mode, modes, 3)) {
      settings_.touch_mode = mode;
      Save();
    }
    if (ImGui::SliderInt(T("Button size", "Ukuran tombol"), &settings_.touch_size, 50, 150, "%d%%"))
      Save();
    if (ImGui::SliderInt(T("Opacity", "Opasitas"), &settings_.touch_opacity, 20, 100, "%d%%"))
      Save();
    if (ImGui::Checkbox(T("Vibrate on press", "Getar saat ditekan"), &settings_.touch_vibrate)) Save();
    CardEnd();
    CardBegin("##touch-edit");
    SectionHeader(T("EDIT LAYOUT", "EDIT TATA LETAK"), nullptr);
    if (ImGui::Button(T("MOVE THE CONTROLS", "PINDAHKAN KONTROL")))
      platform::EditTouchLayout(settings_.touch_size, settings_.touch_opacity);
    ImGui::SameLine();
    std::error_code ec;
    const bool saved = std::filesystem::exists(files_dir_ / "touch_layout.txt", ec);
    if (saved) {
      ImGui::TextDisabled("%s", T("Layout moved from the defaults.", "Layout sudah dipindah dari bawaan."));
      if (ImGui::Button(T("PUT THE CONTROLS BACK", "KEMBALIKAN KONTROL"))) {
        std::filesystem::remove(files_dir_ / "touch_layout.txt", ec);
        if (ec) status_ = T("Could not remove the saved layout.", "Layout tersimpan tidak bisa dihapus.");
      }
    } else {
      ImGui::TextDisabled("%s", T("Layout: the defaults.", "Layout: bawaan."));
    }
    ImGui::Spacing();
    ImGui::TextWrapped("%s", T("MOVE THE CONTROLS opens the move screen: drag a control to move it, tap it to resize it, then DONE. The face buttons move as one.",
                       "PINDAHKAN KONTROL membuka layar pindah: seret kontrol untuk memindahkannya, ketuk untuk mengubah ukurannya, lalu SELESAI. Tombol A/B/X/Y bergerak sebagai satu kesatuan."));
    CardEnd();
  }

  // DLC is a section of MODS now, not a page of its own (it is a
  // kind of extra content, like the mod kinds above it). Same contents.
  void DrawDlcSection() {
    CardBegin("##mods-dlc");
    SectionHeader("DLC", nullptr);
    if (ImGui::Button(T("ADD DLC", "TAMBAH DLC"))) platform::AddDlc(DlcInbox());
    ImGui::Spacing();
    const std::vector<fs::path> files = ListFiles(DlcInbox());
    if (files.empty()) {
      ImGui::TextDisabled("%s", T("No DLC waiting to install.", "Tidak ada DLC menunggu dipasang."));
    } else {
      for (const fs::path& f : files)
        ImGui::TextWrapped("%s", f.filename().string().c_str());
    }
    ImGui::Spacing();
    ImGui::TextWrapped("%s", T("DLC packs wait in the inbox until the game starts: the game installs each one once, then it disappears from here. A pack that stays here could not install — check the game log.",
                       "Paket DLC menunggu di inbox sampai game dimulai: game memasang masing-masing sekali, lalu paket itu hilang dari sini. Paket yang tetap di sini gagal dipasang — cek log game."));
    CardEnd();
  }

  // A picker's answer: install what it staged into the mods folder.
  // Each installed file is reported with ModSourceInstalled (its
  // picked original may go now) and the staged copy removed; a
  // staged file that failed to install is left alone, so its
  // original is never touched.
  void InstallModKind(mods::Kind kind, const Event& e) {
    if (!e.ok) {
      status_ = e.a.empty() ? T("Nothing picked.", "Tidak ada yang dipilih.") : e.a;
      return;
    }
    const mods::InstallResult r =
        mods::InstallStaged(user_folder_.root, files_dir_, kind);
    std::error_code ec;
    for (const mods::Installed& in : r.installed) {
      platform::ModSourceInstalled(in.staged);
      fs::remove(in.staged, ec);
    }
    std::string s;
    if (r.installed.empty()) {
      s = e.a.empty() ? T("Nothing installed.", "Tidak ada yang terpasang.") : e.a;
      if (!r.failed.empty()) s += " " + r.failed;
    } else {
      // Indonesian has no plural "s", and its kind names differ
      // (mods::KindNameId): "2 lagu terpasang", not "2 songs installed".
      const bool id = settings_.language == "id";
      s = std::to_string(r.installed.size()) + " " +
          (id ? mods::KindNameId(kind) : mods::KindName(kind)) +
          (id ? "" : (r.installed.size() == 1 ? "" : "s")) +
          T(" installed", " terpasang");
      if (kind == mods::Kind::kVideos && !e.a.empty()) s += ": " + e.a;
      if (r.skipped > 0)
        s += ", " + std::to_string(r.skipped) + T(" skipped", " dilewati");
      if (!r.failed.empty()) s += ". " + r.failed;
    }
    status_ = s;
    Log("mods: %s", s.c_str());
  }

  void DrawModKind(mods::Kind kind, const char* id, const char* title,
                   const char* note, const char* add_label) {
    CardBegin(id);
    SectionHeader(title, nullptr);
    ImGui::TextDisabled("%s", note);
    const std::vector<fs::path> files =
        mods::ListKind(user_folder_.root, kind);
    if (files.empty()) {
      ImGui::TextDisabled("%s", T("Nothing installed yet.", "Belum ada yang terpasang."));
    } else {
      for (const fs::path& f : files) {
        ImGui::TextWrapped("%s", f.filename().string().c_str());
        ImGui::SameLine();
        if (ImGui::Button((std::string(T("REMOVE", "HAPUS")) + "##" + U8(f)).c_str())) {
          const std::string err = mods::RemoveMod(user_folder_.root, f);
          // Word order differs ("Removed X." vs "X dihapus."), so the
          // two sentences are built separately, not through T().
          status_ = err.empty()
                        ? (settings_.language == "id"
                               ? f.filename().string() + " dihapus."
                               : "Removed " + f.filename().string() + ".")
                        : err;
        }
      }
    }
    if (ImGui::Button(add_label)) {
      const fs::path staging = mods::StagingDir(files_dir_, kind);
      switch (kind) {
        case mods::Kind::kTextures:
          platform::PickTextures(staging);
          break;
        case mods::Kind::kMusic:
          platform::PickAudio(staging, "");
          break;
        case mods::Kind::kLogos:
          platform::PickLogos(staging);
          break;
        case mods::Kind::kVideos:
          platform::PickVideo(staging, "video");
          break;
      }
    }
    CardEnd();
  }

  void DrawMods() {
    ImGui::TextWrapped("%s", T("Installing a mod moves the file you pick into the mods folder — it does not copy it, so the phone does not hold the same file twice. The picked original is removed only after the installed copy is verified.",
                       "Memasang mod memindahkan file yang kamu pilih ke folder mods — bukan menyalinnya, jadi HP tidak menyimpan file yang sama dua kali. File asli yang dipilih baru dihapus setelah salinan yang terpasang terverifikasi."));
    ImGui::Spacing();
    DrawModKind(mods::Kind::kTextures, "##mods-textures", T("TEXTURE PACKS", "PAKET TEKSTUR"),
                T("The game reads these: install a pack and it replaces that texture. Files are .png / .dds named _<hash>.",
                "Game membacanya: pasang paket, tekstur itu langsung terganti. File .png / .dds bernama _<hash>."),
                T("ADD TEXTURE PACKS", "TAMBAH PAKET TEKSTUR"));
    DrawModKind(mods::Kind::kMusic, "##mods-music", T("MUSIC", "MUSIK"),
                T("The game plays them: name a song Play_MUS_<id>_<var>_<mode>_0.wav after the wrestler's theme (see the slot list), and it replaces that entrance theme. WAV only.",
                "Game memainkannya: beri lagu nama Play_MUS_<id>_<var>_<mode>_0.wav sesuai tema pegulatnya (lihat daftar slot), dan lagu itu menggantikan tema entrance-nya. Hanya WAV."),
                T("ADD SONGS", "TAMBAH LAGU"));
    DrawModKind(mods::Kind::kLogos, "##mods-logos", T("LOGOS", "LOGO"),
                T("Staged for now: the game has no logo writer yet. Pictures the phone can open.",
                "Dititipkan dulu: game belum punya penulis logo. Gambar yang bisa dibuka HP."),
                T("ADD PICTURES", "TAMBAH GAMBAR"));
    DrawModKind(mods::Kind::kVideos, "##mods-videos", T("VIDEOS", "VIDEO"),
                T("Staged for now: the video override is not on yet — it needs one phone run to prove the movie path. A .bk2 only takes effect under the game's own titantron name (ent_0100_0_0.bk2). MP4, MOV, MKV or BIK2.",
                "Dititipkan dulu: pengganti video belum menyala — butuh satu run HP untuk membuktikan jalur filmnya. File .bk2 baru berpengaruh bila memakai nama titantron game sendiri (ent_0100_0_0.bk2). MP4, MOV, MKV atau BIK2."),
                T("ADD VIDEO", "TAMBAH VIDEO"));
    DrawDlcSection();
    CardBegin("##mods-stars");
    SectionHeader(T("SUPERSTARS", "SUPERSTAR"), nullptr);
    ImGui::TextDisabled("%s", T("The game has no superstar importer yet, so there is nothing to install here. Created superstars live in the save.",
                        "Game belum punya pengimpor superstar, jadi tidak ada yang bisa dipasang di sini. Superstar buatan tersimpan di save."));
    CardEnd();
  }

  // SAVES is a card on MORE now (Generals' Tools tab holds its
  // file work the same way). Same contents.
  void DrawSavesCard() {
    CardBegin("##more-saves");
    SectionHeader(T("SAVES", "SAVE"), nullptr);
    ImGui::TextWrapped(T("Save folder: %s", "Folder save: %s"), U8(user_folder_.saves).c_str());
    if (ImGui::Button(T("EXPORT SAVES", "EKSPOR SAVE"))) platform::ExportSaves(user_folder_.saves);
    ImGui::SameLine();
    if (ImGui::Button(T("IMPORT SAVES", "IMPOR SAVE"))) platform::ImportSaves(user_folder_.saves);
    ImGui::Spacing();
    const std::vector<fs::path> files = ListFiles(user_folder_.saves);
    if (files.empty()) {
      ImGui::TextDisabled("%s", T("No saves yet.", "Belum ada save."));
    } else {
      for (const fs::path& f : files)
        ImGui::TextWrapped("%s", f.filename().string().c_str());
    }
    CardEnd();
  }

  // LOGS & UPDATES is four cards on MORE now (Generals' Tools tab
  // holds its logs and diagnostics the same way). Same contents,
  // split where the old page's sections were.
  void DrawUpdateCard() {
    CardBegin("##more-update");
    SectionHeader("UPDATE", nullptr);
    if (update_.has &&
        launcher::IsNewer(update_.version, WWE2K17_LAUNCHER_VERSION)) {
      ImGui::Text(T("Update %s is available.", "Update %s tersedia."), update_.version.c_str());
      if (ImGui::Button(T("DOWNLOAD UPDATE", "UNDUH UPDATE")))
        platform::DownloadUpdate(update_.download_url, update_.sha256);
      ImGui::SameLine();
      if (update_downloaded_ && ImGui::Button(T("INSTALL UPDATE", "PASANG UPDATE")))
        platform::InstallUpdate();
      ImGui::SameLine();
      if (ImGui::Button(T("DISMISS", "ABAIKAN"))) {
        update_ = launcher::UpdateInfo{};
        platform::ClearUpdate();
      }
    } else {
      ImGui::TextDisabled("Launcher %s", WWE2K17_LAUNCHER_VERSION);
      if (ImGui::Button(T("CHECK FOR UPDATES", "PERIKSA UPDATE"))) {
        update_checked_ = false;
        platform::CheckForUpdate(WWE2K17_LAUNCHER_VERSION);
      }
      ImGui::SameLine();
      if (ImGui::Checkbox(T("Check at start", "Periksa saat mulai"), &settings_.check_updates)) Save();
    }
    CardEnd();
  }

  void DrawDriversCard() {
    CardBegin("##more-drivers");
    SectionHeader(T("GPU DRIVERS", "DRIVER GPU"), nullptr);
    ImGui::TextWrapped("%s", T("The phone's own driver stays the default. A pack is opt-in, and each pack is tested against this game before it is marked recommended.",
                       "Driver bawaan HP tetap menjadi bawaan. Paket bersifat pilihan, dan setiap paket diuji terhadap game ini sebelum ditandai direkomendasikan."));
    if (ImGui::Button(T("IMPORT DRIVER", "IMPOR DRIVER"))) platform::ImportDriver(platform::DriversDir());
    if (settings_.driver.empty())
      ImGui::TextDisabled("%s", T("Using the phone's own driver.", "Memakai driver bawaan HP."));
    else
      ImGui::Text(T("Using: %s", "Memakai: %s"), settings_.driver.c_str());
    if (!settings_.driver.empty() && ImGui::Button(T("USE PHONE DRIVER", "PAKAI DRIVER HP"))) {
      settings_.driver.clear();
      Save();
    }
    for (const std::string& folder : installed_drivers_) {
      ImGui::Separator();
      ImGui::TextWrapped("%s", folder.c_str());
      if (folder != settings_.driver &&
          ImGui::Button((std::string(T("USE", "PAKAI")) + "##" + folder).c_str())) {
        settings_.driver = folder;
        Save();
      }
    }
    if (ImGui::Button(feed_fetching_ ? T("FETCHING...", "MENGAMBIL...") : T("FETCH DRIVER FEED", "AMBIL KATALOG DRIVER"))) {
      if (!feed_fetching_) FetchFeed();
    }
    for (const driver_feed::Offer& o : feed_offers_) {
      ImGui::Separator();
      ImGui::TextWrapped("%s  %s", o.name.c_str(), o.driver_name.c_str());
      ImGui::TextDisabled("%s  %s%s", o.gpu_family.c_str(),
                          HumanSize(o.size).c_str(),
                          o.recommended ? T("  RECOMMENDED", "  DIREKOMENDASIKAN") : "");
      if (!o.note.empty()) ImGui::TextWrapped("%s", o.note.c_str());
      if (ImGui::Button((std::string(T("Download", "Unduh")) + "##" + o.url).c_str()))
        platform::DownloadDriver(o.url, o.sha256);
    }
    CardEnd();
  }

  void DrawOverlayCard() {
    CardBegin("##more-overlay");
    SectionHeader(T("PERFORMANCE OVERLAY", "OVERLAY PERFORMA"), nullptr);
    // The performance overlay (FPS HUD, src/perf_overlay.h): the mode is
    // the master switch, the bits are the saved per-meter selection
    // (OFF shows none of them, LIGHT/VERBOSE shows the ones on). The
    // bits are src/perf_overlay.h's kPerfMeter*, mirrored here (the
    // launcher cannot include the game's header).
    {
      static constexpr const char* kOverlay[] = {"OFF", "LIGHT", "VERBOSE"};
      static constexpr const char* kOverlayId[] = {"MATI", "RINGAN", "DETAIL"};
      for (int i = 0; i < 3; ++i) {
        if (i) ImGui::SameLine();
        const bool active = settings_.perf_overlay == i;
        if (active) ImGui::PushStyleColor(ImGuiCol_Button, ImVec4(0.80f, 0.00f, 0.00f, 1.0f));
        if (ImGui::Button(T(kOverlay[i], kOverlayId[i]), ImVec2(120, 40))) {
          settings_.perf_overlay = i;
          Save();
        }
        if (active) ImGui::PopStyleColor();
      }
    }
    ImGui::TextWrapped("%s", T("A bar over the game while you play: the renderer and driver, the CPU and RAM, the power, the temperatures, the frame rate and the frame time. VERBOSE adds the frame-time graph.",
                       "Sebuah bar di atas game saat kamu bermain: renderer dan driver, CPU dan RAM, daya, suhu, frame rate dan frame time. DETAIL menambah grafik frame time."));
    if (ImGui::Checkbox(T("Pin the bar (locked: it cannot be touched)", "Sematkan bar (terkunci: tidak bisa disentuh)"),
                        &settings_.perf_pinned))
      Save();
    ImGui::TextDisabled("%s", T("Unpinned, drag the bar itself; its place is saved when the drag ends.",
                        "Kalau tidak disematkan, seret barnya sendiri; posisinya disimpan saat seretan selesai."));
    static constexpr int kFps = 1, kFrameMs = 2, kGpuDriver = 4, kGpuMs = 8,
                         kCpu = 16, kRam = 32, kPower = 64, kCpuTemp = 128,
                         kBatteryTemp = 256;
    auto meter = [&](const char* label, int bit) {
      bool on = (settings_.perf_meters & bit) != 0;
      if (ImGui::Checkbox(label, &on)) {
        settings_.perf_meters =
            on ? (settings_.perf_meters | bit) : (settings_.perf_meters & ~bit);
        Save();
      }
    };
    meter("FPS", kFps);
    meter("Frame time", kFrameMs);
    meter("GPU / driver", kGpuDriver);
    meter(T("GPU time", "Waktu GPU"), kGpuMs);
    ImGui::TextDisabled("%s", T("GPU time shows -- until the renderer reports it.", "Waktu GPU menampilkan -- sampai renderer melaporkannya."));
    meter("CPU", kCpu);
    meter("RAM", kRam);
    meter(T("Power", "Daya"), kPower);
    meter(T("CPU temperature", "Suhu CPU"), kCpuTemp);
    meter(T("Battery temperature", "Suhu baterai"), kBatteryTemp);
    CardEnd();
  }

  void DrawLogsCard() {
    CardBegin("##more-logs");
    SectionHeader(T("LOGS", "LOG"), nullptr);
    const std::vector<fs::path> logs = ListFiles(files_dir_ / "logs");
    if (logs.empty()) {
      ImGui::TextDisabled("%s", T("No logs yet.", "Belum ada log."));
    } else {
      for (const fs::path& f : logs)
        ImGui::TextWrapped("%s", f.filename().string().c_str());
      if (ImGui::Button(T("SHARE LOGS", "BAGIKAN LOG"))) platform::Share(logs);
    }
    CardEnd();
  }

  // The about card (Generals' Help tab holds its About card the
  // same way, with the version chip). The port's name is here too —
  // and this is the only place in the launcher that names anyone:
  // the upstream PC port's author is credited in README.md and the
  // docs, not in this launcher.
  void DrawAboutCard() {
    CardBegin("##more-about");
    SectionHeader(T("ABOUT", "TENTANG"), (std::string(T("Version ", "Versi ")) + WWE2K17_LAUNCHER_VERSION).c_str());
    ImGui::TextWrapped("%s", T("WWE 2K17 - Unofficial Android port by UnknuwProjects.", "WWE 2K17 - Port Android tidak resmi oleh UnknuwProjects."));
    ImGui::TextDisabled(T("Project: %s", "Proyek: %s"), kRepo);
    ImGui::TextDisabled(T("Files: %s", "File: %s"), U8(files_dir_).c_str());
    CardEnd();
  }

  void DrawMore() {
    DrawSavesCard();
    DrawUpdateCard();
    DrawDriversCard();
    DrawOverlayCard();
    DrawLogsCard();
    DrawAboutCard();
  }

  bool restart_play_ = false;

 private:
  Page page_ = kHome;
  Settings settings_;
  platform::UserFolder user_folder_;
  fs::path files_dir_;
  std::string game_address_;
  std::string status_;
  std::string shader_seed_note_;  // set when this build has no shader seed (or it could not be
                                  // installed): the game picture stays black, said on HOME
  // Whether this build's APK carried the Indonesian payload and it
  // installed: the LANGUAGE card says so when the language is "id"
  // (a missing payload means the game plays in English that run).
  bool indonesian_payload_ = false;
  launcher::UpdateInfo update_;
  bool update_checked_ = false;
  bool update_downloaded_ = false;
  std::vector<driver_feed::Offer> feed_offers_;
  std::vector<std::string> installed_drivers_;  // installed pack folders under DriversDir()
  int feed_index_ = 0;
  bool feed_fetching_ = false;
};

#ifdef __ANDROID__
// Android loads the launcher as a shared library, and SDL's activity
// looks the entry point up by name (dlsym("SDL_main")) — a plain main()
// is never called there, so without this the app closes the moment it
// opens and no launcher code runs at all. The game library has the same
// shape (patches/sdk/0012). Desktop keeps the plain main() below.
extern "C" __attribute__((visibility("default"))) int SDL_main(int argc, char* argv[]) {
#else
int main(int argc, char** argv) {
#endif
  // The first lines go to the file before anything that can fail:
  // a run that dies in SDL_Init never reaches App::Init, and without
  // this there is no log to send back.
  EarlyLog("early: SDL_main entry, launcher %s, log dir %s, started %s",
           WWE2K17_LAUNCHER_VERSION, U8(EarlyLogDir()).c_str(),
           EarlyTimestamp().c_str());
  // SDL 3.5.0 polls the game controller on Android even when the app
  // never touches one; the poll can stall the first frames on some
  // phones, so the launcher turns it off. TODO: drop this once the
  // SDK's SDL passes the upstream fix.
  SDL_SetHint(SDL_HINT_POLL_SENTINEL, "0");
  if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMEPAD) != 0) {
    EarlyLog("early: SDL_Init failed: %s", SDL_GetError());
    return 1;
  }
  EarlyLog("early: SDL_Init ok");
  int w = 1280, h = 720;
  platform::ScreenSize(w, h);
  SDL_Window* window = nullptr;
#ifdef __ANDROID__
  window = SDL_CreateWindow("WWE 2K17", w, h, SDL_WINDOW_FULLSCREEN);
#else
  window = SDL_CreateWindow("WWE 2K17", w, h, SDL_WINDOW_RESIZABLE);
#endif
  if (!window) {
    EarlyLog("early: SDL_CreateWindow failed: %s", SDL_GetError());
    return 1;
  }
  EarlyLog("early: window ok (%dx%d)", w, h);
  SDL_Renderer* renderer = SDL_CreateRenderer(window, nullptr);
  if (!renderer) {
    EarlyLog("early: SDL_CreateRenderer failed: %s", SDL_GetError());
    return 1;
  }
  EarlyLog("early: renderer ok");
  IMGUI_CHECKVERSION();
  ImGui::CreateContext();
  ImGuiIO& io = ImGui::GetIO();
  io.IniFilename = nullptr;  // no imgui.ini on the phone
  ApplyStyle();
  ImGui_ImplSDL3_InitForSDLRenderer(window, renderer);
  ImGui_ImplSDLRenderer3_Init(renderer);
  EarlyLog("early: ImGui ok");

  App app;
  app.Init();
  if (app.restart_play_) app.Play();

  bool running = true;
  while (running) {
    SDL_Event ev;
    while (SDL_PollEvent(&ev)) {
      ImGui_ImplSDL3_ProcessEvent(&ev);
      if (ev.type == SDL_EVENT_QUIT) running = false;
      // Back from the game: the game may have written the settings file
      // (the performance overlay's dragged bar position), so re-read it
      // before any save can overwrite it with the stale copy in memory.
      if (ev.type == SDL_EVENT_DID_ENTER_FOREGROUND) app.ReloadSettings();
    }
    platform::Event pe;
    while (platform::PollEvent(pe)) app.OnEvent(pe);
    ImGui_ImplSDLRenderer3_NewFrame();
    ImGui_ImplSDL3_NewFrame();
    ImGui::NewFrame();
    app.Draw();
    ImGui::Render();
    SDL_SetRenderDrawColor(renderer, 13, 13, 13, 255);
    SDL_RenderClear(renderer);
    ImGui_ImplSDLRenderer3_RenderDrawData(ImGui::GetDrawData(), renderer);
    SDL_RenderPresent(renderer);
    SDL_Delay(16);
  }

  EarlyLog("early: launcher exiting cleanly");
  ImGui_ImplSDLRenderer3_Shutdown();
  ImGui_ImplSDL3_Shutdown();
  ImGui::DestroyContext();
  SDL_DestroyRenderer(renderer);
  SDL_DestroyWindow(window);
  SDL_Quit();
  (void)argc;
  (void)argv;
  return 0;
}
