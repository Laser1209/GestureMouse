#!/usr/bin/env python3
"""生成问题手势列表 (Phase 4)"""
import json
import os

REPORT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "metrics", "training_eval")

with open(os.path.join(REPORT_DIR, "evaluation_report.json"), encoding="utf-8") as f:
    report = json.load(f)

problems = report["problem_gestures"]

# 生成详细的 Markdown 问题列表
lines = [
    "# 问题手势列表",
    "",
    f"共 {len(problems)} 个手势类别存在识别问题",
    "",
    "| # | 手势类别 | 中文名称 | 样本数 | 正确 | 准确率 | 严重度 |",
    "|---|---------|---------|--------|------|--------|--------|",
]

severity = lambda acc: "🔴 严重" if acc == 0 else ("🟡 中等" if acc < 50 else "🟢 轻微")

for i, pg in enumerate(problems, 1):
    sev = severity(pg["accuracy"])
    lines.append(f"| {i} | {pg['gesture']} | {pg['cn_name']} | {pg['total']} | {pg['correct']} | {pg['accuracy']:.0f}% | {sev} |")

lines.append("")
lines.append("## 逐样本分析")
lines.append("")

for pg in problems:
    lines.append(f"### {pg['cn_name']} ({pg['gesture']})")
    lines.append(f"- 准确率: {pg['accuracy']:.0f}% ({pg['correct']}/{pg['total']})")
    lines.append("")
    for s in pg["failed_samples"]:
        lines.append(f"- **{s['file']}** → 预测为 `{s['predicted']}`")
    lines.append("")

# 根因分类
lines.append("## 根因分类")
lines.append("")

root_causes = {
    "thumb_pinch_distance": {
        "title": "拇指捏合距离超出阈值",
        "samples": ["食指与大拇指捏合.jpg"],
        "desc": "拇指与目标手指的 3D TIP 距离 > 0.40 阈值。MediaPipe 3D 坐标在特定角度下精度不足。",
    },
    "thumb_too_close": {
        "title": "拇指与非目标手指意外靠近",
        "samples": ["中指与大拇指捏合.jpg", "中指单根伸出手背展示.jpg", "食指与中指捏合手心展示.jpg", "食指单根伸出前倾.jpg"],
        "desc": "手背/侧面视角下拇指与非目标手指在 3D 空间中意外靠近，被拇指捏合检测误捕获。",
    },
    "finger_pinch_too_far": {
        "title": "非拇指指尖捏合距离过大",
        "samples": ["食指与中指捏合手心展示.jpg", "食指与无名指捏合手心展示.jpg"],
        "desc": "预期的非拇指指尖对 (食-中、食-无名) 在 MediaPipe 中 3D 距离 > 0.15，无法触发捏合检测。图片中手指可能未完全闭合。",
    },
    "thumb_direction_missed": {
        "title": "拇指方向检测失败",
        "samples": ["大拇指向右.jpg"],
        "desc": "拇指方向偏移量低于检测阈值 (0.08)，方向检测未触发。横向偏移在此手型下不明显。",
    },
    "thumb_extension_false": {
        "title": "拇指伸出误判",
        "samples": ["食指单根伸出垂直于地面.jpg", "食指单根伸出后倾.jpg"],
        "desc": "拇指角度在 149-165° 之间，略低于新阈值 155° 但仍可能被误判。食指在某些角度被识别为弯曲。",
    },
    "mediapipe_3d_error": {
        "title": "MediaPipe 3D 关键点漂移",
        "samples": ["大拇指和小拇指捏合.jpg", "食指与拇指捏合，手心正面展示.jpg"],
        "desc": "手部大角度旋转时 MediaPipe 3D z 坐标不准，导致 TIP 间的 3D 距离与实际不符。",
    },
}

for key, info in root_causes.items():
    lines.append(f"### {info['title']}")
    lines.append(f"- {info['desc']}")
    lines.append(f"- 涉及样本: {', '.join(info['samples'])}")
    lines.append("")

out_path = os.path.join(REPORT_DIR, "problem_gestures.md")
with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

print(f"问题手势列表已生成: {out_path}")
print(f"共 {len(problems)} 个问题类别, {len(root_causes)} 类根因")
