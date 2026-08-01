from dataclasses import dataclass, field

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_tasks
from mediapipe.tasks.python import vision


@dataclass
class HandResult:
    present: bool
    landmarks: list = field(default_factory=list)
    gesture: str = ""
    confidence: float = 0.0
    ts_ms: float = 0.0


class HandTracker:
    def __init__(self, model_path, min_conf=0.6, num_hands=1):
        base = mp_tasks.BaseOptions(model_asset_path=model_path)
        opts = vision.GestureRecognizerOptions(
            base_options=base,
            running_mode=vision.RunningMode.VIDEO,
            num_hands=num_hands,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._rec = vision.GestureRecognizer.create_from_options(opts)
        self._min_conf = min_conf

    def process(self, bgr, ts_ms):
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        res = self._rec.recognize_for_video(img, int(ts_ms))
        if not res.gestures:
            return HandResult(present=False, ts_ms=ts_ms)
        cat = res.gestures[0][0]
        name = cat.category_name
        conf = cat.score
        lms = [(p.x, p.y, p.z) for p in res.hand_landmarks[0]]
        if conf < self._min_conf:
            return HandResult(
                present=True,
                landmarks=lms,
                gesture="",
                confidence=conf,
                ts_ms=ts_ms,
            )
        return HandResult(
            present=True,
            landmarks=lms,
            gesture=name,
            confidence=conf,
            ts_ms=ts_ms,
        )
