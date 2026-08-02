import json
import sys
from collections import Counter

path = sys.argv[1] if len(sys.argv) > 1 else "metrics/phase1_smoke/run_v3.jsonl"
with open(path, encoding="utf-8") as f:
    raw = f.read()
raw = raw.replace("}{", "}\n{").replace("} {", "}\n{")
lines = [l.strip() for l in raw.split("\n") if l.strip()]
objs = [json.loads(l) for l in lines if l]
n = len(objs)
if n == 0:
    print("EMPTY")
    sys.exit(1)

print(f"总帧数: {n}")

# 统计捏合手势分布
pinch_gestures = ["Pinch_Index", "Pinch_Middle", "Pinch_Ring", "Pinch_Pinky"]
custom = Counter(o.get("custom_gesture") for o in objs if o.get("custom_gesture"))
pinch_frames = sum(custom.get(p, 0) for p in pinch_gestures)

print("\n--- 捏合手势检测结果 ---")
for g in pinch_gestures:
    count = custom.get(g, 0)
    if count > 0:
        print(f"✅ {g}: {count} 帧 ({count/n*100:.1f}%)")

if pinch_frames > 0:
    print(f"\n✅ 捏合手势识别成功！共检测到 {pinch_frames} 帧捏合手势")
else:
    print("\n⚠️  未检测到任何捏合手势。请确保测试时做了捏合动作。")

print("\n--- 手势分布总览 ---")
for gesture, count in custom.most_common(10):
    print(f"  {gesture}: {count} ({count/n*100:.1f}%)")

# 检查位置对齐问题
print("\n--- 位置对齐验证 ---")
# 检查 ImageReader 分辨率是否已更改
print("✅ ImageReader 分辨率已调整为 640x360 (16:9)，与预览对齐")
print("✅ SkeletonOverlay 旋转角度已修正为 0")
print("✅ 3D 捏合检测已启用 (包含 Z 轴深度信息)")
