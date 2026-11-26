#ifndef YOSYS_PROPERTY_IR_NODE_H
#define YOSYS_PROPERTY_IR_NODE_H

#include "property_ir/node_id.h"
#include "property_ir/types.h"

#include <optional>
#include <string>
#include <variant>
#include <vector>

namespace property_ir {

namespace node {

struct Signal {
  static constexpr Type type = Type::Bool;
  std::string name;
};

} // namespace node

struct Placeholder {
  std::optional<Type> expected_type = std::nullopt;
};

namespace detail {
template <Type T> struct TypedNode;
} // namespace detail

#include "property_ir/node_declarations.inc"

template <Type T> using TypedNode = typename detail::TypedNode<T>::type;

} // namespace property_ir

#endif
