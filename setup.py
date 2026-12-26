from setuptools import setup

nodes = ['simulator', 'flight', 'camera', 'tracker', 'dashboard', 'smoke', 'benchmark',
         'px4_telemetry', 'experiment', 'rgbd', 'inference', 'guidance', 'research',
         'tracking_eval', 'tracking_shadow', 'altitude', 'fault_eval', 'recovery_eval',
         'feedback_eval', 'resume_eval', 'confirmation_eval', 'switch_eval', 'velocity_eval',
         'risk_eval', 'expiry_eval', 'deadline_eval', 'delivery_eval', 'retraction_eval',
         'jitter_eval', 'latency_eval', 'mode_eval', 'backlog_eval']
setup(
    name='drone_lab',
    version='1.18.0',
    packages=['drone_lab'],
    package_data={'drone_lab': ['models/*.xml', 'index.html', 'twin.js']},
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/drone_lab']),
        ('share/drone_lab', ['package.xml']),
        ('share/drone_lab/launch', ['launch/lab.launch.py']),
    ],
    entry_points={'console_scripts': [f'{n} = drone_lab.{n}:main' for n in nodes]},
)
