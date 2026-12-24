"""Lockstep simulation: only advance when the current state's motor reply arrives."""
from time import monotonic

from builtin_interfaces.msg import Time
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import Imu, JointState
from std_msgs.msg import Header

from .control import ROTORS, DT, rotation
from .ros import run, set_pose, vector
from .scene import Simulation


class Simulator(Node):
    def __init__(self):
        super().__init__('simulator')
        self.sim = Simulation()
        self.gust = float(self.declare_parameter('gust_newtons', .032).value)
        self.clock_pub = self.create_publisher(Clock, '/clock', 1)
        self.odom = self.create_publisher(Odometry, '/drone/odom', 1)
        self.imu = self.create_publisher(Imu, '/drone/imu', 1)
        self.create_subscription(JointState, '/drone/motors', self.motors, 1)
        self.pending = None
        self.last_sent = -1.
        self.stamp = None
        self.create_timer(DT, self.tick)

    def motors(self, msg):
        if msg.header.stamp == self.stamp and msg.name == ROTORS:
            self.pending = msg.velocity

    def tick(self):
        s, d = self.sim, self.sim.data
        if self.pending is not None:
            force = self.gust if 6.0 <= s.time % 12 < 6.4 else 0.
            try:
                s.advance(self.pending, force)
            except ValueError as exc:
                self.get_logger().error(str(exc), throttle_duration_sec=2.)
            self.pending = None
        elif monotonic() - self.last_sent < .05:
            return

        self.last_sent = monotonic()
        # Use a single state timestamp for sensor readings and the control reply.
        sec, ns = divmod(s.tick * round(DT * 1e9), 10**9)
        self.stamp = Time(sec=sec, nanosec=ns)
        self.clock_pub.publish(Clock(clock=self.stamp))
        state = Odometry(header=Header(stamp=self.stamp, frame_id='world'),
                         child_frame_id='base_link')
        set_pose(state.pose.pose, d.qpos[:3], d.qpos[3:])
        state.twist.twist.linear = vector(rotation(d.qpos[3:]).T @ d.qvel[:3])
        state.twist.twist.angular = vector(d.qvel[3:])
        self.odom.publish(state)
        self.imu.publish(Imu(header=Header(stamp=self.stamp, frame_id='base_link'),
                             orientation=state.pose.pose.orientation,
                             angular_velocity=vector(d.sensor('gyro').data),
                             linear_acceleration=vector(d.sensor('accel').data)))


def main():
    run(Simulator)
