// wwe2k17 - Android only: tell the phone's CPU governor how long a frame
// needs, through Android's performance hint API (APerformanceHint, API 33+).
//
// One call per present (src/reblue/gpu/present.cpp: the render thread's
// work time for the frame, in ms). The governor only sees how busy each
// core looks, not the frame deadline: without the hint it can park the
// busy game threads on slow clocks while frames run late. A session holds
// the threads that make a frame and a target frame time; every frame
// reports how long it took, and the governor raises those threads'
// clocks when frames run over the target (and may lower them when they
// finish early).
//
// The mechanism is the WWE '12 Android port's (whose file this one
// replaces: android/wwe12_perf_hint.cpp, declared in present.cpp).
// This file is the minimal form of it, written for 2K17: the session,
// the busy-thread scan, and the per-frame report. Deliberately left out
// (tuning, not the contract): keeping threads off the slowest CPU
// cluster, the createSession retry plan, and the API 35 GPU-time report.
// If any of those is wanted later it goes here, not in a second file.
//
// The functions come from libandroid.so by dlsym, so the game still
// starts on phones older than API 33 (no session then, and this file is
// a no-op). --wwe2k17_android_perf_hint=false turns it off;
// --wwe2k17_android_perf_hint_target_us sets the target (16667 =
// 60 fps, 0 = follow the game's frame rate: 33.33 ms while a scene runs
// at the game's 30 FPS, 16.67 ms otherwise).
//
// Threading: everything here runs on the render thread only (present.cpp
// calls Wwe12PerfHintReport once per present), so the session state has
// no lock. Do not call it from anywhere else.
//
// PAL: the scene target below is the NTSC rate (60/30). A PAL disc runs
// its scenes at 50/25, and the target would read 20/40 ms there; the
// timing block knows the rate, but this file does not read guest memory
// for it. TODO if a PAL player reports the governor holding clocks in
// 30 fps scenes: read the rate from the engine timing block instead of
// assuming NTSC.

#if defined(__ANDROID__)

#include <rex/cvar.h>
#include <rex/logging/macros.h>

#include <dirent.h>
#include <dlfcn.h>
#include <unistd.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>

REXCVAR_DEFINE_BOOL(wwe2k17_android_perf_hint, true, "WWE2K17",
                    "Android: an APerformanceHint session for the game's busy threads "
                    "(android/wwe12_perf_hint.cpp)");
REXCVAR_DEFINE_INT32(wwe2k17_android_perf_hint_target_us, 0, "WWE2K17",
                     "Android: the performance hint's target frame time in microseconds "
                     "(16667 = 60 fps); 0 = the game's frame rate (33333 while a scene runs "
                     "at the game's 30 fps)");

// The frame time the game aims for now (framerate_hooks.cpp): 33.33 ms
// while a scene runs at the game's 30 FPS, 16.67 ms otherwise (matches
// are 60 on the console, and so are scenes kept at 60).
double Wwe2k17SceneTargetMs();

namespace {

struct APerformanceHintManager;
struct APerformanceHintSession;

class PerfHint {
 public:
  // Once per present, with the render thread's work time for the frame.
  void OnFrame(double work_ms) {
    if (state_ == State::kOff) return;
    if (state_ == State::kUnset) {
      if (!REXCVAR_GET(wwe2k17_android_perf_hint) || !Load()) {
        state_ = State::kOff;
        return;
      }
      state_ = State::kOn;
    }
    const auto now = std::chrono::steady_clock::now();
    if (now >= next_scan_) {
      next_scan_ = now + std::chrono::seconds(kScanSeconds);
      UpdateThreads();
    }
    // The frame rate changes mid-run (30 fps scenes): the session's
    // target follows it at once, so a 30 fps frame is not reported
    // against a 16.67 ms target (the governor would hold the clocks
    // at the top: heat, then throttling).
    const int64_t target_ns = TargetNs();
    if (session_ && update_target_ && target_ns != session_target_ns_ &&
        update_target_(session_, target_ns) == 0) {
      REXLOG_INFO("[perf_hint] target now {:.2f} ms", target_ns / 1e6);
      session_target_ns_ = target_ns;
    }
    if (session_ && work_ms > 0.0 && work_ms < 1000.0) {
      report_(session_, int64_t(work_ms * 1e6));
    }
  }

 private:
  enum class State { kUnset, kOn, kOff };
  static constexpr int kScanSeconds = 5;
  static constexpr double kMinBusyPercent = 15.0;
  static constexpr size_t kMaxThreads = 16;

  using GetManagerFn = APerformanceHintManager* (*)();
  using CreateSessionFn = APerformanceHintSession* (*)(APerformanceHintManager*, const int32_t*, size_t, int64_t);
  using ReportFn = int (*)(APerformanceHintSession*, int64_t);
  using SetThreadsFn = int (*)(APerformanceHintSession*, const int32_t*, size_t);
  using UpdateTargetFn = int (*)(APerformanceHintSession*, int64_t);
  using CloseFn = void (*)(APerformanceHintSession*);

  static int64_t TargetNs() {
    const int32_t forced_us = REXCVAR_GET(wwe2k17_android_perf_hint_target_us);
    if (forced_us > 0) return int64_t(std::max(1000, forced_us)) * 1000;
    return int64_t(Wwe2k17SceneTargetMs() * 1e6);
  }

  bool Load() {
    void* lib = dlopen("libandroid.so", RTLD_NOW);
    if (!lib) return false;
    auto get_manager = reinterpret_cast<GetManagerFn>(dlsym(lib, "APerformanceHint_getManager"));
    create_ = reinterpret_cast<CreateSessionFn>(dlsym(lib, "APerformanceHint_createSession"));
    report_ = reinterpret_cast<ReportFn>(dlsym(lib, "APerformanceHint_reportActualWorkDuration"));
    set_threads_ = reinterpret_cast<SetThreadsFn>(dlsym(lib, "APerformanceHint_setThreads"));  // API 34
    update_target_ = reinterpret_cast<UpdateTargetFn>(dlsym(lib, "APerformanceHint_updateTargetWorkDuration"));
    close_ = reinterpret_cast<CloseFn>(dlsym(lib, "APerformanceHint_closeSession"));
    if (!get_manager || !create_ || !report_ || !close_) {
      REXLOG_INFO("[perf_hint] APerformanceHint not available (Android before 13): off");
      return false;
    }
    manager_ = get_manager();
    if (!manager_) {
      REXLOG_INFO("[perf_hint] no performance hint manager on this phone: off");
      return false;
    }
    return true;
  }

  // CPU time (utime + stime, clock ticks) per thread of this process.
  static std::map<int32_t, uint64_t> ReadThreadTimes(std::map<int32_t, std::string>* names) {
    std::map<int32_t, uint64_t> out;
    DIR* dir = opendir("/proc/self/task");
    if (!dir) return out;
    while (dirent* e = readdir(dir)) {
      const int32_t tid = std::atoi(e->d_name);
      if (tid <= 0) continue;
      char path[64];
      std::snprintf(path, sizeof(path), "/proc/self/task/%d/stat", tid);
      FILE* f = std::fopen(path, "r");
      if (!f) continue;
      char buf[512];
      const size_t n = std::fread(buf, 1, sizeof(buf) - 1, f);
      std::fclose(f);
      buf[n] = 0;
      // "tid (comm) state ..." - comm may hold spaces and parentheses: the
      // fields start after the last ')'. After it: state(3) ppid pgrp
      // session tty_nr tpgid flags minflt cminflt majflt cmajflt
      // utime(14) stime(15).
      const char* close_paren = std::strrchr(buf, ')');
      const char* open_paren = std::strchr(buf, '(');
      if (!close_paren || !open_paren) continue;
      unsigned long long utime = 0, stime = 0;
      if (std::sscanf(close_paren + 2, "%*c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %llu %llu", &utime, &stime) != 2) {
        continue;
      }
      out[tid] = utime + stime;
      if (names) (*names)[tid] = std::string(open_paren + 1, close_paren);
    }
    closedir(dir);
    return out;
  }

  void UpdateThreads() {
    const auto now = std::chrono::steady_clock::now();
    std::map<int32_t, std::string> names;
    std::map<int32_t, uint64_t> times = ReadThreadTimes(&names);
    const double seconds = std::chrono::duration<double>(now - last_scan_time_).count();
    const double ticks_per_second = double(sysconf(_SC_CLK_TCK));
    std::vector<std::pair<double, int32_t>> busy;
    if (!last_times_.empty() && seconds > 0.5) {
      for (const auto& [tid, t] : times) {
        auto it = last_times_.find(tid);
        if (it == last_times_.end() || t < it->second) continue;
        const double percent = 100.0 * double(t - it->second) / ticks_per_second / seconds;
        if (percent >= kMinBusyPercent) busy.push_back({percent, tid});
      }
    }
    last_times_ = std::move(times);
    last_scan_time_ = now;
    if (busy.empty()) return;  // the first look, or nothing busy: keep the session as it is
    std::sort(busy.rbegin(), busy.rend());
    if (busy.size() > kMaxThreads) busy.resize(kMaxThreads);
    std::vector<int32_t> tids;
    for (const auto& b : busy) tids.push_back(b.second);
    std::sort(tids.begin(), tids.end());
    if (tids == tids_) return;
    std::string list;
    for (const auto& b : busy) {
      list += std::string(list.empty() ? "" : ", ") + names[b.second] + " (" +
              std::to_string(int(b.first)) + "%)";
    }
    const int64_t target_ns = TargetNs();
    if (session_ && set_threads_ && set_threads_(session_, tids.data(), tids.size()) == 0) {
      REXLOG_INFO("[perf_hint] threads now: {}", list);
    } else {
      if (session_) close_(session_);
      session_ = nullptr;
      tids_.clear();  // a failed create must not leave the old set: the next scan would see it unchanged and never retry
      session_ = create_(manager_, tids.data(), tids.size(), target_ns);
      if (!session_) {
        // One failed create is not fatal: the next scan tries again with
        // the live set. If the phone has no hint support at all, Load()
        // already turned this off; a create that keeps failing only
        // costs a log line every 5 seconds, and the game plays on.
        REXLOG_INFO("[perf_hint] createSession failed ({} threads): retry at the next scan", tids.size());
        return;
      }
      session_target_ns_ = target_ns;
      REXLOG_INFO("[perf_hint] session, target {:.2f} ms, threads: {}", target_ns / 1e6, list);
    }
    tids_ = std::move(tids);
  }

  State state_ = State::kUnset;
  APerformanceHintManager* manager_ = nullptr;
  APerformanceHintSession* session_ = nullptr;
  CreateSessionFn create_ = nullptr;
  ReportFn report_ = nullptr;
  SetThreadsFn set_threads_ = nullptr;
  UpdateTargetFn update_target_ = nullptr;
  CloseFn close_ = nullptr;
  int64_t session_target_ns_ = 0;
  std::chrono::steady_clock::time_point next_scan_{};
  std::chrono::steady_clock::time_point last_scan_time_{};
  std::map<int32_t, uint64_t> last_times_;
  std::vector<int32_t> tids_;
};

PerfHint g_perf_hint;

}  // namespace

// The function present.cpp declares (global scope, once per present).
void Wwe12PerfHintReport(double work_ms) {
  g_perf_hint.OnFrame(work_ms);
}

#else  // not __ANDROID__

// The file is only compiled into the Android target; this keeps it
// harmless if it ever lands in a host build.
void Wwe12PerfHintReport(double /*work_ms*/) {}

#endif  // __ANDROID__
