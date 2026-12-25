"""Time-paired Gazebo RGB-D observations and annotated selected-track stream."""
from io import BytesIO
from math import atan, tan
import os

import numpy as np
from PIL import Image as Picture, ImageDraw
from geometry_msgs.msg import Point, PointStamped, Vector3, Vector3Stamped
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, CompressedImage
from std_msgs.msg import Header

from .association import ByteTracker, optical_point
from .ros import pixels, run, seconds
from .vision import vest, YoloX


class RGBD(Node):
    def __init__(self):
        super().__init__('rgbd_tracker')
        self.pairs = {}
        self.tracker = ByteTracker(ttl=.9)
        method = os.getenv('DETECTOR', 'vest')
        if method not in ('vest', 'yolox'):
            raise ValueError(method)
        self.yolo = YoloX() if method == 'yolox' else None
        self.declare_parameter('target_id', int(os.getenv('TARGET_ID', '1')))
        self.create_subscription(Image, '/camera/image_raw', self.accept, 2)
        self.create_subscription(Image, '/camera/depth', self.accept, 2)
        self.point = self.create_publisher(PointStamped, '/vision/optical', 1)
        self.target = self.create_publisher(Vector3Stamped, '/vision/target', 1)
        self.annotated = self.create_publisher(CompressedImage, '/vision/overlay/compressed',
                                               qos_profile_sensor_data)

    def accept(self, msg):
        stamp = seconds(msg)
        pair = self.pairs.setdefault(stamp, {})
        pair[msg.encoding] = msg
        if len(self.pairs) > 6:
            del self.pairs[min(self.pairs)]
        if stamp < self.tracker.now - 2.:
            self.tracker = ByteTracker(ttl=.9)
        if len(pair) != 2 or stamp <= self.tracker.now or stamp not in self.pairs:
            return
        del self.pairs[stamp]
        header = Header(frame_id='camera_optical', stamp=self.get_clock().now().to_msg())
        rgb = pixels(pair['rgb8'])
        d = pair['32FC1']
        depth = np.frombuffer(d.data, '<f4').reshape(d.height, d.step//4)[:, :d.width]
        if depth.shape != rgb.shape[:2]:
            return
        focal = d.width/(2*tan(1.326/2))
        if self.yolo:
            boxes = self.yolo.detect(rgb)
        else:
            box = vest(rgb, ratio=1.65)
            boxes = [(box, 1.)] if box else []
        tracks = self.tracker.update(boxes, stamp)
        frame = Picture.fromarray(rgb)
        draw = ImageDraw.Draw(frame)
        error = Vector3()
        for k in tracks:
            chosen = k.id == self.get_parameter('target_id').value if self.yolo else k.last == stamp
            live = k.last == stamp
            color = '#5cfbc4' if chosen and live else '#ece493'
            draw.rectangle(k.box, outline=color, width=2)
            draw.text(k.box[:2], str(k.id)+('' if live else ' ?'), fill=color)
            if chosen and live:
                xyz = optical_point(depth, k.box, focal, .35 if self.yolo else .5)
                if xyz is not None:
                    x, y, z = xyz
                    self.point.publish(PointStamped(header=header, point=Point(x=x, y=y, z=z)))
                    error = Vector3(x=atan(x/z), y=atan(y/z), z=1.)
        self.target.publish(Vector3Stamped(header=header, vector=error))
        out = BytesIO()
        frame.save(out, format='JPEG', quality=85)
        self.annotated.publish(CompressedImage(header=header, format='jpeg', data=out.getvalue()))


def main():
    run(RGBD)


if __name__ == '__main__':
    main()
