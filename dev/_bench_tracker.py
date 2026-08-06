"""Benchmark hand_tracker recognition latency: original resolution vs downscaled inference.

Usage: python dev/_bench_tracker.py
Compares recognize_for_video cost on a synthetic 1280x720 frame with
max_infer_width=0 (orig) vs 640 vs 480. Normalized keypoints are unaffected
by downscaling, so this measures pure inference speedup.
"""
import os
import sys
import time

import numpy as np
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pc", "server"))
from hand_tracker import HandTracker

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


MODEL = safe_model_path(MODEL_RAW)


def make_frame(w=1280, h=720):
    img_path = os.path.join(
        ROOT, "metrics", "training_eval", "gesture_atlas", "images",
        "食指与中指伸出剪刀手.jpg",
    )
    buf = np.fromfile(img_path, dtype=np.uint8)
    img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError(f"cannot load sampled hand image: {img_path}")
    return cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)


def bench(tracker, frame, n=30):
    ts = 0
    times = np.empty(n, dtype=np.float64)
    for i in range(n):
        t0 = time.perf_counter()
        tracker.process_multi(frame, ts)
        times[i] = (time.perf_counter() - t0) * 1000.0
        ts += 33
    return times


def main():
    frame = make_frame()
    print(f"source frame: {frame.shape[1]}x{frame.shape[0]}")
    for hands in (1, 2):
        for w in (0, 640):
            tr = HandTracker(MODEL, num_hands=hands, max_infer_width=w)
            t = bench(tr, frame)
            label = f"hands={hands} infer={w if w else 'orig'}"
            print(
                f"{label:<24} avg={t.mean():6.2f}ms  "
                f"p50={np.percentile(t, 50):6.2f}ms  "
                f"p95={np.percentile(t, 95):6.2f}ms  "
                f"~{1000.0 / t.mean():5.1f} fps"
            )
            tr._rec.close()


if __name__ == "__main__":
    main()