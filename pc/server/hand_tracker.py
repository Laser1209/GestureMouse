from dataclasses import dataclass, field
from typing import List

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
    handedness: str = ""  # "Left" / "Right"


class HandTracker:
    def __init__(self, model_path, min_conf=0.4, num_hands=2):
        base = mp_tasks.BaseOptions(model_asset_path=model_path)
        opts = vision.GestureRecognizerOptions(
            base_options=base,
            running_mode=vision.RunningMode.VIDEO,
            num_hands=num_hands,
            min_hand_detection_confidence=0.4,
            min_hand_presence_confidence=0.4,
            min_tracking_confidence=0.4,
        )
        self._rec = vision.GestureRecognizer.create_from_options(opts)
        self._min_conf = min_conf
        self._num_hands = num_hands

    def process(self, bgr, ts_ms):
        """单手模式：返回第一个检测到的手 (向后兼容)"""
        results = self.process_multi(bgr, ts_ms)
        if not results:
            return HandResult(present=False, ts_ms=ts_ms)
        return results[0]

    def process_multi(self, bgr, ts_ms) -> List[HandResult]:
        """双手模式：返回所有检测到的手，按 x 坐标排序 (左→右)"""
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        res = self._rec.recognize_for_video(img, int(ts_ms))

        if not res.gestures or not res.hand_landmarks:
            return []

        results = []
        for i in range(len(res.hand_landmarks)):
            cat = res.gestures[i][0]
            name = cat.category_name
            conf = cat.score
            lms = [(p.x, p.y, p.z) for p in res.hand_landmarks[i]]
            handedness = ""
            if res.handedness and i < len(res.handedness) and res.handedness[i]:
                handedness = res.handedness[i][0].category_name

            if conf < self._min_conf:
                results.append(HandResult(
                    present=True, landmarks=lms, gesture="",
                    confidence=conf, ts_ms=ts_ms, handedness=handedness,
                ))
            else:
                results.append(HandResult(
                    present=True, landmarks=lms, gesture=name,
                    confidence=conf, ts_ms=ts_ms, handedness=handedness,
                ))

        # 按 x 坐标排序 (画面左→右)，保持稳定顺序
        results.sort(key=lambda r: r.landmarks[0][0] if r.landmarks else 0)
        return results
