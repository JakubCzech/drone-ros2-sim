"""SITL only. In the same network namespace as the private Gazebo world."""
from math import nan, pi
import os
from pathlib import Path
from time import monotonic

import rclpy
from geometry_msgs.msg import PointStamped
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data as sensors
from std_msgs.msg import String
from px4_msgs.msg import (VehicleCommand, VehicleLocalPosition, VehicleStatus,
                          OffboardControlMode, TrajectorySetpoint)

from drone_lab.mission import Mission


def topic(name, cls):
    version = getattr(cls, 'MESSAGE_VERSION', 0)
    return '/fmu/out/' + name + (f'_v{version}' if version else '')


class Sitl(Node):
    def __init__(self):
        super().__init__('sitl_mission')
        self.m = Mission(float(os.getenv('DWELL_S', '18')), planned=True)
        self.status = self.local = self.next_point = None
        self.last_request = self.last_status = self.last_position = self.last_point = -10.
        self.create_subscription(VehicleStatus, topic('vehicle_status', VehicleStatus),
                                 self.on_status, sensors)
        self.create_subscription(VehicleLocalPosition,
                                 topic('vehicle_local_position', VehicleLocalPosition),
                                 self.on_position, sensors)
        self.create_subscription(PointStamped, '/lab/waypoint', self.waypoint, 1)
        self.cmd = self.create_publisher(VehicleCommand, '/fmu/in/vehicle_command', 5)
        self.mode = self.create_publisher(OffboardControlMode, '/fmu/in/offboard_control_mode', 5)
        self.ref = self.create_publisher(TrajectorySetpoint, '/fmu/in/trajectory_setpoint', 5)
        self.phase = self.create_publisher(String, '/flight/mode', 1)
        self.create_timer(.05, self.fly)

    def on_status(self, msg):
        self.status, self.last_status = msg, monotonic()

    def on_position(self, msg):
        self.local, self.last_position = msg, monotonic()

    def waypoint(self, msg):
        if msg.header.frame_id != 'px4_enu':
            return
        stamp = msg.header.stamp
        age = self.get_clock().now().nanoseconds*1e-9 - stamp.sec - stamp.nanosec*1e-9
        if 0 <= age < .5:
            self.next_point = (msg.point.x, msg.point.y, msg.point.z)
            self.last_point = monotonic()

    def fly(self):
        p, s = self.local, self.status
        if p is None or s is None:
            return
        now = monotonic()
        armed = s.arming_state == s.ARMING_STATE_ARMED
        healthy = (p.xy_valid and p.z_valid and not s.failsafe and not s.gcs_connection_lost
                   and now-self.last_status < 2 and now-self.last_position < .7)
        if self.m.state == 'WAIT' and not s.pre_flight_checks_pass:
            return
        previous = self.m.state
        goal, action = self.m.step(
            now, (p.y, p.x, -p.z), healthy, armed, s.nav_state == s.NAVIGATION_STATE_OFFBOARD,
            self.next_point if now-self.last_point < .5 else None)
        if previous != self.m.state:
            print(f'{self.m.state} ENU={p.y:.2f},{p.x:.2f},{-p.z:.2f} armed={armed}')
        self.phase.publish(String(data=self.m.state))
        stamp = self.get_clock().now().nanoseconds // 1000
        if goal is not None:
            self.mode.publish(OffboardControlMode(timestamp=stamp, position=True))
            self.ref.publish(TrajectorySetpoint(
                timestamp=stamp, position=[goal[1], goal[0], -goal[2]], yaw=pi/2,
                velocity=[nan]*3, acceleration=[nan]*3, jerk=[nan]*3, yawspeed=nan))
        if action and (action == 'land' or now-self.last_request >= 1.):
            if action == 'land' and previous == 'LAND' and now-self.last_request < 2.:
                return
            cmd, a, b = {
                'offboard': (VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1., 6.),
                'arm': (VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1., 0.),
                'land': (VehicleCommand.VEHICLE_CMD_NAV_LAND, 0., 0.),
            }[action]
            self.cmd.publish(VehicleCommand(timestamp=stamp, command=cmd, param1=a, param2=b,
                                            param5=nan, param6=nan, param7=nan,
                                            target_system=1, target_component=1,
                                            source_system=1, source_component=190,
                                            from_external=True))
            self.last_request = now


if __name__ == '__main__':
    if not (os.getenv('PX4_SIM_MODEL') == 'gz_x500_lab' and Path('/tmp/default.sdf').exists()
            and Path('/opt/px4-gazebo/bin/px4').exists()):
        raise SystemExit('Requires the bundled PX4 Gazebo SITL container')
    rclpy.init()
    rclpy.spin(Sitl())
