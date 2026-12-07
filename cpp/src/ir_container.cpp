#include "property_ir/ir_container.h"

#include <cstddef>
#include <utility>

namespace property_ir {

AnyNodeId IrContainer::add_node(Node node) {
  std::size_t index = nodes.size();
  nodes.emplace_back(std::in_place_type<Node>, std::move(node));
  return AnyNodeId{index};
}

Node &IrContainer::operator[](AnyNodeId id) {
  return std::get<Node>(nodes[id.index()]);
}

const Node &IrContainer::operator[](AnyNodeId id) const {
  return std::get<Node>(nodes[id.index()]);
}

} // namespace property_ir
