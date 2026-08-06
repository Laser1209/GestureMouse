#!/usr/bin/env python3
"""
手势类型图鉴生成器 (Phase 5)
生成包含所有手势类型的 HTML 图鉴 + JSON 结构化数据
"""

import json
import os
import shutil
from pathlib import Path

TRAIN_DIR = r"D:\手势动作训练图"
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "metrics", "training_eval", "gesture_atlas")
REPORT_PATH = os.path.join(os.path.dirname(OUTPUT_DIR), "evaluation_report.json")

# 所有手势类型定义 (来源: GestureClassifier.kt GESTURE_LABELS + 训练数据)
GESTURE_CATALOG = [
    # === 基础手势 ===
    {
        "id": "Open_Palm",
        "cn_name": "手掌(五指张开)",
        "en_name": "Open Palm",
        "category": "基础手势",
        "description": "所有五根手指全部伸直张开。掌心通常朝向摄像头。",
        "trigger_action": "忽略/释放所有按键",
        "detection_criteria": "五指角度均 > 125° (FINGER_EXTENDED_ANGLE)",
        "mp_gesture": "Open_Palm",
        "training_samples": ["五根手指.jpg"],
    },
    {
        "id": "Fist",
        "cn_name": "握拳",
        "en_name": "Fist / Closed Fist",
        "category": "基础手势",
        "description": "四指（食指/中指/无名指/小指）全部卷曲握紧。拇指可能卷曲或伸出。",
        "trigger_action": "双击",
        "detection_criteria": "四指角度均 <= 125°",
        "mp_gesture": "Closed_Fist",
        "training_samples": [],
    },
    {
        "id": "Victory",
        "cn_name": "V手势(剪刀手)",
        "en_name": "Victory / Peace Sign",
        "category": "基础手势",
        "description": "食指和中指同时伸直分开，其余手指卷曲。",
        "trigger_action": "右键点击",
        "detection_criteria": "食指和中指角度 > 125°，其他三指 <= 125°",
        "mp_gesture": "Victory",
        "training_samples": ["食指与中指伸出剪刀手.jpg"],
    },

    # === 单指手势 ===
    {
        "id": "Index_Only",
        "cn_name": "食指",
        "en_name": "Index Finger Only",
        "category": "单指手势",
        "description": "仅伸出食指指向目标，其余手指卷曲。拇指可能自然伸展。",
        "trigger_action": "光标移动",
        "detection_criteria": "食指角度 > 125°，中/无名/小指 <= 125°，拇指需通过方向区分",
        "mp_gesture": "Pointing_Up",
        "training_samples": [
            "食指单根伸出前倾.jpg", "食指单根伸出后倾.jpg",
            "食指单根伸出向上.jpg", "食指单根伸出垂直于地面.jpg",
        ],
    },
    {
        "id": "Middle_Only",
        "cn_name": "中指",
        "en_name": "Middle Finger Only",
        "category": "单指手势",
        "description": "仅伸出中指，其余手指卷曲。常见于手背展示。",
        "trigger_action": "自定义",
        "detection_criteria": "中指角度 > 125°，其他四指 <= 125°",
        "mp_gesture": "Closed_Fist",
        "training_samples": ["中指单根伸出手背展示.jpg"],
    },
    {
        "id": "Ring_Only",
        "cn_name": "无名指",
        "en_name": "Ring Finger Only",
        "category": "单指手势",
        "description": "仅伸出无名指，其余手指卷曲。较难独立做出。",
        "trigger_action": "自定义",
        "detection_criteria": "无名指角度 > 125°，其他四指 <= 125°",
        "training_samples": [],
    },
    {
        "id": "Pinky_Only",
        "cn_name": "小指",
        "en_name": "Pinky Finger Only",
        "category": "单指手势",
        "description": "仅伸出小指，其余手指卷曲。",
        "trigger_action": "自定义",
        "detection_criteria": "小指角度 > 125°，其他四指 <= 125°",
        "training_samples": [],
    },
    {
        "id": "Thumb_Only",
        "cn_name": "拇指",
        "en_name": "Thumb Only",
        "category": "单指手势",
        "description": "仅拇指独立伸出，四指卷曲。可通过方向检测区分上/下/左/右。",
        "trigger_action": "自定义",
        "detection_criteria": "拇指角度 > 155° 且远离食指根 (>0.35)，四指角度 <= 125°",
        "training_samples": [],
    },

    # === 拇指方向手势 ===
    {
        "id": "Thumb_Up",
        "cn_name": "拇指向上(赞)",
        "en_name": "Thumbs Up",
        "category": "拇指方向",
        "description": "拇指向上伸出，其余四指握拳。拇指尖位于手腕上方。",
        "trigger_action": "向上滚动",
        "detection_criteria": "拇指角度 > 155°，拇指尖 y < 手腕 y - 0.03",
        "mp_gesture": "Thumb_Up",
        "training_samples": ["大拇指向上单个伸出.jpg"],
    },
    {
        "id": "Thumb_Down",
        "cn_name": "拇指向下(踩)",
        "en_name": "Thumbs Down",
        "category": "拇指方向",
        "description": "拇指向下伸出，其余四指握拳。拇指尖位于手腕下方。",
        "trigger_action": "向下滚动",
        "detection_criteria": "拇指角度 > 155°，拇指尖 y > 手腕 y + 0.02",
        "mp_gesture": "Thumb_Down",
        "training_samples": ["大拇指向下.jpg"],
    },
    {
        "id": "Thumb_Right",
        "cn_name": "拇指向右",
        "en_name": "Thumb Right",
        "category": "拇指方向",
        "description": "拇指向右水平伸出，其余四指握拳。",
        "trigger_action": "向右滚动",
        "detection_criteria": "拇指角度 > 155°，|dx| > |dy| 且 dx > 0",
        "training_samples": ["大拇指向右.jpg"],
    },
    {
        "id": "Thumb_Left",
        "cn_name": "拇指向左",
        "en_name": "Thumb Left",
        "category": "拇指方向",
        "description": "拇指向左水平伸出，其余四指握拳。",
        "trigger_action": "向左滚动",
        "detection_criteria": "拇指角度 > 155°，|dx| > |dy| 且 dx < 0",
        "training_samples": ["大拇指向左.jpg"],
    },

    # === 捏合手势 ===
    {
        "id": "Pinch_Thumb_Index",
        "cn_name": "捏合(拇-食)",
        "en_name": "Thumb-Index Pinch",
        "category": "捏合手势",
        "description": "拇指与食指指尖捏合在一起，形成环状。其余三指可伸开或卷曲。OK 手势的变体。",
        "trigger_action": "左键点击/拖拽",
        "detection_criteria": "拇指-食指 3D 归一化距离 < 0.40",
        "mp_gesture": "Closed_Fist",
        "training_samples": [
            "食指与大拇指捏合.jpg",
            "食指与拇指捏合 手背展示.jpg",
            "食指与拇指捏合，其余手指伸开，OK手势手心展示.jpg",
            "食指与拇指捏合，手心展示.jpg",
            "食指与拇指捏合，手心正面展示.jpg",
        ],
    },
    {
        "id": "Pinch_Thumb_Middle",
        "cn_name": "捏合(拇-中)",
        "en_name": "Thumb-Middle Pinch",
        "category": "捏合手势",
        "description": "拇指与中指指尖捏合。",
        "trigger_action": "自定义",
        "detection_criteria": "拇指-中指 3D 归一化距离 < 0.40",
        "training_samples": ["中指与大拇指捏合.jpg"],
    },
    {
        "id": "Pinch_Thumb_Ring",
        "cn_name": "捏合(拇-无名)",
        "en_name": "Thumb-Ring Pinch",
        "category": "捏合手势",
        "description": "拇指与无名指指尖捏合。",
        "trigger_action": "自定义",
        "detection_criteria": "拇指-无名指 3D 归一化距离 < 0.40",
        "training_samples": [],
    },
    {
        "id": "Pinch_Thumb_Pinky",
        "cn_name": "捏合(拇-小)",
        "en_name": "Thumb-Pinky Pinch",
        "category": "捏合手势",
        "description": "拇指与小指指尖真正捏合在一起（指尖相触）。注意：这与'打电话'手势不同——打电话是拇指和小指张开伸出。",
        "trigger_action": "自定义",
        "detection_criteria": "拇指-小指 3D 归一化距离 < 0.40",
        "mp_gesture": "Closed_Fist",
        "training_samples": [],
    },
    {
        "id": "Pinch_Index_Middle",
        "cn_name": "捏合(食-中)",
        "en_name": "Index-Middle Pinch",
        "category": "捏合手势",
        "description": "食指与中指指尖捏合。",
        "trigger_action": "右键点击",
        "detection_criteria": "食指-中指 3D 归一化距离 < 0.15, 至少一根手指角度 > 80°",
        "training_samples": ["食指与中指捏合手心展示.jpg"],
    },
    {
        "id": "Pinch_Index_Ring",
        "cn_name": "捏合(食-无名)",
        "en_name": "Index-Ring Pinch",
        "category": "捏合手势",
        "description": "食指与无名指指尖捏合。",
        "trigger_action": "自定义",
        "detection_criteria": "食指-无名指 3D 归一化距离 < 0.15, 至少一根手指角度 > 80°",
        "training_samples": ["食指与无名指捏合手心展示.jpg"],
    },

    # === 双指组合 (非捏合) ===
    {
        "id": "Pinch_Open",
        "cn_name": "拇食指(双伸)",
        "en_name": "Thumb + Index Extended",
        "category": "双指组合",
        "description": "拇指和食指同时伸出但未捏合，其余手指卷曲。",
        "trigger_action": "自定义",
        "detection_criteria": "拇指和食指角度均 > 阈值，两者不靠近(>0.40)",
        "training_samples": [],
    },
    {
        "id": "Call_Me",
        "cn_name": "打电话(拇小伸出)",
        "en_name": "Call Me (Thumb + Pinky)",
        "category": "双指组合",
        "description": "拇指和小指张开伸出，中间三指弯下——像打电话的手势。注意：不是捏合，是伸出。",
        "trigger_action": "自定义",
        "detection_criteria": "拇指和小指角度 > 阈值，食/中/无名 <= 阈值",
        "training_samples": ["大拇指和小拇指捏合.jpg", "大拇指和小拇指捏合 正面.jpg"],
    },
    {
        "id": "Rock",
        "cn_name": "摇滚(食小伸)",
        "en_name": "Rock On (Index + Pinky)",
        "category": "双指组合",
        "description": "食指和小指伸出，中/无名指卷曲被拇指按住。",
        "trigger_action": "自定义",
        "detection_criteria": "食指和小指角度 > 阈值，中/无名 <= 阈值",
        "mp_gesture": "ILoveYou",
        "training_samples": [],
    },
]

# 复制训练图片到图鉴目录
os.makedirs(os.path.join(OUTPUT_DIR, "images"), exist_ok=True)

# 更新 training_samples 路径
for g in GESTURE_CATALOG:
    image_rel_paths = []
    for sample in g["training_samples"]:
        src = os.path.join(TRAIN_DIR, sample)
        if os.path.exists(src):
            dst = os.path.join(OUTPUT_DIR, "images", sample)
            if not os.path.exists(dst):
                shutil.copy2(src, dst)
            image_rel_paths.append(f"images/{sample}")
    g["image_paths"] = image_rel_paths

# --- 生成 JSON ---
json_path = os.path.join(OUTPUT_DIR, "gesture_catalog.json")
with open(json_path, "w", encoding="utf-8") as f:
    json.dump(GESTURE_CATALOG, f, ensure_ascii=False, indent=2)
print(f"JSON 图鉴: {json_path}")

# --- 生成 HTML ---
html_parts = []
html_parts.append("""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>手势控制 — 完整手势类型图鉴</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: 'Microsoft YaHei', 'Segoe UI', sans-serif; background: #0f1923; color: #e0e0e0; padding: 20px; }}
  h1 {{ text-align: center; color: #00bcd4; margin-bottom: 30px; font-size: 2em; }}
  .summary {{ text-align: center; color: #888; margin-bottom: 40px; }}
  .category {{ margin-bottom: 40px; }}
  .category h2 {{ color: #ff9800; border-bottom: 2px solid #333; padding-bottom: 8px; margin-bottom: 20px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(380px, 1fr)); gap: 20px; }}
  .card {{ background: #1a2733; border-radius: 12px; overflow: hidden; border: 1px solid #2a3a4a; transition: transform .2s; }}
  .card:hover {{ transform: translateY(-4px); border-color: #00bcd4; }}
  .card-header {{ background: #1e3044; padding: 15px; display: flex; justify-content: space-between; align-items: center; }}
  .card-header h3 {{ color: #fff; font-size: 1.1em; }}
  .card-header .en {{ color: #78909c; font-size: 0.8em; }}
  .card-body {{ padding: 15px; }}
  .card-body .desc {{ color: #b0bec5; margin-bottom: 10px; line-height: 1.6; }}
  .card-body .info {{ font-size: 0.85em; color: #78909c; }}
  .card-body .info span {{ display: block; margin: 3px 0; }}
  .card-body .info .label {{ color: #4fc3f7; }}
  .card-images {{ display: flex; flex-wrap: wrap; gap: 8px; padding: 10px 15px; background: #111d29; }}
  .card-images img {{ max-width: 160px; max-height: 120px; border-radius: 6px; border: 1px solid #333; }}
  .no-image {{ color: #546e7a; font-style: italic; padding: 10px 15px; background: #111d29; font-size: 0.85em; }}
  .tag {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 0.75em; margin-left: 8px; }}
  .tag-pinch {{ background: #e91e6333; color: #f48fb1; }}
  .tag-base {{ background: #4caf5033; color: #a5d6a7; }}
  .tag-single {{ background: #2196f333; color: #90caf9; }}
  .tag-dir {{ background: #ff980033; color: #ffcc80; }}
  .tag-double {{ background: #9c27b033; color: #ce93d8; }}
  .accuracy {{ font-size: 0.8em; padding: 2px 6px; border-radius: 4px; }}
  .acc-good {{ background: #4caf5044; color: #81c784; }}
  .acc-mid {{ background: #ff980044; color: #ffb74d; }}
  .acc-bad {{ background: #f4433644; color: #ef9a9a; }}
</style>
</head>
<body>
<h1>手势控制 — 完整手势类型图鉴</h1>
<p class="summary">共 {} 种手势类型 | 基于 MediaPipe 21 关键点 + 规则分类器 v5</p>
""".format(len(GESTURE_CATALOG)))

# 加载准确率数据
try:
    with open(REPORT_PATH, encoding="utf-8") as f:
        eval_data = json.load(f)
    per_class = eval_data.get("per_class", {})
except:
    per_class = {}

# 按类别分组
categories = {}
for g in GESTURE_CATALOG:
    cat = g["category"]
    if cat not in categories:
        categories[cat] = []
    categories[cat].append(g)

cat_tags = {
    "基础手势": "tag-base",
    "单指手势": "tag-single",
    "拇指方向": "tag-dir",
    "捏合手势": "tag-pinch",
    "双指组合": "tag-double",
}

for cat_name, gestures in categories.items():
    tag_cls = cat_tags.get(cat_name, "")
    html_parts.append(f'<div class="category"><h2>{cat_name}</h2><div class="grid">')

    for g in gestures:
        # 准确率标签
        acc_info = per_class.get(g["id"], {})
        if acc_info and acc_info.get("total", 0) > 0:
            acc_val = acc_info["accuracy"]
            if acc_val >= 80:
                acc_html = f'<span class="accuracy acc-good">准确率 {acc_val:.0f}%</span>'
            elif acc_val >= 40:
                acc_html = f'<span class="accuracy acc-mid">准确率 {acc_val:.0f}%</span>'
            else:
                acc_html = f'<span class="accuracy acc-bad">准确率 {acc_val:.0f}%</span>'
        else:
            acc_html = ""

        # 图片
        if g["image_paths"]:
            imgs = "".join(f'<img src="{p}" alt="样本" loading="lazy">' for p in g["image_paths"])
            img_html = f'<div class="card-images">{imgs}</div>'
        else:
            img_html = '<div class="no-image">暂无训练样本</div>'

        html_parts.append(f"""
<div class="card">
  <div class="card-header">
    <div>
      <h3>{g["cn_name"]} <span class="tag {tag_cls}">{cat_name}</span></h3>
      <div class="en">{g["en_name"]} / {g["id"]}</div>
    </div>
    {acc_html}
  </div>
  <div class="card-body">
    <div class="desc">{g["description"]}</div>
    <div class="info">
      <span><span class="label">触发动作:</span> {g["trigger_action"]}</span>
      <span><span class="label">判定条件:</span> {g["detection_criteria"]}</span>
      <span><span class="label">MediaPipe内置:</span> {g.get("mp_gesture", "—")}</span>
    </div>
  </div>
  {img_html}
</div>""")

    html_parts.append("</div></div>")

html_parts.append("</body></html>")

html_path = os.path.join(OUTPUT_DIR, "gesture_atlas.html")
with open(html_path, "w", encoding="utf-8") as f:
    f.write("\n".join(html_parts))
print(f"HTML 图鉴: {html_path}")
print(f"共 {len(GESTURE_CATALOG)} 种手势, {len(categories)} 个类别")
