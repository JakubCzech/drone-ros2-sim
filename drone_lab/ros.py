"""Shared ROS 2 message conventions and process lifecycle."""
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from geometry_msgs.msg import Quaternion, Vector3, Point
from sensor_msgs.msg import Image


def seconds(msg):
    stamp = msg.header.stamp
    return stamp.sec + stamp.nanosec * 1e-9


def vec(v):
    return np.array([v.x, v.y, v.z])


def vector(v, cls=Vector3):
    return cls(x=float(v[0]), y=float(v[1]), z=float(v[2]))


def unpack(msg):
    pose, twist = msg.pose.pose, msg.twist.twist
    q = pose.orientation
    return (vec(pose.position), np.array([q.w, q.x, q.y, q.z]),
            vec(twist.linear), vec(twist.angular))


def set_pose(msg, xyz, quat):
    msg.position = vector(xyz, Point)
    msg.orientation = Quaternion(w=float(quat[0]), x=float(quat[1]),
                                 y=float(quat[2]), z=float(quat[3]))


def raw_image(header, rgb):
    h, w = rgb.shape[:2]
    return Image(header=header, height=h, width=w, encoding='rgb8',
                 step=3*w, data=rgb.tobytes())


def pixels(msg):
    if msg.encoding != 'rgb8':
        raise ValueError('Expected rgb8')
    return np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.step)[:, :msg.width*3].reshape(msg.height, msg.width, 3)


def run(factory):
    rclpy.init()
    node = factory()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
