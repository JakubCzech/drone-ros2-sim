"""ROS 2 Lyrical local planner. Only the SITL bridge consumes its waypoints."""
from collections import deque
from time import monotonic

import numpy as np
from geometry_msgs.msg import Point, PointStamped, PoseStamped
from nav_msgs.msg import Odometry, Path
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data as sensors
from sensor_msgs.msg import PointCloud2
from std_msgs.msg import Header, String

from .control import rotation
from .planning import Occupancy, backproject, lookahead
from .ros import run, seconds, unpack, vec, vector


class Guidance(Node):
    def __init__(self):
        super().__init__('guidance')
        self.poses = deque(maxlen=150)
        self.map = Occupancy()
        self.actor, self.stamp, self.phase = None, -10., 'WAIT'
        self.create_subscription(Odometry, '/px4/odom', self.odom, sensors)
        self.create_subscription(PointCloud2, '/lidar/points', self.scan, sensors)
        self.create_subscription(PointStamped, '/vision/optical', self.observe, 1)
        self.create_subscription(String, '/flight/mode', self.mode, 1)
        self.goal = self.create_publisher(PointStamped, '/lab/waypoint', 1)
        self.target = self.create_publisher(PointStamped, '/flight/estimate', 1)
        self.route = self.create_publisher(Path, '/lab/path', 1)
        self.reason = self.create_publisher(String, '/lab/guidance', 1)
        self.create_timer(.15, self.plan)

    def mode(self, msg):
        self.phase = msg.data

    def odom(self, msg):
        p, q, _, _ = unpack(msg)
        self.poses.append((seconds(msg), p, rotation(q)))

    def nearest(self, stamp):
        if self.poses:
            t, p, r = min(self.poses, key=lambda pose: abs(pose[0]-stamp))
            if abs(t-stamp) < .22:
                return p, r

    def scan(self, msg):
        pose = self.nearest(seconds(msg))
        if pose is None or msg.header.frame_id != 'lidar' or msg.point_step != 12:
            return
        p, r = pose
        points = np.frombuffer(msg.data, '<f4').reshape(-1, 3)
        self.map.insert(p + (points + [0., 0., .16])@r.T, monotonic())

    def observe(self, msg):
        pose = self.nearest(seconds(msg))
        if pose is None or msg.header.frame_id != 'camera_optical' or seconds(msg) <= self.stamp:
            return
        actor = backproject(*pose, vec(msg.point))
        if not (.55 < actor[2] < 1.9 and 4.5 < actor[0] < 8 and abs(actor[1]) < 3.5):
            return
        self.stamp, self.actor = seconds(msg), actor
        self.target.publish(PointStamped(header=Header(frame_id='px4_enu', stamp=msg.header.stamp),
                                         point=vector(actor, Point)))

    def plan(self):
        if not self.poses or self.phase not in ('HOVER', 'RETURN'):
            return
        t, xyz, _ = self.poses[-1]
        now = self.get_clock().now()
        wall = now.nanoseconds*1e-9
        if not 0 <= wall-t < .35:
            return
        header = Header(frame_id='px4_enu', stamp=now.to_msg())
        active = 0 <= wall-self.stamp < .8
        target = self.actor if active else None
        path, reason = [], 'NO_TARGET'
        if self.phase == 'RETURN' or active:
            end = (0., 0., 2.5) if self.phase == 'RETURN' else (
                min(2., target[0]-4.), np.clip(target[1], -2.5, 2.5), 2.5)
            path = self.map.plan(xyz, end, monotonic(), target)
            reason = ('RETURN' if self.phase == 'RETURN' else 'FOLLOW') if path else 'BLOCKED'
        route = Path(header=header)
        for point in path:
            m = PoseStamped(header=header)
            m.pose.position, m.pose.orientation.w = vector(point, Point), 1.
            route.poses.append(m)
        self.route.publish(route)
        self.reason.publish(String(data=reason))
        self.goal.publish(PointStamped(header=header, point=vector(lookahead(path) if path else (*xyz[:2], 2.5), Point)))


def main():
    run(Guidance)


if __name__ == '__main__':
    main()
