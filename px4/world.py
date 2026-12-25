"""Populate the stock PX4 world without replacing its physics or plugins."""
from pathlib import Path
import xml.etree.ElementTree as ET

root = ET.parse('/opt/px4-gazebo/share/gz/worlds/default.sdf')
world = root.find('world')


def model(name, xy, parts):
    body = ET.SubElement(world, 'model', name=name)
    ET.SubElement(body, 'static').text = 'true'
    ET.SubElement(body, 'pose').text = f'{xy} 0 0 0 0'
    link = ET.SubElement(body, 'link', name='link')
    for i, (size, pos, color) in enumerate(parts):
        for kind in ('visual', 'collision'):
            part = ET.SubElement(link, kind, name=f'{kind}{i}')
            ET.SubElement(part, 'pose').text = f'0 {pos} 0 0 0'
            geometry = ET.SubElement(part, 'geometry')
            if ' ' in size:
                ET.SubElement(ET.SubElement(geometry, 'box'), 'size').text = size
            else:
                ET.SubElement(ET.SubElement(geometry, 'sphere'), 'radius').text = size
            if kind == 'visual':
                mat = ET.SubElement(part, 'material')
                for k in ('ambient', 'diffuse'):
                    ET.SubElement(mat, k).text = color+' 1'


for name, x, coat in [('walker', 5.5, '1 .28 .01'), ('other', 7, '.03 .3 .6')]:
    parts = [('.14', '0 1.67', '.72 .55 .4'), ('.28 .44 .64', '0 1.2', coat)]
    for sign in (-1, 1):
        parts.extend([('.18 .16 .88', f'{sign*.12} .44', '.08 .1 .15'),
                      ('.14 .13 .59', f'{sign*.29} 1.18', '.1 .18 .27')])
    model(name, f'{x} 0', parts)
model('post', '2.5 2.4', [('.6 .6 3.2', '0 1.6', '.15 .43 .42')])
model('cart', '3 -3', [('.6 .8 2.5', '0 1.25', '.3 .4 .5')])
root.write(Path('/tmp/default.sdf'))
