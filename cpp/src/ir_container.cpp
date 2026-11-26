#include "property_ir/ir_container.h"

#include <cstddef>
#include <utility>

namespace property_ir {

AnyNodeId IrContainer::add_node(Node node) {
  std::size_t index = nodes.size();
  nodes.emplace_back(std::move(node));
  return AnyNodeId{index};
}

Node &IrContainer::operator[](AnyNodeId id) { return nodes[id.index()]; }

const Node &IrContainer::operator[](AnyNodeId id) const {
  return nodes[id.index()];
}

} // namespace property_ir
