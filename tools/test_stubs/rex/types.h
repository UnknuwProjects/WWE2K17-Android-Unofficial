// Host-test stub for <rex/types.h> (tools/test_music_player.cpp only).
// Models what src/reblue/core/memory_helpers.h needs from the real
// header: the fixed-width aliases (global, as the real header exports
// them) and the rex::be<T> byte-swapped scalar. The stub be<T> is the
// plain type — the host test never exercises the byte swap (the mute
// hook reads a guest string, not a be<> field), and the real header's
// load()/store() templates are never instantiated here.
#pragma once

#include <cstdint>

using u8 = uint8_t;
using u16 = uint16_t;
using u32 = uint32_t;
using u64 = uint64_t;
using i8 = int8_t;
using i16 = int16_t;
using i32 = int32_t;
using i64 = int64_t;

namespace rex {

template <typename T>
using be = T;

}  // namespace rex
