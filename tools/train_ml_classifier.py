#!/usr/bin/env python3
"""
ML 手势分类器训练脚本 (Step 2)

功能:
1. 扫描 D:\手势动作训练图 下所有子目录的图片
2. MediaPipe 提取 21 关键点，构建 88 维特征向量
3. 训练 Random Forest 分类器
4. 评估准确率 (整体 + 每类)，与规则分类器对比
5. 保存模型供后续加载

用法: python tools/train_ml_classifier.py
"""

import json
import math
import os
import pickle
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_tasks
from mediapipe.tasks.python import vision

from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score

# ── 路径 ────────────────────────────────────────────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(PROJECT_ROOT, "pc", "models", "gesture_recognizer.task")
TRAIN_DIR = r"D:\手势动作训练图"
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "metrics", "training_eval")
ML_MODEL_PATH = os.path.join(OUTPUT_DIR, "ml_classifier.pkl")
FEATURE_PATH = os.path.join(OUTPUT_DIR, "ml_features.json")

# ── 关键点索引 ──────────────────────────────────────────────────────────────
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

# ── 几何工具 ────────────────────────────────────────────────────────────────
def dist2d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])

def dist3d(a, b):
    return math.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2 + (a[2]-b[2])**2)

def angle_deg(a, b, c):
    v1x, v1y = a[0] - b[0], a[1] - b[1]
    v2x, v2y = c[0] - b[0], c[1] - b[1]
    dot = v1x * v2x + v1y * v2y
    m1 = math.hypot(v1x, v1y)
    m2 = math.hypot(v2x, v2y)
    if m1 < 1e-6 or m2 < 1e-6:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, dot / (m1 * m2)))))


def extract_features(lms):
    """
    从 21 个关键点提取 88 维特征向量。
    特征包含:
    - 63 维：21 个关键点的 (x, y, z)，以手腕为中心、掌宽归一化
    - 15 维：5 根手指的 MCP-PIP-DIP 角度（每指 3 个角）
    - 10 维：指尖对之间的归一化 3D 距离
    """
    if len(lms) != 21:
        return None

    palm_w = dist2d(lms[K_INDEX_MCP], lms[K_PINKY_MCP])
    if palm_w < 1e-6:
        return None

    wrist = lms[K_WRIST]

    features = []

    # 1) 21 个关键点归一化坐标 (以手腕为原点, 掌宽归一化)
    for p in lms:
        features.append((p[0] - wrist[0]) / palm_w)
        features.append((p[1] - wrist[1]) / palm_w)
        features.append((p[2] - wrist[2]) / palm_w)

    # 2) 15 个关节角度 — 每指 3 个 (MCP-PIP, PIP-DIP, 整体 MCP-DIP)
    for fname in ("thumb", "index", "middle", "ring", "pinky"):
        j = FINGER_JOINTS[fname]
        # MCP-PIP-DIP
        if fname == "thumb":
            ang1 = angle_deg(lms[j[0]], lms[j[1]], lms[j[2]])  # CMC-MCP-IP
        else:
            ang1 = angle_deg(lms[j[0]], lms[j[1]], lms[j[2]])  # MCP-PIP-DIP
            ang2 = angle_deg(lms[j[1]], lms[j[2]], lms[j[3]])  # PIP-DIP-TIP
            ang3 = angle_deg(lms[j[0]], lms[j[1]], lms[j[3]])  # MCP-PIP-TIP

        if fname == "thumb":
            features.extend([ang1, 0.0, 0.0])  # 拇指只有 1 个主角度
        else:
            features.extend([ang1, ang2, ang3])

    # 3) 10 个指尖对归一化距离 (拇指到四指 + 四指两两)
    tip_pairs = [
        (K_THUMB_TIP, K_INDEX_TIP),
        (K_THUMB_TIP, K_MIDDLE_TIP),
        (K_THUMB_TIP, K_RING_TIP),
        (K_THUMB_TIP, K_PINKY_TIP),
        (K_INDEX_TIP, K_MIDDLE_TIP),
        (K_INDEX_TIP, K_RING_TIP),
        (K_INDEX_TIP, K_PINKY_TIP),
        (K_MIDDLE_TIP, K_RING_TIP),
        (K_MIDDLE_TIP, K_PINKY_TIP),
        (K_RING_TIP, K_PINKY_TIP),
    ]
    for a, b in tip_pairs:
        features.append(dist3d(lms[a], lms[b]) / palm_w)

    return np.array(features, dtype=np.float32)


def safe_path(p):
    """MediaPipe 不支持中文路径"""
    try:
        p.encode("ascii")
        return p
    except UnicodeEncodeError:
        import shutil
        dst = os.path.join(os.environ.get("TEMP", "."), "gesturemouse_train_models", os.path.basename(p))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst):
            shutil.copy2(p, dst)
        return dst


def load_training_data():
    """
    扫描 D:\手势动作训练图 下所有子目录，
    每张图片 → MediaPipe 提取关键点 → 特征向量 + 标签
    """
    train_dir = Path(TRAIN_DIR)
    if not train_dir.exists():
        print(f"ERROR: 训练目录 {TRAIN_DIR} 不存在")
        sys.exit(1)

    # 从子目录名解析标签 (格式: "01_手掌_Open_Palm")
    subdirs = sorted([d for d in train_dir.iterdir() if d.is_dir()])

    # 已知的手势类别 (用于校验目录名解析结果)
    KNOWN_CLASSES = {
        "Open_Palm", "Fist", "Victory",
        "Index_Only", "Middle_Only",
        "Thumb_Up", "Thumb_Down", "Thumb_Right", "Thumb_Left",
        "Call_Me",
        "Pinch_Thumb_Index", "Pinch_Thumb_Middle", "Pinch_Index_Middle", "Pinch_Index_Ring",
    }

    # 初始化 MediaPipe
    base = mp_tasks.BaseOptions(model_asset_path=safe_path(MODEL_PATH))
    opts = vision.GestureRecognizerOptions(
        base_options=base, running_mode=vision.RunningMode.IMAGE,
        num_hands=1,
        min_hand_detection_confidence=0.3,
        min_hand_presence_confidence=0.3,
        min_tracking_confidence=0.3,
    )
    recognizer = vision.GestureRecognizer.create_from_options(opts)

    X, y, filenames = [], [], []
    stats = defaultdict(int)
    errors = []

    for subdir in subdirs:
        # 解析标签: 目录名末尾的英文标识符
        # "01_手掌_Open_Palm" → "Open_Palm" (不能 split("_") 取最后一段!)
        dirname = subdir.name
        m = re.search(r"[A-Za-z][A-Za-z_]*$", dirname)
        if m:
            class_name = m.group(0)
        else:
            class_name = dirname  # 兜底: 无英文标识符时用整个目录名

        if class_name not in KNOWN_CLASSES:
            print(f"  [警告] 目录 {dirname} 解析出未知类别 '{class_name}'，请检查目录名格式")

        images = list(subdir.glob("*.jpg")) + list(subdir.glob("*.png"))
        if not images:
            print(f"  [空] {dirname} — 还没有照片，跳过")
            continue

        print(f"  处理类别 [{class_name}]: {len(images)} 张 ...")
        ok = 0
        for i, img_path in enumerate(images, 1):
            try:
                # 读取图片
                with open(str(img_path), "rb") as f:
                    img_bytes = f.read()
                img_array = bytearray(img_bytes)
                img = cv2.imdecode(np.asarray(img_array, dtype=np.uint8), cv2.IMREAD_COLOR)
                if img is None:
                    errors.append(f"{img_path.name} (无法解码)")
                    continue

                # 缩小大图 (最长边 640) — MediaPipe 在该尺寸又快又准
                h, w = img.shape[:2]
                max_side = max(h, w)
                if max_side > 640:
                    scale = 640.0 / max_side
                    img = cv2.resize(img, (int(w * scale), int(h * scale)),
                                     interpolation=cv2.INTER_AREA)

                rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                result = recognizer.recognize(mp_img)

                if not result.hand_landmarks or len(result.hand_landmarks) == 0:
                    errors.append(f"{img_path.name} (未检测到手)")
                    continue

                lms = [(p.x, p.y, p.z) for p in result.hand_landmarks[0]]
                feat = extract_features(lms)
                if feat is None:
                    errors.append(f"{img_path.name} (特征提取失败)")
                    continue

                X.append(feat)
                y.append(class_name)
                filenames.append(str(img_path))
                stats[class_name] += 1
                ok += 1
            except Exception as e:
                errors.append(f"{img_path.name} (异常: {e})")
                continue

            # 进度提示 (每 10 张)
            if i % 10 == 0 or i == len(images):
                print(f"      [{i}/{len(images)}] 已成功 {ok} 张")

        print(f"  完成 [{class_name}]: 成功 {ok}/{len(images)}")

    X = np.array(X)
    y = np.array(y)
    return X, y, filenames, dict(stats), errors


def train_and_evaluate(X, y, filenames):
    """训练 Random Forest + 评估"""
    print(f"\n样本分布:")
    for cls, cnt in sorted(Counter(y).items()):
        print(f"  {cls}: {cnt} 张")

    # 按类别分层拆分 80/20
    unique_classes = np.unique(y)
    X_train, X_test, y_train, y_test, f_train, f_test = [], [], [], [], [], []

    for cls in unique_classes:
        mask = y == cls
        X_cls = X[mask]
        y_cls = y[mask]
        f_cls = [filenames[i] for i, m in enumerate(mask) if m]

        if len(X_cls) < 2:
            # 样本太少，全部放入训练集
            X_train.extend(X_cls)
            y_train.extend(y_cls)
        else:
            split_idx = max(1, int(len(X_cls) * 0.8))
            X_train.extend(X_cls[:split_idx])
            y_train.extend(y_cls[:split_idx])
            X_test.extend(X_cls[split_idx:])
            y_test.extend(y_cls[split_idx:])
            f_test.extend(f_cls[split_idx:])

    X_train = np.array(X_train)
    y_train = np.array(y_train)
    X_test = np.array(X_test)
    y_test = np.array(y_test)

    if len(X_test) == 0:
        print("\nWARNING: 测试集为空（每类样本太少），无法评估")
        return None

    # 训练
    print(f"\n训练集: {len(X_train)} 张, 测试集: {len(X_test)} 张")
    clf = RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1)
    clf.fit(X_train, y_train)

    # 评估
    y_pred = clf.predict(X_test)
    acc = accuracy_score(y_test, y_pred) * 100

    print(f"\n整体准确率: {acc:.1f}%")

    # 分类报告
    print("\n每类评估:")
    report = classification_report(y_test, y_pred, zero_division=0)
    print(report)

    # 混淆矩阵
    cm = confusion_matrix(y_test, y_pred)
    classes = sorted(set(y_test))

    # 打印错误
    print("错误分类样本:")
    for i in range(len(y_test)):
        if y_test[i] != y_pred[i]:
            print(f"  {f_test[i]}: 真实={y_test[i]} 预测={y_pred[i]}")

    # 交叉验证
    print("\n5 折交叉验证:")
    cv_scores = cross_val_score(clf, X, y, cv=min(5, min(Counter(y).values())))
    print(f"  各折: {[round(s*100,1) for s in cv_scores]}")
    print(f"  平均: {np.mean(cv_scores)*100:.1f}% (+/- {np.std(cv_scores)*100:.1f}%)")

    return clf, acc, report, cm


def compare_with_rules(clf, X, y):
    """与规则分类器对比"""
    sys.path.insert(0, os.path.join(PROJECT_ROOT, "tools"))
    from train_gesture_model import classify_fingers, classify_gesture

    print("\n--- 与规则分类器对比 ---")

    correct_ml = 0
    correct_rule = 0
    total = len(y)

    for i in range(total):
        # ML 预测
        ml_pred = clf.predict(X[i:i+1])[0]

        # 规则预测
        # 需要从特征反推 landmarks (近似)
        feat = X[i]
        palm_w = 1.0 / (abs(feat[3]) + abs(feat[6]) + 1e-6)  # 近似掌宽
        lms_approx = []
        for j in range(21):
            lms_approx.append((feat[j*3], feat[j*3+1], feat[j*3+2]))
        fs = classify_fingers(lms_approx)
        rule_pred = classify_gesture(fs, lms_approx)

        if ml_pred == y[i]:
            correct_ml += 1
        if rule_pred == y[i]:
            correct_rule += 1

    print(f"  ML 分类器: {correct_ml}/{total} = {correct_ml/total*100:.1f}%")
    print(f"  规则分类器: {correct_rule}/{total} = {correct_rule/total*100:.1f}%")


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("=" * 70)
    print("ML 手势分类器训练")
    print("=" * 70)

    # 加载数据
    print("\n[1/3] 加载训练数据...")
    X, y, filenames, stats, errors = load_training_data()

    if len(X) == 0:
        print("\nERROR: 没有加载到任何有效样本！")
        print("请确认:")
        print(f"  1. 图片已放入 {TRAIN_DIR} 下的子目录中")
        print(f"  2. 每个子目录至少有 1 张 .jpg 或 .png 图片")
        if errors:
            print(f"\n  详细错误 ({len(errors)}):")
            for e in errors[:20]:
                print(f"    - {e}")
        sys.exit(1)

    print(f"  有效样本: {len(X)} 张")

    if errors:
        print(f"  跳过 ({len(errors)} 张无法处理, 见上方)")

    # 训练
    print("\n[2/3] 训练 Random Forest 分类器...")
    result = train_and_evaluate(X, y, filenames)
    if result is None:
        sys.exit(1)
    clf, acc, report, cm = result

    # 保存模型
    print(f"\n[3/3] 保存模型...")
    with open(ML_MODEL_PATH, "wb") as f:
        pickle.dump({
            "model": clf,
            "classes": sorted(set(y)),
            "feature_dim": X.shape[1],
            "accuracy": acc,
        }, f)
    print(f"  模型: {ML_MODEL_PATH}")

    # 保存特征数据（供后续分析）
    feature_data = {
        "n_samples": len(X),
        "n_features": X.shape[1],
        "classes": sorted(set(y)),
        "class_distribution": stats,
        "errors": errors,
    }
    with open(FEATURE_PATH, "w", encoding="utf-8") as f:
        json.dump(feature_data, f, ensure_ascii=False, indent=2)
    print(f"  特征信息: {FEATURE_PATH}")

    print("\n训练完成！")


if __name__ == "__main__":
    main()
