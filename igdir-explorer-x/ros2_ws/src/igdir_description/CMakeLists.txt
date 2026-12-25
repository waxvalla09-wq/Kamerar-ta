cmake_minimum_required(VERSION 3.10)
project(igdir_description)

find_package(ament_cmake REQUIRED)
install(DIRECTORY urdf meshes rviz launch DESTINATION share/${PROJECT_NAME})
ament_package()
