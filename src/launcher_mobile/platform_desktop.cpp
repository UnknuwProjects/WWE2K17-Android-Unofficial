// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the PC test build of mobile_platform.h.
//
// The same launcher in a phone-shaped window, so the pages, the
// settings and the update check can be looked at without a phone.
// Anything the phone owns (the system pickers are SDL's file dialogs
// here; the update check, the driver feed and the game start have no
// desktop equivalent yet) logs clearly instead of pretending to work.
#include "mobile_platform.h"

#include <SDL3/SDL.h>

#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <mutex>
#include <string>
#include <vector>

namespace mlauncher::platform {

namespace {

void Log(const char* fmt, ...) {
  char buf[1024];
  va_list args;
  va_start(args, fmt);
  std::vsnprintf(buf, sizeof(buf), fmt, args);
  va_end(args);
  std::fprintf(stderr, "launcher: %s\n", buf);
}

std::deque<Event> g_events;
std::mutex g_events_mutex;

void PostMessage(const std::string& text) {
  Event e;
  e.kind = Event::kMessage;
  e.ok = false;
  e.a = text;
  Post(std::move(e));
}

void FilePicked(void* userdata, const char* const* filelist, int filter) {
  (void)filter;
  const int kind = int((intptr_t)userdata);
  Event e;
  e.kind = (Event::Kind)kind;
  e.ok = filelist && filelist[0];
  if (e.ok) e.a = filelist[0];
  Post(std::move(e));
}

}  // namespace

void Init(int argc, char** argv) {
  (void)argc;
  (void)argv;
}

fs::path FilesDir() {
  if (const char* dir = std::getenv("WWE2K17_FILES_DIR");
      dir && *dir)
    return fs::path(dir);
  return fs::current_path() / "wwe2k17_android";
}

UserFolder GetUserFolder() {
  UserFolder out;
  out.state = "default";
  out.root = FilesDir();
  out.saves = FilesDir() / "saves";
  out.offered = U8(FilesDir());
  return out;
}

void ChangeUserFolder(const std::string& how) {
  (void)how;
  PostMessage("Changing the files folder is a phone feature.");
}

const char* Name() { return "desktop"; }

fs::path NativeLibDir() { return {}; }

fs::path DriversDir() { return FilesDir() / "drivers"; }

void ImportDriver(const fs::path& drivers_dir) {
  Log("import driver: make the folders by hand under %s", U8(drivers_dir).c_str());
  PostMessage("On the PC test build, put driver packs under drivers/ by hand.");
}

void PickGameFile() {
  SDL_ShowOpenFileDialog(FilePicked, (void*)(intptr_t)Event::kGamePicked,
                         nullptr, nullptr, 0, nullptr, false);
}

std::string OpenGameFile(const std::string& address) {
  // On the PC test build the address is already a path.
  return address;
}

void AddDlc(const fs::path& dlc_dir) {
  (void)dlc_dir;
  SDL_ShowOpenFileDialog(FilePicked, (void*)(intptr_t)Event::kDlcAdded,
                         nullptr, nullptr, 0, nullptr, true);
}

// The mod pickers are phone features on the PC test build: the file
// picker, the copy off a content:// address and the move rule all
// need Android. The MODS page still lists and removes what is in
// the mods folder, so the page itself can be checked here.
void PickAudio(const fs::path& staging_dir, const std::string& stem) {
  (void)staging_dir;
  (void)stem;
  PostMessage("Picking music is a phone feature.");
}

void PickLogos(const fs::path& staging_dir) {
  (void)staging_dir;
  PostMessage("Picking pictures is a phone feature.");
}

void PickVideo(const fs::path& staging_dir, const std::string& purpose) {
  (void)staging_dir;
  (void)purpose;
  PostMessage("Picking videos is a phone feature.");
}

void PickTextures(const fs::path& staging_dir) {
  (void)staging_dir;
  PostMessage("Picking texture packs is a phone feature.");
}

void ModSourceInstalled(const fs::path& staged_path) {
  (void)staged_path;
  // Nothing to remove on the PC test build: no picker ever staged a file.
}

void Share(const std::vector<fs::path>& files) {
  for (const fs::path& f : files) Log("share: %s", U8(f).c_str());
  PostMessage("Sharing is a phone feature; the files are in the logs folder.");
}

void ExportSaves(const fs::path& save_dir) {
  (void)save_dir;
  PostMessage("Exporting saves is a phone feature.");
}

void ImportSaves(const fs::path& save_dir) {
  (void)save_dir;
  SDL_ShowOpenFileDialog(FilePicked, (void*)(intptr_t)Event::kSavesImported,
                         nullptr, nullptr, 0, nullptr, false);
}

void PromptText(const std::string& title, const std::string& initial,
                const std::string& tag) {
  (void)title;
  (void)initial;
  Event e;
  e.kind = Event::kTextEntered;
  e.ok = false;
  e.b = tag;
  Post(std::move(e));
}

void CheckForUpdate(const std::string& version) {
  (void)version;
  Log("update check: no HTTP on the PC test build");
  Event e;
  e.kind = Event::kUpdate;
  e.ok = false;
  e.a = "The update check needs the phone build.";
  Post(std::move(e));
}

void DownloadUpdate(const std::string& url, const std::string& sha256) {
  (void)url;
  (void)sha256;
  PostMessage("Downloading updates is a phone feature.");
}

void InstallUpdate() { PostMessage("Installing updates is a phone feature."); }

void ClearUpdate() { PostMessage("Clearing updates is a phone feature."); }

void FetchDriverFeed(const std::string& url) {
  (void)url;
  Log("driver feed: no HTTP on the PC test build");
  Event e;
  e.kind = Event::kDriverFeed;
  e.ok = false;
  e.a = "The driver feed needs the phone build.";
  Post(std::move(e));
}

void DownloadDriver(const std::string& url, const std::string& sha256) {
  (void)url;
  (void)sha256;
  PostMessage("Downloading drivers is a phone feature.");
}

void OpenUrl(const std::string& url) {
  if (SDL_OpenURL(url.c_str()) != 0)
    Log("cannot open %s: %s", url.c_str(), SDL_GetError());
}

void StartGame(const std::vector<std::string>& args,
               const std::string& game_address, const TouchChoice& touch) {
  (void)touch;
  Log("start game: the PC test build does not start the game");
  for (const std::string& a : args) Log("  arg: %s", a.c_str());
  Log("  game: %s", game_address.c_str());
  PostMessage("Starting the game needs the phone build.");
}

void EditTouchLayout(int size, int opacity) {
  (void)size;
  (void)opacity;
  PostMessage("Editing the touch layout needs the phone build.");
}

std::string DeviceKey() { return "desktop"; }

bool GameAlive() { return false; }

void KillGame() {}

void Quit() {
  SDL_Event e{};
  e.type = SDL_EVENT_QUIT;
  SDL_PushEvent(&e);
}

void ScreenSize(int& w, int& h) {
  w = 1280;
  h = 720;
}

bool PollEvent(Event& e) {
  std::lock_guard<std::mutex> lock(g_events_mutex);
  if (g_events.empty()) return false;
  e = g_events.front();
  g_events.pop_front();
  return true;
}

void Post(Event e) {
  std::lock_guard<std::mutex> lock(g_events_mutex);
  g_events.push_back(std::move(e));
}

}  // namespace mlauncher::platform
