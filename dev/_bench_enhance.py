"""Validate night vision enhancement on real low-light hand images.

Usage: python dev/_bench_enhance.py "<image_path>"
Prints frame luma, then compares hand detection (count / gesture / confidence /
landmark count) with enhancement off vs on for the same frame.
"""
import json
import os
import sys

import numpy as np
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pc", "server"))
from hand_tracker import HandTracker
from frame_enhance import enhance_for_detection

MODEL_RAW = os.path.join(ROOT, "pc", "models", "gesture_recognizer.task")


def safe_model_path(path):
    try:
        path.encode("ascii")
        return path
    except UnicodeEncodeError:
        pass
    dst = os.path.join(
        os.environ.get("TEMP", "."), "gesturemouse_models", "gesture_recognizer.task"
    )
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst) or os.path.getmtime(path) != os.path.getmtime(dst):
        import shutil
        shutil.copy2(path, dst)
    return dst


def load(path):
    buf = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def main(path):
    cfg = json.load(open(
        os.path.join(ROOT, "config", "gesture_map.json"), encoding="utf-8",
    ))["frame_enhance"]

    # 目录模式: 扫描所有 jpg, 挑亮度最接近 target(真实夜间场景) 的一张做增强对比
    if os.path.isdir(path):
        target = 45
        best = None
        best_diff = float("inf")
        for root, _, files in os.walk(path):
            for fn in files:
                if not fn.lower().endswith((".jpg", ".jpeg")):
                    continue
                p = os.path.join(root, fn)
                img = load(p)
                if img is None:
                    continue
                l = float(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).mean())
                if abs(l - target) < best_diff:
                    best_diff = abs(l - target)
                    best = (l, p)
        print(f"scanned dir, picked luma={best[0]:.1f} (closest to {target}) -> {best[1]}")
        path = best[1]

    bgr = load(path)
    if bgr is None:
        print(f"load failed: {path}")
        return

    luma = float(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).mean())
    print(f"frame: {bgr.shape[1]}x{bgr.shape[0]}  mean_luma={luma:.1f}  "
          f"enhance_active={luma < cfg['dark_luma_threshold']}")
    enhanced = enhance_for_detection(bgr, cfg)
    print(f"after enhance luma = {cv2.cvtColor(enhanced, cv2.COLOR_BGR2GRAY).mean():.1f} "
          f"(gamma on, should be brighter than orig)")
    del enhanced

    model = safe_model_path(MODEL_RAW)
    for name, efg in (("orig-infer", None), ("enhanced", cfg)):
        tr = HandTracker(model, num_hands=1, max_infer_width=640, frame_enhance_cfg=efg)
        vals = []
        for pts in (0, 33, 66, 99, 132, 165, 198, 231):
            res = tr.process_multi(bgr, pts)
            if res:
                vals.append((res[0].gesture, round(res[0].confidence, 3), len(res[0].landmarks)))
        tr._rec.close()
        first = vals[0] if vals else ("NONE", 0.0, 0)
        print(f"{name:<12} det_hands={len(vals)}/8  first={first}")


if __name__ == "__main__":
    main(sys.argv[1])