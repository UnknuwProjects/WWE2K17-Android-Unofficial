// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: a small PNG codec with no third-party dependency.
//
// Only what the texture-pack reader needs: decode a PNG file image to
// RGBA8 (8-bit, colour types 0/2/3/4/6, non-interlaced) and encode RGBA8
// rows back to a PNG (for the texture dump). The inflate step is a
// from-scratch RFC 1951 decoder (stored, fixed and dynamic Huffman
// blocks) so the game target links nothing new: no libpng, no zlib in
// the build, and no CMake change. Two honest limits, both logged by the
// caller: interlaced (Adam7) files and 16-bit samples are refused
// instead of decoded wrong.
#pragma once

#include <array>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace wwe2k17::png {

// Decoded image: RGBA8, rows top to bottom, width * 4 bytes per row.
struct Image {
  uint32_t width = 0;
  uint32_t height = 0;
  std::vector<uint8_t> rgba;  // height * width * 4 bytes
};

// CRC32 (IEEE, the one PNG chunks carry) of a byte range.
inline uint32_t Crc32(const uint8_t* data, size_t size) {
  static const std::array<uint32_t, 256> table = [] {
    std::array<uint32_t, 256> t{};
    for (uint32_t i = 0; i < 256; ++i) {
      uint32_t c = i;
      for (int k = 0; k < 8; ++k) c = (c & 1) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
      t[i] = c;
    }
    return t;
  }();
  uint32_t crc = 0xFFFFFFFFu;
  for (size_t i = 0; i < size; ++i) crc = table[(crc ^ data[i]) & 0xFF] ^ (crc >> 8);
  return crc ^ 0xFFFFFFFFu;
}

// Adler32 (the zlib trailer), mod 65521.
inline uint32_t Adler32(const uint8_t* data, size_t size) {
  uint32_t a = 1, b = 0;
  for (size_t i = 0; i < size; ++i) {
    a += data[i];
    b += a;
    if ((i & 0xFFF) == 0xFFF) {  // keep the sums small instead of modding per byte
      a %= 65521;
      b %= 65521;
    }
  }
  return ((b % 65521) << 16) | (a % 65521);
}

namespace detail {

inline uint32_t ReadBe32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | uint32_t(p[3]);
}
inline uint16_t ReadBe16(const uint8_t* p) {
  return uint16_t((uint32_t(p[0]) << 8) | uint32_t(p[1]));
}
inline void AppendBe32(std::vector<uint8_t>& out, uint32_t v) {
  out.push_back(uint8_t(v >> 24));
  out.push_back(uint8_t(v >> 16));
  out.push_back(uint8_t(v >> 8));
  out.push_back(uint8_t(v));
}

// LSB-first bit reader: deflate packs bits low bit first in each byte.
struct BitReader {
  const uint8_t* p = nullptr;
  const uint8_t* end = nullptr;
  uint32_t buf = 0;
  int cnt = 0;

  int Bit() {
    if (cnt == 0) {
      if (p >= end) return -1;
      buf = *p++;
      cnt = 8;
    }
    const int b = int(buf & 1u);
    buf >>= 1;
    --cnt;
    return b;
  }
  int Bits(int n) {
    int v = 0;
    for (int i = 0; i < n; ++i) {
      const int b = Bit();
      if (b < 0) return -1;
      v |= (b << i);
    }
    return v;
  }
  void AlignByte() {
    cnt = 0;
    buf = 0;
  }
};

// A canonical Huffman code: counts[len] codes of that length, symbols in
// canonical order. Decoded a bit at a time, which is slow but short and
// hard to get wrong; a texture pack loads once, not per frame.
struct Huffman {
  uint16_t counts[16] = {};
  uint16_t symbols[288] = {};

  bool Build(const uint8_t* lengths, int n) {
    std::memset(counts, 0, sizeof(counts));
    for (int i = 0; i < n; ++i) {
      if (lengths[i] > 15) return false;
      ++counts[lengths[i]];
    }
    counts[0] = 0;
    int left = 1;  // Kraft sum: an oversubscribed code is corrupt input
    for (int len = 1; len <= 15; ++len) {
      left <<= 1;
      left -= counts[len];
      if (left < 0) return false;
    }
    uint16_t offs[16] = {};
    for (int len = 1; len < 15; ++len) offs[len + 1] = offs[len] + counts[len];
    for (int i = 0; i < n; ++i) {
      const uint8_t len = lengths[i];
      if (len) symbols[offs[len]++] = uint16_t(i);
    }
    return true;
  }

  int Decode(BitReader& br) const {
    int code = 0, first = 0, index = 0;
    for (int len = 1; len <= 15; ++len) {
      const int bit = br.Bit();
      if (bit < 0) return -1;
      code |= bit;
      const int count = counts[len];
      if (code - first < count) return symbols[index + (code - first)];
      index += count;
      first += count;
      first <<= 1;
      code <<= 1;
    }
    return -1;
  }
};

inline bool InflateBlock(BitReader& br, const Huffman& lit, const Huffman& dist,
                         std::vector<uint8_t>& out, size_t max_out) {
  static constexpr uint16_t kLenBase[29] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23,
                                            27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163,
                                            195, 227, 258};
  static constexpr uint8_t kLenExtra[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2,
                                            3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
  static constexpr uint16_t kDistBase[30] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25,
                                             33, 49, 65, 97, 129, 193, 257, 385, 513, 769,
                                             1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
  static constexpr uint8_t kDistExtra[30] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6,
                                             7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};
  for (;;) {
    const int sym = lit.Decode(br);
    if (sym < 0) return false;
    if (sym < 256) {
      if (out.size() >= max_out) return false;
      out.push_back(uint8_t(sym));
      continue;
    }
    if (sym == 256) return true;
    const int li = sym - 257;
    if (li >= 29) return false;
    const int extra = br.Bits(kLenExtra[li]);
    if (extra < 0) return false;
    const size_t length = kLenBase[li] + size_t(extra);
    const int dsym = dist.Decode(br);
    if (dsym < 0 || dsym >= 30) return false;
    const int dextra = br.Bits(kDistExtra[dsym]);
    if (dextra < 0) return false;
    const size_t distance = kDistBase[dsym] + size_t(dextra);
    if (distance == 0 || distance > out.size() || out.size() + length > max_out) return false;
    for (size_t i = 0; i < length; ++i) out.push_back(out[out.size() - distance]);
  }
}

// Raw deflate stream to bytes, capped at max_out. False on corrupt input.
inline bool Inflate(const uint8_t* data, size_t size, std::vector<uint8_t>& out, size_t max_out) {
  BitReader br{data, data + size, 0, 0};
  uint8_t fixed_lit_lengths[288];
  uint8_t fixed_dist_lengths[32];
  for (int i = 0; i < 288; ++i)
    fixed_lit_lengths[i] = i < 144 ? 8 : (i < 256 ? 9 : (i < 280 ? 7 : 8));
  for (int i = 0; i < 32; ++i) fixed_dist_lengths[i] = 5;
  for (;;) {
    const int bfinal = br.Bit();
    if (bfinal < 0) return false;
    const int btype = br.Bits(2);
    if (btype < 0) return false;
    if (btype == 0) {  // stored: byte-aligned, LEN + NLEN + raw bytes
      br.AlignByte();
      if (size_t(br.end - br.p) < 4) return false;
      const uint16_t len = uint16_t(br.p[0] | (br.p[1] << 8));
      const uint16_t nlen = uint16_t(br.p[2] | (br.p[3] << 8));
      br.p += 4;
      if (len != uint16_t(~nlen) || size_t(br.end - br.p) < len ||
          out.size() + len > max_out)
        return false;
      out.insert(out.end(), br.p, br.p + len);
      br.p += len;
    } else if (btype == 1 || btype == 2) {
      Huffman lit, dist;
      if (btype == 1) {
        if (!lit.Build(fixed_lit_lengths, 288) || !dist.Build(fixed_dist_lengths, 32))
          return false;
      } else {
        const int hlit = br.Bits(5);
        const int hdist = br.Bits(5);
        const int hclen = br.Bits(4);
        if (hlit < 0 || hdist < 0 || hclen < 0) return false;
        static constexpr uint8_t kOrder[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5,
                                               11, 4, 12, 3, 13, 2, 14, 1, 15};
        uint8_t cl_lengths[19] = {};
        for (int i = 0; i < hclen + 4; ++i) {
          const int v = br.Bits(3);
          if (v < 0) return false;
          cl_lengths[kOrder[i]] = uint8_t(v);
        }
        Huffman cl;
        if (!cl.Build(cl_lengths, 19)) return false;
        const int total = hlit + 257 + hdist + 1;
        uint8_t lengths[288 + 32] = {};
        int i = 0;
        while (i < total) {
          const int sym = cl.Decode(br);
          if (sym < 0) return false;
          if (sym < 16) {
            lengths[i++] = uint8_t(sym);
          } else if (sym == 16) {
            if (i == 0) return false;
            const int rep = br.Bits(2);
            if (rep < 0) return false;
            const int n = rep + 3;
            if (i + n > total) return false;
            for (int k = 0; k < n; ++k) {
              const uint8_t prev = lengths[i - 1];
              lengths[i++] = prev;
            }
          } else if (sym == 17) {
            const int rep = br.Bits(3);
            if (rep < 0) return false;
            const int n = rep + 3;
            if (i + n > total) return false;
            for (int k = 0; k < n; ++k) lengths[i++] = 0;
          } else {  // 18: repeat zero 11-138 times
            const int rep = br.Bits(7);
            if (rep < 0) return false;
            const int n = rep + 11;
            if (i + n > total) return false;
            for (int k = 0; k < n; ++k) lengths[i++] = 0;
          }
        }
        if (!lit.Build(lengths, hlit + 257) || !dist.Build(lengths + hlit + 257, hdist + 1))
          return false;
      }
      if (!InflateBlock(br, lit, dist, out, max_out)) return false;
    } else {
      return false;  // btype 3: reserved, corrupt input
    }
    if (bfinal) return true;
  }
}

inline uint8_t Paeth(int a, int b, int c) {
  const int p = a + b - c;
  const int pa = p > a ? p - a : a - p;
  const int pb = p > b ? p - b : b - p;
  const int pc = p > c ? p - c : c - p;
  return uint8_t(pa <= pb && pa <= pc ? a : (pb <= pc ? b : c));
}

}  // namespace detail

// Decode a PNG file image to RGBA8. False (with *error set when given) on
// anything this decoder does not handle: not a PNG, a bad chunk CRC, an
// interlaced image, 16-bit samples, a corrupt deflate stream, or a size
// outside the limits below.
inline bool Decode(const uint8_t* data, size_t size, Image& out, std::string* error) {
  const auto fail = [&](const char* what) {
    if (error) *error = what;
    return false;
  };
  static constexpr uint8_t kSignature[8] = {137, 80, 78, 71, 13, 10, 26, 10};
  if (size < 8 || std::memcmp(data, kSignature, 8) != 0) return fail("not a PNG file");
  uint32_t width = 0, height = 0;
  int bit_depth = 0, color_type = -1, interlace = 0;
  std::vector<uint8_t> palette;   // PLTE, 3 bytes per entry
  std::vector<uint8_t> trns;      // tRNS: palette alpha, or the transparent grey/RGB
  std::vector<uint8_t> idat;
  bool saw_ihdr = false, saw_iend = false, saw_plte = false;
  size_t pos = 8;
  while (pos + 8 <= size) {
    const uint32_t len = detail::ReadBe32(data + pos);
    const uint8_t* type = data + pos + 4;
    if (pos + 8ull + len + 4 > size) return fail("chunk runs past the end of the file");
    const uint8_t* chunk = data + pos + 8;
    if (detail::ReadBe32(chunk + len) != Crc32(type, 4ull + len))
      return fail("chunk CRC mismatch");
    if (std::memcmp(type, "IHDR", 4) == 0) {
      if (saw_ihdr || len != 13) return fail("bad IHDR");
      saw_ihdr = true;
      width = detail::ReadBe32(chunk);
      height = detail::ReadBe32(chunk + 4);
      bit_depth = chunk[8];
      color_type = chunk[9];
      if (chunk[10] != 0 || chunk[11] != 0) return fail("unknown PNG compression/filter method");
      interlace = chunk[12];
      if (width == 0 || height == 0 || width > 8192 || height > 8192 ||
          uint64_t(width) * height > 64ull * 1024 * 1024)
        return fail("image too large");
      if (bit_depth != 8) return fail("only 8-bit samples are supported");
      if (color_type != 0 && color_type != 2 && color_type != 3 && color_type != 4 &&
          color_type != 6)
        return fail("unsupported colour type");
      if (interlace != 0) return fail("interlaced PNGs are not supported");
    } else if (std::memcmp(type, "PLTE", 4) == 0) {
      if (!saw_ihdr || len == 0 || len % 3 != 0 || len > 768) return fail("bad PLTE");
      saw_plte = true;
      palette.assign(chunk, chunk + len);
    } else if (std::memcmp(type, "tRNS", 4) == 0) {
      if (!saw_ihdr) return fail("tRNS before IHDR");
      trns.assign(chunk, chunk + len);
    } else if (std::memcmp(type, "IDAT", 4) == 0) {
      if (!saw_ihdr) return fail("IDAT before IHDR");
      idat.insert(idat.end(), chunk, chunk + len);
      if (idat.size() > 256ull * 1024 * 1024) return fail("IDAT too large");
    } else if (std::memcmp(type, "IEND", 4) == 0) {
      saw_iend = true;
      break;
    }
    // Unknown chunks are skipped: ancillary chunks carry nothing the reader needs.
    pos += 8ull + len + 4;
  }
  if (!saw_ihdr) return fail("no IHDR");
  if (!saw_iend) return fail("no IEND");
  if (idat.size() < 6) return fail("no image data");
  if (color_type == 3 && !saw_plte) return fail("palette image without PLTE");
  // Bytes per pixel in the raw scanlines: palette and grey are 1.
  const size_t bpp = color_type == 0 || color_type == 3 ? 1 : (color_type == 4 ? 2 : (color_type == 2 ? 3 : 4));
  const size_t stride = size_t(width) * bpp;  // bytes per scanline, filter byte excluded
  const size_t raw_size = size_t(height) * (stride + 1);
  if (idat.size() < 2 || (idat[0] & 0x0F) != 8 || (uint32_t(idat[0]) * 256 + idat[1]) % 31 != 0)
    return fail("bad zlib header");
  std::vector<uint8_t> raw;
  if (!detail::Inflate(idat.data() + 2, idat.size() - 2 - 4, raw, raw_size) || raw.size() != raw_size)
    return fail("corrupt deflate stream");
  if (idat.size() >= 4) {
    const uint32_t want = detail::ReadBe32(idat.data() + idat.size() - 4);
    if (Adler32(raw.data(), raw.size()) != want) return fail("Adler32 mismatch");
  }
  // Unfilter, then expand to RGBA8.
  std::vector<uint8_t> prev(stride, 0), cur(stride, 0);
  out.width = width;
  out.height = height;
  out.rgba.assign(size_t(width) * height * 4, 0);
  for (uint32_t y = 0; y < height; ++y) {
    const uint8_t* row = raw.data() + size_t(y) * (stride + 1);
    const uint8_t filter = row[0];
    if (filter > 4) return fail("bad row filter");
    const uint8_t* src = row + 1;
    for (size_t i = 0; i < stride; ++i) {
      const int a = i >= bpp ? cur[i - bpp] : 0;
      const int b = int(prev[i]);
      const int c = i >= bpp ? prev[i - bpp] : 0;
      const int v = src[i];
      switch (filter) {
        case 0: cur[i] = uint8_t(v); break;
        case 1: cur[i] = uint8_t(v + a); break;
        case 2: cur[i] = uint8_t(v + b); break;
        case 3: cur[i] = uint8_t(v + (a + b) / 2); break;
        default: cur[i] = uint8_t(v + detail::Paeth(a, b, c)); break;
      }
    }
    uint8_t* dst = out.rgba.data() + size_t(y) * width * 4;
    for (uint32_t x = 0; x < width; ++x) {
      uint8_t r = 0, g = 0, b = 0, a = 255;
      switch (color_type) {
        case 0: {  // grey
          const uint8_t v = cur[x];
          r = g = b = v;
          if (trns.size() == 2 && detail::ReadBe16(trns.data()) == v) a = 0;
          break;
        }
        case 2: {  // RGB
          r = cur[x * 3];
          g = cur[x * 3 + 1];
          b = cur[x * 3 + 2];
          if (trns.size() == 6 && detail::ReadBe16(trns.data()) == r &&
              detail::ReadBe16(trns.data() + 2) == g && detail::ReadBe16(trns.data() + 4) == b)
            a = 0;
          break;
        }
        case 3: {  // palette
          const uint8_t idx = cur[x];
          if (size_t(idx) * 3 + 2 < palette.size()) {
            r = palette[size_t(idx) * 3];
            g = palette[size_t(idx) * 3 + 1];
            b = palette[size_t(idx) * 3 + 2];
          }
          if (idx < trns.size()) a = trns[idx];
          break;
        }
        case 4: {  // grey + alpha
          r = g = b = cur[x * 2];
          a = cur[x * 2 + 1];
          break;
        }
        default: {  // 6: RGBA
          r = cur[x * 4];
          g = cur[x * 4 + 1];
          b = cur[x * 4 + 2];
          a = cur[x * 4 + 3];
          break;
        }
      }
      dst[x * 4] = r;
      dst[x * 4 + 1] = g;
      dst[x * 4 + 2] = b;
      dst[x * 4 + 3] = a;
    }
    prev.swap(cur);
  }
  return true;
}

// Encode RGBA8 rows as a PNG: 8-bit colour type 6, filter 0 on every row,
// zlib stored blocks (no compression — a dump is written once, and a
// stored stream cannot fail to compress). False when the size is outside
// the decoder's limits above.
inline bool Encode(uint32_t width, uint32_t height, const uint8_t* rgba, size_t row_pitch,
                   std::vector<uint8_t>& out) {
  if (!rgba || width == 0 || height == 0 || width > 8192 || height > 8192 ||
      uint64_t(width) * height > 64ull * 1024 * 1024)
    return false;
  out.clear();
  static constexpr uint8_t kSignature[8] = {137, 80, 78, 71, 13, 10, 26, 10};
  out.insert(out.end(), kSignature, kSignature + 8);
  const auto chunk = [&](const char* type, const uint8_t* data, size_t len) {
    detail::AppendBe32(out, uint32_t(len));
    const size_t type_at = out.size();
    out.insert(out.end(), type, type + 4);
    if (len) out.insert(out.end(), data, data + len);
    detail::AppendBe32(out, Crc32(out.data() + type_at, 4 + len));
  };
  uint8_t ihdr[13] = {};
  ihdr[0] = uint8_t(width >> 24);
  ihdr[1] = uint8_t(width >> 16);
  ihdr[2] = uint8_t(width >> 8);
  ihdr[3] = uint8_t(width);
  ihdr[4] = uint8_t(height >> 24);
  ihdr[5] = uint8_t(height >> 16);
  ihdr[6] = uint8_t(height >> 8);
  ihdr[7] = uint8_t(height);
  ihdr[8] = 8;  // bit depth
  ihdr[9] = 6;  // colour type 6: RGBA
  chunk("IHDR", ihdr, 13);
  // Raw scanlines first: one filter byte (0) per row, then the RGBA row.
  std::vector<uint8_t> raw;
  raw.reserve(size_t(height) * (size_t(width) * 4 + 1));
  for (uint32_t y = 0; y < height; ++y) {
    raw.push_back(0);
    raw.insert(raw.end(), rgba + size_t(y) * row_pitch, rgba + size_t(y) * row_pitch + size_t(width) * 4);
  }
  std::vector<uint8_t> z;
  z.push_back(0x78);  // zlib: deflate, 32K window
  z.push_back(0x01);  // (0x7801 % 31 == 0), no compression level hint
  size_t off = 0;
  while (off < raw.size() || raw.empty()) {
    const size_t n = std::min<size_t>(65535, raw.size() - off);
    const bool last = off + n == raw.size();
    z.push_back(last ? 1 : 0);  // BFINAL, BTYPE 00 (stored)
    z.push_back(uint8_t(n & 0xFF));
    z.push_back(uint8_t(n >> 8));
    z.push_back(uint8_t(~n & 0xFF));
    z.push_back(uint8_t((~n >> 8) & 0xFF));
    z.insert(z.end(), raw.begin() + int64_t(off), raw.begin() + int64_t(off + n));
    off += n;
    if (last) break;
  }
  const uint32_t adler = Adler32(raw.data(), raw.size());
  z.push_back(uint8_t(adler >> 24));
  z.push_back(uint8_t(adler >> 16));
  z.push_back(uint8_t(adler >> 8));
  z.push_back(uint8_t(adler));
  chunk("IDAT", z.data(), z.size());
  chunk("IEND", nullptr, 0);
  return true;
}

}  // namespace wwe2k17::png
