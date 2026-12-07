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

void IrContainer::check_same_type(AnyNodeId first, AnyNodeId second) {
  std::optional<Type> first_type = node_type(first);
  std::optional<Type> second_type = node_type(second);
  if (first_type.has_value()) {
    check_type(second, *first_type);
  } else if (second_type.has_value()) {
    check_type(first, *second_type);
  }
}

AnyNodeId IrContainer::merge_nodes(AnyNodeId first, AnyNodeId second) {
  first = canonical_id(first);
  second = canonical_id(second);

  bool first_is_placeholder =
      std::holds_alternative<Placeholder>(std::get<Node>(nodes[first.index()]));
  bool second_is_placeholder = std::holds_alternative<Placeholder>(
      std::get<Node>(nodes[second.index()]));

  if (!first_is_placeholder && !second_is_placeholder) {
    throw std::invalid_argument("cannot merge two non-placeholder nodes");
  }

  if (first == second) {
    return first;
  }

  check_same_type(first, second);

  if (!first_is_placeholder) {
    std::swap(first, second);
  }

  nodes[first.index()] = Forward{second};
  return second;
}

AnyNodeId IrContainer::replace_node(AnyNodeId old_id, AnyNodeId new_id) {
  old_id = canonical_id(old_id);
  new_id = canonical_id(new_id);

  check_same_type(old_id, new_id);

  if (old_id == new_id) {
    return new_id;
  }

  nodes[old_id.index()] = Forward{new_id};
  return new_id;
}

Node &IrContainer::operator[](AnyNodeId id) {
  return std::get<Node>(nodes[canonical_id(id).index()]);
}

const Node &IrContainer::operator[](AnyNodeId id) const {
  return std::get<Node>(nodes[canonical_id(id).index()]);
}

} // namespace property_ir
