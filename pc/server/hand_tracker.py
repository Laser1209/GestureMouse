from dataclasses import dataclass, field
from typing import List

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_tasks
from mediapipe.tasks.python import vision

from frame_enhance import enhance_for_detection


@dataclass
class HandResult:
    present: bool
    landmarks: list = field(default_factory=list)
    gesture: str = ""
    confidence: float = 0.0
    ts_ms: float = 0.0
    handedness: str = ""  # "Left" / "Right"


class HandTracker:
    def __init__(self, model_path, min_conf=0.4, num_hands=2, max_infer_width=640,
                 frame_enhance_cfg=None):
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
        # 性能优化: 识别前把帧缩放到这一宽度 (<=0 表示不缩放, 保持原分辨率).
        # MediaPipe 输出的是归一化坐标 (0~1), 缩放不影响后续坐标映射;
        # 而 recognize_for_video 的耗时随输入面积下降显著, 720p->360p 可使
        # 识别从 ~50ms 降到 ~15ms (FPS 20 -> 50+). 代价是低光下定位精度略降.
        self._max_infer_width = max_infer_width
        # 夜间视觉增强配置 (None/空 = 禁用). 见 frame_enhance.enhance_for_detection
        self._enhance_cfg = frame_enhance_cfg

    def process(self, bgr, ts_ms):
        """单手模式：返回第一个检测到的手 (向后兼容)"""
        results = self.process_multi(bgr, ts_ms)
        if not results:
            return HandResult(present=False, ts_ms=ts_ms)
        return results[0]

    def process_multi(self, bgr, ts_ms) -> List[HandResult]:
        """双手模式：返回所有检测到的手，按 x 坐标排序 (左→右)"""
        # 性能优化: 先降到识别分辨率再送模型, 归一化坐标不受影响
        if self._max_infer_width and bgr.shape[1] > self._max_infer_width:
            w = self._max_infer_width
            h = int(round(bgr.shape[0] * w / bgr.shape[1]))
            if h % 2:
                h += 1
            bgr = cv2.resize(
                bgr, (w, h), interpolation=cv2.INTER_LINEAR,
            )
        # 夜间视觉增强: 只在暗场景激活, 亮场景返回原帧 (低成本)
        if self._enhance_cfg:
            bgr = enhance_for_detection(bgr, self._enhance_cfg)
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
