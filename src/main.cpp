// wwe2k17 - ReXGlue Recompiled Project

#include "generated/default/wwe2k17_init.h"

#include "wwe2k17_app.h"

// Ask NVIDIA Optimus / AMD switchable graphics to power and prefer the discrete GPU for this title
// (same as WWE 2K15 PC). Wwe2k17App::OnPreSetup also picks the D3D12 adapter with the most video memory,
// because the SDK otherwise takes the first DXGI adapter, the integrated one on a laptop.
// Windows only: the drivers read these exports from the exe itself, and Clang on Android does not
// support __declspec attributes, so the exports are compiled out of the Android shared library
// (same guard as WWE 2K14's src/main.cpp, and as the SDK's own copies in
// src/graphics/graphics_system.cpp, guarded by REX_PLATFORM_WIN32).
#ifdef _WIN32
extern "C" __declspec(dllexport) unsigned long NvOptimusEnablement = 0x00000001;
extern "C" __declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
#endif  // _WIN32

REX_DEFINE_APP(wwe2k17, Wwe2k17App::Create)
