// wwe2k17 - Android only: the FPS lock (30 / 60) and the screen's frame rate.
//
// Both pieces run once per guest present, from Wwe2k17PacingOnPresent
// (src/render_hooks.cpp: the single per-present funnel, called by the
// Swap hook in the wwe2k17.exe build and by the native renderer in the
// native builds).
//
// 1. The lock: the render thread sleeps until the target interval has
//    passed since the last present (33.33 ms for a 30 lock, 16.67 ms
//    for 60). The game still steps on its own clock - the lock caps the
//    presented rate, it does not slow the simulation: a 30 lock shows
//    each 60 Hz frame twice, the way a 30 fps scene does on the
//    console. A frame that is already late is never held back further,
//    and a sleep is never more than one interval, so a slow scene
//    cannot fall further behind by waiting.
// 2. The screen's rate: ANativeWindow_setFrameRate (Android 11+; the
//    WithChangeStrategy form on 12+) asks for a fixed 60 fps source,
//    so a 90 Hz phone runs its screen at a multiple of 60 instead of
//    showing 60 fps frames for 1, 2, 1, 2 refreshes. Always 60: 30 fps
//    frames divide 60 evenly too.
//
// The lock comes from --wwe2k17_android_fps_lock (0 = off, 30, 60;
// anything else is clamped to the nearest of the three). The launcher
// passes it from the settings file (fps_lock, default 60); a run
// without the launcher (args.txt) gets the cvar default, also 60. The
// performance hint reads the lock through Wwe2k17FpsLockTargetMs()
// (framerate_hooks.cpp: the session target is the slower of the scene
// rate and the lock, so the governor is never asked for 16.67 ms while
// the lock only presents 30).
//
// Safe fallbacks: off the phone (not __ANDROID__) this file is a
// no-op; a lock of 0 never sleeps; a phone without
// ANativeWindow_setFrameRate (Android before 11) leaves the screen's
// rate alone. Nothing here touches guest memory.
//
// TODO (first phone run): confirm the sleep lands on the render thread
// in the native build too (in the Swap-hook build it runs before the
// swap; where the native renderer calls Wwe2k17PacingOnPresent
// relative to its present was not checked), and that <SDL3/SDL.h>
// resolves for the game library (the SDK's entry point is SDL, so it
// should - if it does not, the frame-rate part moves out of this file
// instead of taking the lock down with it).

#if defined(__ANDROID__)

#include <SDL3/SDL.h>
#include <android/native_window.h>
#include <dlfcn.h>

#include <rex/cvar.h>
#include <rex/logging/macros.h>

#include <chrono>
#include <cstdint>
#include <thread>

REXCVAR_DEFINE_INT32(wwe2k17_android_fps_lock, 60, "WWE2K17",
                     "Android: the presented frame rate cap (0 = off, 30, 60; "
                     "anything else is clamped to the nearest of the three) "
                     "(android/wwe2k17_fps_lock.cpp)")
    .range(0, 60);
REXCVAR_DEFINE_BOOL(wwe2k17_android_frame_rate, true, "WWE2K17",
                    "Android: ask the screen for a fixed 60 fps source "
                    "(android/wwe2k17_fps_lock.cpp)");

namespace {

// The lock target in ms: 0 when the lock is off.
double LockTargetMs() {
  const int32_t lock = REXCVAR_GET(wwe2k17_android_fps_lock);
  if (lock <= 0) return 0.0;
  if (lock < 45) return 1000.0 / 30.0;
  return 1000.0 / 60.0;
}

// The screen's rate (always 60 for 2K17:
// there is no 120 Hz mode in this game, so there is nothing to declare
// but 60). Declared once per new window and once per change, never per
// frame: the call is non-seamless.
class FrameRate {
 public:
  // Once per guest present; looks at the window every 30 frames.
  void OnPresent(uint64_t frame) {
    if (off_ || frame % 30) return;
    if (!loaded_) {
      loaded_ = true;
      if (!REXCVAR_GET(wwe2k17_android_frame_rate) || !Load()) {
        off_ = true;
        return;
      }
    }
    SDL_Window* sdl_window = FirstWindow();
    if (!sdl_window) return;
    auto* window = static_cast<ANativeWindow*>(SDL_GetPointerProperty(
        SDL_GetWindowProperties(sdl_window), SDL_PROP_WINDOW_ANDROID_WINDOW_POINTER, nullptr));
    const auto now = std::chrono::steady_clock::now();
    // A new window (the app came back from the background) is declared
    // again. The pointer is the identity: a new ANativeWindow at the
    // old address is not told apart, which only costs a missed
    // re-declare after a background return, not a wrong one. TODO if a
    // phone shows the rate stuck after a return: carry the epoch from
    // the surface lifecycle.
    if (window && window != set_for_) {
      set_for_ = window;
      const float before = ScreenHz(sdl_window);
      // 1 = ANATIVEWINDOW_FRAME_RATE_COMPATIBILITY_FIXED_SOURCE,
      // 1 = ANATIVEWINDOW_CHANGE_FRAME_RATE_ALWAYS.
      const int result = with_strategy_ ? with_strategy_(window, 60.0f, 1, 1) : plain_(window, 60.0f, 1);
      REXLOG_INFO("[fps_lock] asked for a fixed 60 fps source (result {}); the screen was {:.2f} Hz", result,
                  before);
      check_at_ = now + std::chrono::seconds(3);
      checked_ = false;
    }
    if (!checked_ && set_for_ && now >= check_at_) {
      checked_ = true;
      REXLOG_INFO("[fps_lock] the screen now runs at {:.2f} Hz", ScreenHz(sdl_window));
    }
  }

 private:
  using WithStrategyFn = int32_t (*)(ANativeWindow*, float, int8_t, int8_t);
  using PlainFn = int32_t (*)(ANativeWindow*, float, int8_t);

  bool Load() {
    void* lib = dlopen("libnativewindow.so", RTLD_NOW);
    if (!lib) lib = dlopen("libandroid.so", RTLD_NOW);
    if (!lib) return false;
    with_strategy_ = reinterpret_cast<WithStrategyFn>(dlsym(lib, "ANativeWindow_setFrameRateWithChangeStrategy"));
    plain_ = reinterpret_cast<PlainFn>(dlsym(lib, "ANativeWindow_setFrameRate"));
    if (!with_strategy_ && !plain_) {
      REXLOG_INFO("[fps_lock] ANativeWindow_setFrameRate not available (Android before 11): off");
      return false;
    }
    return true;
  }

  static SDL_Window* FirstWindow() {
    int count = 0;
    SDL_Window** windows = SDL_GetWindows(&count);
    SDL_Window* first = (windows && count > 0) ? windows[0] : nullptr;
    SDL_free(windows);
    return first;
  }

  static float ScreenHz(SDL_Window* window) {
    const SDL_DisplayMode* mode = SDL_GetCurrentDisplayMode(SDL_GetDisplayForWindow(window));
    return mode ? mode->refresh_rate : 0.0f;
  }

  bool loaded_ = false, off_ = false, checked_ = true;
  WithStrategyFn with_strategy_ = nullptr;
  PlainFn plain_ = nullptr;
  ANativeWindow* set_for_ = nullptr;
  std::chrono::steady_clock::time_point check_at_{};
};

FrameRate g_frame_rate;

uint64_t g_last_present_us = 0;  // the last present's scheduled time (or arrival, when late)
uint64_t g_present_count = 0;
double g_last_target_ms = -1.0;

}  // namespace

// The lock target for the performance hint (framerate_hooks.cpp): 0
// when the lock is off, else the interval the presents are capped to.
double Wwe2k17FpsLockTargetMs() { return LockTargetMs(); }

// Once per guest present (render_hooks.cpp), on the render thread.
void Wwe2k17FpsLockOnPresent(uint64_t now_us) {
  ++g_present_count;
  g_frame_rate.OnPresent(g_present_count);
  const double target_ms = LockTargetMs();
  if (target_ms != g_last_target_ms) {
    g_last_target_ms = target_ms;
    REXLOG_INFO("[fps_lock] target now {:.2f} ms ({})", target_ms,
                target_ms <= 0.0 ? "off" : target_ms > 20.0 ? "30 fps" : "60 fps");
  }
  if (target_ms <= 0.0) {
    g_last_present_us = now_us;
    return;
  }
  const uint64_t interval_us = uint64_t(target_ms * 1000.0);
  if (g_last_present_us != 0) {
    const uint64_t due = g_last_present_us + interval_us;
    if (now_us < due) {
      std::this_thread::sleep_for(std::chrono::microseconds(due - now_us));
      g_last_present_us = due;  // the swap lands on the schedule
    } else {
      g_last_present_us = now_us;  // late already: never wait, reschedule from here
    }
  } else {
    g_last_present_us = now_us;
  }
}

#else  // not __ANDROID__

// The file is only compiled into the Android target; this keeps it
// harmless if it ever lands in a host build.
double Wwe2k17FpsLockTargetMs() { return 0.0; }
void Wwe2k17FpsLockOnPresent(uint64_t /*now_us*/) {}

#endif  // __ANDROID__
