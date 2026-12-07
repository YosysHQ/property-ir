#include "property_ir/ir_container.h"

#include <cstddef>
#include <stdexcept>
#include <utility>

namespace property_ir {

AnyNodeId IrContainer::add_node(Node node) {
  std::size_t index = nodes.size();
  nodes.emplace_back(std::in_place_type<Node>, std::move(node));
  return AnyNodeId{index};
}

AnyNodeId IrContainer::add_placeholder(std::optional<Type> expected_type) {
  return add_node(Placeholder{expected_type});
}

AnyNodeId IrContainer::canonical_id(AnyNodeId id) const {
  AnyNodeId root = id;
  while (const auto *forward = std::get_if<Forward>(&nodes[root.index()])) {
    root = forward->target;
  }

  AnyNodeId current = id;
  while (const auto *forward = std::get_if<Forward>(&nodes[current.index()])) {
    AnyNodeId next = forward->target;
    forward->target = root;
    current = next;
  }

  return root;
}

std::optional<Type> IrContainer::node_type(AnyNodeId id) const {
  return property_ir::node_type((*this)[id]);
}

void IrContainer::check_type(AnyNodeId id, Type expected_type) {
  Node &node = (*this)[id];
  if (auto *placeholder = std::get_if<Placeholder>(&node)) {
    if (!placeholder->expected_type.has_value()) {
      placeholder->expected_type = expected_type;
      return;
    }
  }

  if (property_ir::node_type(node) != expected_type) {
    throw std::invalid_argument("node type mismatch");
  }
}

Node &IrContainer::operator[](AnyNodeId id) {
  return std::get<Node>(nodes[canonical_id(id).index()]);
}

const Node &IrContainer::operator[](AnyNodeId id) const {
  return std::get<Node>(nodes[canonical_id(id).index()]);
}

} // namespace property_ir
