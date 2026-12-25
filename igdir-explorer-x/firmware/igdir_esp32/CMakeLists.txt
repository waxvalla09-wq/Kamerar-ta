cmake_minimum_required(VERSION 3.16)

# PlatformIO kaynakları `src` klasöründe arar; ESP-IDF'e de aynı klasör gösterilir
set(EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/src")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(igdir_esp32)
