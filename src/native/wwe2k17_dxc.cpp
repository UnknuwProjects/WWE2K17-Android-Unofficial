// wwe2k17_d3d12.exe: whether DXC (dxcompiler.dll, delay-loaded) is next to the exe. The shipped exe has none: its
// spec-constant shaders come pre-linked (wwe2k17_prelink), and a variant missing from that cache is not drawn instead
// of being linked (guest_shaders.cpp). Dev builds have it. From WWE '12 PC (native/wwe12_dxc.cpp).
//
// On Android there is no DXC, ever — and no dxcompiler.dll to look for. The file stays in the native renderer's
// glob (cmake/native_renderer.cmake compiles every src/native/*.cpp), so the Android build gets a stub that always
// says no instead of the file being dropped from the target: guest_shaders.cpp calls Wwe12DxcAvailable()
// unconditionally when a variant is missing from the pre-linked cache, and dropping the file would break the link.
// On a phone that variant is simply not drawn (logged once there), the same as on a PC without dxcompiler.dll.
// The preconverted seed (work/2K17-SHADER-SEED.md) is what provides the phone's shaders, not this path.

#if defined(_WIN32)
#include <windows.h>

bool Wwe12DxcAvailable() {
  static const bool available =
      LoadLibraryExW(L"dxcompiler.dll", nullptr,
                     LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32) != nullptr;
  return available;
}

#else

bool Wwe12DxcAvailable() {
  // No DXC on a phone: a missing pre-linked variant is never linked at run time.
  return false;
}

#endif  // _WIN32
