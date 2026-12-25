"""Gazebo Harmonic transport to standard ROS messages. Perception has no world access."""
from math import sin, cos
import numpy as np
import gz.transport13 as gz
from gz.msgs10.boolean_pb2 import Boolean
from gz.msgs10.image_pb2 import Image as GzImage
from gz.msgs10.laserscan_pb2 import LaserScan
from gz.msgs10.pose_pb2 import Pose
import rclpy
from geometry_msgs.msg import TransformStamped
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data as sensors
from sensor_msgs.msg import Image, PointCloud2, PointField
from std_msgs.msg import Header
from tf2_ros import TransformBroadcaster, StaticTransformBroadcaster


class Bridge(Node):
    def __init__(self):
        super().__init__('gazebo_sensors')
        self.gz = gz.Node()
        self.rgb = self.create_publisher(Image, '/camera/image_raw', 2)
        self.depth = self.create_publisher(Image, '/camera/depth', 2)
        self.cloud = self.create_publisher(PointCloud2, '/lidar/points', sensors)
        self.tf = TransformBroadcaster(self)
        self.fixed = StaticTransformBroadcaster(self)
        transforms = []
        for name, x, z, p in [('lidar', 0., .16, 0.), ('camera', .18, .01, .262)]:
            tf = TransformStamped()
            tf.header.frame_id, tf.child_frame_id = 'x500_base', name
            tf.transform.translation.x, tf.transform.translation.z = x, z
            tf.transform.rotation.y, tf.transform.rotation.w = sin(p/2), cos(p/2)
            transforms.append(tf)
        optical = TransformStamped()
        optical.header.frame_id, optical.child_frame_id = 'camera', 'camera_optical'
        q = optical.transform.rotation
        q.x, q.y, q.z, q.w = -.5, .5, -.5, .5
        self.fixed.sendTransform(transforms+[optical])
        self.create_subscription(Odometry, '/px4/odom', self.pose, sensors)
        self.t = 0.
        self.gz.subscribe(GzImage, '/lab/rgbd/image', self.image)
        self.gz.subscribe(GzImage, '/lab/rgbd/depth_image', self.image)
        self.gz.subscribe(LaserScan, '/lab/lidar', self.scan)
        self.create_timer(.1, self.move)

    def pose(self, odom):
        tf = TransformStamped(header=odom.header, child_frame_id=odom.child_frame_id)
        p = odom.pose.pose.position
        tf.transform.translation.x, tf.transform.translation.y, tf.transform.translation.z = p.x, p.y, p.z
        tf.transform.rotation = odom.pose.pose.orientation
        self.tf.sendTransform(tf)

    def image(self, msg):
        depth = len(msg.data) == 4*msg.width*msg.height
        if not depth and len(msg.data) != 3*msg.width*msg.height:
            return
        self.t = msg.header.stamp.sec + msg.header.stamp.nsec*1e-9
        # The two images from a single render carry identical simulation stamps.
        h = Header(frame_id='camera_optical')
        h.stamp.sec, h.stamp.nanosec = msg.header.stamp.sec, msg.header.stamp.nsec
        (self.depth if depth else self.rgb).publish(Image(
            header=h, width=msg.width, height=msg.height, step=len(msg.data)//msg.height,
            encoding='32FC1' if depth else 'rgb8', data=msg.data))

    def scan(self, msg):
        ranges = np.array(msg.ranges).reshape(msg.vertical_count, msg.count)
        a = msg.angle_min + np.arange(msg.count)*msg.angle_step
        v = (msg.vertical_angle_min + np.arange(msg.vertical_count)*msg.vertical_angle_step)[:, None]
        valid = np.isfinite(ranges) & (ranges >= msg.range_min) & (ranges < msg.range_max)
        r = np.where(valid, ranges, 0.)
        points = np.stack((r*np.cos(v)*np.cos(a), r*np.cos(v)*np.sin(a), r*np.sin(v)), -1)
        data = points[valid].astype('<f4')
        self.cloud.publish(PointCloud2(
            header=Header(frame_id='lidar', stamp=self.get_clock().now().to_msg()),
            height=1, width=len(data), point_step=12, row_step=12*len(data), is_dense=True,
            fields=[PointField(name=n, offset=4*i, datatype=PointField.FLOAT32, count=1)
                    for i, n in enumerate('xyz')], data=data.tobytes()))

    def move(self):
        for name, x, y in [('walker', 5.5, 1.65*sin(.45*self.t)),
                           ('other', 7., -2.2*sin(.45*self.t)),
                           ('cart', 3., -2.6+.95*sin(.55*self.t))]:
            pose = Pose(name=name)
            pose.position.x, pose.position.y, pose.orientation.w = x, y, 1.
            self.gz.request('/world/default/set_pose', pose, Pose, Boolean, 30)


if __name__ == '__main__':
    rclpy.init()
    rclpy.spin(Bridge())
