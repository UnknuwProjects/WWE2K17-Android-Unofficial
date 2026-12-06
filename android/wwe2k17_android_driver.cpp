// wwe2k17 - Android only: the driver cvars (android/wwe2k17_android_driver.h).
//
// The cvars live here, not in a central cvars file: this port defines
// each cvar in the file that owns it (android/wwe12_perf_hint.cpp does
// the same). The launcher passes them as --name=value arguments
// (src/launcher_mobile/mobile_settings.h: the chosen driver, its
// folder, and the trial file; GameActivity adds the library folder and
// the writable folder itself).
//
// The values are file names and folders, not driver choices: the
// launcher picks the driver (an installed pack's folder), and the
// game only ever sees the library name the pack's wwe2k17_driver.json
// names. An empty driver means the phone's own driver.

#if defined(__ANDROID__)

#include <rex/cvar.h>

REXCVAR_DEFINE_STRING(wwe2k17_android_driver, "", "WWE2K17",
                      "Android: a custom Vulkan driver's file name in the app's library folder "
                      "(empty = the phone's own driver) (android/wwe2k17_android_driver.h)");
REXCVAR_DEFINE_STRING(wwe2k17_android_lib_dir, "", "WWE2K17",
                      "Android: the app's native library folder, where the libadrenotools hooks "
                      "and the bundled drivers are (GameActivity passes it)");
REXCVAR_DEFINE_STRING(wwe2k17_android_driver_dir, "", "WWE2K17",
                      "Android: a driver the player imported, in its own folder under "
                      "getFilesDir()/drivers (empty = the library folder)");
REXCVAR_DEFINE_STRING(wwe2k17_android_tmp_dir, "", "WWE2K17",
                      "Android: a writable folder libadrenotools needs on Android 9 "
                      "(GameActivity passes it)");
REXCVAR_DEFINE_STRING(wwe2k17_android_driver_trial, "", "WWE2K17",
                      "Android: the trial file the launcher writes before PLAY; the game deletes "
                      "it after 600 drawn frames (android/wwe2k17_android_driver.h)");

#endif  // __ANDROID__
