// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: what the phone does for the native launcher.
//
// One header, two implementations: platform_android.cpp (calls into
// LauncherActivity.java over JNI) and platform_desktop.cpp (the PC test
// build: the same launcher in a phone-shaped window, so it can be checked
// without a phone).
//
// Everything slow or owned by the system (file pickers, copying DLC, the
// share sheet, GitHub) answers later with an Event; the UI thread collects
// them with PollEvent once per frame.
//
// The Java/native event bridge for this game: package
// com.unknuw.wwe2k17.unofficial, storage 0/WWE2K17, and only the Java
// methods the 2K17 LauncherActivity skeleton already has. The methods the
// Java side does not have yet are listed at the bottom of this file under
// JAVA GAPS: the native side calls them and logs clearly when they are
// missing, so a missing method is a visible TODO, never a silent no-op
// the player has to guess about. See work/2K17-LAUNCHER-NOTES.md for the
// exact Java methods to add.
#pragma once

#include <filesystem>
#include <string>
#include <vector>

#include "driver_feed.h"  // Event::offers
#include "update_check.h"  // Event::update

namespace mlauncher {

// A path as UTF-8 in a std::string (C++20's u8string() is a std::u8string).
inline std::string U8(const std::filesystem::path& p) {
  const std::u8string s = p.u8string();
  return std::string(s.begin(), s.end());
}

}  // namespace mlauncher

namespace mlauncher::platform {

namespace fs = std::filesystem;

struct Event {
  // The kind numbers match LauncherActivity.java's EV_* constants, in the
  // same order as LauncherActivity.java's EV_* constants. Only the kinds
  // the Java skeleton sends are listed here.
  enum Kind {
    kGamePicked = 0,      // a = the address (content:// or a path); ok = false: cancelled
    kDlcAdded = 1,        // a = what happened (shown)
    kSavesExported = 2,   // a = what happened
    kSavesImported = 3,   // a = what happened
    kUpdate = 4,          // update = GitHub's answer
    kBack = 5,            // Android's Back gesture
    kMessage = 6,         // a = text to show
    kDriverImported = 7,  // a = what happened (shown); ok = false: not imported
    kUpdateProgress = 8,  // a = "done total" bytes of the update's download
    kUpdateDownloaded = 9,  // ok = downloaded and checked; else a = why not
    kSongsAdded = 11,     // a = what happened (shown); b = the picker's purpose ("", or a stem); ok = false: nothing picked
    kTextEntered = 12,    // a = the text typed in PromptText, b = its tag; ok = false: cancelled
    kUserFolder = 13,     // a change of the player's files folder ended: ok = it changed; a = what happened ("" = cancelled)
    kLogosPicked = 14,    // a = what happened (shown); ok = false: nothing picked
    kVideoPicked = 15,    // a = the staged file's name; b = the picker's purpose; ok = false: nothing picked
    kDriverFeed = 16,     // a = a driver feed's GitHub answer (releases list), b = its address; ok = false: not fetched
    kTexturesPicked = 17, // a = what happened (shown); ok = false: nothing picked
  } kind = kMessage;
  bool ok = true;
  std::string a, b;
  launcher::UpdateInfo update;
  std::vector<driver_feed::Offer> offers;  // kDriverFeed: the packs the answer offers
};

// What the game's activity needs besides the command line (the touch
// controls). GameActivity reads EXTRA_TOUCH as four ints in this order:
// mode (0 automatic, 1 always, 2 off - TouchOverlay.MODE_*), size and
// opacity in percent, vibrate 0/1.
struct TouchChoice {
  int mode = 0, size = 100, opacity = 70;
  bool vibrate = false;
};

void Init(int argc, char** argv);
// The WWE 2K17 folder on the phone's storage (0/WWE2K17, or a folder the
// player picked): the working folder and the player-data folder, one path.
fs::path FilesDir();
// Where the player's own files are. UserFolder.java decides it (the one
// place); the game gets the same folders from GameActivity. state:
// "unasked" (never chosen yet), "default" (the WWE 2K17 folder on the
// phone's storage), "shared" (a folder the player picked), "moving" (a
// move has not finished), "lost" (the shared folder or All files access
// is gone). root holds mods/, dlc/ and game/; saves is the game's save
// folder (its --user_data_root); offered = the default folder offered
// first.
struct UserFolder {
  std::string state = "default";
  fs::path root, saves;
  std::string offered;
};
UserFolder GetUserFolder();
// how: "default" (the offered folder), "pick" (the system's folder
// picker). Asks for All files access when a shared folder needs it, moves
// the files, answers kUserFolder.
void ChangeUserFolder(const std::string& how);
// A name for the platform's log lines ("android" / "desktop").
const char* Name();
// The app's native library folder, where the bundled custom Vulkan
// drivers are (empty on the PC test build: no drivers to offer).
fs::path NativeLibDir();
// Where the player's own drivers are, one folder each with
// wwe2k17_driver.json (the phone: internal storage, getFilesDir()/drivers;
// the external files folder cannot hold loadable code). ImportDriver lets
// the player pick a driver .zip or .so and copies it there, answering
// with kDriverImported; the PC test build has no import (make the folders
// by hand).
fs::path DriversDir();
void ImportDriver(const fs::path& drivers_dir);

void PickGameFile();
// A path the launcher can read the picked game file through (the phone:
// /proc/self/fd/N of a file it opened from the address), or empty when it
// cannot be opened (moved, deleted, access lost).
std::string OpenGameFile(const std::string& address);
// Copies the files the player picks into `dlc_dir` (packs as they sit on
// the console's drive). The launcher passes the game's DLC inbox
// (the save folder's dlc_inbox): the game installs each pack once at
// start and deletes the inbox copy (src/wwe2k17_app.h InstallDlcInbox).
void AddDlc(const fs::path& dlc_dir);
// The mod pickers (the MODS page): each opens the system's file
// picker and copies what the player chose into a staging folder
// under the files folder, answering kSongsAdded / kLogosPicked /
// kVideoPicked / kTexturesPicked. stem "" = several songs, each
// keeping its name; a stem such as "343" = one file, saved as
// 343.<its extension>. purpose is the launcher's tag, carried back
// unchanged. The native side installs the staged files into the
// mods folder (see mods.h) and reports each one with
// ModSourceInstalled, which is what lets Java remove the picked
// original — a staged file that is never installed keeps its
// original.
void PickAudio(const fs::path& staging_dir, const std::string& stem);
void PickLogos(const fs::path& staging_dir);
void PickVideo(const fs::path& staging_dir, const std::string& purpose);
void PickTextures(const fs::path& staging_dir);
void ModSourceInstalled(const fs::path& staged_path);
// The system's share sheet with these files (logs).
void Share(const std::vector<fs::path>& files);
// A .zip of the save folder to a place the player picks / the save folder
// replaced from one (the old one kept as <save>.before_import).
void ExportSaves(const fs::path& save_dir);
void ImportSaves(const fs::path& save_dir);
// A one-line text box (renaming, or any short input), answers
// kTextEntered with the same tag.
void PromptText(const std::string& title, const std::string& initial,
                const std::string& tag);
void CheckForUpdate(const std::string& version);
// The launcher installs its own updates. DownloadUpdate fetches the
// release's APK (GitHub release downloads only) and checks its SHA-256
// (kUpdateProgress ..., then kUpdateDownloaded); InstallUpdate hands the
// file to Android's installer (the player taps Install); ClearUpdate
// deletes the downloaded file (the app is up to date).
void DownloadUpdate(const std::string& url, const std::string& sha256);
void InstallUpdate();
void ClearUpdate();
// Fetch a driver feed (one driver repo's GitHub releases; answers
// kDriverFeed) and download one offered pack (GitHub release downloads of
// the driver repos only; the pack is imported through DriverImport and
// answers kDriverImported, like a picked file). The phone's own driver
// stays the default: a pack is opt-in.
void FetchDriverFeed(const std::string& url);
void DownloadDriver(const std::string& url, const std::string& sha256);
void OpenUrl(const std::string& url);
// Starts the game with these arguments (game_address: the picked file,
// opened by the game's own process) and closes the launcher. The args
// carry the "@GAME_FD@" placeholder where GameActivity must put the
// opened game file.
void StartGame(const std::vector<std::string>& args,
               const std::string& game_address, const TouchChoice& touch);
// The touch controls' edit screen (TouchEditActivity) at this Size /
// Opacity; it saves FilesDir()/touch_layout.txt (no file = the default
// places).
void EditTouchLayout(int size, int opacity);
// What identifies this phone's GPU stack for the shader precompile's
// stamp - the build fingerprint (a system update can change the Vulkan
// driver, and with it the translator's device limits). "desktop" on the
// PC test build.
std::string DeviceKey();
// Whether the game's process (":game") is alive. Always false on the PC
// test build.
bool GameAlive();
// Ends the game's process (STOP on a stuck run). Nothing on the PC test
// build.
void KillGame();
// Leaves the app (Back on the main page).
void Quit();
// The screen's size in pixels, landscape (width >= height).
void ScreenSize(int& w, int& h);

bool PollEvent(Event& e);
void Post(Event e);  // any thread

// JAVA GAPS (LauncherActivity.java methods the native side calls, but
// the Java side does not have yet - see work/2K17-LAUNCHER-NOTES.md.
// Closed in round 4: jStartGame, jDownloadUpdate, jInstallUpdate,
// jClearUpdate, jDownloadDriver, jOpenUrl, jGameAlive, jKillGame,
// jQuit, jModSourceInstalled, jPickAudio, jPickLogos, jPickVideo.
// Closed in round 5: jEditTouch (its screen, TouchEditActivity, is in
// the repo now).
// Closed in round 6: the mod pickers' native handling — jPickAudio /
// jPickLogos / jPickVideo now open real pickers and copy into the
// staging folders, and jPickTextures joins them. What is left behind
// them is game-side, not Java: the texture-pack reader is still a
// stub, and the game has no music / logo / video / superstar reader
// yet (see work/2K17-MODS.md).
// Present in Java: jFilesDir, jDriversDir, jImportDriver, jScreenSize,
// jPickGame, jOpenFd, jAddDlc, jPromptText, jShare, jExportSaves,
// jImportSaves, jUserFolder, jChangeUserFolder, jCheckUpdate,
// jFetchDriverFeed, jStartGame, jDownloadUpdate, jInstallUpdate,
// jClearUpdate, jDownloadDriver, jOpenUrl, jEditTouch, jGameAlive,
// jKillGame, jQuit, jModSourceInstalled, jPickAudio, jPickLogos,
// jPickVideo, jPickTextures, nativeEvent.

}  // namespace mlauncher::platform
