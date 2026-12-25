from io import BytesIO

from geometry_msgs.msg import Vector3, Vector3Stamped
from PIL import Image as PILImage, ImageDraw
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image, CompressedImage

from .ros import pixels, run
from .scene import FOCAL
from .vision import YoloX, bearing, vest, vertical_bearing


class Tracker(Node):
    def __init__(self):
        super().__init__('tracker')
        method = self.declare_parameter('detector', 'vest').value
        if method not in ('vest', 'yolox'):
            raise ValueError('detector must be vest or yolox')
        self.method = method
        self.detect = vest if method == 'vest' else YoloX()
        self.target = self.create_publisher(Vector3Stamped, '/vision/target', 1)
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.annotated = self.create_publisher(CompressedImage, '/vision/overlay/compressed', qos)
        self.create_subscription(Image, '/camera/image_raw', self.process, 1)
        self.get_logger().info('Detector: ' + method)

    def process(self, msg):
        rgb = pixels(msg)
        box = self.detect(rgb)
        error = Vector3()
        if box:
            error.x = bearing(box, msg.width, FOCAL)
            error.y = vertical_bearing(box, msg.height, FOCAL, self.method)
            error.z = 1.
        self.target.publish(Vector3Stamped(header=msg.header, vector=error))
        frame = PILImage.fromarray(rgb)
        if box:
            ImageDraw.Draw(frame).rectangle(box, outline='#57ffcd', width=2)
        out = BytesIO()
        frame.save(out, format='JPEG', quality=88)
        self.annotated.publish(CompressedImage(header=msg.header, format='jpeg', data=out.getvalue()))


def main():
    run(Tracker)
