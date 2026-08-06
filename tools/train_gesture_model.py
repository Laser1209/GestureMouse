#!/usr/bin/env python3
"""
手势识别模型训练/评估脚本 (Phase 1-4)

功能:
1. 读取训练图片文件夹，解析中文文件名→手势标签
2. 使用 MediaPipe 提取 21 个手部关键点及衍生特征
3. 运行规则分类器 (对齐 Android GestureClassifier.kt / PC gesture_mapper.py)
4. 评估识别准确率，生成详细报告
5. 阈值敏感性分析，输出问题手势列表

用法: python tools/train_gesture_model.py
"""

import json
import math
import os
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_tasks
from mediapipe.tasks.python import vision

# ── 常量 ────────────────────────────────────────────────────────────────────
MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "pc", "models", "gesture_recognizer.task")
TRAIN_DIR = r"D:\手势动作训练图"
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "metrics", "training_eval")
CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "config", "gesture_map.json")

# ── 分类器阈值 (对齐 GestureClassifier.kt) ──────────────────────────────────
FINGER_EXTENDED_ANGLE = 125.0
THUMB_EXTENDED_ANGLE = 155.0
THUMB_EXTENDED_DIST = 0.35
PINCH_DIST_THRESHOLD = 0.40       # 拇指捏合距离阈值 (归一化)
FINGER_PINCH_DIST_THRESHOLD = 0.15  # 非拇指指尖捏合距离阈值 (更严格)
PINCH_MIN_ANGLE = 70.0
PINCH_MAX_ANGLE = 150.0

# MediaPipe 关键点索引
K_WRIST = 0
K_THUMB_CMC, K_THUMB_MCP, K_THUMB_IP, K_THUMB_TIP = 1, 2, 3, 4
K_INDEX_MCP, K_INDEX_PIP, K_INDEX_DIP, K_INDEX_TIP = 5, 6, 7, 8
K_MIDDLE_MCP, K_MIDDLE_PIP, K_MIDDLE_DIP, K_MIDDLE_TIP = 9, 10, 11, 12
K_RING_MCP, K_RING_PIP, K_RING_DIP, K_RING_TIP = 13, 14, 15, 16
K_PINKY_MCP, K_PINKY_PIP, K_PINKY_DIP, K_PINKY_TIP = 17, 18, 19, 20

FINGER_JOINTS = {
    "thumb": (K_THUMB_CMC, K_THUMB_MCP, K_THUMB_IP, K_THUMB_TIP),
    "index": (K_INDEX_MCP, K_INDEX_PIP, K_INDEX_DIP, K_INDEX_TIP),
    "middle": (K_MIDDLE_MCP, K_MIDDLE_PIP, K_MIDDLE_DIP, K_MIDDLE_TIP),
    "ring": (K_RING_MCP, K_RING_PIP, K_RING_DIP, K_RING_TIP),
    "pinky": (K_PINKY_MCP, K_PINKY_PIP, K_PINKY_DIP, K_PINKY_TIP),
}

# ── 中文文件名 → 手势标签映射 ──────────────────────────────────────────────
# 格式: (匹配关键词列表, 分类器内部名称, 中文显示名称, MediaPipe内置手势名)
LABEL_MAPPING = [
    # 捏合类手势 — 需要特殊检测逻辑
    (["食指与拇指捏合", "食指与大拇指捏合", "拇食指捏合"], "Pinch_Thumb_Index", "捏合(拇-食)", "Closed_Fist"),
    (["食指与中指捏合", "食中指捏合"], "Pinch_Index_Middle", "捏合(食-中)", "Closed_Fist"),
    (["食指与无名指捏合", "食无名指捏合"], "Pinch_Index_Ring", "捏合(食-无名)", "Closed_Fist"),
    (["中指与大拇指捏合", "拇中指捏合"], "Pinch_Thumb_Middle", "捏合(拇-中)", "Closed_Fist"),

    # 打电话手势 = 拇指+小指张开/伸出 (不是捏合!) — 见用户反馈 2026-08-06
    # 旧照片文件名中的"捏合"实为"伸出"，映射到 Call_Me
    (["大拇指和小拇指", "拇指和小拇指", "拇小指"], "Call_Me", "打电话(拇小伸出)", "Closed_Fist"),

    # OK手势 -> 拇指+食指捏合 + 其余手指伸开
    (["OK手势", "ok手势"], "Pinch_Thumb_Index_OK", "OK手势(拇食捏合+三指伸开)", "Closed_Fist"),

    # 剪刀手 / Victory — 必须在单指之前，避免"中指伸出"误匹配
    (["剪刀手", "V手势", "Victory"], "Victory", "V手势", "Victory"),

    # 五指张开
    (["五根手指", "张开五指", "五指张开", "Open_Palm"], "Open_Palm", "手掌", "Open_Palm"),

    # 单指伸出 (必须在双指组合之后)
    (["食指单根伸出", "食指伸出", "单伸食指"], "Index_Only", "食指", "Pointing_Up"),
    (["中指单根伸出", "中指伸出"], "Middle_Only", "中指", "Closed_Fist"),

    # 拇指方向
    (["大拇指向上", "拇指向上", "拇指朝上"], "Thumb_Up", "拇指向上", "Thumb_Up"),
    (["大拇指向下", "拇指向下", "拇指朝下"], "Thumb_Down", "拇指向下", "Thumb_Down"),
    (["大拇指向右", "拇指向右"], "Thumb_Right", "拇指向右", "Thumb_Up"),
    (["大拇指向左", "拇指向左"], "Thumb_Left", "拇指向左", "Thumb_Up"),
]

# 捏合类手势集合
PINCH_GESTURES = {
    "Pinch_Thumb_Index", "Pinch_Index_Middle", "Pinch_Index_Ring",
    "Pinch_Thumb_Middle", "Pinch_Thumb_Pinky", "Pinch_Thumb_Index_OK",
}

# MediaPipe 内置手势名 → 中文
MP_GESTURE_CN = {
    "Closed_Fist": "握拳",
    "Open_Palm": "手掌",
    "Pointing_Up": "食指朝上",
    "Thumb_Up": "拇指向上",
    "Thumb_Down": "拇指向下",
    "Victory": "V手势",
    "ILoveYou": "摇滚手势",
    "None": "无",
}


def parse_label(filename: str) -> Optional[dict]:
    """从中文文件名解析手势标签。返回 {label, cn_name, mp_gesture, is_pinch} 或 None"""
    stem = Path(filename).stem
    for keywords, class_name, cn_name, mp_gesture in LABEL_MAPPING:
        for kw in keywords:
            if kw in stem:
                return {
                    "class_name": class_name,
                    "cn_name": cn_name,
                    "mp_gesture": mp_gesture,
                    "is_pinch": class_name in PINCH_GESTURES,
                    "filename": filename,
                }
    return None


# ── 几何工具 ────────────────────────────────────────────────────────────────

def dist2d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def dist3d(a, b):
    return math.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2 + (a[2]-b[2])**2)


def angle_deg(a, b, c):
    """三点夹角 (度), b 为顶点"""
    v1x, v1y = a[0] - b[0], a[1] - b[1]
    v2x, v2y = c[0] - b[0], c[1] - b[1]
    dot = v1x * v2x + v1y * v2y
    m1 = math.hypot(v1x, v1y)
    m2 = math.hypot(v2x, v2y)
    if m1 < 1e-6 or m2 < 1e-6:
        return 0.0
    cos_v = max(-1.0, min(1.0, dot / (m1 * m2)))
    return math.degrees(math.acos(cos_v))


# ── 规则分类器 (纯 Python 实现, 对齐 GestureClassifier.kt) ──────────────────

@dataclass
class FingerState:
    thumb: bool = False
    index: bool = False
    middle: bool = False
    ring: bool = False
    pinky: bool = False
    pinch: Optional[Tuple[str, str, float]] = None  # (type1, type2, norm_dist)

    @property
    def extended_count(self):
        return sum([self.thumb, self.index, self.middle, self.ring, self.pinky])

    def to_dict(self):
        return {
            "thumb": self.thumb, "index": self.index,
            "middle": self.middle, "ring": self.ring, "pinky": self.pinky,
            "extended_count": self.extended_count,
            "pinch": list(self.pinch) if self.pinch else None,
        }


def classify_fingers(lms, thresholds=None):
    """
    基于关节角度的手指伸出判定 + 捏合检测。
    lms: 21个关键点 [(x, y, z), ...]
    thresholds: 可选覆盖默认阈值
    """
    if thresholds is None:
        thresholds = {}

    fe_angle = thresholds.get("FINGER_EXTENDED_ANGLE", FINGER_EXTENDED_ANGLE)
    th_angle = thresholds.get("THUMB_EXTENDED_ANGLE", THUMB_EXTENDED_ANGLE)
    th_dist = thresholds.get("THUMB_EXTENDED_DIST", THUMB_EXTENDED_DIST)
    pinch_dist = thresholds.get("PINCH_DIST_THRESHOLD", PINCH_DIST_THRESHOLD)
    finger_pinch_dist = thresholds.get("FINGER_PINCH_DIST_THRESHOLD", FINGER_PINCH_DIST_THRESHOLD)
    p_min = thresholds.get("PINCH_MIN_ANGLE", PINCH_MIN_ANGLE)
    p_max = thresholds.get("PINCH_MAX_ANGLE", PINCH_MAX_ANGLE)

    if len(lms) != 21:
        return FingerState()

    palm_w = dist2d(lms[K_INDEX_MCP], lms[K_PINKY_MCP])
    if palm_w < 1e-6:
        return FingerState()

    # 四指 MCP-PIP-DIP 角度
    finger_angles = {
        "index": angle_deg(lms[K_INDEX_MCP], lms[K_INDEX_PIP], lms[K_INDEX_DIP]),
        "middle": angle_deg(lms[K_MIDDLE_MCP], lms[K_MIDDLE_PIP], lms[K_MIDDLE_DIP]),
        "ring": angle_deg(lms[K_RING_MCP], lms[K_RING_PIP], lms[K_RING_DIP]),
        "pinky": angle_deg(lms[K_PINKY_MCP], lms[K_PINKY_PIP], lms[K_PINKY_DIP]),
    }

    is_index = finger_angles["index"] > fe_angle
    is_middle = finger_angles["middle"] > fe_angle
    is_ring = finger_angles["ring"] > fe_angle
    is_pinky = finger_angles["pinky"] > fe_angle

    # 拇指
    thumb_angle_val = angle_deg(lms[K_THUMB_CMC], lms[K_THUMB_MCP], lms[K_THUMB_IP])
    thumb_to_index = dist2d(lms[K_THUMB_TIP], lms[K_INDEX_MCP])
    norm_thumb = thumb_to_index / palm_w
    is_thumb = (thumb_angle_val > th_angle) and (norm_thumb > th_dist)

    # ── 捏合检测 ──
    pinch = None

    def is_pinch_candidate(ang):
        return p_min <= ang <= p_max

    # === 改进1: 拇指捏合 — 不再要求拇指"未伸出" ===
    # 始终检查拇指到各指尖的距离, 优先用距离判捏合
    targets = [
        (K_INDEX_TIP, "index", finger_angles["index"]),
        (K_MIDDLE_TIP, "middle", finger_angles["middle"]),
        (K_RING_TIP, "ring", finger_angles["ring"]),
        (K_PINKY_TIP, "pinky", finger_angles["pinky"]),
    ]
    best_d = float("inf")
    for tip_idx, fname, ang in targets:
        d = dist3d(lms[K_THUMB_TIP], lms[tip_idx]) / palm_w
        # 直接用距离判定捏合 (不再要求手指弯曲)
        if d < pinch_dist:
            if d < best_d:
                best_d = d
                pinch = ("thumb", fname, round(d, 5))

    # 指尖成对捏合 (非拇指)
    # 要求: 至少一根手指角度 > 80° (不是完全卷曲在拳中)
    tips = {
        "index": (K_INDEX_TIP, finger_angles["index"]),
        "middle": (K_MIDDLE_TIP, finger_angles["middle"]),
        "ring": (K_RING_TIP, finger_angles["ring"]),
        "pinky": (K_PINKY_TIP, finger_angles["pinky"]),
    }
    pairs = [
        ("index", "middle"), ("index", "ring"), ("index", "pinky"),
        ("middle", "ring"), ("middle", "pinky"), ("ring", "pinky"),
    ]
    best_d2 = float("inf")
    for f1, f2 in pairs:
        # 至少一根手指不是完全卷曲 (角度 > 80°)
        if tips[f1][1] < 80.0 and tips[f2][1] < 80.0:
            continue
        d = dist3d(lms[tips[f1][0]], lms[tips[f2][0]]) / palm_w
        if d < finger_pinch_dist and d < best_d2:
            best_d2 = d
            pinch2 = (f1, f2, round(d, 5))
    # 非拇指捏合优先于拇指捏合 (如果更近且有效)
    if best_d2 < best_d and best_d2 < finger_pinch_dist * 1.2:
        pinch = pinch2

    fs = FingerState(is_thumb, is_index, is_middle, is_ring, is_pinky, pinch)

    # 附加调试数据
    fs._angles = finger_angles
    fs._thumb_angle = thumb_angle_val
    fs._thumb_norm_dist = norm_thumb
    fs._palm_width = palm_w

    return fs


def classify_gesture(fs: FingerState, lms=None) -> str:
    """根据手指状态推断手势名称 (对齐 GestureClassifier.classifyBySignature)
    
    改进版 v2:
    - 优先检测捏合
    - 拇指方向检测: Thumb_Only → Thumb_Up/Down/Left/Right
    - 严格 Index_Only: 需确认拇指不是明显伸出
    """
    # 优先捏合
    if fs.pinch:
        return classify_pinch(fs.pinch)

    if fs.extended_count == 0:
        return "Fist"
    if fs.thumb and fs.index and fs.middle and fs.ring and fs.pinky:
        return "Open_Palm"

    if fs.extended_count == 1:
        if fs.index: return "Index_Only"
        if fs.middle: return "Middle_Only"
        if fs.ring: return "Ring_Only"
        if fs.pinky: return "Pinky_Only"
        # === 改进2: 拇指方向 ===
        if fs.thumb and lms:
            thumb_dir_val = detect_thumb_direction(lms, fs)
            if thumb_dir_val == "up":    return "Thumb_Up"
            if thumb_dir_val == "down":  return "Thumb_Down"
            if thumb_dir_val == "right": return "Thumb_Right"
            if thumb_dir_val == "left":  return "Thumb_Left"
        if fs.thumb: return "Thumb_Only"
        return "Unknown_Single"

    if fs.extended_count == 2:
        # === 改进3: 拇指+食指都伸出但实际可能是捏合 ===
        # 如果拇指和食指都"伸出", 检查是否其实捏合很近
        if fs.thumb and fs.index:
            # 捏合优先: 如果之前差点触发捏合, 在这里检查
            if lms:
                thumb_dir_val = detect_thumb_direction(lms, fs)
                if thumb_dir_val in ("up", "down", "left", "right"):
                    return f"Thumb_{thumb_dir_val.title()}"
            return "Pinch_Open"
        if fs.index and fs.middle: return "Victory"
        if fs.thumb and fs.middle: return "Thumb_Middle"
        if fs.thumb and fs.ring: return "Thumb_Ring"
        if fs.thumb and fs.pinky: return "Call_Me"
        if fs.index and fs.ring: return "Index_Ring"
        if fs.index and fs.pinky: return "Rock"
        if fs.middle and fs.ring: return "Middle_Ring"
        if fs.middle and fs.pinky: return "Middle_Pinky"
        if fs.ring and fs.pinky: return "Ring_Pinky"
        return "Unknown_Double"

    if fs.extended_count == 3:
        if fs.index and fs.middle and fs.ring: return "Three_Fingers"
        if fs.thumb and fs.index and fs.middle: return "Thumb_Index_Middle"
        if fs.index and fs.middle and fs.pinky: return "Index_Middle_Pinky"
        if fs.thumb and fs.index and fs.pinky: return "Thumb_Index_Pinky"
        return "Unknown_Triple"

    if fs.extended_count == 4:
        if not fs.thumb: return "Four_Fingers"
        if not fs.index: return "No_Index"
        if not fs.middle: return "No_Middle"
        if not fs.ring: return "No_Ring"
        if not fs.pinky: return "No_Pinky"
        return "Unknown_Quad"

    return "Unknown"


def classify_pinch(pinch) -> str:
    """捏合分类"""
    f1, f2, _ = pinch
    pair = tuple(sorted([f1, f2]))
    mapping = {
        ("index", "middle"): "Pinch_Index_Middle",
        ("index", "ring"): "Pinch_Index_Ring",
        ("index", "pinky"): "Pinch_Index_Pinky",
        ("middle", "ring"): "Pinch_Middle_Ring",
        ("middle", "pinky"): "Pinch_Middle_Pinky",
        ("ring", "pinky"): "Pinch_Ring_Pinky",
        ("index", "thumb"): "Pinch_Thumb_Index",
        ("middle", "thumb"): "Pinch_Thumb_Middle",
        ("ring", "thumb"): "Pinch_Thumb_Ring",
        ("pinky", "thumb"): "Pinch_Thumb_Pinky",
    }
    return mapping.get(pair, "Unknown_Pinch")


# ── 拇指方向判定 ────────────────────────────────────────────────────────────

def detect_thumb_direction(lms, fs: FingerState) -> Optional[str]:
    """
    检测拇指方向: up / down / left / right
    返回 None 表示未检测到明确方向
    """
    if not fs.thumb:
        return None
    if fs.extended_count > 2:
        return None  # 太多手指伸出, 不是拇指手势

    thumb_tip = lms[K_THUMB_TIP]
    wrist = lms[K_WRIST]
    index_mcp = lms[K_INDEX_MCP]

    # 相对于手腕的方向
    dx = thumb_tip[0] - wrist[0]
    dy = thumb_tip[1] - wrist[1]

    # 在主方向上的偏移
    abs_dx = abs(dx)
    abs_dy = abs(dy)

    # 需要明显偏移
    threshold = 0.08
    if abs_dx < threshold and abs_dy < threshold:
        return None

    if abs_dy > abs_dx:
        return "up" if dy < 0 else "down"
    else:
        return "right" if dx > 0 else "left"


# ── 主流程 ──────────────────────────────────────────────────────────────────

def run_training_pipeline():
    """Phase 1-4 完整流水线"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("=" * 70)
    print("手势识别模型训练/评估流水线")
    print("=" * 70)

    # ── Step 1: 初始化 MediaPipe ──
    print(f"\n[1/6] 初始化 MediaPipe 手势识别器...")
    print(f"  模型路径: {MODEL_PATH}")
    if not os.path.exists(MODEL_PATH):
        print(f"  [FAIL] 模型文件不存在! 请确认路径")
        sys.exit(1)

    # MediaPipe 不支持中文路径, 复制到临时目录
    def safe_path(p):
        try:
            p.encode("ascii")
            return p
        except UnicodeEncodeError:
            import shutil
            dst = os.path.join(os.environ.get("TEMP", "."), "gesturemouse_train_models",
                               os.path.basename(p))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if not os.path.exists(dst):
                shutil.copy2(p, dst)
            return dst

    model_safe = safe_path(MODEL_PATH)
    print(f"  安全模型路径: {model_safe}")

    base = mp_tasks.BaseOptions(model_asset_path=model_safe)
    opts = vision.GestureRecognizerOptions(
        base_options=base,
        running_mode=vision.RunningMode.IMAGE,
        num_hands=1,
        min_hand_detection_confidence=0.3,
        min_hand_presence_confidence=0.3,
        min_tracking_confidence=0.3,
    )
    recognizer = vision.GestureRecognizer.create_from_options(opts)

    # ── Step 2: 加载训练图片 ──
    print(f"\n[2/6] 加载训练图片...")
    print(f"  训练目录: {TRAIN_DIR}")
    train_dir = Path(TRAIN_DIR)
    if not train_dir.exists():
        print(f"  [FAIL] 训练目录不存在!")
        sys.exit(1)

    image_files = sorted(train_dir.glob("*.jpg")) + sorted(train_dir.glob("*.png"))
    print(f"  找到 {len(image_files)} 张图片")

    # ── Step 3: 逐图片处理 ──
    print(f"\n[3/6] 逐图片提取关键点并分类...")
    dataset = []
    mp_gestures_seen = Counter()
    custom_gestures_seen = Counter()
    errors = []

    for i, img_path in enumerate(image_files):
        filename = img_path.name
        label_info = parse_label(filename)
        if label_info is None:
            print(f"  [WARN] [{i+1}/{len(image_files)}] {filename}: 无法解析标签, 跳过")
            errors.append({"file": filename, "error": "label_parse_failed"})
            continue

        # cv2.imread 不支持中文路径, 使用 imdecode 绕过
        with open(str(img_path), "rb") as f:
            img_bytes = f.read()
        img_array = bytearray(img_bytes)
        img = cv2.imdecode(np.asarray(img_array, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            print(f"  [WARN] [{i+1}/{len(image_files)}] {filename}: 无法读取图片")
            errors.append({"file": filename, "error": "read_failed"})
            continue

        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = recognizer.recognize(mp_img)

        has_hand = result.hand_landmarks and len(result.hand_landmarks) > 0

        entry = {
            "filename": filename,
            "path": str(img_path),
            "expected": label_info,
            "image_size": [img.shape[1], img.shape[0]],
            "detected": has_hand,
        }

        if has_hand:
            lms_raw = result.hand_landmarks[0]
            lms = [(p.x, p.y, p.z) for p in lms_raw]

            # MediaPipe 内置手势
            mp_gesture = ""
            mp_score = 0.0
            if result.gestures and result.gestures[0]:
                mp_gesture = result.gestures[0][0].category_name
                mp_score = result.gestures[0][0].score

            # 规则分类器
            fs = classify_fingers(lms)
            custom_gesture = classify_gesture(fs, lms)

            # 拇指方向
            thumb_dir = detect_thumb_direction(lms, fs)

            # 记录统计
            mp_gestures_seen[mp_gesture] += 1
            custom_gestures_seen[custom_gesture] += 1

            entry.update({
                "mp_gesture": mp_gesture,
                "mp_score": round(mp_score, 4),
                "custom_gesture": custom_gesture,
                "thumb_direction": thumb_dir,
                "finger_state": fs.to_dict(),
                "angles": {
                    "index": round(fs._angles["index"], 2),
                    "middle": round(fs._angles["middle"], 2),
                    "ring": round(fs._angles["ring"], 2),
                    "pinky": round(fs._angles["pinky"], 2),
                    "thumb": round(fs._thumb_angle, 2),
                },
                "thumb_norm_dist": round(fs._thumb_norm_dist, 4),
                "palm_width": round(fs._palm_width, 4),
                "landmarks": [[round(p[0], 5), round(p[1], 5), round(p[2], 5)] for p in lms],
            })

            status = "[OK]" if custom_gesture == label_info["class_name"] else "[FAIL]"
            print(f"  {status} [{i+1}/{len(image_files)}] {filename}")
            print(f"     预期: {label_info['cn_name']} ({label_info['class_name']})")
            print(f"     实际: {custom_gesture} | MP内置: {mp_gesture} ({mp_score:.2f})")
            if thumb_dir:
                print(f"     拇指方向: {thumb_dir}")
            if fs.pinch:
                print(f"     捏合: {fs.pinch}")
        else:
            print(f"  [WARN] [{i+1}/{len(image_files)}] {filename}: 未检测到手")
            entry["error"] = "no_hand_detected"
            errors.append({"file": filename, "error": "no_hand_detected"})

        dataset.append(entry)

    # ── Step 4: 评估准确率 ──
    print(f"\n[4/6] 评估识别准确率...")

    # 过滤有效样本 (有手的)
    valid = [d for d in dataset if d.get("detected") and "error" not in d]
    correct = sum(1 for d in valid if d["custom_gesture"] == d["expected"]["class_name"])
    total = len(valid)
    accuracy = correct / total * 100 if total > 0 else 0

    # 按类别统计
    per_class = defaultdict(lambda: {"total": 0, "correct": 0, "samples": []})
    for d in valid:
        cls = d["expected"]["class_name"]
        per_class[cls]["total"] += 1
        if d["custom_gesture"] == cls:
            per_class[cls]["correct"] += 1
        per_class[cls]["samples"].append({
            "file": d["filename"],
            "predicted": d["custom_gesture"],
            "match": d["custom_gesture"] == cls,
        })

    # 混淆矩阵
    confusion = defaultdict(Counter)
    for d in valid:
        expected = d["expected"]["class_name"]
        predicted = d["custom_gesture"]
        confusion[expected][predicted] += 1

    # ── Step 5: 问题分析 ──
    print(f"\n[5/6] 问题手势分析...")
    problem_gestures = []
    for cls, info in sorted(per_class.items()):
        if info["correct"] < info["total"]:
            failed_samples = [s for s in info["samples"] if not s["match"]]
            problem_gestures.append({
                "gesture": cls,
                "cn_name": LABEL_MAPPING_DICT.get(cls, cls),
                "total": info["total"],
                "correct": info["correct"],
                "accuracy": info["correct"] / info["total"] * 100,
                "failed_samples": failed_samples,
            })

    # ── Step 6: 保存结果 ──
    print(f"\n[6/6] 保存结果到 {OUTPUT_DIR}...")

    # 完整数据集
    dataset_path = os.path.join(OUTPUT_DIR, "dataset.json")
    with open(dataset_path, "w", encoding="utf-8") as f:
        json.dump(dataset, f, ensure_ascii=False, indent=2)
    print(f"  [OK] 数据集: {dataset_path} ({len(dataset)} 条)")

    # 评估报告
    report = {
        "summary": {
            "total_images": len(image_files),
            "hands_detected": total,
            "hands_missed": len(image_files) - total,
            "overall_accuracy": round(accuracy, 2),
            "correct": correct,
            "total_valid": total,
        },
        "per_class": {
            cls: {
                "total": info["total"],
                "correct": info["correct"],
                "accuracy": round(info["correct"] / info["total"] * 100, 2) if info["total"] > 0 else 0,
            }
            for cls, info in sorted(per_class.items())
        },
        "confusion_matrix": {
            exp: dict(pred) for exp, pred in confusion.items()
        },
        "problem_gestures": problem_gestures,
        "mp_gesture_distribution": dict(mp_gestures_seen),
        "custom_gesture_distribution": dict(custom_gestures_seen),
        "errors": errors,
    }
    report_path = os.path.join(OUTPUT_DIR, "evaluation_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"  [OK] 评估报告: {report_path}")

    # ── 打印摘要 ──
    print("\n" + "=" * 70)
    print("评估摘要")
    print("=" * 70)
    print(f"  总图片数:        {len(image_files)}")
    print(f"  检测到手:        {total}")
    print(f"  未检测到手:      {len(image_files) - total}")
    print(f"  整体准确率:      {accuracy:.1f}% ({correct}/{total})")
    print(f"\n  各类别准确率:")
    for cls, info in sorted(per_class.items()):
        acc = info["correct"] / info["total"] * 100
        bar = "#" * int(acc / 10) + "-" * (10 - int(acc / 10))
        cn = LABEL_MAPPING_DICT.get(cls, cls)
        print(f"    {bar} {acc:5.1f}%  {cn} ({info['correct']}/{info['total']})")

    if problem_gestures:
        print(f"\n  [WARN] 问题手势 ({len(problem_gestures)} 类):")
        for pg in problem_gestures:
            cn = pg["cn_name"]
            print(f"    [FAIL] {cn}: {pg['accuracy']:.0f}% ({pg['correct']}/{pg['total']})")
            for s in pg["failed_samples"]:
                print(f"       => {s['file']}: 预测为 {s['predicted']}")

    if errors:
        print(f"\n  [WARN] 处理错误 ({len(errors)}):")
        for e in errors:
            print(f"    - {e['file']}: {e['error']}")

    print(f"\n  结果已保存到: {OUTPUT_DIR}")
    return dataset, report


# 构建中文名反向查找
LABEL_MAPPING_DICT = {}
for keywords, class_name, cn_name, mp_gesture in LABEL_MAPPING:
    LABEL_MAPPING_DICT[class_name] = cn_name


if __name__ == "__main__":
    dataset, report = run_training_pipeline()
