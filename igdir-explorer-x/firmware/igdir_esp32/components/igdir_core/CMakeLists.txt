idf_component_register(
  SRCS "src/board.cpp" "src/devices.cpp" "src/frame.cpp" "src/servos.cpp" "src/wheel.cpp"
  INCLUDE_DIRS "include")
target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra)
