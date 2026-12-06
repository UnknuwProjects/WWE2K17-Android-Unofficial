# wwe2k17 - ReXGlue Recompiled Project
#
# SDK boilerplate lives in generated/rexglue.cmake. The SDK is ReXGlue v0.10.1 built from source with patches\sdk
# (tools\build-sdk.ps1, installed to sdk\rexglue-install): Vulkan in the Xenos plugin and a "null" GPU backend.

cmake_minimum_required(VERSION 3.25)
project(wwe2k17 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

include(generated/rexglue.cmake)

# Sources
set(WWE2K17_SOURCES
    src/main.cpp
    src/memory_hooks.cpp
    src/content_hooks.cpp
    src/render_hooks.cpp
    src/framerate_hooks.cpp
    src/movie_bind_log.cpp
    src/text_hooks.cpp
    src/shadows.cpp
    src/test_input.cpp
    src/exit_menu.cpp
    src/string_tables.cpp
    src/universe_stories.cpp
)

# The default runtime settings, built into the exes: the game writes them as wwe2k17.toml next to itself at the first
# start when the file is missing, so the release zip does not ship that file and an update can never overwrite the
# player's settings and key bindings (the F4 menu saves them there).
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/wwe2k17_runtime.toml" WWE2K17_DEFAULT_TOML)
configure_file(src/default_config.h.in "${CMAKE_CURRENT_BINARY_DIR}/wwe2k17_generated/default_config.h" @ONLY)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/wwe2k17_runtime.toml")
include_directories("${CMAKE_CURRENT_BINARY_DIR}/wwe2k17_generated")

if(ANDROID)
    # Android port (tools/android/build_all.ps1, preset android-arm64-release):
    # a shared library; SDL's Java activity loads libmain.so and calls SDL_main
    # (the SDK's windowed_app_main_sdl.cpp). Vulkan only: no D3D executables.
    # The Android-only sources: the perf-hint report present.cpp calls on
    # every present (android/wwe12_perf_hint.cpp), the FPS lock and the
    # screen's frame rate (android/wwe2k17_fps_lock.cpp, called from
    # render_hooks.cpp), the driver cvars (android/
    # wwe2k17_android_driver.cpp; the driver header itself is included
    # by render_hooks.cpp), the performance overlay's Java entry
    # points (android/perf_overlay_jni.cpp: the battery temperature and
    # the bar hit test), and the in-game settings panel's Java entry
    # points (android/ingame_panel_jni.cpp: the gear button and the
    # restart ask).
    add_library(wwe2k17 SHARED ${WWE2K17_SOURCES} android/wwe12_perf_hint.cpp android/wwe2k17_fps_lock.cpp
                                android/wwe2k17_android_driver.cpp android/perf_overlay_jni.cpp
                                android/ingame_panel_jni.cpp)
    set_target_properties(wwe2k17 PROPERTIES OUTPUT_NAME main)
    # Codegen stays on the PC: the PC SDK's rexglue.exe (the build script
    # passes it as WWE2K17_PC_REXGLUE), never the Android build of the tool.
    if(TARGET rex::rexglue AND WWE2K17_PC_REXGLUE)
        set_target_properties(rex::rexglue PROPERTIES IMPORTED_LOCATION "${WWE2K17_PC_REXGLUE}"
                                                      IMPORTED_LOCATION_RELEASE "${WWE2K17_PC_REXGLUE}")
    endif()
elseif(WIN32)
    add_executable(wwe2k17 WIN32 ${WWE2K17_SOURCES})
else()
    add_executable(wwe2k17 ${WWE2K17_SOURCES})
endif()

# Native renderer (docs/PORTING_PLAN.md, cmake/native_renderer.cmake): executables that draw the game's D3D calls
# through re:Blue + plume instead of emulating the Xenos GPU, from the same recompiled objects as wwe2k17.exe:
# wwe2k17_native.exe (Vulkan), wwe2k17_d3d12.exe and wwe2k17_d3d11.exe (once the game's shaders were converted at
# build time, tools\dump_shaders.ps1). Added before the SDK libraries so plume's VMA wins over rexruntime's.
option(WWE2K17_NATIVE_RENDERER "Also build the native renderer executables" ON)
set(WWE2K17_NATIVE_TARGETS "")
if(WWE2K17_NATIVE_RENDERER)
    include(cmake/native_renderer.cmake)
    if(ANDROID)
        # Vulkan only: the shared library is the game; no D3D executables.
        # The Vulkan branch's dxcompiler.dll post-build copy is skipped on
        # Android (cmake/native_renderer.cmake): there is no DXC on a phone,
        # and the runtime shader path is an open item (work/2K17-BUILD-CHAIN.md).
        wwe2k17_add_native_renderer(wwe2k17)
        list(APPEND WWE2K17_NATIVE_TARGETS wwe2k17)
    else()
        add_executable(wwe2k17_native WIN32 ${WWE2K17_SOURCES})
        wwe2k17_add_native_renderer(wwe2k17_native)
        list(APPEND WWE2K17_NATIVE_TARGETS wwe2k17_native)
        if(WWE2K17_D3D12_EXE)
            add_executable(wwe2k17_d3d12 WIN32 ${WWE2K17_SOURCES})
            wwe2k17_add_native_renderer(wwe2k17_d3d12 D3D12)
            list(APPEND WWE2K17_NATIVE_TARGETS wwe2k17_d3d12)
        endif()
        if(WWE2K17_D3D11_EXE)
            add_executable(wwe2k17_d3d11 WIN32 ${WWE2K17_SOURCES})
            wwe2k17_add_native_renderer(wwe2k17_d3d11 D3D11)
            list(APPEND WWE2K17_NATIVE_TARGETS wwe2k17_d3d11)
        endif()
    endif()
endif()

rexglue_setup_target(wwe2k17 GPU_PLUGINS xenos)

foreach(native_target IN LISTS WWE2K17_NATIVE_TARGETS)
    # wwe2k17_recomp only exists once codegen has written generated/ (a fresh checkout's first configure doesn't).
    if(TARGET wwe2k17_recomp)
        target_sources(${native_target} PRIVATE $<TARGET_OBJECTS:wwe2k17_recomp>)
    endif()
    target_include_directories(${native_target} PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}
        ${CMAKE_CURRENT_SOURCE_DIR}/src
        ${REXGLUE_ENTRYPOINT_INCLUDE_DIR})
    target_link_libraries(${native_target} PRIVATE rex::runtime)
    add_dependencies(${native_target} wwe2k17_codegen)
    rexglue_apply_target_settings(${native_target})
    rexglue_configure_target(${native_target} GPU_PLUGINS xenos)
endforeach()

if(ANDROID)
    # The NDK's libc++ does #include <version>, which the case-insensitive
    # Windows disk resolves to our VERSION file while the repo root is an
    # -I folder. Search the root for "quoted" includes only (nothing
    # includes from it with <...>); the PC build never includes <version>
    # and is unchanged.
    foreach(_wwe2k17_t wwe2k17 wwe2k17_recomp)
        if(TARGET ${_wwe2k17_t})
            get_target_property(_wwe2k17_dirs ${_wwe2k17_t} INCLUDE_DIRECTORIES)
            list(REMOVE_ITEM _wwe2k17_dirs "${CMAKE_CURRENT_SOURCE_DIR}")
            set_property(TARGET ${_wwe2k17_t} PROPERTY INCLUDE_DIRECTORIES "${_wwe2k17_dirs}")
            target_compile_options(${_wwe2k17_t} PRIVATE "-iquote${CMAKE_CURRENT_SOURCE_DIR}")
        endif()
    endforeach()
    # Report every error of a pass, not the first 20 (main.cpp holds all
    # our headers in one file).
    target_compile_options(wwe2k17 PRIVATE -ferror-limit=0)
    # No floating-point contraction. Clang's default (-ffp-contract=on)
    # fuses a*b+c into one FMA on ARM64 but cannot on the PC (built without
    # FMA), so hooks would compute different bits per device. Explicit
    # std::fma (the guest's fmadd) is unchanged; the PC build is not affected.
    foreach(_wwe2k17_t wwe2k17 wwe2k17_recomp)
        if(TARGET ${_wwe2k17_t})
            target_compile_options(${_wwe2k17_t} PRIVATE -ffp-contract=off)
        endif()
    endforeach()
    target_link_libraries(wwe2k17 PRIVATE android log)
    # Bind the library's own function calls locally: without it every
    # guest-to-guest call went through a PLT stub. Hooks are still bound
    # at the static link.
    target_link_options(wwe2k17 PRIVATE "-Wl,-Bsymbolic-functions")
    # Android drivers (src/android_driver.h is still to be written): libadrenotools
    # (BSD-2-Clause, thirdparty/libadrenotools) loads a bundled custom
    # Vulkan driver; its hook libraries (libhook_impl.so, libmain_hook.so)
    # go into the APK beside libmain.so.
    set(WWE2K17_ADRENOTOOLS "${CMAKE_CURRENT_SOURCE_DIR}/thirdparty/libadrenotools")
    if(NOT EXISTS "${WWE2K17_ADRENOTOOLS}/CMakeLists.txt")
        message(FATAL_ERROR "thirdparty/libadrenotools is missing (git clone --depth 1 --recursive https://github.com/bylaws/libadrenotools)")
    endif()
    if(NOT CMAKE_ANDROID_ARCH_ABI)
        set(CMAKE_ANDROID_ARCH_ABI ${ANDROID_ABI})
    endif()
    add_subdirectory("${WWE2K17_ADRENOTOOLS}" adrenotools EXCLUDE_FROM_ALL)
    target_link_libraries(wwe2k17 PRIVATE adrenotools)
    add_dependencies(wwe2k17 hook_impl main_hook)
endif()
