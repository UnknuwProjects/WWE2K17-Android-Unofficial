// Host-test stub for <rex/cvar.h> (tools/test_music_player.cpp only).
// Models the real macros' semantics closely enough to test against:
// a cvar is a mutable variable, REXCVAR_GET reads it. The real SDK
// (rex/cvar.h) wraps the same value in a cvar object; nothing under
// test depends on that wrapper.
#pragma once

#include <cstdint>

#define REXCVAR_DEFINE_BOOL(name, def, group, desc) inline bool name = (def)
#define REXCVAR_DEFINE_INT32(name, def, group, desc) inline int32_t name = (def)
#define REXCVAR_DECLARE(type, name) extern type name
#define REXCVAR_GET(name) (name)
