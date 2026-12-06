// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the seed files the launcher installs before PLAY.
//
// The game cannot convert its own shaders on a phone (its translator is DXC, a Windows DLL), so
// the preconverted shaders ship as a seed file in the APK's assets and the launcher installs
// them into the cache folder (saves/cache/, the game's --cache_root) before PLAY. The two
// pipeline seeds ride the same way: they only cut first-start stutter, they never fix a black
// picture, so a missing one is a warning, never a refusal.
//
//   shader_seed.bin        the game's preconverted shaders (tools/make_shader_seed.ps1, from the
//                          PC build's cache/native_shaders.bin). Byte-identical to that cache
//                          file: magic W2KS, a converter tag, then (hash, spec_mask, size,
//                          smol-v) records. The game (src/native/wwe2k17_shader_cache.cpp)
//                          loads it unchanged; a record the seed does not have stays black.
//   pipelines_seed.w12p    the pipelines recorded on the PC (tools/package.ps1's pipelines.bin),
//                          read by src/reblue/gpu/pipeline/pso_recorder.cpp.
//   declarations_seed.w12d the vertex declarations recorded on the PC
//                          (tools/package.ps1's declarations.bin), read by
//                          src/native/svr_resources.cpp.
//
// Install rules (the same shape as mods.h: write via .part, verify, rename — an interrupted
// install never leaves a half file for the game to read):
//   - The shader seed is reinstalled only when its tag changed (the first 8 bytes carry the
//     magic + the converter tag, so a multi-megabyte compare is one read of 8 bytes). The tag
//     also changes when the APK was rebuilt with a new seed, so an update is picked up at the
//     next PLAY without the player doing anything.
//   - The two small pipeline seeds are reinstalled when their bytes differ (they are small
//     enough to compare whole).
// A seed the APK does not have is not an error here — the caller says so (the game picture
// stays black without the shader seed, and the launcher shows that on HOME). Nothing here
// deletes a seed: a stale one is overwritten by the next install.
#pragma once

#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>

namespace mlauncher::seed_files {

namespace fs = std::filesystem;

// The asset names (flat in the APK's assets/, copied by tools/android/build_apk.ps1) and the
// file names under the cache folder.
inline constexpr const char* kShaderSeedAsset = "shader_seed.bin";
inline constexpr const char* kShaderSeedFile = "shader_seed.bin";
inline constexpr const char* kPipelinesSeedAsset = "pipelines_seed.w12p";
inline constexpr const char* kPipelinesSeedFile = "pipelines_seed.w12p";
inline constexpr const char* kDeclSeedAsset = "declarations_seed.w12d";
inline constexpr const char* kDeclSeedFile = "declarations_seed.w12d";
// The Indonesian payload: the game's Indonesian strings
// (tools/indonesian/build_payload.py, from the p40 string table).
// The game (src/indonesian_strings.h) reads it from the cache folder
// when the launcher picked language "id"; a build without one plays in
// English, so a missing asset is a note, never a refusal.
inline constexpr const char* kIndonesianAsset = "indonesian_strings.bin";
inline constexpr const char* kIndonesianFile = "indonesian_strings.bin";
// The music slot table: the proven theme list (assets/launcher/music_slots.txt) the
// staged-music player (src/music_player.h) reads from the cache folder.
// A build without one plays every theme stock, so a missing asset is a
// note, never a refusal — but a present file with the wrong content is a
// bug, and the install below refuses it.
inline constexpr const char* kMusicSlotsAsset = "music_slots.txt";
inline constexpr const char* kMusicSlotsFile = "music_slots.txt";

// The seed file's first 8 bytes: magic W2KS + the converter tag (CommonTag() in
// src/native/wwe2k17_shader_cache.cpp). False when the bytes are not a seed file at all.
inline bool ReadTag(const uint8_t* data, size_t size, uint32_t& tag) {
  if (!data || size < 8)
    return false;
  static constexpr uint8_t kMagic[4] = {'W', '2', 'K', 'S'};
  if (std::memcmp(data, kMagic, 4) != 0)
    return false;
  std::memcpy(&tag, data + 4, 4);
  return true;
}

// Writes bytes to path via path.part (verified whole, then renamed): an interrupted write never
// leaves a half file behind. False when the write or the rename failed.
inline bool WriteViaPart(const fs::path& path, const uint8_t* data, size_t size) {
  std::error_code ec;
  const fs::path part = path.string() + ".part";
  {
    std::ofstream out(part, std::ios::binary | std::ios::trunc);
    if (!out)
      return false;
    out.write(reinterpret_cast<const char*>(data), std::streamsize(size));
    out.flush();
    if (!out)
      return false;
  }
  if (fs::file_size(part, ec) != size || ec)
    return false;
  fs::rename(part, path, ec);
  return !ec;
}

enum class InstallResult { kInstalled, kUpToDate, kWriteFailed };

// Installs the shader seed from the APK asset's bytes into the cache folder. The installed copy
// is replaced only when its tag differs from the asset's (a new APK with a new seed), so PLAY
// after PLAY costs one 8-byte read. `note` says what happened, for the launcher's log.
inline InstallResult InstallShaderSeed(const uint8_t* asset, size_t asset_size,
                                       const fs::path& cache_dir, std::string& note) {
  uint32_t asset_tag = 0;
  if (!ReadTag(asset, asset_size, asset_tag)) {
    note = "shader_seed.bin in this build is not a seed file (bad magic): ignored";
    return InstallResult::kWriteFailed;
  }
  std::error_code ec;
  fs::create_directories(cache_dir, ec);
  const fs::path target = cache_dir / kShaderSeedFile;
  if (fs::is_regular_file(target, ec)) {
    std::ifstream in(target, std::ios::binary);
    uint8_t head[8] = {};
    if (in && in.read(reinterpret_cast<char*>(head), 8)) {
      uint32_t installed_tag = 0;
      if (ReadTag(head, 8, installed_tag) && installed_tag == asset_tag) {
        note = "shader seed already installed";
        return InstallResult::kUpToDate;
      }
    }
  }
  if (!WriteViaPart(target, asset, asset_size)) {
    note = "could not write the shader seed (no space or no access to the cache folder?)";
    return InstallResult::kWriteFailed;
  }
  note = "shader seed installed";
  return InstallResult::kInstalled;
}

// Installs one of the small pipeline seeds from the APK asset's bytes into the cache folder,
// replacing the installed copy only when the bytes differ. `note` says what happened.
inline InstallResult InstallIfDifferent(const uint8_t* asset, size_t asset_size,
                                        const fs::path& cache_dir, const char* filename,
                                        std::string& note) {
  std::error_code ec;
  fs::create_directories(cache_dir, ec);
  const fs::path target = cache_dir / filename;
  if (fs::is_regular_file(target, ec) && fs::file_size(target, ec) == asset_size) {
    std::ifstream in(target, std::ios::binary);
    std::string installed((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (installed.size() == asset_size &&
        std::memcmp(installed.data(), asset, asset_size) == 0) {
      note = std::string(filename) + " already installed";
      return InstallResult::kUpToDate;
    }
  }
  if (!WriteViaPart(target, asset, asset_size)) {
    note = std::string("could not write ") + filename;
    return InstallResult::kWriteFailed;
  }
  note = std::string(filename) + " installed";
  return InstallResult::kInstalled;
}

// Installs the Indonesian payload from the APK asset's bytes into the
// cache folder, replacing the installed copy only when the bytes
// differ (a new APK with more translations is picked up at the next
// PLAY without the player doing anything). The magic is checked first,
// so a file that is not a payload can never be installed as one.
inline InstallResult InstallIndonesianPayload(const uint8_t* asset, size_t asset_size,
                                              const fs::path& cache_dir, std::string& note) {
  if (!asset || asset_size < 16 || std::memcmp(asset, "INDOSTR1", 8) != 0) {
    note = "indonesian_strings.bin in this build is not an Indonesian payload (bad magic): ignored";
    return InstallResult::kWriteFailed;
  }
  return InstallIfDifferent(asset, asset_size, cache_dir, kIndonesianFile, note);
}

// Installs the music slot table from the APK asset's bytes into the
// cache folder, replacing the installed copy only when the bytes
// differ (a new APK with a corrected slot map is picked up at the
// next PLAY without the player doing anything). The first line is
// checked first, so a file that is not the slot table can never be
// installed as one — the player trusts it as the theme allowlist.
inline InstallResult InstallMusicSlots(const uint8_t* asset, size_t asset_size,
                                       const fs::path& cache_dir, std::string& note) {
  constexpr const char* kHeader = "# WWE 2K17 music slot map";
  if (!asset || asset_size < std::strlen(kHeader) ||
      std::memcmp(asset, kHeader, std::strlen(kHeader)) != 0) {
    note = "music_slots.txt in this build is not the WWE 2K17 music slot map (bad header): ignored";
    return InstallResult::kWriteFailed;
  }
  return InstallIfDifferent(asset, asset_size, cache_dir, kMusicSlotsFile, note);
}

}  // namespace mlauncher::seed_files
