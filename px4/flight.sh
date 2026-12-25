#!/bin/sh
# Use only the commander bundled with the local X500 simulation.
set -eu
cd "$(dirname "$0")/.."
case "${1:-}" in
  status|takeoff|land) ;;
  *) echo 'Usage: ./px4/flight.sh status|takeoff|land' >&2; exit 2 ;;
esac
exec docker compose -f compose.px4.yaml exec -T px4 /opt/px4-gazebo/bin/px4-commander "$1"
