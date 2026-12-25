cmake_minimum_required(VERSION 3.10)
project(igdir_bringup)

find_package(ament_cmake REQUIRED)
install(DIRECTORY launch config rviz DESTINATION share/${PROJECT_NAME})
ament_package()
