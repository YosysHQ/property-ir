#ifndef YOSYS_PROPERTY_IR_STABLE_VEC_H
#define YOSYS_PROPERTY_IR_STABLE_VEC_H

#include <cassert>
#include <cstddef>
#include <memory>
#include <utility>
#include <vector>

namespace property_ir {

template <class T> class StableVec {
public:
  StableVec() = default;
  StableVec(const StableVec &) = delete;
  StableVec &operator=(const StableVec &) = delete;

  StableVec(StableVec &&other) noexcept = default;
  StableVec &operator=(StableVec &&other) noexcept = default;

  const T &operator[](std::size_t index) const {
    assert(index < flat.size());
    return *flat[index];
  }

  T &operator[](std::size_t index) {
    assert(index < flat.size());
    return *flat[index];
  }

  std::size_t size() const { return flat.size(); }

  template <class... Args> T &emplace_back(Args &&...args) {
    if (chunks.empty() || chunks.back().size() == chunks.back().capacity()) {
      std::vector<T> chunk;
      chunk.reserve(chunks.empty() ? 32 : chunks.back().capacity() * 2);
      chunks.push_back(std::move(chunk));
    }

    T &element = chunks.back().emplace_back(std::forward<Args>(args)...);
    try {
      flat.push_back(std::addressof(element));
    } catch (...) {
      chunks.back().pop_back();
      throw;
    }
    return element;
  }

private:
  std::vector<std::vector<T>> chunks;
  std::vector<T *> flat;
};

} // namespace property_ir

#endif
