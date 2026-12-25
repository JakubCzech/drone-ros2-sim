#!/bin/bash
set -eo pipefail
trap 'kill $(jobs -pr) 2>/dev/null || true' EXIT
ros2 run drone_lab px4_telemetry &
ros2 run drone_lab rgbd &
ros2 run drone_lab guidance &
ros2 run drone_lab dashboard --ros-args -p px4:=true &
wait -n
exit 1
