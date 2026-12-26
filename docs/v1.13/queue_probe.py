"""Send opposing synthetic messages before spinning the local ROS 2 executor."""
from time import monotonic
from uuid import uuid4
import json

import rclpy
from geometry_msgs.msg import Vector3Stamped
from rclpy.duration import Duration
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.utilities import get_rmw_implementation_identifier

from drone_lab.control import Pilot
from drone_lab.flight import Flight
from drone_lab.tracker import Tracker


class Receiver(Flight):
    def __init__(self):
        super().__init__()
        self.seen = []

    def observe(self, msg):
        self.seen.append(msg.vector.z > .5)
        super().observe(msg)


def run():
    root = '/pair_' + uuid4().hex
    args = ['--ros-args']
    for topic in ('/vision/target', '/vision/overlay/compressed', '/camera/image_raw',
                  '/flight/mode', '/flight/height_recovered', '/flight/distance',
                  '/flight/estimate', '/drone/motors', '/drone/odom'):
        args.extend(['-r', f'{topic}:={root}{topic}'])
    rclpy.init(args=args)
    tracker, flight, mirror = Tracker(), Receiver(), Node('pair_depth')
    executor = SingleThreadedExecutor()
    for node in (tracker, flight, mirror):
        executor.add_node(node)
    seen = {'one': [], 'two': [], 'flight': flight.seen}
    pilots = {'one': Pilot(), 'two': Pilot(), 'flight': flight.pilot}

    def callback(key):
        def receive(msg):
            hit = msg.vector.z > .5
            seen[key].append(hit)
            pilots[key].observe(float(msg.header.stamp.sec), 0., hit, 0.)
        return receive

    for name, depth in [('one', 1), ('two', 2)]:
        mirror.create_subscription(Vector3Stamped, '/vision/target', callback(name), depth)
    pub = tracker.target

    def wait_for(test):
        deadline = monotonic()+10.
        while not test() and monotonic() < deadline:
            executor.spin_once(timeout_sec=.05)
        if not test():
            raise RuntimeError('ROS discovery or transport timed out')

    results = {key: dict(both=0, visible=0) for key in seen}
    try:
        wait_for(lambda: pub.get_subscription_count() == 3)
        for i in range(60):
            sequence = [False, True] if i % 2 else [True, False]
            for events in seen.values():
                events.clear()
            for hit in sequence:
                packet = Vector3Stamped()
                packet.header.stamp.sec = i+1
                packet.header.frame_id = 'camera_optical'
                packet.vector.z = float(hit)
                pub.publish(packet)
                if not pub.wait_for_all_acked(Duration(seconds=2)):
                    raise RuntimeError('Target message not acknowledged')
            wait_for(lambda: all(seen.values()) and len(seen['two']) == 2)
            # Allow remaining ready callbacks to drain before scoring.
            for _ in range(8):
                executor.spin_once(timeout_sec=.001)
            for name, events in seen.items():
                if events not in (sequence, sequence[-1:]):
                    raise ValueError(f'Unexpected callback sequence {events}')
                results[name]['both'] += events == sequence
                results[name]['visible'] += pilots[name].bearing is not None
        print(json.dumps(dict(rmw=get_rmw_implementation_identifier(), pairs=60, **results)))
    finally:
        executor.shutdown()
        for node in (tracker, flight, mirror):
            node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    run()
