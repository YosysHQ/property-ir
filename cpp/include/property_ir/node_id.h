#ifndef YOSYS_PROPERTY_IR_NODE_ID_H
#define YOSYS_PROPERTY_IR_NODE_ID_H

#include "property_ir/types.h"

#include <cstddef>
#include <type_traits>

namespace property_ir {

template <auto T = nullptr> class NodeId {
  static_assert(std::is_same_v<decltype(T), Type> ||
                std::is_same_v<decltype(T), std::nullptr_t>);

public:
  static constexpr auto type = T;

  explicit constexpr NodeId(std::size_t index) noexcept : raw_index(index) {}

  template <auto U,
            std::enable_if_t<std::is_same_v<decltype(T), std::nullptr_t> &&
                                 std::is_same_v<decltype(U), Type>,
                             int> = 0>
  constexpr NodeId(NodeId<U> other) noexcept : raw_index(other.index()) {}

  constexpr std::size_t index() const noexcept { return raw_index; }

  friend constexpr bool operator==(NodeId lhs, NodeId rhs) noexcept {
    return lhs.raw_index == rhs.raw_index;
  }

  friend constexpr bool operator!=(NodeId lhs, NodeId rhs) noexcept {
    return !(lhs == rhs);
  }

  friend constexpr bool operator<(NodeId lhs, NodeId rhs) noexcept {
    return lhs.raw_index < rhs.raw_index;
  }

  friend constexpr bool operator<=(NodeId lhs, NodeId rhs) noexcept {
    return !(rhs < lhs);
  }

  friend constexpr bool operator>(NodeId lhs, NodeId rhs) noexcept {
    return rhs < lhs;
  }

  friend constexpr bool operator>=(NodeId lhs, NodeId rhs) noexcept {
    return !(lhs < rhs);
  }

private:
  std::size_t raw_index;
};

using AnyNodeId = NodeId<>;

#include "property_ir/node_id_declarations.inc"

} // namespace property_ir

#endif
