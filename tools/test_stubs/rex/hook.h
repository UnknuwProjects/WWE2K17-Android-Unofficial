// Host-test stub for <rex/hook.h> (tools/test_music_player.cpp only).
// REX_EXTERN declares the original as a plain function taking the hook
// context (the test .cpp defines both originals as no-ops).
// REX_HOOK_RAW defines the hook body as a plain function the test calls
// directly (rex_hook_<name>), instead of registering it with the SDK.
#pragma once

#include <rex/ppc/context.h>

#include <cstdint>

#define REX_EXTERN(name) extern "C" void name(rex::PPCContext&, uint64_t)
#define REX_HOOK_RAW(name) void rex_hook_##name(rex::PPCContext& ctx, uint64_t base)
