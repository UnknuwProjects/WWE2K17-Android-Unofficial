// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: checking GitHub for a newer release.
//
// Update check: same release layout and version compare as the
// sibling port, adapted to this repo. The release assets of this port are named
//   wwe2k17-android-<version>.apk
// and the tags are android-v<version>, for example android-v1.0.0 or
// android-v1.0.0.1. The asset name must match what build_apk.ps1 writes;
// the launcher's update check cannot find a file named differently.
//
// Pure (no includes beyond the standard library): the caller fetches the
// JSON and hands the body to ReadAndroidRelease.
//
// Header-only: both launcher translation units (mobile_main.cpp and
// platform_android.cpp, via mobile_platform.h) include this file, so the
// helpers below must be inline — a plain definition here would be
// emitted once per unit and fail the link with duplicate symbols.
#pragma once

#include <cctype>
#include <cstring>
#include <string>

namespace mlauncher::launcher {

struct UpdateInfo {
  bool has = false;  // true: GitHub's answer held an Android release asset
  std::string version;  // "1.0.0" or "1.0.0.1" (the tag without android-v)
  std::string download_url;  // the APK download address
  std::string sha256;        // lower-case hex of the asset (from the release notes)
};

// Is "version" the same or newer than "current"? The last number is the
// hotfix: 1.0.0.1 is newer than 1.0.0. A release that does not parse is
// treated as newer, because a badly named tag still means a real release,
// and the player can decide.
inline bool IsNewer(const std::string& version, const std::string& current) {
  auto part = [](const std::string& v, int n, bool& bad) {
    size_t at = 0;
    for (int i = 0; i < n; ++i) {
      at = v.find('.', at);
      if (at == std::string::npos) return 0;
      ++at;
    }
    if (at >= v.size()) return 0;
    int d = 0;
    for (size_t i = at; i < v.size() && v[i] != '.'; ++i) {
      if (v[i] < '0' || v[i] > '9') {
        bad = true;
        return d;
      }
      d = d * 10 + (v[i] - '0');
    }
    return d;
  };
  bool bad_version = false, bad_current = false;
  for (int i = 0; i < 4; ++i) {
    const int a = part(version, i, bad_version);
    const int b = part(current, i, bad_current);
    if (a != b) return a > b;
  }
  return bad_version || bad_current;
}

// Is this the URL the updater may download? GitHub release downloads of
// this port's own assets only - never a bare github.com or object
// storage address, and never a .apk from anywhere else.
inline bool IsOurAssetUrl(const std::string& url) {
  if (url.rfind("https://github.com/UnknuwProjects/WWE2K17-Android-Unofficial/", 0) != 0 &&
      url.rfind("https://objects.githubusercontent.com/", 0) != 0)
    return false;
  return url.ends_with(".apk");
}

// Reads the tag and body of one release's JSON (a GitHub releases/latest
// answer). The notes carry the SHA-256 the build wrote as
// "sha256:<hex>"; the file is skipped when no
// digest is found.
inline UpdateInfo ReadAndroidRelease(const std::string& body) {
  UpdateInfo out;
  const std::string tag = "\"tag_name\":\"";
  const size_t at = body.find(tag);
  if (at == std::string::npos) return out;
  const size_t value = at + tag.size();
  const size_t end = body.find('"', value);
  if (end == std::string::npos) return out;
  const std::string name = body.substr(value, end - value);
  if (name.rfind("android-v", 0) != 0) return out;
  out.version = name.substr(strlen("android-v"));
  const std::string prefix = "wwe2k17-android-";
  const std::string suffix = ".apk\"";
  const size_t pick = body.find(prefix);
  if (pick == std::string::npos) return out;
  const size_t close = body.find(suffix, pick);
  if (close == std::string::npos) return out;
  // The URL belongs to this asset, not to the text around it: walk back
  // to the "browser_download_url":" that opens this asset.
  const std::string url_key = "\"browser_download_url\":\"";
  size_t url_at = body.rfind(url_key, pick);
  if (url_at == std::string::npos) return out;
  url_at += url_key.size();
  const size_t url_end = body.find('"', url_at);
  if (url_end == std::string::npos) return out;
  out.download_url = body.substr(url_at, url_end - url_at);
  const std::string sha_key = "sha256:";
  const size_t sha_at = body.find(sha_key);
  if (sha_at == std::string::npos) return out;
  const size_t sha_begin = sha_at + sha_key.size();
  size_t sha_end = sha_begin;
  while (sha_end < body.size() &&
         ((body[sha_end] >= '0' && body[sha_end] <= '9') ||
          (body[sha_end] >= 'a' && body[sha_end] <= 'f') ||
          (body[sha_end] >= 'A' && body[sha_end] <= 'F')))
    ++sha_end;
  if (sha_end - sha_begin != 64) return out;
  out.sha256 = body.substr(sha_begin, 64);
  for (char& c : out.sha256) c = char(std::tolower((unsigned char)c));
  out.has = true;
  return out;
}

}  // namespace mlauncher::launcher
