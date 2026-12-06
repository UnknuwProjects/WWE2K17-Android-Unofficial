#pragma once
// wwe2k17 - Android only: a custom Vulkan driver chosen in the launcher.
//
// The APK carries custom drivers built from source (Turnip, MaliSX2,
// PanVK, RADV Xclipse and the Adreno/Exynos packs - the six driver
// feeds in src/launcher_mobile/driver_feed.h) next to the game's
// libraries, plus libadrenotools' hook libraries
// (thirdparty/libadrenotools, BSD-2-Clause). With
// --wwe2k17_android_driver=<soname> the SDK's Vulkan instance opens
// libvulkan through libadrenotools, which loads that driver in place
// of the phone's (SetVulkanLoaderOverride, SDK patch). Before handing
// it over, the driver is test-started here (an instance, at least one
// GPU): if that fails, the phone's own driver is used and the log says
// why.
//
// A driver that crashes the game cannot be caught here: the launcher
// writes a trial file before PLAY (--wwe2k17_android_driver_trial=
// <path>) and this deletes it after kTrialFrames frames. A trial file
// still there at the next launcher start means the driver did not get
// that far: the launcher goes back to the phone's driver and says so.
//
//   --wwe2k17_android_driver=libvulkan_freedreno.so   the driver's file name in the app's library folder
//   --wwe2k17_android_lib_dir=<nativeLibraryDir>/     GameActivity passes it (where the hooks and drivers are)
//   --wwe2k17_android_driver_dir=<dir>/               a driver the player imported (DriverImport.java), in
//                                                     the app's internal storage; the hooks stay in lib_dir
//   --wwe2k17_android_tmp_dir=<cache>/                Android 9 (API 28) needs a writable folder for patched libraries
//
// Driver loading for Android, adapted to this game: package and cvar
// names, the six 2K17 driver feeds. Left out on purpose (no 2K17
// counterpart yet): the lane-256 loader opener for a second renderer
// (rdr::vk::SetLoaderOpener), the last-present
// diagnostic at trial removal, and the boot-trial removal (in 2K17 the
// boot trial is Java's - GameActivity deletes it on quit - and the
// launcher does not write one yet).
//
// OPEN (not guessed, must be proven at the first Android run):
// - Install() must run before the first VkInstance is created. The
//   2K17 call site is the app setup (before anything starts Vulkan)
//   and is not
//   written yet. If it runs too late, the phone's driver is already
//   chosen and the choice is silently ignored.
// - Whether the native renderer even goes through the SDK's Vulkan
//   instance (and so through this override). No vkCreateInstance was
//   found in src/native or src/reblue/gpu, so the instance-creation
//   site is unproven: if the native renderer creates its own instance
//   with its own loader, the fix is to call OpenDriver() from there,
//   not from here. The first run must check both the "[driver] using
//   ..." log line AND the device the game reports - TestStart only
//   proves the driver loads, not that the game uses it.
// - The SDK patch behind SetVulkanLoaderOverride must exist in this
//   port's SDK build (patches/sdk); the declaration below is the same
//   forward declaration, because the SDK header pulls in
//   RenderDoc's, which the Android SDK install does not carry.
// - No pack is recommended yet: every feed source carries
//   recommended = false until its pack is tested against reblue
//   (src/launcher_mobile/driver_feed.h). A pack the launcher offers
//   has passed the import checks only - it has never drawn a frame.

#if defined(__ANDROID__)

#include <dlfcn.h>
#include <unistd.h>

#include <cstdint>
#include <mutex>
#include <string>
#include <vector>

#include <adrenotools/driver.h>
#include <vulkan/vulkan.h>

#include <rex/cvar.h>
#include <rex/logging/macros.h>

namespace rex::ui::vulkan {
// From the SDK's rex/ui/vulkan/instance.h (this port's SDK patch),
// declared here: that header pulls in RenderDoc's, which the Android
// SDK install does not carry.
using VulkanLoaderOverride = void* (*)();
void SetVulkanLoaderOverride(VulkanLoaderOverride override_fn);
}  // namespace rex::ui::vulkan

REXCVAR_DECLARE(std::string, wwe2k17_android_driver);
REXCVAR_DECLARE(std::string, wwe2k17_android_lib_dir);
REXCVAR_DECLARE(std::string, wwe2k17_android_driver_dir);
REXCVAR_DECLARE(std::string, wwe2k17_android_tmp_dir);
REXCVAR_DECLARE(std::string, wwe2k17_android_driver_trial);

namespace wwe2k17::android_driver {

inline constexpr uint32_t kTrialFrames = 600;  // ~10 s at 60 fps: past the boot logos, with real draws behind it
inline std::string g_driver_used;              // empty = the phone's driver; guarded by g_driver_mu (written on the opener's thread, read on the guest thread)
inline std::mutex g_driver_mu;
inline uint32_t g_frames = 0;

// Instance + at least one GPU through this libvulkan handle; logs the GPU and driver it reports.
inline bool TestStart(void* handle, const std::string& name) {
  auto gipa = reinterpret_cast<PFN_vkGetInstanceProcAddr>(dlsym(handle, "vkGetInstanceProcAddr"));
  if (!gipa) {
    REXLOG_WARN("[driver] {}: no vkGetInstanceProcAddr", name);
    return false;
  }
  auto create = reinterpret_cast<PFN_vkCreateInstance>(gipa(nullptr, "vkCreateInstance"));
  if (!create) {
    REXLOG_WARN("[driver] {}: no vkCreateInstance", name);
    return false;
  }
  VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
  app.pApplicationName = "wwe2k17 driver test";
  app.apiVersion = VK_API_VERSION_1_1;
  VkInstanceCreateInfo ci{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
  ci.pApplicationInfo = &app;
  VkInstance instance = VK_NULL_HANDLE;
  VkResult r = create(&ci, nullptr, &instance);
  if (r != VK_SUCCESS || !instance) {
    REXLOG_WARN("[driver] {}: vkCreateInstance failed ({})", name, int(r));
    return false;
  }
  auto destroy = reinterpret_cast<PFN_vkDestroyInstance>(gipa(instance, "vkDestroyInstance"));
  auto enumerate = reinterpret_cast<PFN_vkEnumeratePhysicalDevices>(gipa(instance, "vkEnumeratePhysicalDevices"));
  auto props = reinterpret_cast<PFN_vkGetPhysicalDeviceProperties>(gipa(instance, "vkGetPhysicalDeviceProperties"));
  uint32_t count = 0;
  bool ok = enumerate && props && enumerate(instance, &count, nullptr) == VK_SUCCESS && count > 0;
  if (ok) {
    std::vector<VkPhysicalDevice> devices(count);
    enumerate(instance, &count, devices.data());
    VkPhysicalDeviceProperties p{};
    props(devices[0], &p);
    REXLOG_INFO("[driver] {}: {} GPU(s); first: {}, Vulkan {}.{}.{}, driver 0x{:08X}", name, count, p.deviceName,
                VK_API_VERSION_MAJOR(p.apiVersion), VK_API_VERSION_MINOR(p.apiVersion),
                VK_API_VERSION_PATCH(p.apiVersion), p.driverVersion);
  } else {
    REXLOG_WARN("[driver] {}: the driver reports no GPU", name);
  }
  if (destroy) destroy(instance, nullptr);
  return ok;
}

// SetVulkanLoaderOverride callback: the custom driver's libvulkan, or nullptr (the phone's driver).
inline void* OpenDriverOnce() {
  const std::string name = REXCVAR_GET(wwe2k17_android_driver);
  const std::string lib_dir = REXCVAR_GET(wwe2k17_android_lib_dir);
  if (name.empty()) return nullptr;
  if (lib_dir.empty()) {
    REXLOG_WARN("[driver] {} chosen but no library folder given: the phone's driver is used", name);
    return nullptr;
  }
  const std::string tmp = REXCVAR_GET(wwe2k17_android_tmp_dir);
  // An imported driver sits in its own folder; libadrenotools' hooks always come from the library folder.
  std::string driver_dir = REXCVAR_GET(wwe2k17_android_driver_dir);
  if (driver_dir.empty()) driver_dir = lib_dir;
  else if (driver_dir.back() != '/') driver_dir += '/';  // libadrenotools joins folder + name as they are
  REXLOG_INFO("[driver] opening {} from {}", name, driver_dir);
  void* handle = adrenotools_open_libvulkan(RTLD_NOW, ADRENOTOOLS_DRIVER_CUSTOM, tmp.empty() ? nullptr : tmp.c_str(),
                                            lib_dir.c_str(), driver_dir.c_str(), name.c_str(), nullptr, nullptr);
  if (!handle) {
    REXLOG_WARN("[driver] libadrenotools could not open {} ({}): the phone's driver is used", name,
                dlerror() ? dlerror() : "");
    return nullptr;
  }
  if (!TestStart(handle, name)) {
    REXLOG_WARN("[driver] {} did not start: the phone's driver is used", name);
    return nullptr;  // the handle stays open: unloading a half-started driver is not safe
  }
  REXLOG_INFO("[driver] using {} (custom driver)", name);
  { std::lock_guard<std::mutex> lock(g_driver_mu); g_driver_used = name; }
  return handle;
}

// The SDK's instance asks; the driver is opened and test-started once (a magic static: thread-safe).
// (The cached handle assumes no second SDK VulkanInstance after the first is destroyed - DynamicLibrary::Adopt closes
// the handle then.)
inline void* OpenDriver() {
  static void* const handle = OpenDriverOnce();
  return handle;
}

// OnPreSetup, before anything starts Vulkan. TODO: the 2K17 call site
// (see the OPEN
// notes at the top of this file.
inline void Install() {
  rex::ui::vulkan::SetVulkanLoaderOverride(&OpenDriver);
}

// Once per guest frame (render_hooks.cpp: Wwe2k17PacingOnPresent): the trial file goes once the game has drawn
// kTrialFrames frames.
inline void OnFrame() {
  if (g_frames > kTrialFrames) return;
  if (++g_frames == kTrialFrames) {
    const std::string trial = REXCVAR_GET(wwe2k17_android_driver_trial);
    if (!trial.empty() && unlink(trial.c_str()) == 0)
      REXLOG_INFO("[driver] {} frames drawn with {}: trial file removed", kTrialFrames,
                  [] { std::lock_guard<std::mutex> lock(g_driver_mu); return g_driver_used.empty() ? std::string("the phone's driver") : g_driver_used; }());
  }
}

}  // namespace wwe2k17::android_driver

#endif  // __ANDROID__
