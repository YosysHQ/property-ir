#ifndef YOSYS_PROPERTY_IR_NODE_H
#define YOSYS_PROPERTY_IR_NODE_H

#include "property_ir/node_id.h"
#include "property_ir/types.h"

#include <optional>
#include <string>
#include <type_traits>
#include <variant>
#include <vector>

namespace property_ir {

namespace node {

struct Signal {
  static constexpr Type type = Type::Bool;
  std::string name;
};

template <typename F> void visit_children(Signal &, F &&) {}
template <typename F> void visit_children(const Signal &, F &&) {}

} // namespace node

struct Placeholder {
  std::optional<Type> expected_type = std::nullopt;
};

template <typename F> void visit_children(Placeholder &, F &&) {}
template <typename F> void visit_children(const Placeholder &, F &&) {}

namespace detail {
template <Type T> struct TypedNode;
} // namespace detail

#include "property_ir/node_declarations.inc"

using node::visit_children;

template <typename... Ts, typename F>
void visit_children(std::variant<Ts...> &node, F &&fn) {
  std::visit([&](auto &inner) { visit_children(inner, fn); }, node);
}

template <typename... Ts, typename F>
void visit_children(const std::variant<Ts...> &node, F &&fn) {
  std::visit([&](const auto &inner) { visit_children(inner, fn); }, node);
}

template <Type T> using TypedNode = typename detail::TypedNode<T>::type;

inline std::optional<Type> node_type(const Node &node) {
  return std::visit(
      [](const auto &inner) -> std::optional<Type> {
        using T = std::decay_t<decltype(inner)>;
        if constexpr (std::is_same_v<T, Placeholder>) {
          return inner.expected_type;
        } else {
          return std::variant_alternative_t<0, T>::type;
        }
      },
      node);
}

} // namespace property_ir

#endif
