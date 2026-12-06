// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the GPU driver pack feed.
//
// The phone's own driver stays the default: a pack is opt-in. The feed
// is a GitHub releases answer from a driver repo, parsed into the offers
// below. The feed list is the one LauncherActivity.java already allows
// (its DRIVER_FEED_REPOS: six driver repos — the driver packs are
// game-independent). Each pack still
// must be tested against reblue before it is marked recommended for
// 2K17: a driver that works on one renderer is not proven on another.
// Until then every source has recommended = false and the feed page
// offers the packs without a "recommended" badge. See
// work/2K17-LAUNCHER-NOTES.md.
//
// A pack the game already ships is not offered (OffersFiltered), and the
// one the player picked is the active one: the game still needs the
// 2K17 driver cvar to tell the renderer which pack to load (no 2K17
// counterpart exists yet - a TODO for the game side).
//
// Pure (no includes beyond the standard library): the caller fetches the
// JSON and hands the body to ParseDriverFeed.
#pragma once

#include <cctype>
#include <string>
#include <vector>

namespace mlauncher::driver_feed {

// One driver pack from a feed.
struct Offer {
  std::string name;        // "Turnip 25.1.0" (the pack's release tag)
  std::string url;         // the .zip download address
  std::string sha256;      // lower-case hex, when the release lists one
  long long size = 0;      // the .zip's size in bytes
  std::string gpu_family;  // "adreno" | "mali" | "exynos"
  std::string driver_name;  // what the pack is, without the version
  bool recommended = false;  // this pack is the one to try first for its family
  std::string note;  // one line about the pack (what it fixes, or the warning)
};

// One driver feed: one driver repo's GitHub releases, filtered to one
// GPU family. The addresses below are exactly the six LauncherActivity
// allows (DRIVER_FEED_REPOS); a different address is refused by Java,
// so the native side must not invent one. `recommended` stays false on
// every source until that pack is tested against reblue - then the one
// pack per family that is the first try gets it.
struct FeedSource {
  const char* label;  // "Turnip (Adreno)"
  const char* url;    // the GitHub releases API address
  const char* gpu_family;  // "adreno" | "mali" | "exynos"
  const char* driver_name;  // what the pack is, without the version
  const char* note;   // one line about the pack
  bool recommended;   // this pack is the one to try first for its family
};

inline const FeedSource kFeedSources[] = {
    {"Turnip (Adreno)",
     "https://api.github.com/repos/bmdhacks/armsx2-turnip/releases?per_page=5",
     "adreno", "Turnip", "Turnip for Adreno GPUs.", false},
    {"MaliSX2 (Mali)",
     "https://api.github.com/repos/bmdhacks/malisx2/releases?per_page=5",
     "mali", "MaliSX2", "MaliSX2 for Mali GPUs.", false},
    {"Adreno Tools Drivers (Adreno)",
     "https://api.github.com/repos/StevenMXZ/Adreno-Tools-Drivers/releases?per_page=5",
     "adreno", "Adreno Tools Drivers", "Adreno driver packs.", false},
    {"ExynosTools (Exynos)",
     "https://api.github.com/repos/WearyConcern1165/ExynosTools/releases?per_page=5",
     "exynos", "ExynosTools", "Exynos driver packs.", false},
    {"PanVK (Mali)",
     "https://api.github.com/repos/JimVulkan/mali-panvk/releases?per_page=5",
     "mali", "PanVK", "PanVK for Mali GPUs.", false},
    {"RADV Xclipse (Exynos)",
     "https://api.github.com/repos/JimVulkan/radv-xclipse/releases?per_page=5",
     "exynos", "RADV Xclipse", "RADV Xclipse for Exynos GPUs.", false},
};
inline constexpr int kFeedSourceCount =
    int(sizeof(kFeedSources) / sizeof(kFeedSources[0]));

// Which offer (name or address) is already on the phone: the same driver
// name at the same version, or the same address.
inline bool SameOffer(const Offer& a, const Offer& b) {
  if (a.driver_name == b.driver_name) return a.name == b.name;
  return !a.url.empty() && a.url == b.url;
}

// Which offer (name or address) is already on the phone: the same driver
// name at the same version, or the same address. `installed` are the
// packs already in the drivers folder.
inline std::vector<Offer> FilterInstalled(const std::vector<Offer>& offers,
                                          const std::vector<Offer>& installed) {
  std::vector<Offer> out;
  for (const Offer& o : offers) {
    bool known = false;
    for (const Offer& i : installed)
      if (SameOffer(o, i)) {
        known = true;
        break;
      }
    if (!known) out.push_back(o);
  }
  return out;
}

// Reads one release's JSON (a GitHub releases answer) into the offers
// from that repo: the release's assets named "*.zip". The SHA-256 comes
// from the release's notes when they list "name: <sha256>" (as the driver
// repos do); without a digest the offer carries none, and the launcher
// must not download it.
inline std::vector<Offer> ParseDriverFeed(const std::string& body,
                                          const FeedSource& source) {
  std::vector<Offer> out;
  const std::string tag_key = "\"tag_name\":\"";
  const size_t tag_at = body.find(tag_key);
  if (tag_at == std::string::npos) return out;
  const size_t tag_begin = tag_at + tag_key.size();
  const size_t tag_end = body.find('"', tag_begin);
  if (tag_end == std::string::npos) return out;
  const std::string tag = body.substr(tag_begin, tag_end - tag_begin);
  const std::string asset_key = "\"browser_download_url\":\"";
  size_t at = 0;
  while (true) {
    const size_t url_at = body.find(asset_key, at);
    if (url_at == std::string::npos) break;
    const size_t url_begin = url_at + asset_key.size();
    const size_t url_end = body.find('"', url_begin);
    if (url_end == std::string::npos) break;
    const std::string url = body.substr(url_begin, url_end - url_begin);
    at = url_end;
    if (!url.ends_with(".zip")) continue;
    Offer o;
    o.name = tag;
    o.url = url;
    o.gpu_family = source.gpu_family;
    o.driver_name = source.driver_name;
    o.recommended = source.recommended;
    o.note = source.note;
    // The asset's size, when the JSON lists it after the URL.
    const std::string size_key = "\"size\":";
    const size_t size_at = body.find(size_key, url_end);
    if (size_at != std::string::npos) {
      const size_t n = size_at + size_key.size();
      long long v = 0;
      for (size_t i = n; i < body.size() && body[i] >= '0' && body[i] <= '9'; ++i)
        v = v * 10 + (body[i] - '0');
      o.size = v;
    }
    // The SHA-256 for this asset, when the release notes list it.
    const size_t file_at = url.find_last_of('/');
    const std::string file = (file_at == std::string::npos) ? url : url.substr(file_at + 1);
    const std::string sha_key = file + ": ";
    const size_t sha_at = body.find(sha_key);
    if (sha_at != std::string::npos) {
      const size_t sha_begin = sha_at + sha_key.size();
      size_t sha_end = sha_begin;
      while (sha_end < body.size() &&
             ((body[sha_end] >= '0' && body[sha_end] <= '9') ||
              (body[sha_end] >= 'a' && body[sha_end] <= 'f') ||
              (body[sha_end] >= 'A' && body[sha_end] <= 'F')))
        ++sha_end;
      if (sha_end - sha_begin == 64) {
        o.sha256 = body.substr(sha_begin, 64);
        for (char& c : o.sha256) c = char(std::tolower((unsigned char)c));
      }
    }
    out.push_back(o);
  }
  return out;
}

}  // namespace mlauncher::driver_feed
