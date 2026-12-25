"""Fixed-step dynamics, synthetic sensors and selectable navigation feedback."""
from math import degrees, cos, radians
from time import monotonic

import numpy as np
from builtin_interfaces.msg import Time
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import FluidPressure, Imu, JointState, NavSatFix, NavSatStatus
from std_msgs.msg import Header

from .control import ROTORS, DT, G, rotation
from .navigation import Navigation, GPS_STD, ANGLE_STD, ACC_STD, GYRO_STD, BARO_MODES, BARO_STD
from .ros import run, set_pose, vector
from .scenarios import check, wind
from .scene import Simulation


def covariance(sigma):
    return np.diag(np.broadcast_to(sigma, 3)**2).flatten().tolist()


def odometry(stamp, position, quat, velocity, rates):
    msg = Odometry(header=Header(stamp=stamp, frame_id='world'), child_frame_id='base_link')
    set_pose(msg.pose.pose, position, quat)
    msg.twist.twist.linear = vector(rotation(quat).T @ velocity)
    msg.twist.twist.angular = vector(rates)
    return msg


class Simulator(Node):
    def __init__(self):
        super().__init__('simulator')
        self.sim = Simulation()
        self.gust = float(self.declare_parameter('gust_newtons', .032).value)
        self.scenario = check(self.declare_parameter('scenario', 'legacy').value)
        self.nav = Navigation(self.declare_parameter('estimator', 'truth').value,
                              self.declare_parameter('seed', 42).value)
        self.clock_pub = self.create_publisher(Clock, '/clock', 1)
        self.odom = self.create_publisher(Odometry, '/drone/odom', 1)
        self.truth = self.create_publisher(Odometry, '/sim/truth', 1)
        self.imu = self.create_publisher(Imu, '/drone/imu', 1)
        self.gps = self.create_publisher(NavSatFix, '/drone/gps', 1)
        if self.nav.estimator in BARO_MODES:
            self.baro = self.create_publisher(FluidPressure, '/drone/baro', 1)
        if self.nav.monitor is not None:
            self.guard = self.create_publisher(DiagnosticArray, '/drone/baro_status', 1)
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
            try:
                s.advance(self.pending, wind(self.scenario, s.time, self.gust))
            except ValueError as exc:
                self.get_logger().error(str(exc), throttle_duration_sec=2.)
            self.pending = None
        elif monotonic() - self.last_sent < .05:
            return

        self.last_sent = monotonic()
        sec, ns = divmod(s.tick * round(DT * 1e9), 10**9)
        self.stamp = Time(sec=sec, nanosec=ns)
        self.clock_pub.publish(Clock(clock=self.stamp))
        self.truth.publish(odometry(self.stamp, d.qpos[:3], d.qpos[3:], d.qvel[:3], d.qvel[3:]))
        state = odometry(self.stamp, *self.nav.read(s, self.scenario))
        if self.nav.filter is not None:
            p = self.nav.filter.P
            axes = [0, 1, 2, 6, 7, 8]
            state.pose.covariance = p[np.ix_(axes, axes)].flatten().tolist()
        self.odom.publish(state)
        sample = self.nav.sample
        hdr = Header(stamp=self.stamp, frame_id='base_link')
        imu = Imu(header=hdr, angular_velocity=vector(sample.gyro),
                  linear_acceleration=vector(sample.accel),
                  angular_velocity_covariance=covariance(GYRO_STD*sample.scale),
                  linear_acceleration_covariance=covariance(ACC_STD*sample.scale),
                  orientation_covariance=covariance(ANGLE_STD*sample.scale))
        imu.orientation.w, imu.orientation.x, imu.orientation.y, imu.orientation.z = map(float, sample.orientation)
        self.imu.publish(imu)
        monitor = self.nav.monitor
        if monitor is not None:
            status = DiagnosticStatus(
                name='simulated barometer', hardware_id='cf2x_sim',
                level=DiagnosticStatus.WARN if monitor.alarm else DiagnosticStatus.OK,
                message='isolated' if monitor.alarm else 'monitoring',
                values=[KeyValue(key='step_score', value=str(monitor.score)),
                        KeyValue(key='threshold', value=str(monitor.THRESHOLD)),
                        KeyValue(key='step_estimate_m', value=str(monitor.shift_m))])
            self.guard.publish(DiagnosticArray(header=hdr, status=[status]))
        if sample.baro is not None:
            # Local linear pressure model near the simulated floor, in Pa.
            pa_per_m = 1.225 * G
            self.baro.publish(FluidPressure(
                header=hdr, fluid_pressure=float(101325. - pa_per_m*sample.baro),
                variance=(pa_per_m*BARO_STD*sample.scale)**2))
        if sample.gps is not None:
            east, north, up = sample.gps
            self.gps.publish(NavSatFix(
                header=hdr, status=NavSatStatus(status=0, service=1),
                latitude=52. + degrees(north/6378137.),
                longitude=16. + degrees(east/(6378137.*cos(radians(52.)))),
                altitude=float(up), position_covariance=covariance(GPS_STD*sample.scale),
                position_covariance_type=NavSatFix.COVARIANCE_TYPE_DIAGONAL_KNOWN))


def main():
    run(Simulator)
