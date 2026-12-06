// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// wwe2k17 - Android only: the on-screen touch controls' pad.
// TouchOverlay.java draws the buttons over the game and reports the
// whole pad state on every touch change through nativeUpdate; here
// that state goes into an SDL virtual gamepad, so the SDK's SDL input
// driver sees an ordinary pad. The SDK marks virtual pads synthetic:
// the touch pad joins guest user 0 next to a real controller and
// never takes player 1 away from one connected later.
//
// nativeSetActive(true / false) attaches / removes the pad (the
// overlay hides while a controller is connected in its automatic
// mode, or when the player switched it off). Button bits =
// SDL_GamepadButton numbers; sticks -1..1 (y down positive, as SDL),
// triggers 0..1. Untested on the phone at the time of writing (no
// phone in this round): the first phone run must check the log line
// "[wwe2k17][touch] touch controls on" and that a button press
// reaches the game. This whole file assumes the SDK's input driver
// is SDL-based: if this game's SDK
// build reads pads another way, the virtual pad never attaches and
// nativeSetActive keeps returning false (logged, never a crash).
//
// The touch overlay is a virtual pad over the game surface, with the
// same show/hide rules as the Java overlay.

#pragma once

#if defined(__ANDROID__)

#include <SDL3/SDL.h>
#include <jni.h>

#include <dlfcn.h>

#include <algorithm>
#include <cstdint>
#include <mutex>

#include <rex/logging.h>

namespace wwe2k17::android_touch {

inline std::mutex g_mutex;
inline SDL_JoystickID g_id = 0;
inline SDL_Joystick* g_joy = nullptr;
// GUIDE is declared too (never pressed): SDL numbers a virtual pad's buttons over the declared ones only, in this
// order (SDL_virtualjoystick.c, the virtual gamepad mapping), so a gap shifts every later button. Without GUIDE, a
// later button would reach the game as the wrong one. With buttons 0-14 all declared, button number = SDL_GamepadButton.
inline constexpr uint32_t kButtons =
    (1u << SDL_GAMEPAD_BUTTON_SOUTH) | (1u << SDL_GAMEPAD_BUTTON_EAST) | (1u << SDL_GAMEPAD_BUTTON_WEST) |
    (1u << SDL_GAMEPAD_BUTTON_NORTH) | (1u << SDL_GAMEPAD_BUTTON_BACK) | (1u << SDL_GAMEPAD_BUTTON_GUIDE) |
    (1u << SDL_GAMEPAD_BUTTON_START) |
    (1u << SDL_GAMEPAD_BUTTON_LEFT_STICK) | (1u << SDL_GAMEPAD_BUTTON_RIGHT_STICK) |
    (1u << SDL_GAMEPAD_BUTTON_LEFT_SHOULDER) | (1u << SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER) |
    (1u << SDL_GAMEPAD_BUTTON_DPAD_UP) | (1u << SDL_GAMEPAD_BUTTON_DPAD_DOWN) | (1u << SDL_GAMEPAD_BUTTON_DPAD_LEFT) |
    (1u << SDL_GAMEPAD_BUTTON_DPAD_RIGHT);

// False while SDL's joysticks are not up yet (the overlay tries again a second later).
inline bool SetActiveLocked(bool on) {
  if (on == (g_joy != nullptr)) return true;
  if (on) {
    if (!SDL_WasInit(SDL_INIT_JOYSTICK)) return false;
    SDL_VirtualJoystickDesc desc;
    SDL_INIT_INTERFACE(&desc);
    desc.type = SDL_JOYSTICK_TYPE_GAMEPAD;
    desc.naxes = SDL_GAMEPAD_AXIS_COUNT;
    desc.nbuttons = SDL_GAMEPAD_BUTTON_COUNT;
    desc.button_mask = kButtons;
    desc.axis_mask = (1u << SDL_GAMEPAD_AXIS_COUNT) - 1;
    desc.name = "WWE 2K17 touch controls";
    g_id = SDL_AttachVirtualJoystick(&desc);
    g_joy = g_id ? SDL_OpenJoystick(g_id) : nullptr;
    if (!g_joy) {
      REXLOG_WARN("[wwe2k17][touch] virtual pad failed: {}", SDL_GetError());
      if (g_id) SDL_DetachVirtualJoystick(g_id), g_id = 0;
      return false;
    }
    REXLOG_INFO("[wwe2k17][touch] touch controls on (virtual pad {})", g_id);
  } else {
    SDL_CloseJoystick(g_joy);
    SDL_DetachVirtualJoystick(g_id);
    g_joy = nullptr, g_id = 0;
    REXLOG_INFO("[wwe2k17][touch] touch controls off");
  }
  return true;
}

inline Sint16 Axis(float v) { return Sint16(std::clamp(v, -1.f, 1.f) * 32767.f); }

}  // namespace wwe2k17::android_touch

// How many real pads the game's input driver has OPENED, -1 = the driver has not seen a pad event yet (or this build
// has no such function). TouchOverlay hides the touch controls only when this is above 0: a pad Android lists but SDL
// cannot open used to leave the player with no controls at all. Looked up with dlsym so a library without the function
// still loads.
extern "C" JNIEXPORT jint JNICALL Java_com_unknuw_wwe2k17_unofficial_TouchOverlay_nativeRealPads(JNIEnv*, jclass) {
  using Fn = int (*)();
  static Fn fn = reinterpret_cast<Fn>(dlsym(RTLD_DEFAULT, "rex_input_real_pad_count"));
  return fn ? jint(fn()) : jint(-1);
}

extern "C" JNIEXPORT jboolean JNICALL Java_com_unknuw_wwe2k17_unofficial_TouchOverlay_nativeSetActive(JNIEnv*, jclass,
                                                                                                   jboolean on) {
  std::lock_guard lock(wwe2k17::android_touch::g_mutex);
  return wwe2k17::android_touch::SetActiveLocked(on) ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT void JNICALL Java_com_unknuw_wwe2k17_unofficial_TouchOverlay_nativeUpdate(
    JNIEnv*, jclass, jint buttons, jfloat lx, jfloat ly, jfloat rx, jfloat ry, jfloat lt, jfloat rt) {
  using namespace wwe2k17::android_touch;
  std::lock_guard lock(g_mutex);
  if (!g_joy) return;
  for (int b = 0; b < SDL_GAMEPAD_BUTTON_COUNT; ++b)
    if (kButtons & (1u << b)) SDL_SetJoystickVirtualButton(g_joy, b, (uint32_t(buttons) >> b) & 1);
  SDL_SetJoystickVirtualAxis(g_joy, SDL_GAMEPAD_AXIS_LEFTX, Axis(lx));
  SDL_SetJoystickVirtualAxis(g_joy, SDL_GAMEPAD_AXIS_LEFTY, Axis(ly));
  SDL_SetJoystickVirtualAxis(g_joy, SDL_GAMEPAD_AXIS_RIGHTX, Axis(rx));
  SDL_SetJoystickVirtualAxis(g_joy, SDL_GAMEPAD_AXIS_RIGHTY, Axis(ry));
  // Triggers: a virtual pad's trigger axis is read over the whole joystick range, -32768 released .. 32767 fully
  // pressed (SDL_gamepad.c sets the trigger's zero to the input minimum). 0 would be half pressed.
  auto trigger = [](float t) { return Sint16(-32768 + int(std::clamp(t, 0.f, 1.f) * 65535.f)); };
  SDL_SetJoystickVirtualAxis(g_joy, SDL_GAMEPAD_AXIS_LEFT_TRIGGER, trigger(lt));
  SDL_SetJoystickVirtualAxis(g_joy, SDL_GAMEPAD_AXIS_RIGHT_TRIGGER, trigger(rt));
}

#endif  // __ANDROID__
