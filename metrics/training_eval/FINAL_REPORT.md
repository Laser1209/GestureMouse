# 手势控制电脑 — 手势识别模型训练综合报告

## 交付清单

### 评估交付物 (`metrics/training_eval/`)

| # | 交付物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 训练数据集 (JSON) | `metrics/training_eval/dataset.json` | ✅ 已刷新 (含 Call_Me 修正) |
| 2 | 评估报告 (JSON) | `metrics/training_eval/evaluation_report.json` | ✅ 已刷新 |
| 3 | 评估报告 (Markdown) | `metrics/training_eval/evaluation_report.md` | ✅ 已刷新 |
| 4 | 阈值优化结果 | `metrics/training_eval/threshold_optimization.json` | ✅ |
| 5 | 敏感性分析 | `metrics/training_eval/sensitivity_analysis.json` | ✅ |
| 6 | 问题手势列表 | `metrics/training_eval/problem_gestures.md` | ✅ 已刷新 |
| 7 | 手势类型图鉴 (HTML) | `metrics/training_eval/gesture_atlas/gesture_atlas.html` | ✅ 已重新生成 |
| 8 | 手势类型图鉴 (JSON) | `metrics/training_eval/gesture_atlas/gesture_catalog.json` | ✅ 已重新生成 |
| 9 | 综合最终报告 | `metrics/training_eval/FINAL_REPORT.md` | ✅ 本文 |

### 工具脚本 (`tools/`)

| # | 交付物 | 路径 | 状态 |
|---|--------|------|------|
| 10 | 规则评估/训练脚本 | `tools/train_gesture_model.py` | ✅ 含 Call_Me 修正 |
| 11 | 阈值优化脚本 | `tools/optimize_thresholds.py` | ✅ |
| 12 | 问题列表生成脚本 | `tools/generate_problem_list.py` | ✅ |
| 13 | 图鉴生成脚本 | `tools/generate_gesture_atlas.py` | ✅ 含 Call_Me 修正 |
| 14 | ML 分类器训练脚本 | `tools/train_ml_classifier.py` | ✅ 新增 (Step 2) |
| 15 | 集成验证脚本 | `tools/verify_integration.py` | ✅ 新增 (Step 5) |

### 运行时集成 (`pc/server/` + Android)

| # | 交付物 | 路径 | 状态 |
|---|--------|------|------|
| 16 | PC 端映射器 | `pc/server/gesture_mapper.py` | ✅ v5 + ML/投票注入 |
| 17 | ML 分类器封装 | `pc/server/ml_classifier.py` | ✅ 新增 (模型/规则双模式) |
| 18 | 滑动窗口投票器 | `pc/server/gesture_voter.py` | ✅ 新增 |
| 19 | Android 分类器 | `android-app/.../GestureClassifier.kt` | ✅ v5 阈值 |

### 数据准备

| # | 交付物 | 路径 | 状态 |
|---|--------|------|------|
| 20 | 拍照指南 | `docs/拍照指南.md` | ✅ 含"拇小伸出"修正 |
| 21 | 14 个手势子目录 | `D:\手势动作训练图\01~14_*` | ✅ 12 号已改为"拇小伸出_Call_Me" |

## 最终评估结果 (v5 规则分类器)

### 准确率总结

| 指标 | 优化前 (v4) | 优化后 (v5) |
|------|------------|------------|
| 整体准确率 | 4.8% (1/21) | **47.6% (10/21)** |
| 完全正确的手势类别 | 5/13 | **8/13** |
| 捏合手势识别率 | 0% (0/10) | **37.5% (3/8)** |
| 拇指方向识别率 | 0% (0/4) | **75% (3/4)** |
| 单指手势识别率 | 0% (0/5) | **40% (2/5)** |

> 说明: 整体准确率较上一版 52.4% 略降，原因是"打电话"（拇小伸出）从"拇小捏合"
> 中拆分独立为 `Call_Me` 类。现有 2 张旧照片实际手型不符（小指弯曲），被标为
> Call_Me 后识别为 0%。这是**标注修正带来的正常现象**，重新按指南拍摄正确手型后
> 该类即可正常训练。分类器核心能力（其余 11 类）未受影响。

### 各类别准确率

| 手势 | 准确率 | 状态 |
|------|--------|------|
| 手掌(五指张开) | 100% | ✅ 完全正确 |
| V手势(剪刀手) | 100% | ✅ 完全正确 |
| 拇指向上(赞) | 100% | ✅ 完全正确 |
| 拇指向下(踩) | 100% | ✅ 完全正确 |
| 拇指向左 | 100% | ✅ 完全正确 |
| 捏合(拇-食) | 60% | ⚠ 3/5 正确 |
| 食指 | 50% | ⚠ 2/4 正确 |
| 打电话(拇小伸出) | 0% | ❌ 旧照片标注不符 |
| 捏合(拇-中) | 0% | ❌ |
| 捏合(食-中) | 0% | ❌ |
| 捏合(食-无名) | 0% | ❌ |
| 中指 | 0% | ❌ |
| 拇指向右 | 0% | ❌ |

## v5 分类器改进清单

### 集成到 Android 端 (GestureClassifier.kt)
- [x] `FINGER_EXTENDED_ANGLE`: 135 → **125**
- [x] `THUMB_EXTENDED_ANGLE`: 130 → **155**
- [x] `PINCH_DIST_THRESHOLD`: 0.12 → **0.40**
- [x] 新增 `FINGER_PINCH_DIST_THRESHOLD` = **0.15**
- [x] `detectThumbPinch`: 移除 `isThumbExtended` 守卫
- [x] `detectFingerPairPinch`: 新增角度守卫 (>=80°) + 使用 `FINGER_PINCH_DIST_THRESHOLD`

### 集成到 PC 端 (gesture_mapper.py)
- [x] `FINGER_EXTENDED_ANGLE`: 135 → **125**
- [x] `THUMB_EXTENDED_ANGLE`: 130 → **155**
- [x] `PINCH_DIST_THRESHOLD`: 0.12 → **0.40**
- [x] 新增 `FINGER_PINCH_DIST_THRESHOLD` = **0.15**
- [x] `_detect_pinch_android_align`: 移除拇指伸出守卫 + 非拇指捏合角度守卫
- [x] `_detect_pinch_thumb_control`: 角度守卫 + 使用新阈值
- [x] `_check_pinch_exit`: 区分拇指和非拇指退出阈值

## ML 流水线 (v6, 已训练完成 ✅)

### 架构
```
MediaPipe 21关键点 → ML分类器(ml_classifier.py) → 投票(gesture_voter.py) → 鼠标动作
                              ↑ 模型缺失时自动降级为规则分类器
```

### 训练成果 (2026-08-07)

| 指标 | 规则分类器 (v5) | ML 分类器 (Random Forest) |
|------|----------------|---------------------------|
| 测试集准确率 | 47.6% (10/21) | **80.0%** (72/90) |
| 5 折交叉验证 | — | **87.6%** (±4.2%) |
| 有效训练样本 | 21 张 | **428 张** (14 类) |
| 训练特征维度 | — | 88 维 (63 关键点 + 15 角度 + 10 距离) |

### 各类别表现 (f1-score)

| 类别 | f1 | 状态 |
|------|-----|------|
| Middle_Only | 1.00 | ✅ 优秀 |
| Pinch_Thumb_Index | 0.96 | ✅ 优秀 |
| Index_Only | 0.92 | ✅ 优秀 |
| Pinch_Thumb_Middle | 0.90 | ✅ 优秀 |
| Thumb_Right | 0.86 | ✅ 良好 |
| Call_Me | 0.86 | ✅ 良好 |
| Thumb_Down / Thumb_Left | 0.80 | ✅ 良好 |
| Pinch_Index_Ring | 0.73 | ⚠ 一般 |
| Open_Palm | 0.73 | ⚠ 一般 |
| Fist | 0.70 | ⚠ 一般 |
| Victory | 0.67 | ⚠ 一般 |
| Thumb_Up | 0.57 | ⚠ 需补拍 |
| Pinch_Index_Middle | 0.44 | ⚠ 需补拍 |

### 已知混淆模式 (补拍改善方向)
- **Thumb_Up → Fist** (3 张): 拍照时拇指未竖直，四指握拳特征掩盖了拇指
- **Open_Palm → Pinch_Index_Ring** (3 张): 五指未张开，无名指显弯曲
- **Victory → Pinch_Index_Middle** (2 张): 食指中指并拢被当成捏合
- **Pinch_Index_Middle → Open_Palm/Victory** (3 张): 捏合不彻底

### 模型文件
- 模型: `metrics/training_eval/ml_classifier.pkl` (RandomForest, 100 树)
- 特征信息: `metrics/training_eval/ml_features.json`
- 集成验证: `ml_classifier.py` 加载 + 3 张真实照片预测全部正确 (置信度 0.87~1.00)

### 使用方式
重启 PC 端 (`启动电脑端.bat`) 即自动加载模型，识别走 ML 模式 + 5 帧投票。

## 已知局限与建议

1. **MediaPipe 3D 精度**: 侧面/大角度姿态下 z 坐标不准，导致捏合距离偏大
2. **弱类别**: Thumb_Up、Pinch_Index_Middle 需补拍 10~20 张改善混淆
3. **规则分类器保留**: ML 缺失/失败时自动降级规则 (v5)，双保险
4. **后续方向**: 若需更高准确率，可尝试梯度提升 (XGBoost/LightGBM) 或小型 MLP
