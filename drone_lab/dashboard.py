"""Read-only local HTTP monitor. No flight commands or external assets."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import monotonic

import numpy as np
from geometry_msgs.msg import PointStamped, Vector3Stamped
from std_msgs.msg import Float64, String
from nav_msgs.msg import Odometry, Path as Route
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CompressedImage, JointState, PointCloud2

from .control import euler, rotation
from .ros import run, seconds, unpack


class Dashboard(Node):
    def __init__(self):
        super().__init__('dashboard')
        self.image = b''
        self.px4 = self.declare_parameter('px4', False).value
        self.state = {'px4': self.px4}
        self.transform = None
        if self.px4:
            self.state['distance'] = 4.
            self.create_subscription(Route, '/lab/path', self.route, 1)
            self.create_subscription(PointCloud2, '/lidar/points', self.scan, qos_profile_sensor_data)
            self.create_subscription(String, '/lab/guidance', self.guidance, 1)
        self.last = self.frame_time = -10.
        self.create_subscription(Odometry, '/px4/odom' if self.px4 else '/drone/odom', self.pose, qos_profile_sensor_data)
        self.create_subscription(JointState, '/drone/motors', self.motors, qos_profile_sensor_data)
        self.create_subscription(Vector3Stamped, '/vision/target', self.target, qos_profile_sensor_data)
        self.create_subscription(CompressedImage, '/vision/overlay/compressed', self.frame,
                                 qos_profile_sensor_data)
        self.create_subscription(String, '/flight/mode', self.mode, 1)
        self.create_subscription(PointStamped, '/flight/estimate', self.estimate, 1)
        self.create_subscription(Float64, '/flight/distance', self.distance, 1)
        page = Path(__file__).with_name('index.html').read_bytes()
        page = page.replace(b'/* twin.js */', Path(__file__).with_name('twin.js').read_bytes())
        node = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                path = self.path.partition('?')[0]
                if path == '/':
                    content, mime = page, 'text/html; charset=utf-8'
                elif path == '/state':
                    state = dict(node.state, running=monotonic()-node.last < 1.,
                                 live=monotonic()-node.frame_time < 1.5)
                    content, mime = json.dumps(state).encode(), 'application/json'
                elif path == '/frame.jpg' and node.image:
                    content, mime = node.image, 'image/jpeg'
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header('Content-Type', mime)
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(content)))
                self.end_headers()
                self.wfile.write(content)

        self.server = ThreadingHTTPServer(('0.0.0.0', 8080), Handler)
        Thread(target=self.server.serve_forever, daemon=True).start()

    def mode(self, msg):
        self.state['mode'] = msg.data

    def route(self, msg):
        self.state['route'] = [[p.pose.position.x, p.pose.position.y, p.pose.position.z]
                               for p in msg.poses]

    def guidance(self, msg):
        self.state['guidance'] = msg.data

    def scan(self, msg):
        if self.transform is None or msg.point_step != 12:
            return
        xyz, r = self.transform
        points = np.frombuffer(msg.data, '<f4').reshape(-1, 3)
        cloud = xyz + (points + [0., 0., .16])@r.T
        mask = ((cloud >= [-2, -4, .18]) & (cloud <= [8, 4, 4])).all(1)
        self.state['cloud'] = cloud[mask][:700].round(2).tolist()

    def distance(self, msg):
        self.state['distance'] = msg.data

    def estimate(self, msg):
        self.state.update(tx=msg.point.x, ty=msg.point.y, tz=msg.point.z, estimated_at=seconds(msg))

    def pose(self, msg):
        xyz, q, v, _ = unpack(msg)
        self.transform = xyz, rotation(q)
        roll, pitch, yaw = np.degrees(euler(rotation(q)))
        if self.state.get('t') != seconds(msg):
            self.last = monotonic()
        self.state.update(t=seconds(msg), x=xyz[0], y=xyz[1], z=xyz[2],
                          roll=roll, pitch=pitch, yaw=yaw, speed=np.linalg.norm((rotation(q) @ v)[:2]))

    def motors(self, msg):
        self.state['rpm'] = (np.array(msg.velocity) * 30/np.pi).round().tolist()

    def frame(self, msg):
        self.image = bytes(msg.data)
        self.frame_time = monotonic()

    def target(self, msg):
        self.state.update(visible=msg.vector.z > .5, error=np.degrees(msg.vector.x),
                          exposure=seconds(msg))

    def destroy_node(self):
        self.server.shutdown()
        self.server.server_close()
        return super().destroy_node()


def main():
    run(Dashboard)
