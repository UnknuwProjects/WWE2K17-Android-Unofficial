// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the MODS page's file rules.
//
// What the game actually reads today, and what is only staged:
//   - DLC: real. The game installs STFS packs from userdata/dlc_inbox/
//     at start (src/wwe2k17_app.h InstallDlcInbox) and deletes the
//     inbox copy once installed. The DLC page copies picked packs
//     straight into that inbox; see the DLC page, not this file.
//   - Texture packs: real since round 31. The reader lives in
//     src/native/wwe2k17_texture_packs.cpp (wwe12::texture_packs):
//     it indexes <mods>/textures/ once, at the first texture the
//     game shows, and the renderer replaces that texture when its
//     content hash matches a pack file (Build2DMirror in
//     src/reblue/gpu/native_texture_mirror.cpp). A pack is a .png or
//     .dds whose name ends with _<hash16> (or is <hash16>), the rule
//     below; the launcher stages packs into <mods>/textures/ in
//     exactly that layout, so they are already in place when the
//     game starts. See work/2K17-MODS.md for the formats, the
//     limits, and what the reader cannot replace (cube / volume
//     textures, movie planes).
//   - Music: real since round 61. The player lives in
//     src/music_player.h: it indexes <mods>/music/new/ once at start
//     and plays a staged .wav named Play_MUS_<id>_<var>_<mode>_0.wav
//     after a wrestler's theme, instead of the game's own theme
//     (the proven slot list is assets/launcher/music_slots.txt).
//     WAV only — no other format
//     has a decoder in this repo.
//   - Logos: staged only. The 2K17 game has no logo writer for the
//     save — nothing in src/ reads <mods>/logos yet.
//   - Videos: the redirect exists (src/video_redirect.h) but is off by
//     default: it only takes effect once the file-open probe
//     (--wwe2k17_log_file_opens) names the guest path the game actually
//     opens, and a staged .bk2 must carry the game's own titantron name
//     (ent_0100_0_0.bk2). See work/2K17-VIDEO-REDIRECT.md.
//     The picker + move machinery below is real (pick, verify, move,
//     then the picked original goes), and the files land in the
//     layout the reader uses; the MODS page marks each category by
//     what it actually does.
//   - Superstars: nothing. There is no superstar importer in this
//     game, so the MODS page has no button for it, only the note.
//
// The move rule (the player's own decision): installing a mod moves
// the picked file, it does not copy
// it — so the phone does not hold the same file twice. The picked
// original is removed only after the installed copy is verified
// whole (Java's ModSourceDelete, called from jModSourceInstalled
// once this file reports the staged file installed); a failed or
// cancelled install leaves the original alone, and an original
// that cannot be removed (SAF permission) stays as a copy while
// the install still goes through.
//
// Music mods: header-only file rules, .part files, slots kept by
// the game, adapted to what 2K17 reads: no slot ids (the 2K17 game
// has no music id map), no per-wrestler themes, no
// logo decode (no save writer to feed yet), and the texture-pack
// name rule from wwe12_texture_packs.h.
#pragma once

#include <algorithm>
#include <cctype>
#include <filesystem>
#include <string>
#include <vector>

namespace mlauncher::mods {

namespace fs = std::filesystem;

inline std::string U8s(const fs::path& p) {
  const std::u8string s = p.u8string();
  return std::string(s.begin(), s.end());
}
inline std::string Lower(std::string s) {
  for (auto& c : s) c = char(std::tolower(static_cast<unsigned char>(c)));
  return s;
}

enum class Kind { kTextures, kMusic, kLogos, kVideos };

inline const char* KindName(Kind k) {
  switch (k) {
    case Kind::kTextures: return "texture pack";
    case Kind::kMusic: return "song";
    case Kind::kLogos: return "picture";
    case Kind::kVideos: return "video";
  }
  return "file";
}

// The same kind names in Indonesian, for the install status line when
// the launcher runs in Indonesian (mobile_main.cpp: "2 lagu terpasang").
inline const char* KindNameId(Kind k) {
  switch (k) {
    case Kind::kTextures: return "paket tekstur";
    case Kind::kMusic: return "lagu";
    case Kind::kLogos: return "gambar";
    case Kind::kVideos: return "video";
  }
  return "file";
}

// <root>/mods/... — root is the player's files folder (GetUserFolder).
inline fs::path ModsDir(const fs::path& root) { return root / "mods"; }
inline fs::path TexturesDir(const fs::path& root) { return ModsDir(root) / "textures"; }
inline fs::path MusicDir(const fs::path& root) { return ModsDir(root) / "music" / "new"; }
inline fs::path LogosDir(const fs::path& root) { return ModsDir(root) / "logos"; }
inline fs::path VideosDir(const fs::path& root) { return ModsDir(root) / "videos"; }
inline fs::path KindDir(const fs::path& root, Kind k) {
  switch (k) {
    case Kind::kTextures: return TexturesDir(root);
    case Kind::kMusic: return MusicDir(root);
    case Kind::kLogos: return LogosDir(root);
    case Kind::kVideos: return VideosDir(root);
  }
  return ModsDir(root);
}

// The system picker drops what the player chose here, one folder per
// kind (.incoming): a file is installed from
// staging into its final folder, never straight from the picker.
inline fs::path StagingDir(const fs::path& files_dir, Kind k) {
  const char* sub = "";
  switch (k) {
    case Kind::kTextures: sub = "textures"; break;
    case Kind::kMusic: sub = "music"; break;
    case Kind::kLogos: sub = "logos"; break;
    case Kind::kVideos: sub = "videos"; break;
  }
  return files_dir / "staging" / sub;
}

inline constexpr const char* kSongExts[] = {".mp3", ".m4a", ".wav", ".flac",
                                            ".wma", ".aac", ".ogg", ".opus",
                                            ".oga", ".mp4"};  // (= the Java picker's list)
inline constexpr const char* kVideoExts[] = {".mp4", ".mov", ".mkv",
                                             ".bik2"};  // the game plays Bink 2

inline bool HasExt(const fs::path& f, const char* const* exts, size_t n) {
  const std::string ext = Lower(U8s(f.extension()));
  for (size_t i = 0; i < n; ++i)
    if (ext == exts[i]) return true;
  return false;
}
inline bool IsSongFile(const fs::path& f) {
  return HasExt(f, kSongExts, sizeof(kSongExts) / sizeof(*kSongExts));
}
inline bool IsVideoFile(const fs::path& f) {
  return HasExt(f, kVideoExts, sizeof(kVideoExts) / sizeof(*kVideoExts));
}

// A texture pack file, by wwe12_texture_packs.h's rule: a .png or .dds
// whose name ends with _<16 hex digits> (or is exactly 16 hex digits).
inline bool IsTexturePackFile(const fs::path& f) {
  const std::string ext = Lower(U8s(f.extension()));
  if (ext != ".png" && ext != ".dds") return false;
  const std::string stem = Lower(U8s(f.stem()));
  const std::string hash = stem.size() >= 17 && stem[stem.size() - 17] == '_'
                               ? stem.substr(stem.size() - 16)
                               : (stem.size() == 16 ? stem : "");
  if (hash.size() != 16) return false;
  for (char c : hash)
    if (!std::isxdigit(static_cast<unsigned char>(c))) return false;
  return true;
}

inline bool IsKindFile(Kind k, const fs::path& f) {
  switch (k) {
    case Kind::kTextures: return IsTexturePackFile(f);
    case Kind::kMusic: return IsSongFile(f);
    case Kind::kLogos: return true;  // Java already checked it is a picture the phone can open
    case Kind::kVideos: return IsVideoFile(f);
  }
  return false;
}

// The files of one kind, installed, sorted by name.
inline std::vector<fs::path> ListKind(const fs::path& root, Kind k) {
  std::vector<fs::path> out;
  std::error_code ec;
  const fs::path dir = KindDir(root, k);
  if (!fs::is_directory(dir, ec)) return out;
  for (const auto& e : fs::directory_iterator(dir, ec))
    if (e.is_regular_file(ec)) out.push_back(e.path());
  std::sort(out.begin(), out.end());
  return out;
}

// Deletes one installed mod file. Only a file under the mods folder
// may go: a path outside it is refused, never removed.
inline std::string RemoveMod(const fs::path& root, const fs::path& file) {
  std::error_code ec;
  const fs::path mods = fs::weakly_canonical(ModsDir(root), ec);
  const fs::path target = fs::weakly_canonical(file, ec);
  const std::string m = U8s(mods), t = U8s(target);
  if (t.size() <= m.size() || t.compare(0, m.size(), m) != 0 ||
      t[m.size()] != '/' )
    return "not a mod file";
  if (!fs::remove(target, ec))
    return ec ? "remove failed: " + ec.message() : "file not found";
  return "";
}

struct Installed {
  fs::path staged;  // the staged file, for ModSourceInstalled
  fs::path final;   // where it landed in the mods folder
};

struct InstallResult {
  std::vector<Installed> installed;
  int skipped = 0;      // staged files that are not this kind
  std::string failed;   // the first failure, "" when none
};

// Installs what the picker staged: each file is copied whole to a
// .part file in its final folder first, renamed only when whole, and
// its size checked against the staged copy. A file that is not this
// kind is skipped (counted, left staged). The staged files stay
// until the caller reports each installed one with
// ModSourceInstalled and removes the staged copy itself — a staged
// file whose install failed is never reported, so its picked
// original is never touched.
inline InstallResult InstallStaged(const fs::path& root,
                                   const fs::path& files_dir, Kind k) {
  InstallResult r;
  const fs::path staging = StagingDir(files_dir, k);
  const fs::path dst_dir = KindDir(root, k);
  std::error_code ec;
  if (!fs::is_directory(staging, ec)) return r;
  fs::create_directories(dst_dir, ec);
  if (ec) {
    r.failed = "could not make " + U8s(dst_dir) + ": " + ec.message();
    return r;
  }
  std::vector<fs::path> staged;
  for (const auto& e : fs::directory_iterator(staging, ec))
    if (e.is_regular_file(ec)) staged.push_back(e.path());
  std::sort(staged.begin(), staged.end());
  for (const fs::path& src : staged) {
    if (!IsKindFile(k, src)) {
      ++r.skipped;
      continue;
    }
    const fs::path dst = dst_dir / src.filename();
    const fs::path tmp = dst_dir / (U8s(src.filename()) + ".part");
    const auto want = fs::file_size(src, ec);
    if (ec) {
      if (r.failed.empty()) r.failed = "cannot read " + U8s(src.filename());
      continue;
    }
    fs::copy_file(src, tmp, fs::copy_options::overwrite_existing, ec);
    if (ec) {
      fs::remove(tmp, ec);
      if (r.failed.empty())
        r.failed = "copy failed: " + U8s(src.filename());
      continue;
    }
    const auto got = fs::file_size(tmp, ec);
    if (ec || got != want) {
      fs::remove(tmp, ec);
      if (r.failed.empty())
        r.failed = "the file came out short: " + U8s(src.filename());
      continue;
    }
    fs::rename(tmp, dst, ec);
    if (ec) {
      fs::remove(tmp, ec);
      if (r.failed.empty())
        r.failed = "cannot put in place: " + U8s(src.filename());
      continue;
    }
    r.installed.push_back(Installed{src, dst});
  }
  return r;
}

}  // namespace mlauncher::mods
