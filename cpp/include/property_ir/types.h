#ifndef YOSYS_PROPERTY_IR_TYPES_H
#define YOSYS_PROPERTY_IR_TYPES_H

#include <limits>
#include <optional>
#include <stdexcept>

namespace property_ir {

#include "property_ir/types_declarations.inc"

struct IntLiteral {
  IntLiteral(int value) : value_{value} {
    if (value < 0)
      throw std::invalid_argument("invalid range");
  }

  int value() const { return value_; }

private:
  int value_;
};

struct RangeLiteral {
  RangeLiteral(int lower, std::optional<int> upper = std::nullopt)
      : lower_{lower}, upper_{upper} {

    if (lower < 0 || upper.value_or(std::numeric_limits<int>::max()) < lower)
      throw std::invalid_argument("invalid range");
  }

  int lower() const { return lower_; }
  std::optional<int> upper() const { return upper_; }

  bool single() const { return upper_.has_value() && lower_ == upper_; }
  bool single(int test) const { return single() && lower_ == test; }
  bool unbounded() const { return !upper_.has_value(); }

private:
  int lower_;
  std::optional<int> upper_;
};

struct BoundedRangeLiteral {
  BoundedRangeLiteral(int lower, int upper) : lower_{lower}, upper_{upper} {
    if (lower < 0 || upper < lower)
      throw std::invalid_argument("invalid bounded range");
  }

  int lower() const { return lower_; }
  int upper() const { return upper_; }

  bool single() const { return lower_ == upper_; }
  bool single(int test) const { return single() && lower_ == test; }

private:
  int lower_;
  int upper_;
};

} // namespace property_ir

#endif
