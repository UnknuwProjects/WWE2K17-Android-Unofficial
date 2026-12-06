// Host-test stub for <rex/system/kernel_state.h>
// (tools/test_music_player.cpp only). Models REX_KERNEL_MEMORY() as a
// fake guest memory of 128-byte string slots: TranslateVirtual hands
// back a writable pointer into the slot, so the test can watch the
// mute hook blank [obj+8] through the REAL
// src/reblue/core/memory_helpers.h (its quoted include resolves to
// src/, so it cannot be stubbed — this stub sits underneath it
// instead, at the rex layer it includes with angle brackets).
#pragma once

#include <array>
#include <cstdint>
#include <map>

namespace rex::test {

class FakeMemory {
 public:
  static FakeMemory* instance() {
    static FakeMemory memory;
    return &memory;
  }
  template <typename T>
  T TranslateVirtual(uint32_t va) {
    return reinterpret_cast<T>(Slots()[va].data());
  }
  static std::map<uint32_t, std::array<char, 128>>& Slots() {
    static std::map<uint32_t, std::array<char, 128>> slots;
    return slots;
  }

 private:
  FakeMemory() = default;
};

}  // namespace rex::test

#define REX_KERNEL_MEMORY() (rex::test::FakeMemory::instance())
