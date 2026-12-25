"""Single target localization in RGB. No simulator state or actor coordinates."""
from math import atan2

import numpy as np


def vest(rgb):
    """Saturated orange target in the controlled test scene."""
    r, g, b = rgb.astype(np.int16).transpose(2, 0, 1)
    y, x = np.where((r > 110) & (r > 2*g) & (g > 2*b) & (g > 20))
    if len(x) < 70:
        return None
    return int(x.min()), int(y.min()), int(x.max()), int(y.max())


class YoloX:
    """COCO class 0, best box in the single-person scenario."""
    def __init__(self, path='/opt/yolox.onnx', confidence=.35):
        import cv2
        cv2.setNumThreads(2)
        self.net = cv2.dnn.readNetFromONNX(path)
        self.confidence = confidence

    def __call__(self, rgb):
        import cv2
        h, w = rgb.shape[:2]
        scale = 640 / max(h, w)
        resized = cv2.resize(rgb, (round(w*scale), round(h*scale)))
        frame = np.full((640, 640, 3), 114, dtype=np.uint8)
        frame[:resized.shape[0], :resized.shape[1]] = resized
        self.net.setInput(cv2.dnn.blobFromImage(frame))
        predictions = self.net.forward()[0]
        scores = predictions[:, 4] * predictions[:, 5]
        index = int(np.argmax(scores))
        if scores[index] < self.confidence:
            return None
        row = predictions[index]
        # Feature maps are flattened in order of increasing stride.
        for stride in (8, 16, 32):
            side = 640 // stride
            if index < side * side:
                y, x = divmod(index, side)
                center = (row[:2] + [x, y]) * stride / scale
                radius = np.exp(row[2:4]) * stride / (2 * scale)
                lo = np.maximum(0, center - radius)
                hi = np.minimum([w-1, h-1], center + radius)
                if (hi > lo).all():
                    return tuple(map(int, [*lo, *hi]))
                return None
            index -= side * side
        raise ValueError('Unexpected YOLOX output shape')


def bearing(box, width, focal):
    return atan2((box[0] + box[2] + 1 - width) / 2, focal)


def vertical_bearing(box, height, focal, detector):
    """Aim at the torso for a full-body detection, or at the vest center."""
    fraction = .35 if detector == 'yolox' else .5
    y = box[1] + fraction * (box[3]-box[1])
    return atan2(y - (height-1)/2, focal)
