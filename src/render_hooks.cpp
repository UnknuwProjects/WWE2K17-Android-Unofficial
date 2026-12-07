// wwe2k17 - render thread ring wait and present pacing (ported from WWE 2K15 PC, render_wait_hook.cpp and
// framerate_hook.cpp).
//
// The XDK Direct3D library has the same layout in 2K15 TU4, 2K16 TU3 and 2K17 TU 1.04, shifted by a constant:
// D3DDevice_Swap (the only VdSwap caller) is sub_82BADF20 in 2K15 TU4 and sub_82BDCBA0 here, so 2K17 =
// 2K15 + 0x4568. The predicted functions are function starts in the 2K17 code and call each other as in 2K15:
//   sub_82BDB330  ring poll (2K15 sub_82BAC6B0): r3 == 1 while the GPU read pointer has not passed the target;
//                 on the console it burns cycles with db16cyc, which are no-ops here.
//   sub_82BB46E8, sub_82BB40E0  ring / fence waits that call the poll in a loop.
//   sub_82BDCBA0  D3DDevice_Swap: once per guest present.
//
// Without the yield the render thread spins a whole core while it waits for the host command processor
// (2K15: ~92 % of a core, the whole game 200 % -> 115 % with it, same pacing). With it, after a 150 us spin
// the thread waits in 250 us slices. Every 5 s the log gets "Guest pacing" (presents per second, worst gap,
// share of time spent waiting for the GPU ring).

#include <rex/cvar.h>
#include <rex/logging/macros.h>
#include <rex/ppc.h>

#include "perf_overlay.h"  // the FPS HUD: each present's length, once per present

#if defined(__ANDROID__)
#include "android/wwe2k17_android_driver.h"  // the driver trial, once per present
#endif

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <intrin.h>  // _mm_pause, x86 only; the spin pause below is guarded the same way
#endif

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <thread>

REXCVAR_DEFINE_BOOL(wwe2k17_render_wait_yield, true, "WWE2K17",
                    "Let the render thread sleep briefly while waiting for the GPU ring");

// The performance overlay (src/perf_overlay.h: the FPS HUD). The cvars live here, next to the
// per-present funnel that feeds the overlay its frame times; the launcher passes them from
// launcher_settings.txt at the next PLAY.
REXCVAR_DEFINE_INT32(wwe2k17_perf_overlay, 0, "WWE2K17",
                     "The performance overlay (FPS HUD): 0 off, 1 light (the numbers only), 2 verbose (a plate "
                     "with the frame-time graph). The launcher's LOGS AND UPDATES -> PERFORMANCE OVERLAY.");
REXCVAR_DEFINE_INT32(wwe2k17_perf_meters, 511, "WWE2K17",
                     "The performance overlay's meters, one bit each (src/perf_overlay.h: FPS, frame time, GPU / "
                     "driver, GPU time, CPU, RAM, power, CPU temperature, battery temperature); 511 = all nine "
                     "on. OFF = all off, LIGHT/VERBOSE = the saved selection.");
REXCVAR_DEFINE_INT32(wwe2k17_perf_pinned, 1, "WWE2K17",
                     "The performance overlay's bar, pinned (1) or draggable (0). Pinned it cannot be grabbed or "
                     "tapped at all, so touches pass through to the game; unpinned, drag it by the bar itself.");
REXCVAR_DEFINE_INT32(wwe2k17_perf_x, -1, "WWE2K17",
                     "The performance overlay's bar, its left edge in display pixels; -1 = the top-left default. "
                     "Written by the overlay when a drag ends (launcher_settings.txt).");
REXCVAR_DEFINE_INT32(wwe2k17_perf_y, -1, "WWE2K17",
                     "The performance overlay's bar, its top edge in display pixels; -1 = the top-left default. "
                     "Written by the overlay when a drag ends (launcher_settings.txt).");

REX_EXTERN(__imp__sub_82BDB330);
#if !defined(SVR_NATIVE_RENDERER)
REX_EXTERN(__imp__sub_82BDCBA0);
#endif

namespace {

constexpr double kSpinUs = 150.0;
constexpr double kSleepUs = 250.0;
constexpr double kNewWaitGapUs = 2000.0;

uint64_t NowUs() {
#if defined(_WIN32)
  static const double us_per_tick = [] {
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    return 1e6 / static_cast<double>(f.QuadPart);
  }();
  LARGE_INTEGER c;
  QueryPerformanceCounter(&c);
  return static_cast<uint64_t>(c.QuadPart * us_per_tick);
#else
  // No QueryPerformanceCounter off Windows: steady_clock is monotonic and
  // never jumps, which is all the ring-wait pacing needs.
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::microseconds>(
             std::chrono::steady_clock::now().time_since_epoch())
             .count());
#endif
}

struct WaitState {
  uint64_t last_call = 0;
  uint64_t wait_start = 0;
#if defined(_WIN32)
  HANDLE timer = nullptr;
#endif
};
thread_local WaitState t_state;
thread_local bool t_in_wait = false;
thread_local uint64_t t_wait_begin = 0;
std::atomic<uint64_t> g_gpu_wait_us{0};

void SleepSlice(WaitState& s) {
#if defined(_WIN32)
  if (!s.timer) {
    s.timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
  }
  if (s.timer) {
    LARGE_INTEGER due;
    due.QuadPart = -static_cast<LONGLONG>(kSleepUs * 10.0);  // 100 ns units, relative
    if (SetWaitableTimer(s.timer, &due, 0, nullptr, nullptr, FALSE)) {
      WaitForSingleObject(s.timer, 5);
      return;
    }
  }
  SwitchToThread();
#else
  // Off Windows there is no waitable timer: a plain sleep of the same
  // 250 us slice. The caller only needs "about a slice", not a timer.
  (void)s;
  std::this_thread::sleep_for(std::chrono::microseconds(static_cast<long long>(kSleepUs)));
#endif
}

struct PaceStats {
  uint64_t window_start = 0, last = 0, max_gap = 0, wait_at_start = 0;
  uint32_t frames = 0;
} g_pace;

}  // namespace

// Ring poll.
extern "C" REX_FUNC(sub_82BDB330) {
  __imp__sub_82BDB330(ctx, base);
  const bool waiting = ctx.r3.u32 == 1;
  if (waiting && !t_in_wait) {
    t_in_wait = true;
    t_wait_begin = NowUs();
  } else if (!waiting && t_in_wait) {
    t_in_wait = false;
    g_gpu_wait_us.fetch_add(NowUs() - t_wait_begin, std::memory_order_relaxed);
  }
  if (!waiting || !REXCVAR_GET(wwe2k17_render_wait_yield)) return;
  WaitState& s = t_state;
  const uint64_t now = NowUs();
  if (now - s.last_call > kNewWaitGapUs) s.wait_start = now;  // a new wait began
  s.last_call = now;
  if (now - s.wait_start > kSpinUs) {
    SleepSlice(s);
  } else {
#if defined(_M_X64) || defined(__x86_64__) || defined(_M_IX86) || defined(__i386__)
    _mm_pause();
#else
    // Same shape as src/reblue/core/threading.cpp: CpuPause(): x86 spins
    // on _mm_pause, everything else yields.
    std::this_thread::yield();
#endif
  }
}

// Once per guest present: pacing log every 5 s. Called by the Swap hook below (wwe2k17.exe) or by the native renderer
// for each presented frame (wwe2k17_native.exe, src/native/wwe2k17_native_stubs.cpp). The game's own Swap runs in the
// native builds too (src/native/svr_hook.h: SVR_HOOK_AFTER runs the game's function, then hands the same arguments to
// the renderer); the #if below only keeps this pacing hook out of them, since the renderer calls it from its present.
uint64_t Wwe2k17NowUs() { return NowUs(); }
void Wwe2k17FramerateOnPresent(uint64_t now_us);  // framerate_hooks.cpp
#if defined(__ANDROID__)
void Wwe2k17FpsLockOnPresent(uint64_t now_us);  // android/wwe2k17_fps_lock.cpp
#endif

// Guest presents so far, the same count in every build (Swap hook in wwe2k17.exe, the renderer's present in the
// native ones): lets a log line say which frame it belongs to (movie_bind_log.cpp).
static std::atomic<uint64_t> g_present_count{0};
uint64_t Wwe2k17PresentCount() { return g_present_count.load(std::memory_order_relaxed); }

void Wwe2k17PacingOnPresent() {
  g_present_count.fetch_add(1, std::memory_order_relaxed);
  const uint64_t now = NowUs();
  Wwe2k17FramerateOnPresent(now);
#if defined(__ANDROID__)
  // The FPS lock (android/wwe2k17_fps_lock.cpp: the render thread
  // sleeps until the lock's interval has passed) and the driver trial
  // (android/wwe2k17_android_driver.h: the trial file goes after 600
  // drawn frames). Both run on the render thread, once per present.
  Wwe2k17FpsLockOnPresent(now);
  wwe2k17::android_driver::OnFrame();
#endif
  PaceStats& p = g_pace;
  if (!p.window_start) {
    p.window_start = p.last = now;
    p.wait_at_start = g_gpu_wait_us.load();
  } else {
    p.max_gap = std::max(p.max_gap, now - p.last);
    // The FPS HUD's frame time: the gap since the last present (the first present has none).
    wwe2k17::perf_overlay::PushFrame(double(now - p.last) / 1000.0);
    p.last = now;
    ++p.frames;
    const uint64_t span = now - p.window_start;
    if (span >= 5000000) {
      const uint64_t wait = g_gpu_wait_us.load() - p.wait_at_start;
      REXLOG_INFO("Guest pacing: {} frames in {:.1f} s ({:.1f} fps), max gap {:.1f} ms, GPU-ring wait {:.0f}%",
                  p.frames, span / 1e6, p.frames * 1e6 / span, p.max_gap / 1000.0, 100.0 * wait / span);
      p = PaceStats{};
      p.window_start = p.last = now;
      p.wait_at_start = g_gpu_wait_us.load();
    }
  }
}

#if !defined(SVR_NATIVE_RENDERER)
// D3DDevice_Swap.
extern "C" REX_FUNC(sub_82BDCBA0) {
  Wwe2k17PacingOnPresent();
  __imp__sub_82BDCBA0(ctx, base);
}
#endif
