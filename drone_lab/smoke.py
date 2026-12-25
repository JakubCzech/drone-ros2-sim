"""End-to-end check for the stock scene. Run while Compose is up."""
from time import monotonic
import sys

import numpy as np
import rclpy
from geometry_msgs.msg import PointStamped, Vector3Stamped
from std_msgs.msg import String
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, Imu, JointState

from .control import ROTORS
from .ros import seconds


def main():
    rclpy.init()
    node = rclpy.create_node('lab_smoke')
    seen = set()
    require_follow = '--follow' in sys.argv
    positions = []
    modes = set()
    estimates = []
    heights, errors, stamps = [], [], set()

    def odom(msg):
        t = seconds(msg)
        if t > 5.:
            stamps.add(t)
            heights.append(msg.pose.pose.position.z)
            positions.append(msg.pose.pose.position.y)

    def target(msg):
        if seconds(msg) > 5. and msg.vector.z > .5:
            errors.append(abs(np.degrees(msg.vector.x)))

    def check(key, predicate):
        def receive(msg):
            if predicate(msg):
                seen.add(key)
        return receive

    subs = [(Odometry, '/drone/odom', odom), (Vector3Stamped, '/vision/target', target),
            (Image, '/camera/image_raw', check('rgb', lambda m: m.width == 480 and m.height == 320
                                              and m.encoding == 'rgb8' and len(m.data) == 460800)),
            (Imu, '/drone/imu', check('imu', lambda m: np.isfinite(m.linear_acceleration.z))),
            (JointState, '/drone/motors', check('motors', lambda m: m.name == ROTORS
                                                 and len(m.velocity) == 4 and min(m.velocity) > 0))]
    if require_follow:
        subs.extend([(String, '/flight/mode', lambda m: modes.add(m.data)),
                     (PointStamped, '/flight/estimate', lambda m: estimates.append(m.point.y))])
    for cls, topic, callback in subs:
        node.create_subscription(cls, topic, callback, 1 if cls is Image else qos_profile_sensor_data)
    deadline = monotonic() + 60
    try:
        while monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.25)
            moving = (positions and len(estimates) > 5 and 'FOLLOW' in modes and
                      np.ptp(positions) > .45 and np.ptp(estimates) > .45)
            if (require_follow and not moving):
                continue
            if (len(stamps) >= 100 and max(stamps)-min(stamps) >= 3 and
                    len(errors) >= 4 and len(seen) == 3):
                break
        else:
            raise SystemExit(f'Incomplete data: {seen}, states={len(stamps)}, targets={len(errors)}, modes={modes}')
        dz = max(abs(np.asarray(heights) - 2.6))
        error = np.median(errors)
        print(f'Altitude max error {dz:.4f} m, median absolute bearing {error:.2f} deg, '
              f'{len(stamps)} states, {len(errors)} detections')
        if require_follow:
            print(f'Follow verified: Y travel {np.ptp(positions):.2f} m')
        if dz > .08 or error > 15.:
            raise SystemExit('Default hover/tracking tolerance exceeded')
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
