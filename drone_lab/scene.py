"""Shared MJCF scene, deterministic motion and fixed-step rigid body dynamics."""
from math import cos, sin, tan, radians, pi
from pathlib import Path

import mujoco as mj
import numpy as np

from .control import KF, MAX_THRUST, DT

WORLD = str(Path(__file__).with_name('models') / 'world.xml')
W, H = 480, 320
FOCAL = H / (2 * tan(radians(55) / 2))


def walker(model, data, t, hidden=False):
    # Smooth turns at the ends of the lane, opposite arm and leg swings.
    phase = .42 * t
    y = 3.1 * sin(phase)
    stride = .42 * sin(7.5 * y) * cos(phase)
    heading = .5 * pi * np.tanh(9 * cos(phase))
    data.mocap_pos[0] = (5., y, -4. if hidden else .9 - .7 * (1 - cos(stride)))
    data.mocap_quat[0] = (cos(heading/2), 0, 0, sin(heading/2))
    for name, angle in [('leg_l', stride), ('leg_r', -stride),
                        ('arm_l', -stride), ('arm_r', stride)]:
        model.body(name).quat[:] = (cos(angle/2), 0., sin(angle/2), 0.)


class Simulation:
    def __init__(self):
        self.model = mj.MjModel.from_xml_path(WORLD)
        self.data = mj.MjData(self.model)
        self.substeps = round(DT / self.model.opt.timestep)
        self.tick = 0
        self.speed = np.zeros(4)
        mj.mj_forward(self.model, self.data)

    @property
    def time(self):
        return self.tick * DT

    def advance(self, command, gust=0.):
        if np.shape(command) != (4,) or not np.isfinite(command).all() or np.min(command) < 0:
            raise ValueError('Expected four finite, non-negative rotor speeds')
        command = np.minimum(command, np.sqrt(MAX_THRUST / KF))
        d, m = self.data, self.model
        d.xfrc_applied[m.body('cf2x').id, 1] = gust
        decay = np.exp(-m.opt.timestep / .018)
        for _ in range(self.substeps):
            self.speed = decay * self.speed + (1 - decay) * command
            d.ctrl[:] = KF * self.speed**2
            mj.mj_step(m, d)
        self.tick += 1
        mj.mj_forward(m, d)


class Camera:
    """Render from a snapshot so software rendering never blocks the flight loop."""
    def __init__(self):
        self.model = mj.MjModel.from_xml_path(WORLD)
        self.data = mj.MjData(self.model)
        self.renderer = mj.Renderer(self.model, height=H, width=W)

    def image(self, t, position, quat, hidden=False):
        self.data.qpos[:3] = position
        self.data.qpos[3:] = quat
        walker(self.model, self.data, t, hidden)
        mj.mj_forward(self.model, self.data)
        self.renderer.update_scene(self.data, camera='rgb')
        return self.renderer.render()

    def close(self):
        self.renderer.close()
