"""
ML 手势分类器封装 (Step 4)

加载 pickle 训练的模型，提供 predict() 接口。
如果模型文件不存在，自动降级为规则分类器。

用法:
    from ml_classifier import MLGestureClassifier
    clf = MLGestureClassifier()
    gesture = clf.predict(landmarks)  # "Index_Only"
"""

import math
import os
import pickle
import sys
from typing import List, Optional, Tuple


class MLGestureClassifier:
    """ML 分类器封装，支持模型加载 + 规则降级"""

    # 降级用：规则分类器常量
    FINGER_EXTENDED_ANGLE = 125.0
    THUMB_EXTENDED_ANGLE = 155.0
    THUMB_EXTENDED_DIST = 0.35
    PINCH_DIST_THRESHOLD = 0.40
    FINGER_PINCH_DIST_THRESHOLD = 0.15

    def __init__(self, model_path=None):
        """
        model_path: pickle 模型文件路径，默认从训练输出目录加载
        """
        if model_path is None:
            # 从 pc/server/ 上溯 3 级到项目根: pc/server -> pc -> 项目根
            model_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                "metrics", "training_eval", "ml_classifier.pkl"
            )

        self._clf = None
        self._classes = None
        self._model_loaded = False

        if os.path.exists(model_path):
            try:
                with open(model_path, "rb") as f:
                    data = pickle.load(f)
                self._clf = data["model"]
                self._classes = data["classes"]
                self._model_loaded = True
                print(f"ML 分类器已加载: {model_path} (准确率 {data.get('accuracy','?')})")
            except Exception as e:
                print(f"模型加载失败: {e}，降级为规则分类器")
        else:
            print(f"模型文件不存在 ({model_path})，使用规则分类器")

    @property
    def is_ml(self):
        return self._model_loaded

    def predict(self, landmarks) -> str:
        """
        输入: 21 个关键点 [(x, y, z), ...]
        输出: 手势类别名 (如 "Index_Only")
        """
        if len(landmarks) != 21:
            return "Unknown"

        if self._model_loaded:
            feat = self._extract_features(landmarks)
            if feat is not None:
                try:
                    return self._clf.predict([feat])[0]
                except:
                    pass

        # 降级：规则分类器
        return self._rule_classify(landmarks)

    def predict_with_confidence(self, landmarks) -> Tuple[str, float]:
        """
        返回 (手势名, 置信度)
        ML 模式: 用 predict_proba 的最大值
        规则模式: 固定 0.6
        """
        if len(landmarks) != 21:
            return "Unknown", 0.0

        if self._model_loaded:
            feat = self._extract_features(landmarks)
            if feat is not None:
                try:
                    probs = self._clf.predict_proba([feat])[0]
                    idx = probs.argmax()
                    return self._clf.classes_[idx], float(probs[idx])
                except:
                    pass

        return self._rule_classify(landmarks), 0.6

    # ── 特征提取 (复用训练脚本的逻辑) ──

    def _extract_features(self, lms):
        """88 维特征向量，与 train_ml_classifier.py 一致"""
        import numpy as np

        palm_w = self._dist2d(lms[5], lms[17])
        if palm_w < 1e-6:
            return None

        wrist = lms[0]
        features = []

        # 21 关键点归一化
        for p in lms:
            features.extend([
                (p[0] - wrist[0]) / palm_w,
                (p[1] - wrist[1]) / palm_w,
                (p[2] - wrist[2]) / palm_w,
            ])

        # 15 个关节角度
        finger_configs = {
            "thumb": (1, 2, 3, 4),
            "index": (5, 6, 7, 8),
            "middle": (9, 10, 11, 12),
            "ring": (13, 14, 15, 16),
            "pinky": (17, 18, 19, 20),
        }
        for fname, (mcp, pip, dip, tip) in finger_configs.items():
            if fname == "thumb":
                ang = self._angle_deg(lms[mcp], lms[pip], lms[dip])
                features.extend([ang, 0.0, 0.0])
            else:
                features.extend([
                    self._angle_deg(lms[mcp], lms[pip], lms[dip]),
                    self._angle_deg(lms[pip], lms[dip], lms[tip]),
                    self._angle_deg(lms[mcp], lms[pip], lms[tip]),
                ])

        # 10 个指尖对距离
        tip_pairs = [
            (4,8),(4,12),(4,16),(4,20),
            (8,12),(8,16),(8,20),
            (12,16),(12,20),
            (16,20),
        ]
        for a, b in tip_pairs:
            features.append(self._dist3d(lms[a], lms[b]) / palm_w)

        return np.array(features, dtype=np.float32)

    # ── 规则分类器 (降级用，对齐 train_gesture_model.py v5) ──

    def _rule_classify(self, lms):
        """基于规则的分类"""
        palm_w = self._dist2d(lms[5], lms[17])
        if palm_w < 1e-6:
            return "Unknown"

        # 角度
        angles = {
            "index":  self._angle_deg(lms[5], lms[6], lms[7]),
            "middle": self._angle_deg(lms[9], lms[10], lms[11]),
            "ring":   self._angle_deg(lms[13], lms[14], lms[15]),
            "pinky":  self._angle_deg(lms[17], lms[18], lms[19]),
        }
        thumb_angle = self._angle_deg(lms[1], lms[2], lms[3])
        thumb_dist = self._dist2d(lms[4], lms[5]) / palm_w

        ext = {
            "thumb": thumb_angle > self.THUMB_EXTENDED_ANGLE and thumb_dist > self.THUMB_EXTENDED_DIST,
            "index": angles["index"] > self.FINGER_EXTENDED_ANGLE,
            "middle": angles["middle"] > self.FINGER_EXTENDED_ANGLE,
            "ring": angles["ring"] > self.FINGER_EXTENDED_ANGLE,
            "pinky": angles["pinky"] > self.FINGER_EXTENDED_ANGLE,
        }
        ext_count = sum(ext.values())

        # 捏合检测 (简化版)
        pinch = None
        best_d = float("inf")
        for tip_idx, fname in [(8,"index"),(12,"middle"),(16,"ring"),(20,"pinky")]:
            d = self._dist3d(lms[4], lms[tip_idx]) / palm_w
            if d < self.PINCH_DIST_THRESHOLD and d < best_d:
                best_d = d
                pinch = ("thumb", fname)

        if pinch:
            f2 = pinch[1]
            mapping = {
                "index": "Pinch_Thumb_Index", "middle": "Pinch_Thumb_Middle",
                "ring": "Pinch_Thumb_Ring", "pinky": "Pinch_Thumb_Pinky",
            }
            return mapping.get(f2, "Unknown_Pinch")

        # 手指模式
        if ext_count == 5: return "Open_Palm"
        if ext_count == 0: return "Fist"

        if ext_count == 1:
            if ext["index"]: return "Index_Only"
            if ext["middle"]: return "Middle_Only"
            if ext["ring"]: return "Ring_Only"
            if ext["pinky"]: return "Pinky_Only"
            if ext["thumb"]:
                dir = self._thumb_dir(lms)
                return {"up":"Thumb_Up","down":"Thumb_Down","right":"Thumb_Right","left":"Thumb_Left"}.get(dir,"Thumb_Only")
            return "Unknown_Single"

        if ext_count == 2:
            if ext["index"] and ext["middle"]: return "Victory"
            if ext["thumb"] and ext["index"]: return "Pinch_Open"
            if ext["thumb"] and ext["pinky"]: return "Call_Me"  # 打电话 = 拇小伸出
            return "Unknown_Double"

        return "Unknown"

    def _thumb_dir(self, lms):
        tip, wrist = lms[4], lms[0]
        dx, dy = tip[0]-wrist[0], tip[1]-wrist[1]
        if abs(dx) < 0.08 and abs(dy) < 0.08: return None
        if abs(dy) > abs(dx): return "up" if dy < 0 else "down"
        return "right" if dx > 0 else "left"

    # ── 几何 ──

    @staticmethod
    def _dist2d(a, b): return math.hypot(a[0]-b[0], a[1]-b[1])

    @staticmethod
    def _dist3d(a, b):
        return math.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2 + (a[2]-b[2])**2)

    @staticmethod
    def _angle_deg(a, b, c):
        v1x, v1y = a[0]-b[0], a[1]-b[1]
        v2x, v2y = c[0]-b[0], c[1]-b[1]
        dot = v1x*v2x + v1y*v2y
        m1 = math.hypot(v1x, v1y)
        m2 = math.hypot(v2x, v2y)
        if m1 < 1e-6 or m2 < 1e-6: return 0.0
        return math.degrees(math.acos(max(-1.0, min(1.0, dot/(m1*m2)))))
