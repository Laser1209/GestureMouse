#!/usr/bin/env python3
"""
手势分类器阈值优化工具 (Phase 2)

对关键阈值进行网格搜索，找出使训练集准确率最大化的参数组合。
分析每个阈值对各类手势识别的影响。

用法: python tools/optimize_thresholds.py
"""

import json
import math
import os
import sys
from collections import defaultdict
from itertools import product
from pathlib import Path

# 复用 train_gesture_model 中的分类器
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from train_gesture_model import (
    classify_fingers, classify_gesture, parse_label,
    TRAIN_DIR, OUTPUT_DIR, MODEL_PATH,
    FINGER_EXTENDED_ANGLE, THUMB_EXTENDED_ANGLE, THUMB_EXTENDED_DIST,
    PINCH_DIST_THRESHOLD, PINCH_MIN_ANGLE, PINCH_MAX_ANGLE,
)
import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_tasks
from mediapipe.tasks.python import vision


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


def load_images_with_landmarks():
    """加载所有训练图片并提取关键点 (只做一次)"""
    train_dir = Path(TRAIN_DIR)
    image_files = sorted(list(train_dir.glob("*.jpg")) + list(train_dir.glob("*.png")))

    # 初始化 MediaPipe
    base = mp_tasks.BaseOptions(model_asset_path=safe_path(MODEL_PATH))
    opts = vision.GestureRecognizerOptions(
        base_options=base, running_mode=vision.RunningMode.IMAGE,
        num_hands=1, min_hand_detection_confidence=0.3,
        min_hand_presence_confidence=0.3, min_tracking_confidence=0.3,
    )
    recognizer = vision.GestureRecognizer.create_from_options(opts)

    samples = []
    for img_path in image_files:
        filename = img_path.name
        label_info = parse_label(filename)
        if label_info is None:
            continue

        with open(str(img_path), "rb") as f:
            img_bytes = f.read()
        img_array = bytearray(img_bytes)
        img = cv2.imdecode(np.asarray(img_array, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            continue

        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = recognizer.recognize(mp_img)

        if not result.hand_landmarks or len(result.hand_landmarks) == 0:
            continue

        lms = [(p.x, p.y, p.z) for p in result.hand_landmarks[0]]
        samples.append({
            "filename": filename,
            "expected_class": label_info["class_name"],
            "expected_cn": label_info["cn_name"],
            "landmarks": lms,
        })

    return samples


def evaluate_with_thresholds(samples, thresholds):
    """使用给定阈值评估所有样本，返回 (correct, total, per_class_stats)"""
    correct = 0
    total = len(samples)
    per_class = defaultdict(lambda: {"correct": 0, "total": 0})

    for s in samples:
        fs = classify_fingers(s["landmarks"], thresholds)
        predicted = classify_gesture(fs, s["landmarks"])
        expected = s["expected_class"]

        per_class[expected]["total"] += 1
        if predicted == expected:
            correct += 1
            per_class[expected]["correct"] += 1

    return correct, total, dict(per_class)


def grid_search(samples):
    """网格搜索最优阈值"""
    print("=" * 70)
    print("阈值网格搜索")
    print("=" * 70)
    print(f"样本数: {len(samples)}")
    print(f"手势类别: {len(set(s['expected_class'] for s in samples))}")

    # 定义搜索范围
    fe_angles = range(90, 170, 10)       # FINGER_EXTENDED_ANGLE
    th_angles = range(100, 170, 10)      # THUMB_EXTENDED_ANGLE
    th_dists = [0.20, 0.30, 0.35, 0.40, 0.50, 0.60]  # THUMB_EXTENDED_DIST
    pinch_dists = [0.08, 0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.25]  # PINCH_DIST_THRESHOLD

    total_combos = len(fe_angles) * len(th_angles) * len(th_dists) * len(pinch_dists)
    print(f"搜索组合数: {total_combos}\n")

    results = []
    best_acc = 0
    best_params = None

    for i, (fe, th_a, th_d, pd) in enumerate(product(fe_angles, th_angles, th_dists, pinch_dists)):
        thresholds = {
            "FINGER_EXTENDED_ANGLE": fe,
            "THUMB_EXTENDED_ANGLE": th_a,
            "THUMB_EXTENDED_DIST": th_d,
            "PINCH_DIST_THRESHOLD": pd,
        }
        correct, total, per_cls = evaluate_with_thresholds(samples, thresholds)
        acc = correct / total * 100 if total > 0 else 0

        results.append({
            "thresholds": thresholds,
            "accuracy": round(acc, 2),
            "correct": correct,
            "total": total,
            "per_class": per_cls,
        })

        if acc > best_acc:
            best_acc = acc
            best_params = dict(thresholds)
            print(f"  [NEW BEST] acc={acc:.1f}% ({correct}/{total}) "
                  f"FE={fe} TH_A={th_a} TH_D={th_d} PD={pd}")

    # 排序
    results.sort(key=lambda r: r["accuracy"], reverse=True)

    # 保存
    out_path = os.path.join(OUTPUT_DIR, "threshold_optimization.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({
            "best_params": best_params,
            "best_accuracy": best_acc,
            "top_results": results[:20],
            "total_combinations": len(results),
        }, f, ensure_ascii=False, indent=2)

    print(f"\n{'='*70}")
    print(f"最优参数: FE={best_params['FINGER_EXTENDED_ANGLE']} "
          f"TH_A={best_params['THUMB_EXTENDED_ANGLE']} "
          f"TH_D={best_params['THUMB_EXTENDED_DIST']} "
          f"PD={best_params['PINCH_DIST_THRESHOLD']}")
    print(f"最优准确率: {best_acc:.1f}%")
    print(f"结果已保存: {out_path}")

    return best_params, best_acc, results


def sensitivity_analysis(samples, best_params):
    """单参数敏感性分析: 固定其他最优参数, 变化一个看准确率变化"""
    print(f"\n{'='*70}")
    print("单参数敏感性分析")
    print("=" * 70)

    params_to_test = {
        "FINGER_EXTENDED_ANGLE": range(80, 175, 5),
        "THUMB_EXTENDED_ANGLE": range(90, 175, 5),
        "THUMB_EXTENDED_DIST": [round(x * 0.05 + 0.15, 2) for x in range(0, 15)],
        "PINCH_DIST_THRESHOLD": [round(x * 0.01 + 0.06, 2) for x in range(0, 20)],
    }

    sensitivity = {}
    for param_name, values in params_to_test.items():
        curve = []
        for val in values:
            t = dict(best_params)
            t[param_name] = val
            correct, total, _ = evaluate_with_thresholds(samples, t)
            acc = correct / total * 100 if total > 0 else 0
            curve.append({"value": val, "accuracy": round(acc, 2)})
        sensitivity[param_name] = curve

        # 打印最优值
        best = max(curve, key=lambda c: c["accuracy"])
        print(f"  {param_name}: 最优={best['value']} (acc={best['accuracy']:.1f}%)")

    out_path = os.path.join(OUTPUT_DIR, "sensitivity_analysis.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(sensitivity, f, ensure_ascii=False, indent=2)
    print(f"  结果已保存: {out_path}")


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("加载图片并提取关键点...")
    samples = load_images_with_landmarks()
    print(f"有效样本: {len(samples)}\n")

    best_params, best_acc, results = grid_search(samples)
    sensitivity_analysis(samples, best_params)

    # 默认参数对比
    default_thresholds = {
        "FINGER_EXTENDED_ANGLE": FINGER_EXTENDED_ANGLE,
        "THUMB_EXTENDED_ANGLE": THUMB_EXTENDED_ANGLE,
        "THUMB_EXTENDED_DIST": THUMB_EXTENDED_DIST,
        "PINCH_DIST_THRESHOLD": PINCH_DIST_THRESHOLD,
    }
    correct_def, total_def, _ = evaluate_with_thresholds(samples, default_thresholds)
    acc_def = correct_def / total_def * 100 if total_def > 0 else 0

    print(f"\n{'='*70}")
    print(f"默认参数准确率: {acc_def:.1f}% ({correct_def}/{total_def})")
    print(f"最优参数准确率: {best_acc:.1f}%")
    print(f"提升: {best_acc - acc_def:+.1f}%")


if __name__ == "__main__":
    main()
