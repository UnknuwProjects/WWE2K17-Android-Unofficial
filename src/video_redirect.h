// wwe2k17 - titantron video redirect + file-open probe (round 37).
//
// The game plays its entrance movies (titantrons) from loose Bink 2 files,
// movies/titantron/<name>.bk2 on the disc (183 files, five families: bel /
// ent / tag / cre / uni). The redirect uses a mods: device
// mounted on the player's mods folder, and an RAII swap of the guest ANSI
// string of a titantron open for the duration of the kernel call, so the
// game's own Bink decoder plays the replacement. The original files are
// never touched.
//
// What is proven and what is not, stated plainly:
// - Proven from this repo: the hook itself. REX_HOOK on kernel imports is
//   already used here (src/reblue/core/threading.cpp hooks
//   rex_NtSuspendThread / rex_ResumeThread / rex_Sleep), and the exact
//   NtCreateFile / NtOpenFile override shape (signatures from the
//   rexruntime.lib mangled names, REX_HOOK lines), on SDK line v0.10.1.
//   The first build is
//   still the proof that the two import symbols resolve in this link; a
//   failure there fails the link loudly, not silently.
// - NOT proven: the guest path. No decoded game file references
//   "titantron", "bel_" or ".bk2" as a path (raw sweep of the disc + TU;
//   the one ".bk2" hit, in pac/ingame/motion/all_mot5.pac, is random bytes
//   inside compressed motion data), and the XEX is encrypted, so the path
//   the game actually opens can only be named by the probe below. The
//   redirect therefore defaults OFF (wwe2k17_video_redirect), and its
//   path guess — "game:\movies\titantron\<name>.bk2" — is only a guess:
//   a path that does not match it opens exactly as before, and the probe
//   log names the real one.
//
// The probe: --wwe2k17_log_file_opens=true logs every NtCreateFile /
// NtOpenFile whose path contains --wwe2k17_log_file_opens_filter
// (default ".bk2"), at most --wwe2k17_log_file_opens_per_path times per
// distinct path. On the phone: turn it on, watch one entrance, read the
// [wwe2k17][file] lines — that is the path the redirect must match. If no
// .bk2 open is ever logged during an entrance, the game does not open
// titantrons through NtCreateFile / NtOpenFile at all (the next candidate
// is XFileCreate), and that silence is itself the finding.
//
// Name rule: a staged video only takes effect when it carries the game's
// own file name exactly (ent_0100_0_0.bk2, tag_0003_0_1.bk2, ...),
// including the family prefix and the variant suffix. There is no
// superstar -> file mapping in the repo yet (the ent_ numbers are
// entrance ids, not roster ids), so a friendly-name mapping is a later
// round. Only .bk2 rides this redirect: the game's own decoder plays
// it. MP4 / MOV / MKV need a shim round, which is out of scope here.
//
// Include from exactly one .cpp (src/main.cpp): the REX_HOOK lines at the
// bottom register the overrides once.

#pragma once

#include <rex/cvar.h>
#include <rex/filesystem/devices/host_path_device.h>
#include <rex/filesystem/vfs.h>
#include <rex/hook.h>
#include <rex/logging.h>
#include <rex/system/kernel_state.h>
#include <rex/system/xio.h>
#include <rex/system/xmemory.h>
#include <rex/system/xtypes.h>

#include <atomic>
#include <cctype>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fmt/format.h>
#include <memory>
#include <mutex>
#include <string>
#include <unordered_map>

REXCVAR_DEFINE_BOOL(wwe2k17_video_redirect, false, "WWE2K17",
                    "Titantron video redirect (src/video_redirect.h): when on, a titantron open whose file exists "
                    "under <mods>/videos/ with the game's own file name is redirected there. Off by default: the "
                    "guest path the game opens is not proven yet — the file-open probe "
                    "(--wwe2k17_log_file_opens) names it first.");
REXCVAR_DEFINE_BOOL(wwe2k17_log_file_opens, false, "WWE2K17",
                    "File-open probe (src/video_redirect.h): log every NtCreateFile / NtOpenFile whose path "
                    "contains --wwe2k17_log_file_opens_filter, at most --wwe2k17_log_file_opens_per_path times "
                    "per distinct path. Off by default.");
REXCVAR_DEFINE_STRING(wwe2k17_log_file_opens_filter, ".bk2", "WWE2K17",
                      "File-open probe: only paths containing this (case-insensitive) are logged. Empty logs "
                      "everything — noisy, for development only.");
REXCVAR_DEFINE_INT32(wwe2k17_log_file_opens_per_path, 4, "WWE2K17",
                     "File-open probe: how many times one distinct path is logged.");

namespace rex::kernel::xboxkrnl {
// ReXGlue's implementations, exported by rexruntime.dll but not declared in the public headers.
// Signatures must match exactly (checked against the mangled names in rexruntime.lib — the same
// declarations, same SDK line).
uint32_t NtCreateFile_entry(mapped_u32 handle_out, uint32_t desired_access,
                            ppc_ptr_t<rex::system::X_OBJECT_ATTRIBUTES> object_attrs,
                            ppc_ptr_t<rex::system::X_IO_STATUS_BLOCK> io_status_block,
                            mapped_u64 allocation_size_ptr, uint32_t file_attributes, uint32_t share_access,
                            uint32_t creation_disposition, uint32_t create_options);
uint32_t NtOpenFile_entry(mapped_u32 handle_out, uint32_t desired_access,
                          ppc_ptr_t<rex::system::X_OBJECT_ATTRIBUTES> object_attributes,
                          ppc_ptr_t<rex::system::X_IO_STATUS_BLOCK> io_status_block, uint32_t open_options);
}  // namespace rex::kernel::xboxkrnl

namespace wwe2k17::video_redirect {

inline std::filesystem::path g_dir;  // host folder (set by Install when the redirect is on)
inline bool g_on = false;            // the mods: device is mounted
inline std::atomic<uint32_t> g_overrides{0};

// "game:\movies\titantron\<name>.bk2" (any case, '\' or '/') -> <name>; empty for anything else.
// <name> is one of the five families on the disc: bel / cre / ent / tag / uni, then three
// underscore-separated numbers (the variant suffixes are real: ent_0101_0_2.bk2, ent_0346_2_0.bk2).
// The match is case-insensitive and the returned name is lower case (the disc names are).
inline std::string ParseTitantronPath(const std::string& path) {
  std::string lower = path;
  for (auto& c : lower) c = char(std::tolower(static_cast<unsigned char>(c)));
  static constexpr char kPrefix[] = "game:\\movies\\titantron\\";
  const size_t n = sizeof(kPrefix) - 1;
  if (lower.size() <= n) return {};
  for (size_t i = 0; i < n; ++i) {
    char c = lower[i];
    if (c == '/') c = '\\';
    if (c != kPrefix[i]) return {};
  }
  const std::string name = lower.substr(n);
  // <family>_<digits>_<digits>_<digits>.bk2 — no subfolders, no other extension.
  const size_t first = name.find('_');
  if (first == std::string::npos) return {};
  const std::string family = name.substr(0, first);
  if (family != "bel" && family != "cre" && family != "ent" && family != "tag" && family != "uni") return {};
  size_t i = first + 1;
  for (int group = 0; group < 3; ++group) {
    if (i >= name.size() || !std::isdigit(static_cast<unsigned char>(name[i]))) return {};
    while (i < name.size() && std::isdigit(static_cast<unsigned char>(name[i]))) ++i;
    if (group < 2) {
      if (i >= name.size() || name[i] != '_') return {};
      ++i;
    }
  }
  if (name.substr(i) != ".bk2") return {};
  return name;
}

// The replacement for a titantron file name, or an empty path. Checked on every titantron open
// (the launcher can change the folder while the game runs). Exact name only: there is no
// superstar -> file mapping yet, so a staged file must carry the game's own name.
inline std::filesystem::path FindVideo(const std::string& name) {
  if (!g_on || name.empty()) return {};
  std::error_code ec;
  const auto p = g_dir / "videos" / name;
  if (std::filesystem::is_regular_file(p, ec)) return p;
  return {};
}

inline void Install(rex::filesystem::VirtualFileSystem* file_system,
                    const std::filesystem::path& user_data_root) {
  if (!REXCVAR_GET(wwe2k17_video_redirect)) return;
  g_dir = user_data_root / "mods";
  std::error_code ec;
  std::filesystem::create_directories(g_dir / "videos", ec);
  constexpr std::string_view kMountPath = "\\Device\\WWE2K17Mods";
  auto device = std::make_unique<rex::filesystem::HostPathDevice>(kMountPath, g_dir, true);
  if (!file_system || !device->Initialize() || !file_system->RegisterDevice(std::move(device)) ||
      !file_system->RegisterSymbolicLink("mods:", kMountPath)) {
    REXLOG_WARN("[wwe2k17][video] failed to mount mods: at {}", g_dir.string());
    return;
  }
  g_on = true;
  size_t count = 0;
  for (const auto& e : std::filesystem::directory_iterator(g_dir / "videos", ec)) count += e.is_regular_file();
  REXLOG_INFO("[wwe2k17][video] mods: mounted at {} ({} file(s) in videos\\)", g_dir.string(), count);
}

// The path as the game passed it (relative to root_directory when that's a real directory handle).
inline std::string GuestObjectPath(ppc_ptr_t<rex::system::X_OBJECT_ATTRIBUTES> attrs) {
  if (!attrs) return "<no attributes>";
  const uint32_t name_ptr = attrs->name_ptr;
  if (!name_ptr) return "<no name>";
  auto* name = REX_KERNEL_MEMORY()->TranslateVirtual<rex::system::X_ANSI_STRING*>(name_ptr);
  const uint32_t length = name->length, pointer = name->pointer;
  if (!pointer || !length) return "";
  return std::string(REX_KERNEL_MEMORY()->TranslateVirtual<const char*>(pointer), length);
}

// The probe: one line per matching open, at most wwe2k17_log_file_opens_per_path times per distinct path.
inline void LogFileOpen(const char* call, ppc_ptr_t<rex::system::X_OBJECT_ATTRIBUTES> attrs,
                        uint32_t disposition, uint32_t access, uint32_t result, mapped_u32 handle_out) {
  if (!REXCVAR_GET(wwe2k17_log_file_opens)) return;
  const std::string path = GuestObjectPath(attrs);
  const std::string filter = REXCVAR_GET(wwe2k17_log_file_opens_filter);
  if (!filter.empty()) {
    std::string lower_path = path, lower_filter = filter;
    for (auto& c : lower_path) c = char(std::tolower(static_cast<unsigned char>(c)));
    for (auto& c : lower_filter) c = char(std::tolower(static_cast<unsigned char>(c)));
    if (lower_path.find(lower_filter) == std::string::npos) return;
  }
  {
    static std::mutex mutex;
    static std::unordered_map<std::string, int> seen;
    std::lock_guard<std::mutex> lock(mutex);
    int& count = seen[path];
    if (count >= REXCVAR_GET(wwe2k17_log_file_opens_per_path)) return;
    ++count;
  }
  static constexpr const char* kDispositions[] = {"supersede", "open", "create",
                                                  "open_if",   "overwrite", "overwrite_if"};
  const uint32_t root = attrs ? uint32_t(attrs->root_directory) : 0;
  const std::string root_note =
      (root && root != 0xFFFFFFFD) ? fmt::format(" (relative to handle 0x{:X})", root) : "";
  REXLOG_INFO("[wwe2k17][file] {} '{}'{} {} access=0x{:X} -> 0x{:08X}{}", call, path, root_note,
              disposition < 6 ? kDispositions[disposition] : "?", access, result,
              result == 0 && handle_out ? fmt::format(" handle=0x{:X}", uint32_t(*handle_out)) : "");
}

// RAII: redirects one NtCreateFile / NtOpenFile of a titantron to mods:\videos\<name>.bk2 when that file exists.
class OpenRedirect {
 public:
  explicit OpenRedirect(ppc_ptr_t<rex::system::X_OBJECT_ATTRIBUTES> attrs) {
    if (!g_on || !attrs || !attrs->name_ptr) return;
    auto* mem = REX_KERNEL_MEMORY();
    name_ = mem->TranslateVirtual<rex::system::X_ANSI_STRING*>(attrs->name_ptr);
    const uint32_t len = name_->length, ptr = name_->pointer;
    if (!ptr || !len) return;
    const std::string path(mem->TranslateVirtual<const char*>(ptr), len);
    const std::string name = ParseTitantronPath(path);
    if (name.empty()) return;
    const auto host = FindVideo(name);
    if (host.empty()) return;
    const std::string guest = "mods:\\videos\\" + name;
    buf_ = mem->SystemHeapAlloc(uint32_t(guest.size() + 1));
    if (!buf_) return;
    std::memcpy(mem->TranslateVirtual<char*>(buf_), guest.c_str(), guest.size() + 1);
    old_len_ = name_->length, old_max_ = name_->maximum_length, old_ptr_ = name_->pointer;
    name_->length = uint16_t(guest.size());
    name_->maximum_length = uint16_t(guest.size() + 1);
    name_->pointer = buf_;
    REXLOG_INFO("[wwe2k17][video] titantron {} -> {} (override #{})", name, guest, ++g_overrides);
  }
  ~OpenRedirect() {
    if (!buf_) return;
    name_->length = old_len_, name_->maximum_length = old_max_, name_->pointer = old_ptr_;
    REX_KERNEL_MEMORY()->SystemHeapFree(buf_);
  }
  OpenRedirect(const OpenRedirect&) = delete;
  OpenRedirect& operator=(const OpenRedirect&) = delete;

 private:
  rex::system::X_ANSI_STRING* name_ = nullptr;
  uint32_t buf_ = 0;
  uint16_t old_len_ = 0, old_max_ = 0;
  uint32_t old_ptr_ = 0;
};

inline uint32_t NtCreateFileOverride(mapped_u32 handle_out, uint32_t desired_access,
                                     ppc_ptr_t<rex::system::X_OBJECT_ATTRIBUTES> object_attrs,
                                     ppc_ptr_t<rex::system::X_IO_STATUS_BLOCK> io_status_block,
                                     mapped_u64 allocation_size_ptr, uint32_t file_attributes,
                                     uint32_t share_access, uint32_t creation_disposition,
                                     uint32_t create_options) {
  OpenRedirect redirect(object_attrs);  // no-op unless --wwe2k17_video_redirect and a replacement exists
  const uint32_t result = rex::kernel::xboxkrnl::NtCreateFile_entry(
      handle_out, desired_access, object_attrs, io_status_block, allocation_size_ptr, file_attributes,
      share_access, creation_disposition, create_options);
  LogFileOpen("NtCreateFile", object_attrs, creation_disposition, desired_access, result, handle_out);
  return result;
}

inline uint32_t NtOpenFileOverride(mapped_u32 handle_out, uint32_t desired_access,
                                   ppc_ptr_t<rex::system::X_OBJECT_ATTRIBUTES> object_attributes,
                                   ppc_ptr_t<rex::system::X_IO_STATUS_BLOCK> io_status_block,
                                   uint32_t open_options) {
  OpenRedirect redirect(object_attributes);  // no-op unless --wwe2k17_video_redirect and a replacement exists
  const uint32_t result = rex::kernel::xboxkrnl::NtOpenFile_entry(handle_out, desired_access, object_attributes,
                                                                  io_status_block, open_options);
  LogFileOpen("NtOpenFile", object_attributes, 1 /* open */, desired_access, result, handle_out);
  return result;
}

}  // namespace wwe2k17::video_redirect

REX_HOOK(__imp__NtCreateFile, wwe2k17::video_redirect::NtCreateFileOverride)
REX_HOOK(__imp__NtOpenFile, wwe2k17::video_redirect::NtOpenFileOverride)
