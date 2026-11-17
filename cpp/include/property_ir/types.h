#ifndef YOSYS_PROPERTY_IR_TYPES_H
#define YOSYS_PROPERTY_IR_TYPES_H

#include <limits>
#include <optional>
#include <stdexcept>

namespace property_ir {

#include "property_ir/types_declarations.inc"

struct IntLiteral {
  const int value;

  IntLiteral(int value) : value{value} {
    if (value < 0)
      throw std::invalid_argument("invalid range");
  }
};

struct RangeLiteral {
  const int lower;
  const std::optional<int> upper;

  RangeLiteral(int lower, std::optional<int> upper = std::nullopt)
      : lower{lower}, upper{upper} {

    if (lower < 0 || upper.value_or(std::numeric_limits<int>::max()) < lower)
      throw std::invalid_argument("invalid range");
  }

  bool single() const { return upper.has_value() && lower == upper; }
  bool single(int test) const { return single() && lower == test; }
  bool unbounded() const { return !upper.has_value(); }
};

struct BoundedRangeLiteral {
  const int lower;
  const int upper;

  BoundedRangeLiteral(int lower, int upper) : lower{lower}, upper{upper} {
    if (lower < 0 || upper < lower)
      throw std::invalid_argument("invalid bounded range");
  }

  bool single() const { return lower == upper; }
  bool single(int test) const { return single() && lower == test; }
};

} // namespace property_ir

#endif
