// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the in-game settings panel's Java entry
// points (TouchOverlay.java's gear button, GameActivity.java's exit
// poll). A file of their own, not in ingame_panel.h: that header is
// included from two translation units and JNIEXPORT needs one
// definition (the same reason perf_overlay_jni.cpp exists).
#include <jni.h>

#include "launcher_mobile/ingame_panel.h"

extern "C" JNIEXPORT jboolean JNICALL
Java_com_unknuw_wwe2k17_unofficial_TouchOverlay_nativePanelOpen(JNIEnv*, jclass) {
  return wwe2k17::ingame_panel::PanelIsOpen() ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT void JNICALL
Java_com_unknuw_wwe2k17_unofficial_TouchOverlay_nativePanelToggle(JNIEnv*, jclass) {
  wwe2k17::ingame_panel::RequestToggle();
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_unknuw_wwe2k17_unofficial_GameActivity_nativePanelRestartRequested(JNIEnv*,
                                                                           jclass) {
  return wwe2k17::ingame_panel::TakeRestartRequested() ? JNI_TRUE : JNI_FALSE;
}
