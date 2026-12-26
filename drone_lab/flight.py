from builtin_interfaces.msg import Time
from geometry_msgs.msg import Point, PointStamped, Vector3Stamped
from nav_msgs.msg import Odometry
from rcl_interfaces.msg import FloatingPointRange, ParameterDescriptor
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64, Header, String

from .cadence import HeightRecovery
from .control import DT, Pilot, ROTORS, rotation
from .follow import MARKER_Z, MAX_DISTANCE, MIN_DISTANCE
from .ros import run, seconds, unpack


class Flight(Node):
    def __init__(self):
        super().__init__('flight')
        self.declare_parameter('tracking', True)
        self.declare_parameter('follow_xy', False)
        self.declare_parameter('distance', 4., ParameterDescriptor(
            description='Horizontal offset in the test lane [m]',
            floating_point_range=[FloatingPointRange(
                from_value=MIN_DISTANCE, to_value=MAX_DISTANCE, step=0.)]))
        height = self.declare_parameter('height', 2.6, ParameterDescriptor(read_only=True))
        self.pilot = Pilot(height.value, controller=self.declare_parameter('controller', 'pd').value)
        self.scales = self.declare_parameter(
            'pid_scales', [1., 1., 1.], ParameterDescriptor(read_only=True)).value
        self.pilot.regulator.set_scales(self.scales)
        self.motors = self.create_publisher(JointState, '/drone/motors', 1)
        self.mode = self.create_publisher(String, '/flight/mode', 1)
        confirm = self.declare_parameter('resume_confirm_ticks', 1, ParameterDescriptor(read_only=True))
        self.gate = HeightRecovery(confirm.value)
        self.recovered = self.create_publisher(Time, '/flight/height_recovered', 1)
        self.goal = self.create_publisher(PointStamped, '/flight/estimate', 1)
        self.distance = self.create_publisher(Float64, '/flight/distance', 1)
        self.create_subscription(Odometry, '/drone/odom', self.control, 1)
        # Keep both reports if a conflicting pair arrives before the next spin.
        self.create_subscription(Vector3Stamped, '/vision/target', self.observe, 2)

    def observe(self, msg):
        self.pilot.observe(seconds(msg), msg.vector.x, msg.vector.z > .5, msg.vector.y)

    def control(self, msg):
        xyz, q, v_body, rates = unpack(msg)
        pilot = self.pilot
        pilot.tracking = self.get_parameter('tracking').value
        pilot.follow_xy = self.get_parameter('follow_xy').value
        pilot.follower.distance = self.get_parameter('distance').value
        speeds = pilot.step(seconds(msg), xyz, q, rotation(q) @ v_body, rates)
        self.motors.publish(JointState(
            header=Header(stamp=msg.header.stamp, frame_id='base_link'),
            name=ROTORS, velocity=speeds.tolist()))
        if self.gate.step(round(seconds(msg)/DT), pilot.mode, pilot.height_ok):
            self.recovered.publish(msg.header.stamp)
        if msg.header.stamp.nanosec % 100_000_000 == 0:
            self.mode.publish(String(data=pilot.mode))
            self.distance.publish(Float64(data=pilot.follower.distance))
            if pilot.follower.locked:
                x, y = pilot.follower.goal
                self.goal.publish(PointStamped(header=msg.header,
                                               point=Point(x=float(x), y=float(y), z=MARKER_Z)))


def main():
    run(Flight)
