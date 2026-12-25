"""Single-container equivalent of the five default services."""
import os

from launch import LaunchDescription
from launch.actions import Shutdown
from launch_ros.actions import Node


def generate_launch_description():
    env = os.environ
    scenario = env.get('SCENARIO', 'legacy')
    options = {
        'simulator': {'scenario': scenario, 'estimator': env.get('ESTIMATOR', 'truth'),
                      'seed': int(env.get('SEED', '42')), 'gust_newtons': float(env.get('GUST_N', '.032'))},
        'flight': {'controller': env.get('CONTROLLER', 'pd'), 'height': float(env.get('HEIGHT_M', '2.6')),
                   'resume_confirm_ticks': int(env.get('RESUME_CONFIRM_TICKS', '1')),
                   'pid_scales': [float(v) for v in env.get('PID_SCALES', '1,1,1').split(',')],
                   'follow_xy': env.get('FOLLOW_XY', 'false').lower() == 'true',
                   'distance': float(env.get('DISTANCE_M', '4.0')),
                   'tracking': env.get('TRACKING', 'true').lower() == 'true'},
        'camera': {'scenario': scenario, 'cadence': env.get('CAMERA_CADENCE', 'standard')},
        'tracker': {'detector': env.get('DETECTOR', 'vest')},
        'dashboard': {},
    }
    return LaunchDescription([
        Node(package='drone_lab', executable=name, parameters=[params] if params else [],
             output='screen', on_exit=Shutdown(reason=name + ' exited'))
        for name, params in options.items()
    ])
