// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the texture-pack reader (round 31).
//
// This is the real implementation behind src/native/wwe12_texture_packs.h.
// Before this round the four functions were stubs in
// src/native/wwe2k17_native_stubs.cpp (Active() returned false), so the
// hook in the renderer never fired. The hook itself was already there
// and is untouched: src/reblue/gpu/native_texture_mirror.cpp,
// Build2DMirror(), under SVR_NATIVE_RENDERER — every 2D DXT1/3/5 or
// RGBA8 texture it builds hashes its top level with HashBlocks() and,
// when Find() answers, shows the replacement instead. That is the whole
// hook point: no VFS mount, no guest file open, nothing in the game is
// re-routed. (Another port mounts the mods folder as a guest device
// and redirects opens instead, because its game opens loose files by
// path; 2K17's textures reach the renderer as guest memory,
// so the replacement happens where the mirror is built.)
//
// Where packs live: <user_data_root>/mods/textures/, the folder the
// launcher already stages packs into (src/launcher_mobile/mods.h) —
// the player's files folder, 0/WWE2K17 by default. On a PC build the
// fallback is "textures" beside the exe, the layout
// wwe12_texture_packs.h promises. Files are indexed once, on the first
// texture the game shows; a pack added while the game runs needs a
// restart, and the first show of a replaced texture pays its decode.
//
// Formats: .dds (DXT1/3/5, or uncompressed 32-bit RGBA, with its own
// mip chain kept) and .png (8-bit, colour types 0/2/3/4/6,
// non-interlaced; a box-filtered mip chain is built, as the header
// promises). The file name carries the hash, the same rule the
// launcher enforces: _<16 hex digits> (or exactly 16 hex digits).
// Of two files with one hash, the first by path wins.
//
// What this does NOT replace, by construction of the hook: cube and
// volume textures (BuildCubeMirror / BuildVolumeMirror never ask),
// 16-bit packed formats, and the Bink movie planes (single-channel
// k_8, rebuilt 30 times a second). Those keep the game's own pixels.
//
// Cvars: wwe12_texture_packs (on by default; off turns the reader off
// entirely) and wwe12_texture_dump (off by default; on writes every
// texture shown, once per hash, as <wxh>_<format>_<hash16>.png under
// <user_data_root>/texture_dumps/, with the fetch swizzle applied, as
// it looks in the game — the names the dump writes are the names a
// pack file must carry to replace that texture).
//
// Threading: Find() runs under the renderer's mirror mutex (the caller
// holds it), so this file takes only its own mutex and never calls
// back into the renderer. A pack file is decoded once and cached;
// a file that fails to decode is remembered as failed, not retried
// on every frame that shows the texture.
//
// Picked up by the build with no CMake change:
// cmake/native_renderer.cmake globs src/native/*.cpp into the native
// targets, and it defines SVR_NATIVE_RENDERER=1 for them — including
// the Android library (CMakeLists.txt calls
// wwe2k17_add_native_renderer(wwe2k17) on Android). The #else branch
// below keeps the stub behaviour for any target built without it.

#include "wwe12_texture_packs.h"

#if defined(SVR_NATIVE_RENDERER)

#include <xxhash.h>

#include <rex/cvar.h>
#include <rex/filesystem.h>
#include <rex/logging.h>
#include <rex/runtime.h>

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

#include "wwe2k17_png.h"

REXCVAR_DEFINE_BOOL(wwe12_texture_packs, true, "WWE2K17",
                    "Texture packs: any .png / .dds under <user_data_root>/mods/textures/ whose name "
                    "ends with _<hash16> replaces that texture (false = the game shows its own textures)");
REXCVAR_DEFINE_BOOL(wwe12_texture_dump, false, "WWE2K17",
                    "Texture dumps: write every texture shown, once per hash, as "
                    "<width>x<height>_<format>_<hash16>.png under <user_data_root>/texture_dumps/ "
                    "(the names a pack file must carry to replace that texture)");

namespace wwe12::texture_packs {

namespace {

namespace fs = std::filesystem;

constexpr size_t kMaxPackBytes = 64ull * 1024 * 1024;  // a pack file bigger than this is refused
constexpr uint32_t kMaxDimension = 8192;
constexpr uint32_t kMaxLevels = 16;
constexpr size_t kMaxDumped = 20000;  // the dump writes at most this many files per run

std::string Lower(std::string s) {
  for (auto& c : s) c = char(std::tolower(static_cast<unsigned char>(c)));
  return s;
}

uint32_t ReadLe32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}

// The hash a pack file name carries, by the launcher's rule
// (src/launcher_mobile/mods.h IsTexturePackFile): the stem ends with
// _<16 hex digits>, or is exactly 16 hex digits. 0 when the name
// carries no hash.
uint64_t HashFromName(const fs::path& f) {
  const std::string ext = Lower(f.extension().string());
  if (ext != ".png" && ext != ".dds") return 0;
  const std::string stem = Lower(f.stem().string());
  const std::string hash = stem.size() >= 17 && stem[stem.size() - 17] == '_'
                               ? stem.substr(stem.size() - 16)
                               : (stem.size() == 16 ? stem : "");
  if (hash.size() != 16) return 0;
  uint64_t v = 0;
  for (char c : hash) {
    if (!std::isxdigit(static_cast<unsigned char>(c))) return 0;
    v = (v << 4) | uint64_t(std::isdigit(static_cast<unsigned char>(c)) ? c - '0'
                            : std::tolower(static_cast<unsigned char>(c)) - 'a' + 10);
  }
  return v;
}

// <user_data_root>/mods/textures — the player's files folder, the same
// root the launcher stages packs into. Falls back to "textures" beside
// the exe (the PC layout wwe12_texture_packs.h promises) when no user
// data root is known.
fs::path PacksDir() {
  if (auto* rt = rex::Runtime::instance()) {
    const fs::path root = rt->user_data_root();
    if (!root.empty()) return root / "mods" / "textures";
  }
  return rex::filesystem::GetExecutableFolder() / "textures";
}

fs::path DumpDir() {
  if (auto* rt = rex::Runtime::instance()) {
    const fs::path root = rt->user_data_root();
    if (!root.empty()) return root / "texture_dumps";
  }
  return rex::filesystem::GetExecutableFolder() / "texture_dumps";
}

std::mutex g_mutex;
std::unordered_map<uint64_t, fs::path> g_index;  // content hash -> pack file (first path wins)
std::unordered_map<uint64_t, std::shared_ptr<const Replacement>> g_cache;  // hash -> decoded pack
std::unordered_set<uint64_t> g_failed;           // hashes whose pack file did not decode
std::unordered_set<uint64_t> g_dumped;           // hashes already written by Dump()
bool g_scanned = false;
bool g_dump_dir_ready = false;

void ScanPacks() {
  std::lock_guard lock(g_mutex);
  if (g_scanned) return;
  g_scanned = true;
  const fs::path dir = PacksDir();
  std::error_code ec;
  if (!fs::is_directory(dir, ec)) {
    REXLOG_INFO("[wwe2k17][texture-packs] no pack folder {} (install packs from the MODS page)",
                dir.string());
    return;
  }
  std::vector<fs::path> files;
  for (const auto& e : fs::recursive_directory_iterator(dir, ec)) {
    if (ec) break;
    if (e.is_regular_file(ec)) files.push_back(e.path());
  }
  std::sort(files.begin(), files.end());
  size_t kept = 0, skipped = 0;
  for (const fs::path& f : files) {
    const uint64_t hash = HashFromName(f);
    if (!hash) {
      ++skipped;
      continue;
    }
    if (g_index.emplace(hash, f).second) ++kept;
  }
  REXLOG_INFO("[wwe2k17][texture-packs] {} pack file(s) in {} ({} skipped: no hash in the name)",
              kept, dir.string(), skipped);
}

std::vector<uint8_t> ReadWholeFile(const fs::path& path) {
  std::error_code ec;
  const auto size = fs::file_size(path, ec);
  if (ec || size == 0 || size > kMaxPackBytes) return {};
  std::ifstream in(path, std::ios::binary);
  if (!in) return {};
  std::vector<uint8_t> raw(static_cast<size_t>(size));
  if (!in.read(reinterpret_cast<char*>(raw.data()), std::streamsize(raw.size()))) return {};
  return raw;
}

// Box-filtered mip chain from RGBA8 base pixels: each level halves the
// previous one, averaging the 2x2 block (edge pixels repeat, so odd
// sizes shrink cleanly). Same filter the readback path uses for the
// mips the game never filled (src/native/svr_resources.cpp).
std::shared_ptr<Replacement> RgbaWithMips(uint32_t width, uint32_t height,
                                          std::vector<uint8_t> base) {
  auto out = std::make_shared<Replacement>();
  out->width = width;
  out->height = height;
  out->format = Format::kRGBA8;
  out->levels.push_back(std::move(base));
  uint32_t w = width, h = height;
  while ((w > 1 || h > 1) && out->levels.size() < kMaxLevels) {
    const uint32_t nw = std::max(1u, w / 2), nh = std::max(1u, h / 2);
    const std::vector<uint8_t>& prev = out->levels.back();
    std::vector<uint8_t> next(size_t(nw) * nh * 4);
    for (uint32_t y = 0; y < nh; ++y) {
      for (uint32_t x = 0; x < nw; ++x) {
        const uint32_t x0 = 2 * x, x1 = std::min(2 * x + 1, w - 1);
        const uint32_t y0 = 2 * y, y1 = std::min(2 * y + 1, h - 1);
        const uint32_t n = (x1 - x0 + 1) * (y1 - y0 + 1);
        uint32_t sum[4] = {};
        for (uint32_t sy = y0; sy <= y1; ++sy)
          for (uint32_t sx = x0; sx <= x1; ++sx)
            for (int k = 0; k < 4; ++k)
              sum[k] += prev[(size_t(sy) * w + sx) * 4 + k];
        uint8_t* o = &next[(size_t(y) * nw + x) * 4];
        for (int k = 0; k < 4; ++k) o[k] = uint8_t((sum[k] + n / 2) / n);
      }
    }
    out->levels.push_back(std::move(next));
    w = nw;
    h = nh;
  }
  return out;
}

// A .dds pack: DXT1/3/5 blocks, or uncompressed 32-bit RGBA, with its
// own mip chain kept as it is. A DX10 header ("DX10" FourCC) is
// refused: no DX10 pack has been seen, and guessing its format would
// decode wrong. nullptr with a reason when the file is not a pack.
std::shared_ptr<Replacement> ReadDds(const std::vector<uint8_t>& raw, std::string* why) {
  const auto fail = [&](const char* what) {
    if (why) *why = what;
    return std::shared_ptr<Replacement>{};
  };
  if (raw.size() < 128 || std::memcmp(raw.data(), "DDS ", 4) != 0) return fail("not a DDS file");
  if (ReadLe32(raw.data() + 4) != 124 || ReadLe32(raw.data() + 76) != 32)
    return fail("bad DDS header size");
  const uint32_t height = ReadLe32(raw.data() + 12);
  const uint32_t width = ReadLe32(raw.data() + 16);
  const uint32_t flags = ReadLe32(raw.data() + 8);
  uint32_t levels = (flags & 0x20000u) ? ReadLe32(raw.data() + 28) : 1;
  if (width == 0 || height == 0 || width > kMaxDimension || height > kMaxDimension)
    return fail("bad DDS dimensions");
  if (levels == 0) levels = 1;
  if (levels > kMaxLevels) levels = kMaxLevels;
  const uint32_t fourcc = ReadLe32(raw.data() + 84);
  const uint32_t rgb_bits = ReadLe32(raw.data() + 88);
  Format format;
  uint32_t bpb;  // bytes per block (BC) or per texel (RGBA8)
  bool bgra = false;
  if (fourcc == 0x31545844u) {        // DXT1
    format = Format::kBC1;
    bpb = 8;
  } else if (fourcc == 0x33545844u) {  // DXT3
    format = Format::kBC2;
    bpb = 16;
  } else if (fourcc == 0x35545844u) {  // DXT5
    format = Format::kBC3;
    bpb = 16;
  } else if (fourcc == 0x30315844u) {  // DX10: refused, see above
    return fail("DX10 DDS header is not supported");
  } else if (fourcc == 0 && (ReadLe32(raw.data() + 80) & 0x40u) && rgb_bits == 32) {
    const uint32_t r = ReadLe32(raw.data() + 92), g = ReadLe32(raw.data() + 96);
    const uint32_t b = ReadLe32(raw.data() + 100), a = ReadLe32(raw.data() + 104);
    if (r == 0x00FF0000u && g == 0x0000FF00u && b == 0x000000FFu && a == 0xFF000000u) {
      format = Format::kRGBA8;  // A8R8G8B8: file bytes are B, G, R, A
      bpb = 4;
      bgra = true;
    } else if (r == 0x000000FFu && g == 0x0000FF00u && b == 0x00FF0000u && a == 0xFF000000u) {
      format = Format::kRGBA8;  // already RGBA byte order
      bpb = 4;
    } else {
      return fail("uncompressed DDS with unknown channel masks");
    }
  } else {
    return fail("unsupported DDS format");
  }
  const uint32_t edge = format == Format::kRGBA8 ? 1u : 4u;
  auto out = std::make_shared<Replacement>();
  out->width = width;
  out->height = height;
  out->format = format;
  size_t off = 128;
  uint32_t w = width, h = height;
  for (uint32_t l = 0; l < levels; ++l) {
    const uint32_t bw = (w + edge - 1) / edge, bh = (h + edge - 1) / edge;
    const size_t need = size_t(bw) * bh * bpb;
    if (off + need > raw.size()) return fail("DDS file ends inside a mip level");
    if (format == Format::kRGBA8 && bgra) {
      std::vector<uint8_t> level(need);
      for (size_t i = 0; i < need; i += 4) {
        level[i] = raw[off + i + 2];
        level[i + 1] = raw[off + i + 1];
        level[i + 2] = raw[off + i];
        level[i + 3] = raw[off + i + 3];
      }
      out->levels.push_back(std::move(level));
    } else {
      out->levels.emplace_back(raw.begin() + int64_t(off), raw.begin() + int64_t(off + need));
    }
    off += need;
    if (w == 1 && h == 1) break;
    w = std::max(1u, w / 2);
    h = std::max(1u, h / 2);
  }
  return out;
}

std::shared_ptr<Replacement> ReadPng(const std::vector<uint8_t>& raw, std::string* why) {
  wwe2k17::png::Image img;
  std::string error;
  if (!wwe2k17::png::Decode(raw.data(), raw.size(), img, &error)) {
    if (why) *why = error;
    return {};
  }
  return RgbaWithMips(img.width, img.height, std::move(img.rgba));
}

std::shared_ptr<Replacement> LoadPackFile(const fs::path& path) {
  const std::string ext = Lower(path.extension().string());
  const std::vector<uint8_t> raw = ReadWholeFile(path);
  if (raw.empty()) {
    REXLOG_WARN("[wwe2k17][texture-packs] cannot read {} (missing, empty, or over {} MB)",
                path.string(), kMaxPackBytes / (1024 * 1024));
    return nullptr;
  }
  std::string why;
  std::shared_ptr<Replacement> rep;
  if (ext == ".dds") {
    rep = ReadDds(raw, &why);
  } else if (ext == ".png") {
    rep = ReadPng(raw, &why);
  } else {
    why = "not a .png or .dds";
  }
  if (!rep) {
    REXLOG_WARN("[wwe2k17][texture-packs] {} is not a usable pack: {}", path.string(), why);
    return nullptr;
  }
  REXLOG_INFO("[wwe2k17][texture-packs] pack {}: {}x{} {} ({} level(s))", path.filename().string(),
              rep->width, rep->height,
              rep->format == Format::kBC1 ? "BC1" : rep->format == Format::kBC2 ? "BC2"
              : rep->format == Format::kBC3 ? "BC3" : "RGBA8",
              rep->levels.size());
  return rep;
}

// One BC block decoded to RGBA8 (Dump only: packs are never decoded
// to RGBA8, they ride the mirror as BC). Standard BC1/2/3 layout.
void DecodeBcBlock(Format format, const uint8_t* block, uint8_t* out, uint32_t stride) {
  const auto rgb565 = [](uint16_t v, uint8_t* px) {
    px[0] = uint8_t(((v >> 11) & 31) * 255 / 31);
    px[1] = uint8_t(((v >> 5) & 63) * 255 / 63);
    px[2] = uint8_t((v & 31) * 255 / 31);
    px[3] = 255;
  };
  const uint8_t* color = block + (format == Format::kBC1 ? 0 : 8);
  const uint16_t c0 = uint16_t(color[0] | (color[1] << 8));
  const uint16_t c1 = uint16_t(color[2] | (color[3] << 8));
  uint8_t palette[4][4];
  rgb565(c0, palette[0]);
  rgb565(c1, palette[1]);
  if (format != Format::kBC1 || c0 > c1) {
    for (int k = 0; k < 4; ++k) {
      palette[2][k] = uint8_t((2 * palette[0][k] + palette[1][k]) / 3);
      palette[3][k] = uint8_t((palette[0][k] + 2 * palette[1][k]) / 3);
    }
  } else {
    for (int k = 0; k < 3; ++k) palette[2][k] = uint8_t((palette[0][k] + palette[1][k]) / 2);
    palette[2][3] = 255;
    palette[3][0] = palette[3][1] = palette[3][2] = 0;
    palette[3][3] = 0;
  }
  const uint32_t indices = ReadLe32(color + 4);
  for (int y = 0; y < 4; ++y) {
    for (int x = 0; x < 4; ++x) {
      const int idx = (indices >> (2 * (4 * y + x))) & 3;
      uint8_t* px = out + size_t(y) * stride + size_t(x) * 4;
      std::memcpy(px, palette[idx], 4);
      if (format == Format::kBC2) {
        const uint8_t nibble = (block[(4 * y + x) / 2] >> (4 * ((4 * y + x) % 2))) & 0xF;
        px[3] = uint8_t(nibble * 17);
      } else if (format == Format::kBC3) {
        const uint8_t a0 = block[0], a1 = block[1];
        uint8_t alpha[8];
        alpha[0] = a0;
        alpha[1] = a1;
        if (a0 > a1) {
          for (int i = 2; i < 8; ++i)
            alpha[i] = uint8_t(((8 - i) * a0 + (i - 1) * a1) / 7);
        } else {
          for (int i = 2; i < 6; ++i)
            alpha[i] = uint8_t(((6 - i) * a0 + (i - 1) * a1) / 5);
          alpha[6] = 0;
          alpha[7] = 255;
        }
        const uint64_t bits = uint64_t(block[2]) | (uint64_t(block[3]) << 8) |
                              (uint64_t(block[4]) << 16) | (uint64_t(block[5]) << 24) |
                              (uint64_t(block[6]) << 32) | (uint64_t(block[7]) << 40);
        px[3] = alpha[(bits >> (3 * (4 * y + x))) & 7];
      }
    }
  }
}

// The fetch swizzle as it looks in the game: result channel c takes
// source channel (swizzle >> 3c) & 7 — 0-3 = R/G/B/A, 4 = 0, 5 = 1 —
// the same mapping ApplyFetchSwizzle uses for the mirror's view.
void ApplySwizzle(uint8_t* rgba, size_t pixels, uint32_t swizzle) {
  if (swizzle == 0x688) return;  // plain RGBA, the common case
  static constexpr uint8_t kZero = 0, kOne = 255;
  for (size_t i = 0; i < pixels; ++i) {
    uint8_t* px = rgba + i * 4;
    const uint8_t src[6] = {px[0], px[1], px[2], px[3], kZero, kOne};
    uint8_t dst[4];
    for (int c = 0; c < 4; ++c) {
      const uint32_t sel = (swizzle >> (3 * c)) & 7;
      dst[c] = sel < 6 ? src[sel] : 0;
    }
    std::memcpy(px, dst, 4);
  }
}

}  // namespace

bool Active() {
  if (!REXCVAR_GET(wwe12_texture_packs)) return false;
  ScanPacks();
  std::lock_guard lock(g_mutex);
  return REXCVAR_GET(wwe12_texture_dump) || !g_index.empty();
}

uint64_t HashBlocks(const uint8_t* rows, uint32_t row_bytes, uint32_t blocks_w, uint32_t blocks_h,
                    uint32_t bytes_per_block) {
  if (!rows || !blocks_w || !blocks_h || !bytes_per_block || blocks_w > 65536 ||
      blocks_h > 65536)
    return 0;
  const size_t tight = size_t(blocks_w) * bytes_per_block;
  if (row_bytes < tight) return 0;
  XXH3_state_t* state = XXH3_createState();
  if (!state) return 0;
  XXH3_64bits_reset(state);
  for (uint32_t y = 0; y < blocks_h; ++y)
    XXH3_64bits_update(state, rows + size_t(y) * row_bytes, tight);
  const uint64_t hash = XXH3_64bits_digest(state);
  XXH3_freeState(state);
  return hash;
}

void Dump(uint64_t hash, uint32_t width, uint32_t height, Format format, const uint8_t* rows,
          uint32_t row_bytes, uint32_t swizzle) {
  if (!REXCVAR_GET(wwe12_texture_dump) || !hash || !rows || !width || !height ||
      width > kMaxDimension || height > kMaxDimension)
    return;
  {
    std::lock_guard lock(g_mutex);
    if (g_dumped.size() >= kMaxDumped) return;
    if (!g_dumped.emplace(hash).second) return;  // once per hash
    // The dump folder is made once, under the same lock: Dump runs
    // under the renderer's mirror mutex, but this keeps the flag
    // itself race-free if that ever changes.
    if (!g_dump_dir_ready) {
      std::error_code ec;
      fs::create_directories(DumpDir(), ec);
      g_dump_dir_ready = !ec;
      if (ec) return;
    }
  }
  const uint32_t edge = format == Format::kRGBA8 ? 1u : 4u;
  const uint32_t bpb = format == Format::kRGBA8 ? 4u : format == Format::kBC1 ? 8u : 16u;
  const uint32_t bw = (width + edge - 1) / edge, bh = (height + edge - 1) / edge;
  if (row_bytes < size_t(bw) * bpb) return;
  std::vector<uint8_t> rgba(size_t(width) * height * 4, 0);
  if (format == Format::kRGBA8) {
    for (uint32_t y = 0; y < height; ++y)
      std::memcpy(rgba.data() + size_t(y) * width * 4, rows + size_t(y) * row_bytes,
                  size_t(width) * 4);
  } else {
    for (uint32_t by = 0; by < bh; ++by) {
      for (uint32_t bx = 0; bx < bw; ++bx) {
        const uint8_t* block = rows + size_t(by) * row_bytes + size_t(bx) * bpb;
        uint8_t tmp[4 * 4 * 4] = {};
        DecodeBcBlock(format, block, tmp, 16);
        for (uint32_t y = 0; y < 4 && by * 4 + y < height; ++y)
          for (uint32_t x = 0; x < 4 && bx * 4 + x < width; ++x)
            std::memcpy(rgba.data() + (size_t(by * 4 + y) * width + bx * 4 + x) * 4,
                        tmp + (size_t(y) * 4 + x) * 4, 4);
      }
    }
  }
  ApplySwizzle(rgba.data(), size_t(width) * height, swizzle);
  std::vector<uint8_t> png;
  if (!wwe2k17::png::Encode(width, height, rgba.data(), size_t(width) * 4, png)) return;
  const fs::path dir = DumpDir();
  char name[64];
  std::snprintf(name, sizeof(name), "%ux%u_%s_%016llx.png", width, height,
                format == Format::kBC1 ? "BC1" : format == Format::kBC2 ? "BC2"
                : format == Format::kBC3 ? "BC3" : "RGBA8",
                static_cast<unsigned long long>(hash));
  std::ofstream out(dir / name, std::ios::binary);
  if (out) out.write(reinterpret_cast<const char*>(png.data()), std::streamsize(png.size()));
}

std::shared_ptr<const Replacement> Find(uint64_t hash) {
  if (!hash) return nullptr;
  std::lock_guard lock(g_mutex);
  if (const auto it = g_cache.find(hash); it != g_cache.end()) return it->second;
  if (g_failed.count(hash)) return nullptr;  // tried once, did not decode: do not retry per frame
  const auto it = g_index.find(hash);
  if (it == g_index.end()) return nullptr;
  std::shared_ptr<const Replacement> rep = LoadPackFile(it->second);
  if (!rep) {
    g_failed.insert(hash);
    return nullptr;
  }
  g_cache.emplace(hash, rep);
  return rep;
}

}  // namespace wwe12::texture_packs

#else  // !defined(SVR_NATIVE_RENDERER)

// Any target built without the native renderer keeps the old stub
// behaviour: no packs, no dumps, and the renderer's pack branch (which
// is itself compiled out without SVR_NATIVE_RENDERER) never asks.
namespace wwe12::texture_packs {

bool Active() { return false; }

uint64_t HashBlocks(const uint8_t*, uint32_t, uint32_t, uint32_t, uint32_t) { return 0; }

void Dump(uint64_t, uint32_t, uint32_t, Format, const uint8_t*, uint32_t, uint32_t) {}

std::shared_ptr<const Replacement> Find(uint64_t) { return nullptr; }

}  // namespace wwe12::texture_packs

#endif  // defined(SVR_NATIVE_RENDERER)
