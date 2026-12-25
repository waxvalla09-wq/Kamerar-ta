idf_component_register(
  SRCS "main.cpp" "hal_esp32.cpp"
  INCLUDE_DIRS "."
  REQUIRES igdir_core esp_driver_gpio esp_driver_ledc esp_driver_pcnt esp_driver_uart esp_driver_i2c esp_adc esp_timer nvs_flash)
if(DEFINED IGDIR_SIDE AND NOT CMAKE_BUILD_EARLY_EXPANSION)
  target_compile_definitions(${COMPONENT_LIB} PRIVATE IGDIR_SIDE=${IGDIR_SIDE})
endif()
