#!/bin/bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
source /opt/px4_ros2/install/local_setup.bash
export PX4_GZ_MODELS=/code/px4/models PX4_SIM_MODEL=gz_x500_lab PX4_SYS_AUTOSTART=4001
export PX4_GZ_WORLD=default PX4_GZ_STANDALONE=1 HEADLESS=1 GZ_IP=127.0.0.1
export GZ_SIM_RESOURCE_PATH="/code/px4/models:$GZ_SIM_RESOURCE_PATH"
export PYTHONPATH="/code:$PYTHONPATH" LP_NUM_THREADS=2
python3 /code/px4/world.py
trap 'kill $(jobs -pr) 2>/dev/null || true' EXIT
gz sim -r -s --headless-rendering /tmp/default.sdf &
MicroXRCEAgent udp4 -p 8888 -v 2 &
px4 -d &
python3 -u /code/px4/sensors.py &
python3 -u /code/px4/offboard.py &
wait -n
exit 1
