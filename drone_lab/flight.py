from geometry_msgs.msg import Vector3Stamped
from nav_msgs.msg import Odometry
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Header

from .control import Pilot, ROTORS, rotation
from .ros import run, seconds, unpack


class Flight(Node):
    def __init__(self):
        super().__init__('flight')
        self.pilot = Pilot(self.declare_parameter('height', 2.6).value,
                           self.declare_parameter('tracking', True).value)
        self.motors = self.create_publisher(JointState, '/drone/motors', 1)
        self.create_subscription(Odometry, '/drone/odom', self.control, 1)
        self.create_subscription(Vector3Stamped, '/vision/target', self.observe, 1)

    def observe(self, msg):
        self.pilot.observe(seconds(msg), msg.vector.x, msg.vector.z > .5)

    def control(self, msg):
        xyz, q, v_body, rates = unpack(msg)
        speeds = self.pilot.step(seconds(msg), xyz, q, rotation(q) @ v_body, rates)
        self.motors.publish(JointState(
            header=Header(stamp=msg.header.stamp, frame_id='base_link'),
            name=ROTORS, velocity=speeds.tolist()))


def main():
    run(Flight)
