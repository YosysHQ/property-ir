#include "property_ir/ir_container.h"

#include <gtest/gtest.h>

namespace property_ir {
namespace {

TEST(IrContainerTest, BuildAndInspect) {
  IrContainer container;

  BoolNodeId a = container.add_node(node::Signal{"a"});
  BoolNodeId b = container.add_node(node::Signal{"b"});
  BoolNodeId ab = container.add_node(node::BoolAnd{{a, b}});
  BoolNodeId not_a = container.add_node(BoolNode{node::BoolNot{a}});
  ClkPropNodeId prop = container.add_node(node::ClkPropBool{ab});
  AnyNodeId ranged = container.add_node(
      Node{ClkPropNode{node::ClkPropAlwaysRanged{RangeLiteral{1, 3}, prop}}});

  EXPECT_EQ(std::get<node::Signal>(container[a]).name, "a");
  EXPECT_EQ(std::get<node::BoolAnd>(container[ab]).children,
            (std::vector<BoolNodeId>{a, b}));
  EXPECT_EQ(std::get<node::BoolNot>(container[not_a]).child, a);

  const auto &ranged_node = std::get<node::ClkPropAlwaysRanged>(
      std::get<ClkPropNode>(container[ranged]));
  EXPECT_EQ(ranged_node.child1.lower(), 1);
  EXPECT_EQ(ranged_node.child1.upper(), 3);
  EXPECT_EQ(ranged_node.child2, prop);

  EXPECT_EQ(container.node_type(ab), Type::Bool);
  EXPECT_EQ(container.node_type(ranged), Type::ClkProp);
}

TEST(IrContainerTest, InPlaceEditAndReferenceStability) {
  IrContainer container;

  BoolNodeId a = container.add_node(node::Signal{"a"});
  BoolNodeId b = container.add_node(node::Signal{"b"});
  BoolNodeId ab = container.add_node(node::BoolAnd{{a}});

  auto &conj = std::get<node::BoolAnd>(container[ab]);
  for (int i = 0; i < 64; ++i) {
    container.add_node(node::Constant{i % 2 == 0});
  }

  conj.children.push_back(b);
  EXPECT_EQ(std::get<node::BoolAnd>(container[ab]).children,
            (std::vector<BoolNodeId>{a, b}));
}

} // namespace
} // namespace property_ir
