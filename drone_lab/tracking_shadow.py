"""Read-only camera-motion experiment on the MuJoCo ROS graph."""
from collections import OrderedDict
import json
from time import perf_counter

from .association import ByteTracker, image_rotation
from .control import rotation
from .follow import PITCH
from .scene import FOCAL, W, H
from .tracking_eval import sample_needed
from .vision import YoloX


class Pairs:
    """Match exact simulation timestamps and prefer the newest available pair."""
    def __init__(self):
        self.poses = OrderedDict()
        self.images = OrderedDict()
        self.last = self.newest = -1
        self.epoch = 0

    def add(self, stamp, item, *, pose):
        if pose and stamp < self.newest-1_000_000_000:
            self.poses.clear()
            self.images.clear()
            self.last = self.newest = -1
            self.epoch += 1
        if pose:
            self.newest = max(self.newest, stamp)
        if stamp <= self.last or self.newest-stamp > 700_000_000:
            return None
        queue, limit = (self.poses, 100) if pose else (self.images, 2)
        queue[stamp] = item
        if len(queue) > limit:
            queue.popitem(last=False)
        if stamp not in self.images or stamp not in self.poses:
            return None
        self.last = stamp
        return self.poses.pop(stamp), self.images.pop(stamp)


class Shadow:
    def __init__(self, detector, adaptive):
        self.detector, self.adaptive = detector, adaptive
        self.previous = None
        self.tracker = ByteTracker(ttl=.9)

    def step(self, t, attitude, rgb):
        h = None
        if self.previous is not None:
            h = image_rotation(self.previous, attitude, W, H, FOCAL, PITCH)
        self.previous = attitude
        process = not self.adaptive or sample_needed(self.tracker, t)
        start = perf_counter()
        detections = self.detector.detect(rgb) if process else []
        inference_ms = (perf_counter()-start)*1000 if process else None
        tracks = self.tracker.update(detections, t, h)
        return dict(stamp=t, inference_ms=inference_ms, tracks=[
            dict(id=k.id, box=k.box, measured=k.last == t) for k in tracks])


def main():
    from nav_msgs.msg import Odometry
    from rclpy.node import Node
    from rclpy.qos import QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import Image
    from std_msgs.msg import String
    from .ros import pixels, run, unpack

    class Observer(Node):
        def __init__(self):
            super().__init__('tracking_shadow')
            self.pairs = Pairs()
            self.adaptive = self.declare_parameter('adaptive', False).value
            self.detector = YoloX()
            self.shadow = Shadow(self.detector, self.adaptive)
            self.out = self.create_publisher(String, '/research/tracks', 2)
            # Never backpressure the simulator. The odometry buffer must cover
            # inference latency since camera and odometry use different topics.
            self.create_subscription(Odometry, '/drone/odom', self.pose, QoSProfile(
                depth=100, reliability=ReliabilityPolicy.BEST_EFFORT))
            self.create_subscription(Image, '/camera/image_raw', self.frame, QoSProfile(
                depth=1, reliability=ReliabilityPolicy.BEST_EFFORT))

        def pose(self, msg):
            self.accept(msg, True)

        def frame(self, msg):
            if (msg.width, msg.height, msg.header.frame_id) == (W, H, 'camera_optical'):
                self.accept(msg, False)

        def accept(self, msg, is_pose):
            s = msg.header.stamp
            stamp = s.sec*1_000_000_000+s.nanosec
            epoch = self.pairs.epoch
            pair = self.pairs.add(stamp, msg, pose=is_pose)
            if self.pairs.epoch != epoch:
                self.shadow = Shadow(self.detector, self.adaptive)
            if pair is not None:
                odom, frame = pair
                attitude = rotation(unpack(odom)[1])
                result = self.shadow.step(stamp*1e-9, attitude, pixels(frame))
                # Shutdown can arrive while a CPU inference is still running.
                if self.context.ok():
                    self.out.publish(String(data=json.dumps(result, allow_nan=False)))

    run(Observer)


if __name__ == '__main__':
    main()
