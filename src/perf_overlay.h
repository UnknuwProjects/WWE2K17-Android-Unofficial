// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the performance overlay (FPS HUD).
//
// One Winlator-style bar over the game, in the game's own look: near-black
// #0D0D0D, WWE red #CB0100, gold #F0A100, ALL CAPS, sharp corners. LIGHT
// is the numbers alone with a soft shadow; VERBOSE adds the black plate,
// the red top rule and the last 2 seconds of frame times as a graph.
//   "VULKAN | TURNIP | CPU 85% | RAM 70% | PWR 2.0 W | CPU 41.9 C |
//    BAT 35.0 C | 60 FPS | 16.6 MS | GPU 8.2 MS"
// (the GPU time reads "-- MS" until the renderer reports one: see below).
//
// Every meter is its own toggle (--wwe2k17_perf_meters, one bit each,
// default all on; the mode is the master switch: OFF shows none of them,
// LIGHT/VERBOSE shows the ones on). The bar is draggable while unpinned
// and pinned by default: pinned it cannot be grabbed or tapped at all
// (NoMove + NoInputs, so touches pass through to the game exactly as when
// the overlay is off); unpinned, drag it by the bar itself, and the
// position is saved to launcher_settings.txt (perf_x / perf_y) so it
// survives restarts. On Android the Java pad lets a touch that starts
// inside the draggable bar fall through to the game surface
// (TouchOverlay.java polls nativeHudHit); the pad never sees it, so
// dragging the bar never also drives the game.
//
// The overlay is live: Install() always installs the dialog, and OnDraw
// returns at once when the mode is 0, so the launcher (at the next start)
// can switch it on/off/verbose without a restart. When off it costs
// nothing per present beyond the early-out (PushFrame early-outs the
// same way). An ImGui overlay: it is not in
// screenshots or clips (they capture the game's own picture).
//
// Where the numbers come from, and what is honest about them:
//   FPS / frame time / graph: the game's own presents, pushed once per
//     present from Wwe2k17PacingOnPresent (src/render_hooks.cpp: the
//     single per-present funnel, both builds). There is no second
//     "presented" count in 2K17 (no decoupled renderer), so the one
//     number is both the game's rate and the presented rate.
//   GPU / driver label: "VULKAN" (the native renderer) or the
//     wwe2k17_gpu_backend flag, plus the short name of the driver the
//     --wwe2k17_android_driver flag names (TURNIP / PANVK / the pack's
//     file name cleaned up; STOCK when the phone's own driver runs).
//   GPU time: NO SOURCE on Android. The native renderer's timestamp
//     queries (bd::gpu::GpuTiming*) are off by default and their Vulkan
//     readings are known-wrong on some drivers, and there is no per-frame
//     GPU-ms accessor to read. The meter shows "-- MS", never a made-up
//     number, until such an accessor exists and is validated on a phone.
//   CPU %: /proc/stat deltas, or the clocks against their maximums where
//     newer Android keeps /proc/stat from apps (a frequency ratio, not a
//     load share - the two are never mixed up in the code). RAM %: the
//     ActivityManager's number, pushed in from Java, or /proc/meminfo.
//     Power: the BatteryManager's current_now x the broadcast voltage,
//     pushed in from Java, or the battery's current_now x voltage_now (or
//     power_now). CPU temperature: the best readable thermal zone, from
//     either thermal root, each zone tried in turn. Battery temperature:
//     Android's battery broadcast (GameActivity.java ->
//     nativeBatteryTemperature, tenths of a degree; the one every app may
//     read). Anything unreadable shows "--": a missing number is honest, a
//     made-up one is not. See work/2K17-FPS-HUD.md for the per-meter table
//     and the phone TODOs. The first refresh also logs one line
//     ([wwe2k17][perf] meters: ...) naming what each reader found, so a
//     logs zip says why a meter is blank instead of leaving it a guess.
//
// The overlay: a ring buffer, meter bits, a draggable bar, /proc +
// sysfs readers, adapted to this game's present funnel, driver cvars
// and key=value settings file. No GPU-time meter: the game has no
// presented-split or GPU timestamp to read, and none is faked here.
#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <climits>  // INT_MIN, for the battery temperature's "no value yet" sentinel
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <string>
#include <utility>
#include <vector>

#include <rex/cvar.h>
#include <rex/logging/macros.h>
#include <rex/ui/imgui_dialog.h>
#include <rex/ui/imgui_drawer.h>

#include <imgui.h>

#if defined(__ANDROID__)
#include <jni.h>
#include <unistd.h>  // sysconf, for the CPU clocks fallback below
#endif

REXCVAR_DECLARE(int32_t, wwe2k17_perf_overlay);
REXCVAR_DECLARE(int32_t, wwe2k17_perf_meters);
REXCVAR_DECLARE(int32_t, wwe2k17_perf_pinned);
REXCVAR_DECLARE(int32_t, wwe2k17_perf_x);
REXCVAR_DECLARE(int32_t, wwe2k17_perf_y);

namespace wwe2k17::perf_overlay {

// The meters, one bit each in --wwe2k17_perf_meters (the launcher
// mirrors these bits; it cannot include this header). The graph is not
// a bit: VERBOSE is the graph.
inline constexpr int kPerfMeterFps = 1 << 0;
inline constexpr int kPerfMeterFrameMs = 1 << 1;
inline constexpr int kPerfMeterGpuDriver = 1 << 2;
inline constexpr int kPerfMeterGpuMs = 1 << 3;
inline constexpr int kPerfMeterCpu = 1 << 4;
inline constexpr int kPerfMeterRam = 1 << 5;
inline constexpr int kPerfMeterPower = 1 << 6;
inline constexpr int kPerfMeterCpuTemp = 1 << 7;
inline constexpr int kPerfMeterBatteryTemp = 1 << 8;
inline constexpr int kPerfMetersAll = (1 << 9) - 1;  // 511: all nine on

inline constexpr uint32_t kHistory = 120;  // frames in the graph (2 s at 60 fps)

struct Data {
  std::array<std::atomic<float>, kHistory> ms{};  // a ring of the game's frame times
  std::atomic<uint32_t> next{0};                   // frames pushed so far
  std::atomic<int> battery_tenths{INT_MIN};        // Android: the battery's temperature, tenths of a degree C
  std::atomic<int> ram_pct{-1};                    // Java: ActivityManager used %, -1 = no value yet
  std::atomic<int> power_mw{-1};                   // Java: BatteryManager watts in mW, -1 = no value yet
};

inline Data& D() {
  static Data d;
  return d;
}

// The game's present funnel (src/render_hooks.cpp), every present after the first.
inline void PushFrame(double ms) {
  if (REXCVAR_GET(wwe2k17_perf_overlay) <= 0) return;
  Data& d = D();
  const uint32_t i = d.next.load(std::memory_order_relaxed);
  d.ms[i % kHistory].store(float(ms), std::memory_order_relaxed);
  d.next.store(i + 1, std::memory_order_release);
}

// The bar's last rect on screen (ImGui display pixels, the same space the Java pad uses), for the Java
// hit test below: true while the bar is drawn and draggable, so a touch that starts on it falls through to
// the game surface instead of the pad. Written on the UI thread (OnDraw), read on Android's UI thread.
inline std::atomic<float> g_bar_x{0}, g_bar_y{0}, g_bar_w{0}, g_bar_h{0};
inline std::atomic<bool> g_bar_draggable{false};

inline bool HudHit(float x, float y) {
  if (!g_bar_draggable.load(std::memory_order_relaxed)) return false;
  return x >= g_bar_x.load(std::memory_order_relaxed) &&
         x < g_bar_x.load(std::memory_order_relaxed) + g_bar_w.load(std::memory_order_relaxed) &&
         y >= g_bar_y.load(std::memory_order_relaxed) &&
         y < g_bar_y.load(std::memory_order_relaxed) + g_bar_h.load(std::memory_order_relaxed);
}

#if defined(__ANDROID__)
// The phone's own numbers, read from the OS (Winlator's way: /proc and sysfs, the files a normal app may
// read). Refreshed at most once a second, never per frame. Anything unreadable stays "no value" and its
// meter shows "--": a missing number is honest, a made-up one is not.
struct DeviceStats {
  bool have_cpu = false;       // CPU % from /proc/stat, or the clocks fallback below
  double cpu_pct = 0.0;
  bool have_ram = false;       // RAM used % from Java (ActivityManager) or /proc/meminfo
  double ram_pct = 0.0;
  bool have_power = false;     // watts from Java (BatteryManager) or current_now x voltage_now (or power_now)
  double watts = 0.0;
  bool have_cpu_temp = false;  // degrees C from the best readable thermal zone
  double cpu_temp_c = 0.0;
};

// One line in the log, once, so the next logs zip names the failing step
// instead of guessing: what each reader found (or why it found nothing).
// Filled by the readers below; RefreshStats prints it on the first refresh.
struct Diag {
  std::string cpu = "not-run";
  std::string ram = "not-run";
  std::string power = "not-run";
  std::string cputemp = "not-run";
};

inline Diag& DiagState() {
  static Diag d;
  return d;
}

namespace detail {

// One line from a small file; false when the file is not there or not readable.
inline bool ReadLine(const char* path, char* buf, size_t n) {
  std::FILE* f = std::fopen(path, "r");
  if (!f) return false;
  const bool ok = std::fgets(buf, int(n), f) != nullptr;
  std::fclose(f);
  return ok;
}

inline bool Readable(const char* path) {
  char buf[16];
  return ReadLine(path, buf, sizeof(buf));
}

// The CPU % from the clocks: the average current clock against the top clock, over the cores that answer
// (Winlator's CPUStatus fallback; THPS4's readCpuLoad). Only used when /proc/stat gives nothing: a
// frequency ratio is not a load share, and the two are never mixed - /proc/stat wins whenever it reads.
// The nodes are proven readable on the user's phone: the sibling port reads cpuinfo_max_freq and
// scaling_cur_freq in the same build, and its [thermal] lines show live frequencies.
inline void ReadCpuClocks(DeviceStats& s) {
  unsigned long long cur = 0, max = 0;
  const long cores = sysconf(_SC_NPROCESSORS_ONLN);
  if (cores <= 0 || cores > 64) return;
  char path[128], buf[32];
  for (long cpu = 0; cpu < cores; ++cpu) {
    std::snprintf(path, sizeof(path), "/sys/devices/system/cpu/cpu%ld/cpufreq/scaling_cur_freq", cpu);
    if (!ReadLine(path, buf, sizeof(buf))) continue;
    const unsigned long long c = std::strtoull(buf, nullptr, 10);
    std::snprintf(path, sizeof(path), "/sys/devices/system/cpu/cpu%ld/cpufreq/cpuinfo_max_freq", cpu);
    if (!ReadLine(path, buf, sizeof(buf))) continue;
    const unsigned long long m = std::strtoull(buf, nullptr, 10);
    if (c > 0 && m > 0) {
      cur += c;
      max += m;
    }
  }
  if (max == 0) return;
  s.cpu_pct = 100.0 * double(cur) / double(max);
  s.have_cpu = true;
  DiagState().cpu = "clocks";
}

// The CPU %: /proc/stat's "cpu" line, the delta of (total - idle) / total between two samples (Winlator's
// CPUStatus). No number until the second sample: the first refresh only stores the baseline. Where newer
// Android keeps /proc/stat from apps (SELinux: the untrusted_app domain has no read on it, so fopen fails
// here - proven on the user's phone, where the CPU reader never saw sys_cpu /
// proc_cpu while /proc/meminfo read fine), the clocks above answer instead.
inline void ReadCpu(DeviceStats& s) {
  static uint64_t prev_total = 0, prev_idle = 0;
  static bool have_prev = false;
  char buf[256];
  if (ReadLine("/proc/stat", buf, sizeof(buf))) {
    // unsigned long long, not uint64_t: %llu matches it on every platform (uint64_t is unsigned long on LP64).
    unsigned long long user = 0, nice = 0, system = 0, idle = 0, iowait = 0, irq = 0, softirq = 0, steal = 0;
    if (std::sscanf(buf, "cpu %llu %llu %llu %llu %llu %llu %llu %llu", &user, &nice, &system, &idle, &iowait,
                    &irq, &softirq, &steal) >= 4) {
      const uint64_t total = uint64_t(user + nice + system + idle + iowait + irq + softirq + steal);
      const uint64_t idle_all = idle + iowait;
      if (have_prev && total > prev_total) {
        const uint64_t d_total = total - prev_total, d_idle = idle_all - prev_idle;
        if (d_idle <= d_total) {  // a counter that went backwards is a bad sample, not a negative load
          s.cpu_pct = 100.0 * double(d_total - d_idle) / double(d_total);
          s.have_cpu = true;
          DiagState().cpu = "stat";
          prev_total = total;
          prev_idle = idle_all;
          return;
        }
      }
      if (!have_prev) DiagState().cpu = "stat-baseline";
      prev_total = total;
      prev_idle = idle_all;
      have_prev = true;
    } else {
      DiagState().cpu = "stat-unparsable";
    }
  } else {
    DiagState().cpu = std::string("stat-denied: ") + std::strerror(errno);
  }
  // /proc/stat gave nothing (denied, unparsable, or the first sample): the clocks.
  ReadCpuClocks(s);
}

// The RAM %: the ActivityManager's number, pushed in from Java (GameActivity: the official API, which answers
// on every phone), or /proc/meminfo's MemTotal and MemAvailable (used = total - available, as Winlator does).
// The meminfo path is the open one: /proc/meminfo reads fine three other ways in the same
// process, yet the meter stayed blank - the diagnostic line below names the step that fails here, instead
// of guessing.
inline void ReadRam(DeviceStats& s) {
  const int pushed = D().ram_pct.load(std::memory_order_relaxed);
  if (pushed >= 0 && pushed <= 100) {
    s.ram_pct = double(pushed);
    s.have_ram = true;
    DiagState().ram = "java";
    return;
  }
  std::FILE* f = std::fopen("/proc/meminfo", "r");
  if (!f) {
    DiagState().ram = std::string("meminfo-denied: ") + std::strerror(errno);
    return;
  }
  unsigned long long total = 0, avail = 0;  // %llu matches unsigned long long (see ReadCpu)
  char buf[256];
  while (std::fgets(buf, int(sizeof(buf)), f)) {
    if (std::sscanf(buf, "MemTotal: %llu kB", &total) == 1) continue;
    if (std::sscanf(buf, "MemAvailable: %llu kB", &avail) == 1) continue;
  }
  std::fclose(f);
  if (total == 0 || avail == 0 || avail > total) {  // no MemAvailable line: no value, not 100%
    DiagState().ram = "meminfo-no-lines";
    return;
  }
  s.ram_pct = 100.0 * double(total - avail) / double(total);
  s.have_ram = true;
  DiagState().ram = "meminfo";
}

// The power (W): the BatteryManager's current_now x the broadcast voltage, pushed in from Java
// (GameActivity: the official API, which answers even where sysfs does not), or the battery's
// current_now x voltage_now from sysfs, battery, bms or main (Winlator's order); power_now, when the
// phone exposes it, is read straight. The paths are probed once and kept: a phone either exposes them
// or it does not. A current under 1 mA reads as no value: a phone at idle still draws hundreds of mA,
// so a live node never sits at zero.
inline void ReadPower(DeviceStats& s) {
  const int mw = D().power_mw.load(std::memory_order_relaxed);
  if (mw >= 0) {
    s.watts = double(mw) / 1000.0;
    s.have_power = true;
    DiagState().power = "java";
    return;
  }
  static std::string current_path, voltage_path, power_path;
  static bool probed = false;
  if (!probed) {
    probed = true;
    static const char* kDirs[] = {"battery", "bms", "main"};
    char path[128];
    for (const char* dir : kDirs) {
      std::snprintf(path, sizeof(path), "/sys/class/power_supply/%s/power_now", dir);
      if (power_path.empty() && Readable(path)) power_path = path;
      std::snprintf(path, sizeof(path), "/sys/class/power_supply/%s/current_now", dir);
      if (current_path.empty() && Readable(path)) current_path = path;
      std::snprintf(path, sizeof(path), "/sys/class/power_supply/%s/voltage_now", dir);
      if (voltage_path.empty() && Readable(path)) voltage_path = path;
    }
  }
  char buf[32];
  if (!power_path.empty() && ReadLine(power_path.c_str(), buf, sizeof(buf))) {
    const double uw = std::atof(buf);
    if (uw > 0.0) {
      s.watts = uw / 1e6;
      s.have_power = true;
      DiagState().power = "sysfs-power_now";
      return;
    }
    // A zero power_now is a dead node, not zero watts: fall through to current x voltage.
  }
  if (current_path.empty() || voltage_path.empty()) {
    DiagState().power = "sysfs-none";
    return;
  }
  if (!ReadLine(current_path.c_str(), buf, sizeof(buf))) return;
  const double ua = std::fabs(std::atof(buf));
  if (!ReadLine(voltage_path.c_str(), buf, sizeof(buf))) return;
  const double uv = std::atof(buf);
  if (ua < 1000.0 || uv <= 0.0) return;  // not live: no value, not zero watts
  s.watts = ua * uv / 1e12;
  s.have_power = true;
  DiagState().power = "sysfs";
}

// The CPU temperature: the best readable thermal zone, ranked by type (Winlator's CPUStatus order:
// cpu-silicon first, then cpu-0, the cpu clusters, the SoC sensors; gpu zones are skipped outright).
// Every readable CPU-like zone is kept, best first, and each is tried in turn: a zone that stops
// answering falls through to the next instead of leaving the meter blank (THPS4's findCpuZones).
// Both roots are searched (/sys/class/thermal and /sys/devices/virtual/thermal). The value is
// millidegrees, sane only between 1 and 150 C.
inline void ReadCpuTemp(DeviceStats& s) {
  static std::vector<std::string> temp_paths;  // readable CPU-like zones, best first
  static bool probed = false;
  if (!probed) {
    probed = true;
    static const char* kRoots[] = {"/sys/class/thermal", "/sys/devices/virtual/thermal"};
    std::vector<std::pair<int, std::string>> found;
    for (const char* root : kRoots) {
      for (int i = 0; i < 64; ++i) {
        char type_path[128], temp[128], type[64];
        std::snprintf(type_path, sizeof(type_path), "%s/thermal_zone%d/type", root, i);
        if (!ReadLine(type_path, type, sizeof(type))) continue;
        if (std::strstr(type, "gpu")) continue;
        int rank = 100;
        if (std::strstr(type, "cpu-silicon")) rank = 0;
        else if (std::strstr(type, "cpu-0")) rank = 1;
        else if (std::strstr(type, "cpuss") || std::strstr(type, "mtktscpu") || std::strstr(type, "cpu")) rank = 2;
        else if (std::strstr(type, "s5p-tmu")) rank = 3;
        else if (std::strstr(type, "soc")) rank = 4;
        else if (std::strstr(type, "cputop") || std::strstr(type, "tsens")) rank = 5;
        else if (std::strstr(type, "cluster") || std::strstr(type, "big") || std::strstr(type, "little")) rank = 6;
        else continue;
        std::snprintf(temp, sizeof(temp), "%s/thermal_zone%d/temp", root, i);
        if (!Readable(temp)) continue;
        found.push_back({rank, temp});
      }
    }
    std::sort(found.begin(), found.end(),
              [](const std::pair<int, std::string>& a, const std::pair<int, std::string>& b) {
                return a.first < b.first;
              });
    for (const auto& f : found) {
      if (std::find(temp_paths.begin(), temp_paths.end(), f.second) == temp_paths.end())
        temp_paths.push_back(f.second);
    }
    if (temp_paths.empty()) DiagState().cputemp = "no-readable-zone";
  }
  char buf[32];
  for (const std::string& path : temp_paths) {
    if (!ReadLine(path.c_str(), buf, sizeof(buf))) continue;
    const double c = std::atof(buf) / 1000.0;
    if (c < 1.0 || c > 150.0) continue;
    s.cpu_temp_c = c;
    s.have_cpu_temp = true;
    DiagState().cputemp = path;
    return;
  }
}

// One refresh at most once a second; the first call only stores the CPU baseline.
inline void RefreshStats(DeviceStats& s) {
  static auto last = std::chrono::steady_clock::now() - std::chrono::seconds(2);
  const auto now = std::chrono::steady_clock::now();
  if (now - last < std::chrono::seconds(1)) return;
  last = now;
  ReadCpu(s);
  ReadRam(s);
  ReadPower(s);
  ReadCpuTemp(s);
  // Once: what each reader found, so the next logs zip names the failing step
  // instead of guessing (an earlier build showed "--" for all four with no line saying why).
  static bool said = false;
  if (!said) {
    said = true;
    const Diag& d = DiagState();
    REXLOG_INFO("[wwe2k17][perf] meters: cpu={} ram={} power={} cputemp={}", d.cpu, d.ram, d.power, d.cputemp);
  }
}

}  // namespace detail
#endif  // defined(__ANDROID__)

// The driver this run is using, short: TURNIP / PANVK for the bundled drivers (the driver layer's
// known file names, kept in step), the file name cleaned up for anything else (an imported driver
// included), STOCK for the phone's own driver.
inline std::string DriverShortName() {
  const std::string file = rex::cvar::GetFlagByName("wwe2k17_android_driver");
  if (file.empty()) return "STOCK";
  if (file == "libvulkan_freedreno.so") return "TURNIP";
  if (file == "libvulkan_panfrost.so") return "PANVK";
  std::string name = file;
  static const char* kPrefix = "libvulkan_";
  if (name.rfind(kPrefix, 0) == 0) name.erase(0, std::strlen(kPrefix));
  if (name.size() > 3 && name.compare(name.size() - 3, 3, ".so") == 0) name.erase(name.size() - 3);
  for (char& c : name) c = char(std::toupper(static_cast<unsigned char>(c)));
  return name.empty() ? file : name;
}

// The renderer this run is drawing through: VULKAN for the native renderer (plume), else the
// wwe2k17_gpu_backend flag (vulkan / d3d12 / any) upper-cased.
inline std::string RendererLabel() {
#if defined(SVR_NATIVE_RENDERER)
  return "VULKAN";
#else
  std::string backend = rex::cvar::GetFlagByName("wwe2k17_gpu_backend");
  if (backend.empty()) backend = "vulkan";
  for (char& c : backend) c = char(std::toupper(static_cast<unsigned char>(c)));
  return backend;
#endif
}

class Overlay final : public rex::ui::ImGuiDialog {
 public:
  explicit Overlay(rex::ui::ImGuiDrawer* drawer) : rex::ui::ImGuiDialog(drawer) {}

 protected:
  void OnDraw(ImGuiIO& io) override {
    // Live toggle: off returns at once and costs nothing (PushFrame early-outs the same way).
    const int mode = REXCVAR_GET(wwe2k17_perf_overlay);
    if (mode <= 0) {
      g_bar_draggable.store(false, std::memory_order_relaxed);
      return;
    }
    const int meters = std::clamp(REXCVAR_GET(wwe2k17_perf_meters), 0, kPerfMetersAll);
    if (meters == 0) {  // every meter off: nothing to draw, and nothing to drag
      g_bar_draggable.store(false, std::memory_order_relaxed);
      return;
    }
    Data& d = D();
    const uint32_t count = d.next.load(std::memory_order_acquire);
    const uint32_t n = std::min(count, kHistory);
    // The graph's frames, oldest first; the frame rate over the last second, the frame time over the last 10 frames.
    std::array<float, kHistory> graph{};
    for (uint32_t k = 0; k < n; ++k) graph[k] = d.ms[(count - n + k) % kHistory].load(std::memory_order_relaxed);
    double second = 0.0, recent = 0.0;
    uint32_t in_second = 0, in_recent = 0;
    for (uint32_t k = n; k-- > 0;) {
      if (second < 1000.0) second += graph[k], ++in_second;
      if (in_recent < 10) recent += graph[k], ++in_recent;
    }
    const double fps = second > 0.0 ? 1000.0 * in_second / second : 0.0;
    const double frame_ms = in_recent ? recent / in_recent : 0.0;
    char rate[32];
    std::snprintf(rate, sizeof(rate), "%.0f FPS", fps);
    // Green as a game overlay; the frame time yellow over 20 ms, red over 33 ms. The frame rate and the
    // frame time wear this colour; the other meters stay white (a temperature or a wattage is not good or
    // bad on its own).
    const ImVec4 rate_color = frame_ms > 33.4 ? ImVec4(1.0f, 0.4f, 0.35f, 1.0f)
                              : frame_ms > 20.0 ? ImVec4(1.0f, 0.85f, 0.3f, 1.0f)
                                                : ImVec4(0.35f, 1.0f, 0.35f, 1.0f);

    // The bar's segments: a label (dimmed) and a value (white, or the frame-time colour for the rate).
    // A meter with no value shows "--", never a made-up number.
    struct Segment {
      const char* label;  // with the trailing space, or "" for a bare value (the rate)
      std::string value;
      ImVec4 color;
    };
    std::vector<Segment> segments;
    const ImVec4 white(1.0f, 1.0f, 1.0f, 1.0f);
    if (meters & kPerfMeterGpuDriver) {
      segments.push_back({"", RendererLabel(), white});
      segments.push_back({"", DriverShortName(), white});
    }
#if defined(__ANDROID__)
    DeviceStats stats;
    detail::RefreshStats(stats);
    if (meters & kPerfMeterCpu) {
      char v[16];
      if (stats.have_cpu) std::snprintf(v, sizeof(v), "%.0f%%", stats.cpu_pct);
      else std::snprintf(v, sizeof(v), "--%%");
      segments.push_back({"CPU ", v, white});
    }
    if (meters & kPerfMeterRam) {
      char v[16];
      if (stats.have_ram) std::snprintf(v, sizeof(v), "%.0f%%", stats.ram_pct);
      else std::snprintf(v, sizeof(v), "--%%");
      segments.push_back({"RAM ", v, white});
    }
    if (meters & kPerfMeterPower) {
      char v[16];
      if (stats.have_power) std::snprintf(v, sizeof(v), "%.1f W", stats.watts);
      else std::snprintf(v, sizeof(v), "-- W");
      segments.push_back({"PWR ", v, white});
    }
    if (meters & kPerfMeterCpuTemp) {
      char v[16];
      if (stats.have_cpu_temp) std::snprintf(v, sizeof(v), "%.1f C", stats.cpu_temp_c);
      else std::snprintf(v, sizeof(v), "--.- C");
      segments.push_back({"CPU ", v, white});
    }
    if (meters & kPerfMeterBatteryTemp) {
      const int tenths = d.battery_tenths.load(std::memory_order_relaxed);
      char v[16];
      if (tenths != INT_MIN) std::snprintf(v, sizeof(v), "%.1f C", tenths / 10.0);
      else std::snprintf(v, sizeof(v), "--.- C");
      segments.push_back({"BAT ", v, white});
    }
#endif  // defined(__ANDROID__)
    if (meters & kPerfMeterFps) segments.push_back({"", rate, rate_color});
    if (meters & kPerfMeterFrameMs) {
      char v[16];
      std::snprintf(v, sizeof(v), "%.1f MS", frame_ms);
      segments.push_back({"", v, rate_color});
    }
    if (meters & kPerfMeterGpuMs) {
      // No source on Android: the native renderer's timestamp queries are off by default and their
      // Vulkan readings are known-wrong, and there is no per-frame GPU-ms accessor. "--" until one
      // exists and is validated on a phone (see the header comment).
      segments.push_back({"GPU ", "-- MS", white});
    }
    if (segments.empty()) {  // only Android-only meters, on a build without them: nothing to draw
      g_bar_draggable.store(false, std::memory_order_relaxed);
      return;
    }

    // Sized to the screen: the phone's 1440-row screen gets text as large as a 720p window's at its size.
    const float scale = std::max(1.0f, io.DisplaySize.y / 720.0f);
    const bool verbose = mode >= 2;
    const bool pinned = REXCVAR_GET(wwe2k17_perf_pinned) != 0;
    const ImGuiWindowFlags flags = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_AlwaysAutoResize |
                                   ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoFocusOnAppearing |
                                   ImGuiWindowFlags_NoNav | ImGuiWindowFlags_NoMove |
                                   (pinned ? ImGuiWindowFlags_NoInputs : ImGuiWindowFlags_None);

    // The drag (unpinned only; pinned the bar cannot move, and NoInputs keeps every touch for the game).
    // The position is the bar's top-left in display pixels; a drag ends with a save to the launcher's
    // settings, so it survives restarts. The mouse is the synthetic mouse on Android (the Java pad lets a
    // touch that starts on the bar fall through, so the game never sees the drag either).
    if (!placed_) {
      const int sx = REXCVAR_GET(wwe2k17_perf_x), sy = REXCVAR_GET(wwe2k17_perf_y);
      pos_ = (sx >= 0 && sy >= 0) ? ImVec2(float(sx), float(sy)) : ImVec2(8.0f * scale, 8.0f * scale);
      placed_ = true;
    }
    if (pinned) dragging_ = false;  // pinned mid-drag (the launcher, at the next start): the drag is over
    if (!pinned && dragging_) {
      if (ImGui::IsMouseDown(0)) {
        const ImVec2 m = io.MousePos;
        pos_.x = std::clamp(m.x - grab_.x, 0.0f, std::max(0.0f, io.DisplaySize.x - 40.0f));
        pos_.y = std::clamp(m.y - grab_.y, 0.0f, std::max(0.0f, io.DisplaySize.y - 40.0f));
      } else {
        dragging_ = false;
        SavePosition();
      }
    }

    ImGui::SetNextWindowPos(pos_, ImGuiCond_Always);
    ImGui::SetNextWindowBgAlpha(verbose ? 0.85f : 0.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0.0f);
    if (verbose) ImGui::PushStyleColor(ImGuiCol_WindowBg, IM_COL32(13, 13, 13, 255));  // the game's near-black
    if (ImGui::Begin("##wwe2k17_perf", nullptr, flags)) {
      ImGui::SetWindowFontScale((verbose ? 1.1f : 0.9f) * scale);
      const ImVec2 at = ImGui::GetCursorScreenPos();
      ImDrawList* dl = ImGui::GetWindowDrawList();
      const float line_h = ImGui::GetFontSize();
      // The line, segment by segment: the label dimmed, the value in its colour, " | " between them.
      // One pass draws a single layer: LIGHT draws the shadow layer first (black, one pixel down-right,
      // the soft shadow that reads over a bright picture) and then the numbers over it; VERBOSE has the
      // plate behind it instead, so it draws the numbers only.
      const ImVec4 dim(1.0f, 1.0f, 1.0f, 0.65f), sep(1.0f, 1.0f, 1.0f, 0.4f);
      const float off = std::max(1.0f, scale);
      const auto draw_line = [&](const ImVec2& origin, bool shadow) {
        float cx = origin.x;
        const float oy = origin.y + (shadow ? off : 0.0f);
        bool first = true;
        for (const Segment& seg : segments) {
          if (!first) {
            dl->AddText(ImGui::GetFont(), ImGui::GetFontSize(), ImVec2(cx + (shadow ? off : 0.0f), oy),
                        shadow ? IM_COL32(0, 0, 0, 150) : ImGui::ColorConvertFloat4ToU32(sep), " | ");
            cx += ImGui::CalcTextSize(" | ").x;
          }
          first = false;
          if (seg.label[0] != '\0') {
            dl->AddText(ImGui::GetFont(), ImGui::GetFontSize(), ImVec2(cx + (shadow ? off : 0.0f), oy),
                        shadow ? IM_COL32(0, 0, 0, 150) : ImGui::ColorConvertFloat4ToU32(dim), seg.label);
            cx += ImGui::CalcTextSize(seg.label).x;
          }
          dl->AddText(ImGui::GetFont(), ImGui::GetFontSize(), ImVec2(cx + (shadow ? off : 0.0f), oy),
                      shadow ? IM_COL32(0, 0, 0, 150) : ImGui::ColorConvertFloat4ToU32(seg.color),
                      seg.value.c_str());
          cx += ImGui::CalcTextSize(seg.value.c_str()).x;
        }
        return cx - origin.x;
      };
      float line_w = 0.0f;
      if (!verbose) line_w = draw_line(at, true);  // the shadow, under the light numbers
      line_w = draw_line(at, false);               // the numbers themselves
      // The bar's rect, for the Java hit test; the drag starts on a press inside it.
      const ImVec2 win_pos = ImGui::GetWindowPos();
      const ImVec2 win_size = ImGui::GetWindowSize();
      g_bar_x.store(win_pos.x, std::memory_order_relaxed);
      g_bar_y.store(win_pos.y, std::memory_order_relaxed);
      g_bar_w.store(win_size.x, std::memory_order_relaxed);
      g_bar_h.store(win_size.y, std::memory_order_relaxed);
      g_bar_draggable.store(!pinned, std::memory_order_relaxed);
      if (!pinned && !dragging_ && ImGui::IsMouseDown(0)) {
        const ImVec2 m = io.MousePos;
        if (m.x >= win_pos.x && m.x < win_pos.x + win_size.x && m.y >= win_pos.y &&
            m.y < win_pos.y + win_size.y) {
          dragging_ = true;
          grab_ = ImVec2(m.x - win_pos.x, m.y - win_pos.y);
        }
      }
      ImGui::Dummy(ImVec2(line_w, line_h));
      if (verbose) {
        // The red top rule of the plate (WWE red #CB0100, 2 px); the graph below the line.
        dl->AddLine(ImVec2(win_pos.x, win_pos.y + 1.0f * scale),
                    ImVec2(win_pos.x + win_size.x, win_pos.y + 1.0f * scale), IM_COL32(203, 1, 0, 255),
                    2.0f * scale);
        // The graph: 0..50 ms, newest on the right; the gold line is the 60 fps target (16.7 ms),
        // the red one the 30 fps line (33.3 ms).
        const ImVec2 size(line_w, 34.0f * scale);
        const ImVec2 origin = ImGui::GetCursorScreenPos();
        const float max_ms = 50.0f;
        const auto y_of = [&](float ms) { return origin.y + size.y * (1.0f - std::min(ms, max_ms) / max_ms); };
        dl->AddRectFilled(origin, ImVec2(origin.x + size.x, origin.y + size.y), IM_COL32(0, 0, 0, 90));
        dl->AddLine(ImVec2(origin.x, y_of(16.7f)), ImVec2(origin.x + size.x, y_of(16.7f)), IM_COL32(240, 161, 0, 70));
        dl->AddLine(ImVec2(origin.x, y_of(33.3f)), ImVec2(origin.x + size.x, y_of(33.3f)), IM_COL32(255, 100, 90, 70));
        if (n >= 2) {
          const float step = size.x / float(kHistory - 1);
          const float x0 = origin.x + size.x - step * float(n - 1);
          for (uint32_t k = 1; k < n; ++k) {
            const ImU32 c = graph[k] > 33.4f   ? IM_COL32(255, 100, 90, 255)
                            : graph[k] > 20.0f ? IM_COL32(255, 215, 80, 255)
                                               : IM_COL32(90, 255, 90, 255);
            dl->AddLine(ImVec2(x0 + step * float(k - 1), y_of(graph[k - 1])), ImVec2(x0 + step * float(k), y_of(graph[k])),
                        c, 1.5f * scale);
          }
        }
        ImGui::Dummy(size);
      }
    }
    ImGui::End();
    if (verbose) ImGui::PopStyleColor();
    ImGui::PopStyleVar();
  }

 private:
  // The drag, UI thread only: where the bar sits, whether a drag is running, and where the finger
  // grabbed it. The position is seeded once from the launch flags (or the top-left default).
  bool placed_ = false;
  bool dragging_ = false;
  ImVec2 pos_ = ImVec2(0, 0);
  ImVec2 grab_ = ImVec2(0, 0);

  // A drag ended: the position goes to the launcher's settings (launcher_settings.txt in the files
  // folder, key=value), so the next start puts the bar back. The file is the launcher's: the game
  // only rewrites the two keys, through a .part file and a rename, and leaves the rest alone. No
  // WWE2K17_FILES_DIR (a PC run without the launcher) means no save. The launcher re-reads the file
  // when it comes back to the front, so its own next save does not overwrite the dragged position
  // with the stale one it holds in memory (src/launcher_mobile/mobile_main.cpp).
  void SavePosition() {
    const char* dir = std::getenv("WWE2K17_FILES_DIR");
    if (!dir || !*dir) return;
    const std::filesystem::path file = std::filesystem::path(dir) / "launcher_settings.txt";
    std::string text;
    {
      std::ifstream in(file, std::ios::binary);
      if (in) text.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    }
    const auto set_key = [&](const char* key, int value) {
      const std::string line = std::string(key) + "=" + std::to_string(value);
      const std::string prefix = std::string(key) + "=";
      size_t at = 0;
      while (true) {
        const size_t found = text.find(prefix, at);
        if (found == std::string::npos) break;
        // Only a line start counts (a key must not match inside another key's value).
        if (found != 0 && text[found - 1] != '\n') {
          at = found + prefix.size();
          continue;
        }
        const size_t end = text.find('\n', found);
        text.replace(found, end == std::string::npos ? std::string::npos : end - found, line);
        return;
      }
      if (!text.empty() && text.back() != '\n') text += '\n';
      text += line + '\n';
    };
    set_key("perf_x", int(pos_.x));
    set_key("perf_y", int(pos_.y));
    const std::filesystem::path tmp = std::filesystem::path(file.string() + ".part");
    {
      std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
      if (!out) return;
      out << text;
      if (!out) return;
    }
    std::error_code ec;
    std::filesystem::rename(tmp, file, ec);
  }
};

// The app's UI setup (OnCreateDialogs, beside any later dialogs): always installed; when the mode is 0
// OnDraw returns at once, so the overlay can be switched on and off from the launcher at the next start.
inline void Install(rex::ui::ImGuiDrawer* drawer, std::function<void(std::function<void()>)> post_ui) {
  if (!drawer || !post_ui) return;
  post_ui([drawer] {
    static Overlay* overlay = nullptr;  // for the whole run (the drawer outlives the game)
    if (!overlay) overlay = new Overlay(drawer);
  });
}

}  // namespace wwe2k17::perf_overlay
