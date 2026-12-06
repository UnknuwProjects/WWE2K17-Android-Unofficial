// Host-test stub for <rex/runtime.h> (tools/test_music_player.cpp only).
// Models rex::Runtime::instance() plus the two roots the player reads
// (cache_root for the slot table, user_data_root for the staged folder).
// The test sets both roots to a scratch directory.
#pragma once

#include <filesystem>

namespace rex {

class Runtime {
 public:
  static Runtime* instance() {
    static Runtime rt;
    return &rt;
  }
  std::filesystem::path cache_root() const { return cache_root_; }
  std::filesystem::path user_data_root() const { return user_data_root_; }
  static void set_test_roots(std::filesystem::path cache, std::filesystem::path user) {
    cache_root_ = std::move(cache);
    user_data_root_ = std::move(user);
  }

 private:
  inline static std::filesystem::path cache_root_;
  inline static std::filesystem::path user_data_root_;
};

}  // namespace rex
