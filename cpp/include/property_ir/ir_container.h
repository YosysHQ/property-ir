#ifndef YOSYS_PROPERTY_IR_IR_CONTAINER_H
#define YOSYS_PROPERTY_IR_IR_CONTAINER_H

#include "property_ir/node.h"
#include "property_ir/node_id.h"
#include "property_ir/stable_vec.h"

namespace property_ir {

class IrContainer {
public:
  IrContainer() = default;
  IrContainer(const IrContainer &) = delete;
  IrContainer &operator=(const IrContainer &) = delete;
  IrContainer(IrContainer &&) noexcept = default;
  IrContainer &operator=(IrContainer &&) noexcept = default;

private:
  StableVec<Node> nodes;
};

} // namespace property_ir

#endif
