#include "property_ir/ir_container.h"

#include <gtest/gtest.h>
#include <stdexcept>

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

TEST(IrContainerTest, RecursivePlaceholderAndMerge) {
  IrContainer container;

  BoolNodeId cond = container.add_node(node::Signal{"cond"});
  AutNodeId done = container.add_node(node::AutTrue{});
  AutNodeId loop = container.add_placeholder<Type::Aut>();
  AutNodeId def = container.add_node(node::AutConsume{cond, loop, done});

  AutNodeId merged = container.merge_nodes(loop, def);
  EXPECT_EQ(merged, def);
  EXPECT_EQ(container.canonical_id(loop), def);
  EXPECT_EQ(std::get<node::AutConsume>(container[loop]).child1, cond);
  EXPECT_EQ(container.canonical_id(
                std::get<node::AutConsume>(container[loop]).child2),
            def);
}

TEST(IrContainerTest, UntypedPlaceholderTypeChecking) {
  IrContainer container;

  AnyNodeId p1 = container.add_placeholder();
  AnyNodeId p2 = container.add_placeholder();
  EXPECT_EQ(container.node_type(p1), std::nullopt);

  BoolNodeId typed_p1 = container.check_type<Type::Bool>(p1);
  EXPECT_EQ(typed_p1.index(), p1.index());
  EXPECT_EQ(container.node_type(p1), Type::Bool);

  AnyNodeId merged = container.merge_nodes(p1, p2);
  EXPECT_EQ(container.node_type(merged), Type::Bool);

  ClkPropNodeId wrong = container.add_node(node::ClkPropTrue{});
  EXPECT_THROW(container.check_type(merged, Type::ClkProp),
               std::invalid_argument);
  EXPECT_THROW(container.merge_nodes(merged, wrong), std::invalid_argument);

  BoolNodeId sig = container.add_node(node::Signal{"a"});
  EXPECT_EQ(container.merge_nodes(merged, sig), AnyNodeId{sig});
  EXPECT_EQ(container.canonical_id(p1), AnyNodeId{sig});
  EXPECT_EQ(container.canonical_id(p2), AnyNodeId{sig});
}

TEST(IrContainerTest, ReplaceNode) {
  IrContainer container;

  BoolNodeId a = container.add_node(node::Signal{"a"});
  BoolNodeId b = container.add_node(node::Signal{"b"});
  BoolNodeId ab = container.add_node(node::BoolAnd{{a, b}});

  const auto &old_and = std::get<node::BoolAnd>(container[ab]);
  BoolNodeId replacement = container.add_node(node::BoolOr{old_and.children});
  EXPECT_EQ(container.replace_node(ab, replacement), replacement);

  EXPECT_EQ(container.canonical_id(ab), replacement);
  EXPECT_EQ(std::get<node::BoolOr>(container[ab]).children,
            (std::vector<BoolNodeId>{a, b}));
}

TEST(IrContainerTest, VisitChildren) {
  IrContainer container;

  BoolNodeId a = container.add_node(node::Signal{"a"});
  BoolNodeId b = container.add_node(node::Signal{"b"});
  BoolNodeId ab = container.add_node(node::BoolAnd{{a, b}});

  std::vector<AnyNodeId> children;
  visit_children(container[AnyNodeId{ab}],
                 [&](AnyNodeId child) { children.push_back(child); });
  EXPECT_EQ(children, (std::vector<AnyNodeId>{a, b}));

  visit_children(container[ab], [&](auto &child) { child = a; });
  EXPECT_EQ(std::get<node::BoolAnd>(container[ab]).children,
            (std::vector<BoolNodeId>{a, a}));
}

} // namespace
} // namespace property_ir
