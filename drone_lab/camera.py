from math import isfinite

from builtin_interfaces.msg import Time
from geometry_msgs.msg import Vector3Stamped
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image, CameraInfo
from std_msgs.msg import Header

from .cadence import CaptureSchedule, FEEDBACK_MODES
from .control import DT
from .ros import raw_image, run, seconds, unpack
from .scenarios import camera_off, check
from .scene import Camera, FOCAL, W, H


class CameraNode(Node):
    def __init__(self):
        super().__init__('camera')
        self.camera = Camera()
        self.scenario = check(self.declare_parameter('scenario', 'legacy').value)
        self.schedule = CaptureSchedule.for_ros(self.declare_parameter('cadence', 'standard').value)
        self.declare_parameter('hidden', False)
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.frames = self.create_publisher(Image, '/camera/image_raw', 2)
        self.info = self.create_publisher(CameraInfo, '/camera/camera_info', qos)
        if self.schedule.policy in FEEDBACK_MODES:
            self.create_subscription(Vector3Stamped, '/vision/target', self.observe, 2)
        if self.schedule.policy == 'resume':
            self.create_subscription(Time, '/flight/height_recovered', self.recovered, 1)
        self.create_subscription(Odometry, '/sim/truth', self.capture, qos)

    def recovered(self, msg):
        if msg.nanosec % round(DT*1e9) == 0:
            self.schedule.height_recovered(round((msg.sec + msg.nanosec*1e-9)/DT))

    def observe(self, msg):
        v = msg.vector
        if (msg.header.frame_id == 'camera_optical' and
                msg.header.stamp.nanosec % round(DT*1e9) == 0 and
                all(map(isfinite, (v.x, v.y, v.z)))):
            self.schedule.observe(round(seconds(msg)/DT), v.z > .5)

    def capture(self, msg):
        t = seconds(msg)
        capture = self.schedule.capture(round(t/DT), not camera_off(self.scenario, t))
        if self.schedule.resume_status:
            self.get_logger().info(f'Height recovery at {t:.2f}s: {self.schedule.resume_status}')
        if self.schedule.decision:
            self.get_logger().info(f'RGB at {t:.2f}s: {self.schedule.decision}, capture={capture}')
        if not capture:
            return
        pos, q, _, _ = unpack(msg)
        rgb = self.camera.image(t, pos, q, self.get_parameter('hidden').value)
        hdr = Header(stamp=msg.header.stamp, frame_id='camera_optical')
        f, x, y = FOCAL, (W-1)/2, (H-1)/2
        self.info.publish(CameraInfo(
            header=hdr, width=W, height=H, distortion_model='plumb_bob', d=[0.]*5,
            k=[f, 0., x, 0., f, y, 0., 0., 1.],
            r=[1., 0., 0., 0., 1., 0., 0., 0., 1.],
            p=[f, 0., x, 0., 0., f, y, 0., 0., 0., 1., 0.]))
        self.frames.publish(raw_image(hdr, rgb))

    def destroy_node(self):
        self.camera.close()
        return super().destroy_node()


def main():
    run(CameraNode)
