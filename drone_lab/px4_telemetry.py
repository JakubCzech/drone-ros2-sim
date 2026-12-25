"""PX4 SITL localhost telemetry. Never sends vehicle commands or setpoints."""
from math import cos, sin, pi
import socket
from time import monotonic

import numpy as np
from pymavlink.dialects.v20 import common as mav


def coordinates(position, attitude):
    """NED/FRD Euler angles and velocities to ENU/FLU odometry."""
    r, p, y = attitude.roll/2, -attitude.pitch/2, (pi/2-attitude.yaw)/2
    cr, sr, cp, sp, cy, sy = cos(r), sin(r), cos(p), sin(p), cos(y), sin(y)
    q = np.array([cr*cp*cy + sr*sp*sy, sr*cp*cy - cr*sp*sy,
                  cr*sp*cy + sr*cp*sy, cr*cp*sy - sr*sp*cy])
    return ([position.y, position.x, -position.z], q,
            np.array([position.vy, position.vx, -position.vz]),
            [attitude.rollspeed, -attitude.pitchspeed, -attitude.yawspeed])


class LocalLink:
    def __init__(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(('127.0.0.1', 14540))
        self.socket.setblocking(False)
        self.codec = mav.MAVLink(self, srcSystem=255, srcComponent=190)
        self.codec.robust_parsing = True
        self.last = -1.

    def write(self, payload):
        return self.socket.sendto(payload, ('127.0.0.1', 14580))

    def poll(self):
        if monotonic()-self.last >= 1.:
            self.codec.heartbeat_send(mav.MAV_TYPE_GCS, mav.MAV_AUTOPILOT_INVALID,
                                      0, 0, mav.MAV_STATE_ACTIVE)
            self.last = monotonic()
        for _ in range(128):
            try:
                packet, addr = self.socket.recvfrom(65535)
            except BlockingIOError:
                return
            if addr == ('127.0.0.1', 14580):
                yield from self.codec.parse_buffer(packet) or []


def main():
    from rclpy.node import Node
    from nav_msgs.msg import Odometry
    from std_msgs.msg import Bool
    from .control import rotation
    from .ros import run, set_pose, vector

    class Telemetry(Node):
        def __init__(self):
            super().__init__('px4_telemetry')
            self.link = LocalLink()
            self.attitude = None
            self.odom = self.create_publisher(Odometry, '/px4/odom', 5)
            self.armed = self.create_publisher(Bool, '/px4/armed', 1)
            self.create_timer(.02, self.read)

        def read(self):
            for m in self.link.poll():
                kind = m.get_type()
                if kind == 'HEARTBEAT':
                    self.armed.publish(Bool(data=bool(m.base_mode & mav.MAV_MODE_FLAG_SAFETY_ARMED)))
                elif kind == 'ATTITUDE':
                    self.attitude = m
                elif kind == 'LOCAL_POSITION_NED' and self.attitude is not None:
                    if abs(m.time_boot_ms-self.attitude.time_boot_ms) > 250:
                        continue
                    xyz, q, v, rates = coordinates(m, self.attitude)
                    msg = Odometry(child_frame_id='x500_base')
                    msg.header.frame_id = 'px4_enu'
                    msg.header.stamp = self.get_clock().now().to_msg()
                    set_pose(msg.pose.pose, xyz, q)
                    msg.twist.twist.linear = vector(rotation(q).T @ v)
                    msg.twist.twist.angular = vector(rates)
                    self.odom.publish(msg)

        def destroy_node(self):
            self.link.socket.close()
            return super().destroy_node()

    run(Telemetry)


if __name__ == '__main__':
    main()
