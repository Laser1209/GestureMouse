import numpy as np
import cv2


def enhance_for_detection(bgr, cfg):
    """夜间/低光自适应视觉增强, 只在画面偏暗时激活 (亮时零开销直接返回).

    作用: 提升 MediaPipe 手势识别在低光下的准确率.
    方法: 在 Lab 色彩空间的 L(亮度) 通道上做 伽马提亮 + CLAHE 局部对比度增强,
          避免颜色失真, 且对暗部手部轮廓增强最有效.
    注意: 增强只用于识别输入, 不影响归一化坐标与光标映射.
    """
    if not cfg or not cfg.get("enabled", True):
        return bgr

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    mean_luma = float(gray.mean())
    dark_threshold = float(cfg.get("dark_luma_threshold", 60))
    if mean_luma >= dark_threshold:
        # 正常亮度场景: 跳过, 零开销
        return bgr

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)

    # 自适应伽马: 越暗 gamma 越小(越提亮). mean 越接近 0 越暗.
    gamma_min = float(cfg.get("gamma_min", 0.6))
    gamma_max = float(cfg.get("gamma_max", 1.0))
    ratio = min(1.0, mean_luma / max(1e-6, dark_threshold))
    gamma = gamma_min + ratio * (gamma_max - gamma_min)
    gamma = max(0.3, min(1.0, gamma))
    lut = (np.arange(256, dtype=np.float32) / 255.0) ** gamma * 255.0
    l = cv2.LUT(l, lut.astype(np.uint8))

    # CLAHE 局部对比度增强, 提升暗部细节边界
    clip = float(cfg.get("clahe_clip", 2.0))
    tile = int(cfg.get("clahe_tile", 8))
    clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=(tile, tile))
    l = clahe.apply(l)

    lab = cv2.merge([l, a, b])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)