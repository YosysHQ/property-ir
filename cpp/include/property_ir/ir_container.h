#ifndef YOSYS_PROPERTY_IR_IR_CONTAINER_H
#define YOSYS_PROPERTY_IR_IR_CONTAINER_H

#include "property_ir/node.h"
#include "property_ir/node_id.h"
#include "property_ir/stable_vec.h"

#include <cstddef>
#include <optional>
#include <type_traits>
#include <utility>
#include <variant>

namespace property_ir {

class IrContainer {
public:
  IrContainer() = default;
  IrContainer(const IrContainer &) = delete;
  IrContainer &operator=(const IrContainer &) = delete;
  IrContainer(IrContainer &&) noexcept = default;
  IrContainer &operator=(IrContainer &&) noexcept = default;

  template <typename T,
            std::enable_if_t<
                std::is_constructible_v<TypedNode<std::decay_t<T>::type>, T &&>,
                int> = 0>
  NodeId<std::decay_t<T>::type> add_node(T &&node) {
    constexpr Type type = std::decay_t<T>::type;
    std::size_t index = nodes.size();
    nodes.emplace_back(std::in_place_type<Node>,
                       std::in_place_type<TypedNode<type>>,
                       std::forward<T>(node));
    return NodeId<type>{index};
  }

  template <
      typename V,
      std::enable_if_t<
          std::is_same_v<std::decay_t<V>, TypedNode<std::variant_alternative_t<
                                              0, std::decay_t<V>>::type>>,
          int> = 0>
  NodeId<std::variant_alternative_t<0, std::decay_t<V>>::type>
  add_node(V &&node) {
    constexpr Type type = std::variant_alternative_t<0, std::decay_t<V>>::type;
    std::size_t index = nodes.size();
    nodes.emplace_back(std::in_place_type<Node>,
                       std::in_place_type<TypedNode<type>>,
                       std::forward<V>(node));
    return NodeId<type>{index};
  }

  AnyNodeId add_node(Node node);

  AnyNodeId add_placeholder(std::optional<Type> expected_type = std::nullopt);

  template <Type T> NodeId<T> add_placeholder() {
    return NodeId<T>{add_placeholder(T).index()};
  }

  AnyNodeId canonical_id(AnyNodeId id) const;

  template <Type T> NodeId<T> canonical_id(NodeId<T> id) const {
    return NodeId<T>{canonical_id(AnyNodeId{id}).index()};
  }

  std::optional<Type> node_type(AnyNodeId id) const;

  void check_type(AnyNodeId id, Type expected_type);

  template <Type T> NodeId<T> check_type(AnyNodeId id) {
    check_type(id, T);
    return NodeId<T>{id.index()};
  }

  void check_same_type(AnyNodeId first, AnyNodeId second);

  AnyNodeId merge_nodes(AnyNodeId first, AnyNodeId second);

  template <Type T> NodeId<T> merge_nodes(NodeId<T> first, NodeId<T> second) {
    return NodeId<T>{merge_nodes(AnyNodeId{first}, AnyNodeId{second}).index()};
  }

  AnyNodeId replace_node(AnyNodeId old_id, AnyNodeId new_id);

  template <Type T> NodeId<T> replace_node(NodeId<T> old_id, NodeId<T> new_id) {
    return NodeId<T>{replace_node(AnyNodeId{old_id}, AnyNodeId{new_id}).index()};
  }

  Node &operator[](AnyNodeId id);
  const Node &operator[](AnyNodeId id) const;

  template <Type T> TypedNode<T> &operator[](NodeId<T> id) {
    return std::get<TypedNode<T>>((*this)[AnyNodeId{id}]);
  }

  template <Type T> const TypedNode<T> &operator[](NodeId<T> id) const {
    return std::get<TypedNode<T>>((*this)[AnyNodeId{id}]);
  }

private:
  struct Forward {
    mutable AnyNodeId target;
  };

  using Slot = std::variant<Node, Forward>;

  StableVec<Slot> nodes;
};

} // namespace property_ir

#endif
