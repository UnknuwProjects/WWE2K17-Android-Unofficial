// wwe2k17 - Android only: the performance overlay's Java entry points.
//
// The JNI functions live in their own file (not in src/perf_overlay.h, which is included from two
// translation units): a JNIEXPORT function needs one definition, and a header would give it two.
// The GameActivity calls are guarded on the Java side (UnsatisfiedLinkError), so a library without
// this file still runs - it only loses the battery meter and the bar drag.
#if defined(__ANDROID__)

#include <jni.h>

#include "src/perf_overlay.h"

// GameActivity.java: Android's battery broadcast (EXTRA_TEMPERATURE, tenths of a degree C), at start and on changes.
extern "C" JNIEXPORT void JNICALL Java_com_unknuw_wwe2k17_unofficial_GameActivity_nativeBatteryTemperature(JNIEnv*, jclass,
                                                                                                         jint tenths) {
  wwe2k17::perf_overlay::D().battery_tenths.store(int(tenths), std::memory_order_relaxed);
}

// GameActivity.java: the ActivityManager's used % (0-100) and the BatteryManager's watts in mW, pushed every
// 2 s while the game runs. Java sends nothing when it has no value, so -1 here stays "no value yet".
extern "C" JNIEXPORT void JNICALL Java_com_unknuw_wwe2k17_unofficial_GameActivity_nativeDeviceRam(JNIEnv*, jclass,
                                                                                                 jint pct) {
  if (pct >= 0 && pct <= 100)
    wwe2k17::perf_overlay::D().ram_pct.store(int(pct), std::memory_order_relaxed);
}

extern "C" JNIEXPORT void JNICALL Java_com_unknuw_wwe2k17_unofficial_GameActivity_nativeDevicePower(JNIEnv*, jclass,
                                                                                                  jint mw) {
  if (mw >= 0) wwe2k17::perf_overlay::D().power_mw.store(int(mw), std::memory_order_relaxed);
}

// TouchOverlay.java: true when this touch starts on the bar while it is draggable (unpinned), so the pad
// lets it fall through to the game surface and the bar can be dragged; false otherwise (pinned, off, or
// outside the bar), so the pad handles it as usual.
extern "C" JNIEXPORT jboolean JNICALL Java_com_unknuw_wwe2k17_unofficial_TouchOverlay_nativeHudHit(JNIEnv*, jclass,
                                                                                                    jfloat x, jfloat y) {
  return wwe2k17::perf_overlay::HudHit(x, y) ? JNI_TRUE : JNI_FALSE;
}

#endif  // defined(__ANDROID__)
