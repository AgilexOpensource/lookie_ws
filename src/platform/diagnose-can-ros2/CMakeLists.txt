cmake_minimum_required(VERSION 3.8)
project(diagnose_can_ros2)

find_package(ament_cmake REQUIRED)

install(PROGRAMS
  scripts/diagnostic_can_devices_node.py
  DESTINATION lib/${PROJECT_NAME}
)

install(DIRECTORY
  config
  launch
  DESTINATION share/${PROJECT_NAME}
  PATTERN "__pycache__" EXCLUDE
  PATTERN "*.pyc" EXCLUDE
)

ament_package()
