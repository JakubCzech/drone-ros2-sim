"""Single target localization in RGB. No simulator state or actor coordinates."""
from math import atan2
import os

import numpy as np


def vest(rgb, ratio=2):
    """Saturated orange target in the controlled test scene."""
    r, g, b = rgb.astype(np.int16).transpose(2, 0, 1)
    y, x = np.where((r > 110) & (r > ratio*g) & (g > 2*b) & (g > 20))
    if len(x) < 70:
        return None
    return int(x.min()), int(y.min()), int(x.max()), int(y.max())


class YoloX:
    """COCO class 0, best box in the single-person scenario."""
    def __init__(self, path=None, confidence=.35, cuda=False):
        import cv2
        cv2.setNumThreads(2)
        self.net = cv2.dnn.readNetFromONNX(path or os.getenv('YOLOX_MODEL', '/opt/yolox.onnx'))
        if cuda:
            if cv2.dnn.DNN_TARGET_CUDA not in cv2.dnn.getAvailableTargets(cv2.dnn.DNN_BACKEND_CUDA):
                raise RuntimeError('OpenCV DNN CUDA unavailable')
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_CUDA)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CUDA)
        self.confidence = confidence

    def __call__(self, rgb):
        boxes = self.detect(rgb, self.confidence)
        return boxes[0][0] if boxes else None

    def detect(self, rgb, low=.10):
        import cv2
        h, w = rgb.shape[:2]
        scale = 640 / max(h, w)
        resized = cv2.resize(rgb, (round(w*scale), round(h*scale)))
        frame = np.full((640, 640, 3), 114, dtype=np.uint8)
        frame[:resized.shape[0], :resized.shape[1]] = resized
        self.net.setInput(cv2.dnn.blobFromImage(frame))
        predictions = self.net.forward()[0]
        scores = predictions[:, 4] * predictions[:, 5]
        boxes, confidence = [], []
        for i in np.flatnonzero(scores >= low):
            row, index = predictions[i], int(i)
            for stride in (8, 16, 32):
                side = 640 // stride
                if index < side*side:
                    y, x = divmod(index, side)
                    center = (row[:2] + [x, y]) * stride / scale
                    radius = np.exp(row[2:4]) * stride / (2 * scale)
                    lo = np.maximum(0, center - radius)
                    hi = np.minimum([w-1, h-1], center + radius)
                    if (hi-lo > 1).all():
                        boxes.append(list(map(int, [*lo, *(hi-lo)])))
                        confidence.append(float(scores[i]))
                    break
                index -= side*side
        out = []
        for i in cv2.dnn.NMSBoxes(boxes, confidence, low, .5):
            x, y, width, height = boxes[i]
            out.append(((x, y, x+width, y+height), confidence[i]))
        return out


def bearing(box, width, focal):
    return atan2((box[0] + box[2] + 1 - width) / 2, focal)


def vertical_bearing(box, height, focal, detector):
    """Aim at the torso for a full-body detection, or at the vest center."""
    fraction = .35 if detector == 'yolox' else .5
    y = box[1] + fraction * (box[3]-box[1])
    return atan2(y - (height-1)/2, focal)
