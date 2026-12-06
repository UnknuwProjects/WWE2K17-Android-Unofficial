// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the phone side of mobile_platform.h.
//
// Calls into LauncherActivity.java over JNI (SDL3's SDL_GetAndroidJNIEnv
// and SDL_GetAndroidActivity), exactly the j-methods the Java side has.
// Every method here has a Java side (see mobile_platform.h's JAVA GAPS
// for the history); a method Java throws on is logged, never silent.
// See work/2K17-LAUNCHER-NOTES.md for what is still open.
//
// The Android platform layer: JNI event bridge for this game's package
// and what its Java side has.
#include "mobile_platform.h"

#include <jni.h>
#include <SDL3/SDL.h>

#include <cstdarg>
#include <cstdio>
#include <deque>
#include <mutex>
#include <string>
#include <vector>

namespace mlauncher::platform {

namespace {

void Log(const char* fmt, ...) {
  char buf[1024];
  va_list args;
  va_start(args, fmt);
  std::vsnprintf(buf, sizeof(buf), fmt, args);
  va_end(args);
  SDL_Log("launcher: %s", buf);
}

// JAVA GAP: a method the Java skeleton does not have yet. Logs the call
// and posts a message the player can read, so the missing feature is
// visible instead of silently doing nothing.
void JavaGap(const char* what) {
  Log("%s is not in LauncherActivity.java yet", what);
  Event e;
  e.kind = Event::kMessage;
  e.ok = false;
  e.a = std::string(what) + " is not ready yet.";
  Post(e);
}

std::deque<Event> g_events;
std::mutex g_events_mutex;
std::string g_files_dir;
// The feed address the launcher last asked for. Java's EV_DRIVER_FEED
// carries the HTTP status in `b`, not the address, so the native side
// has to remember which feed the answer belongs to. The launcher fetches
// one feed at a time (see mobile_main.cpp).
std::string g_last_feed_url;

JNIEnv* Env() { return (JNIEnv*)SDL_GetAndroidJNIEnv(); }

jobject Activity() { return (jobject)SDL_GetAndroidActivity(); }

jclass ActivityClass(JNIEnv* env) {
  return env->GetObjectClass(Activity());
}

jmethodID Method(JNIEnv* env, const char* name, const char* sig) {
  jmethodID m = env->GetMethodID(ActivityClass(env), name, sig);
  if (!m) Log("no Java method %s %s", name, sig);
  return m;
}

bool Check(JNIEnv* env, const char* what) {
  if (env->ExceptionCheck()) {
    env->ExceptionDescribe();
    env->ExceptionClear();
    Log("Java threw while calling %s", what);
    return false;
  }
  return true;
}

std::string JString(JNIEnv* env, jstring s) {
  if (!s) return {};
  const char* c = env->GetStringUTFChars(s, nullptr);
  if (!c) return {};
  std::string out(c);
  env->ReleaseStringUTFChars(s, c);
  return out;
}

void CallVoid(const char* name, const char* sig, jstring a = nullptr,
              jstring b = nullptr, jstring c = nullptr) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, name, sig);
  if (!m) return;
  if (c)
    env->CallVoidMethod(Activity(), m, a, b, c);
  else if (b)
    env->CallVoidMethod(Activity(), m, a, b);
  else if (a)
    env->CallVoidMethod(Activity(), m, a);
  else
    env->CallVoidMethod(Activity(), m);
  Check(env, name);
}

std::string CallString(const char* name, const char* sig = "()Ljava/lang/String;") {
  JNIEnv* env = Env();
  if (!env) return {};
  jmethodID m = Method(env, name, sig);
  if (!m) return {};
  jstring s = (jstring)env->CallObjectMethod(Activity(), m);
  if (!Check(env, name)) return {};
  return JString(env, s);
}

std::vector<std::string> CallStringArray(const char* name) {
  JNIEnv* env = Env();
  if (!env) return {};
  jmethodID m = Method(env, name, "()[Ljava/lang/String;");
  if (!m) return {};
  jobjectArray arr = (jobjectArray)env->CallObjectMethod(Activity(), m);
  if (!Check(env, name) || !arr) return {};
  std::vector<std::string> out;
  const jsize n = env->GetArrayLength(arr);
  for (jsize i = 0; i < n; ++i) {
    jstring s = (jstring)env->GetObjectArrayElement(arr, i);
    out.push_back(JString(env, s));
    env->DeleteLocalRef(s);
  }
  return out;
}

jstring NewString(JNIEnv* env, const std::string& s) {
  return env->NewStringUTF(s.c_str());
}

jobjectArray NewStringArray(JNIEnv* env, const std::vector<std::string>& v) {
  jobjectArray arr = env->NewObjectArray((jsize)v.size(), env->FindClass("java/lang/String"), nullptr);
  for (size_t i = 0; i < v.size(); ++i) {
    jstring s = NewString(env, v[i]);
    env->SetObjectArrayElement(arr, (jsize)i, s);
    env->DeleteLocalRef(s);
  }
  return arr;
}

jintArray NewIntArray(JNIEnv* env, const std::vector<int>& v) {
  jintArray arr = env->NewIntArray((jsize)v.size());
  if (!v.empty()) env->SetIntArrayRegion(arr, 0, (jsize)v.size(), v.data());
  return arr;
}

}  // namespace

void Init(int argc, char** argv) {
  (void)argc;
  (void)argv;
}

fs::path FilesDir() {
  if (g_files_dir.empty()) g_files_dir = CallString("jFilesDir");
  return fs::path(g_files_dir);
}

UserFolder GetUserFolder() {
  UserFolder out;
  std::vector<std::string> v = CallStringArray("jUserFolder");
  // [state, root, saves, offered] (LauncherActivity.java jUserFolder).
  if (v.size() >= 4) {
    out.state = v[0];
    out.root = fs::path(v[1]);
    out.saves = fs::path(v[2]);
    out.offered = v[3];
  }
  return out;
}

void ChangeUserFolder(const std::string& how) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jChangeUserFolder", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, how);
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jChangeUserFolder");
}

const char* Name() { return "android"; }

fs::path NativeLibDir() {
  JNIEnv* env = Env();
  if (!env) return {};
  jclass ctx = env->FindClass("android/content/Context");
  if (!ctx) return {};
  jmethodID getAppInfo = env->GetMethodID(ctx, "getApplicationInfo",
                                          "()Landroid/content/pm/ApplicationInfo;");
  if (!getAppInfo) return {};
  jobject info = env->CallObjectMethod(Activity(), getAppInfo);
  if (!Check(env, "getApplicationInfo") || !info) return {};
  jclass infoClass = env->GetObjectClass(info);
  jfieldID libDir = env->GetFieldID(infoClass, "nativeLibraryDir", "Ljava/lang/String;");
  if (!libDir) return {};
  jstring s = (jstring)env->GetObjectField(info, libDir);
  return fs::path(JString(env, s));
}

fs::path DriversDir() { return fs::path(CallString("jDriversDir")); }

void ImportDriver(const fs::path& drivers_dir) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jImportDriver", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, U8(drivers_dir));
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jImportDriver");
}

void PickGameFile() { CallVoid("jPickGame", "()V"); }

std::string OpenGameFile(const std::string& address) {
  JNIEnv* env = Env();
  if (!env) return {};
  jmethodID m = Method(env, "jOpenFd", "(Ljava/lang/String;)I");
  if (!m) return {};
  jstring s = NewString(env, address);
  const jint fd = env->CallIntMethod(Activity(), m, s);
  if (!Check(env, "jOpenFd")) return {};
  if (fd < 0) {
    Log("cannot open the picked game file (fd %d)", int(fd));
    return {};
  }
  return "/proc/self/fd/" + std::to_string(int(fd));
}

void AddDlc(const fs::path& dlc_dir) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jAddDlc", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, U8(dlc_dir));
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jAddDlc");
}

// The mod pickers (the MODS page). Each opens the system's file
// picker; Java copies what the player chose into the staging folder
// and answers with the matching event kind. The native side installs
// the staged files from there (mods.h) and reports each installed
// one with ModSourceInstalled.
void PickAudio(const fs::path& staging_dir, const std::string& stem) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jPickAudio",
                       "(Ljava/lang/String;Ljava/lang/String;)V");
  if (!m) return;
  jstring d = NewString(env, U8(staging_dir));
  jstring s = NewString(env, stem);
  env->CallVoidMethod(Activity(), m, d, s);
  Check(env, "jPickAudio");
}

void PickLogos(const fs::path& staging_dir) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jPickLogos", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, U8(staging_dir));
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jPickLogos");
}

void PickVideo(const fs::path& staging_dir, const std::string& purpose) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jPickVideo",
                       "(Ljava/lang/String;Ljava/lang/String;)V");
  if (!m) return;
  jstring d = NewString(env, U8(staging_dir));
  jstring p = NewString(env, purpose);
  env->CallVoidMethod(Activity(), m, d, p);
  Check(env, "jPickVideo");
}

void PickTextures(const fs::path& staging_dir) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jPickTextures", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, U8(staging_dir));
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jPickTextures");
}

void ModSourceInstalled(const fs::path& staged_path) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jModSourceInstalled", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, U8(staged_path));
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jModSourceInstalled");
}

void Share(const std::vector<fs::path>& files) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jShare", "([Ljava/lang/String;)V");
  if (!m) return;
  jobjectArray arr = env->NewObjectArray(
      (jsize)files.size(), env->FindClass("java/lang/String"), nullptr);
  for (size_t i = 0; i < files.size(); ++i) {
    jstring s = NewString(env, U8(files[i]));
    env->SetObjectArrayElement(arr, (jsize)i, s);
    env->DeleteLocalRef(s);
  }
  env->CallVoidMethod(Activity(), m, arr);
  Check(env, "jShare");
}

void ExportSaves(const fs::path& save_dir) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jExportSaves", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, U8(save_dir));
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jExportSaves");
}

void ImportSaves(const fs::path& save_dir) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jImportSaves", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, U8(save_dir));
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jImportSaves");
}

void PromptText(const std::string& title, const std::string& initial,
                const std::string& tag) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jPromptText",
                       "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V");
  if (!m) return;
  jstring t = NewString(env, title);
  jstring i = NewString(env, initial);
  jstring g = NewString(env, tag);
  env->CallVoidMethod(Activity(), m, t, i, g);
  Check(env, "jPromptText");
}

void CheckForUpdate(const std::string& version) {
  // The address is the repo's latest release; the version argument is
  // what the native side compares against afterwards (the body carries
  // the tag, so Java does not need it).
  (void)version;
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jCheckUpdate", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(
      env, "https://api.github.com/repos/UnknuwProjects/WWE2K17-Android-Unofficial/releases/latest");
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jCheckUpdate");
}

void DownloadUpdate(const std::string& url, const std::string& sha256) {
  // Java takes one string: "url sha256".
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jDownloadUpdate", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, url + " " + sha256);
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jDownloadUpdate");
}

void InstallUpdate() { CallVoid("jInstallUpdate", "()V"); }

void ClearUpdate() { CallVoid("jClearUpdate", "()V"); }

void FetchDriverFeed(const std::string& url) {
  g_last_feed_url = url;
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jFetchDriverFeed", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, url);
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jFetchDriverFeed");
}

void DownloadDriver(const std::string& url, const std::string& sha256) {
  // Java takes one string: "url sha256" (the digest may be empty).
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jDownloadDriver", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, url + " " + sha256);
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jDownloadDriver");
}

void OpenUrl(const std::string& url) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jOpenUrl", "(Ljava/lang/String;)V");
  if (!m) return;
  jstring s = NewString(env, url);
  env->CallVoidMethod(Activity(), m, s);
  Check(env, "jOpenUrl");
}

void StartGame(const std::vector<std::string>& args,
               const std::string& game_address, const TouchChoice& touch) {
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jStartGame", "([Ljava/lang/String;Ljava/lang/String;[I)V");
  if (!m) {
    JavaGap("Start game");
    return;
  }
  jobjectArray a = NewStringArray(env, args);
  jstring g = NewString(env, game_address);
  jintArray t = NewIntArray(env, {touch.mode, touch.size, touch.opacity, touch.vibrate ? 1 : 0});
  env->CallVoidMethod(Activity(), m, a, g, t);
  Check(env, "jStartGame");
}

void EditTouchLayout(int size, int opacity) {
  // Opens TouchEditActivity, the move-the-controls screen (it saves
  // touch_layout.txt itself; the launcher only shows whether one
  // exists).
  JNIEnv* env = Env();
  if (!env) return;
  jmethodID m = Method(env, "jEditTouch", "([I)V");
  if (!m) return;
  jintArray look = NewIntArray(env, {size, opacity});
  env->CallVoidMethod(Activity(), m, look);
  Check(env, "jEditTouch");
}

std::string DeviceKey() {
  JNIEnv* env = Env();
  if (!env) return "android";
  jclass build = env->FindClass("android/os/Build");
  if (!build) return "android";
  jfieldID fingerprint = env->GetStaticFieldID(build, "FINGERPRINT", "Ljava/lang/String;");
  if (!fingerprint) return "android";
  jstring s = (jstring)env->GetStaticObjectField(build, fingerprint);
  const std::string out = JString(env, s);
  return out.empty() ? "android" : out;
}

bool GameAlive() {
  JNIEnv* env = Env();
  if (!env) return false;
  jmethodID m = Method(env, "jGameAlive", "()Z");
  if (!m) return false;
  const jboolean alive = env->CallBooleanMethod(Activity(), m);
  if (!Check(env, "jGameAlive")) return false;
  return alive == JNI_TRUE;
}

void KillGame() { CallVoid("jKillGame", "()V"); }

void Quit() {
  JNIEnv* env = Env();
  if (!env) {
    SDL_Event e{};
    e.type = SDL_EVENT_QUIT;
    SDL_PushEvent(&e);
    return;
  }
  jmethodID m = Method(env, "jQuit", "()V");
  if (!m) {
    // No Java quit: leave through SDL's quit event, which the main loop
    // already handles.
    SDL_Event e{};
    e.type = SDL_EVENT_QUIT;
    SDL_PushEvent(&e);
    return;
  }
  env->CallVoidMethod(Activity(), m);
  Check(env, "jQuit");
}

void ScreenSize(int& w, int& h) {
  JNIEnv* env = Env();
  if (!env) {
    w = 1280;
    h = 720;
    return;
  }
  jmethodID m = Method(env, "jScreenSize", "()[I");
  if (!m) {
    w = 1280;
    h = 720;
    return;
  }
  jintArray arr = (jintArray)env->CallObjectMethod(Activity(), m);
  if (!Check(env, "jScreenSize") || !arr || env->GetArrayLength(arr) < 2) {
    w = 1280;
    h = 720;
    return;
  }
  jint v[2];
  env->GetIntArrayRegion(arr, 0, 2, v);
  w = int(v[0]);
  h = int(v[1]);
  if (w < h) std::swap(w, h);  // landscape
}

bool PollEvent(Event& e) {
  std::lock_guard<std::mutex> lock(g_events_mutex);
  if (g_events.empty()) return false;
  e = g_events.front();
  g_events.pop_front();
  return true;
}

void Post(Event e) {
  std::lock_guard<std::mutex> lock(g_events_mutex);
  g_events.push_back(std::move(e));
}

}  // namespace mlauncher::platform

// Java calls this: LauncherActivity.nativeEvent(kind, ok, a, b).
extern "C" JNIEXPORT void JNICALL
Java_com_unknuw_wwe2k17_unofficial_LauncherActivity_nativeEvent(
    JNIEnv* env, jobject /*thiz*/, jint kind, jboolean ok, jstring a, jstring b) {
  mlauncher::platform::Event e;
  e.kind = (mlauncher::platform::Event::Kind)kind;
  e.ok = ok == JNI_TRUE;
  if (a) {
    const char* c = env->GetStringUTFChars(a, nullptr);
    if (c) {
      e.a = c;
      env->ReleaseStringUTFChars(a, c);
    }
  }
  if (b) {
    const char* c = env->GetStringUTFChars(b, nullptr);
    if (c) {
      e.b = c;
      env->ReleaseStringUTFChars(b, c);
    }
  }
  // The update check and the driver feed carry JSON in `a`: parse it
  // here, on the Java thread, so the UI thread only reads the result.
  if (e.kind == mlauncher::platform::Event::kUpdate && e.ok) {
    e.update = mlauncher::launcher::ReadAndroidRelease(e.a);
  } else if (e.kind == mlauncher::platform::Event::kDriverFeed && e.ok) {
    // `b` is the HTTP status ("200"), not the address - the feed the
    // answer belongs to is the one FetchDriverFeed last asked for.
    for (int i = 0; i < mlauncher::driver_feed::kFeedSourceCount; ++i) {
      const mlauncher::driver_feed::FeedSource& src =
          mlauncher::driver_feed::kFeedSources[i];
      if (mlauncher::platform::g_last_feed_url == std::string(src.url)) {
        e.offers = mlauncher::driver_feed::ParseDriverFeed(e.a, src);
        break;
      }
    }
  }
  mlauncher::platform::Post(std::move(e));
}
