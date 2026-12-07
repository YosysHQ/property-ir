find_package(GTest REQUIRED)
include(GoogleTest)

foreach(test_name IN ITEMS
  sexpr_printer
  sexpr_parser
  emitter
  ir_container
)
  add_executable(${test_name}_test
    ${test_name}.cpp
  )

  target_link_libraries(${test_name}_test PRIVATE
    property_ir
    GTest::gtest_main
  )

  set_target_properties(${test_name}_test PROPERTIES
    CXX_EXTENSIONS OFF
  )

  gtest_discover_tests(${test_name}_test)
endforeach()
