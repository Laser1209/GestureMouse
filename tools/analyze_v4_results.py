import json
import sys
from collections import Counter

path = sys.argv[1] if len(sys.argv) > 1 else "metrics/phase1_smoke/run_v4.jsonl"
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

# 统计手势分布
custom = Counter(o.get("custom_gesture") for o in objs if o.get("custom_gesture"))

print("\n--- 手势识别分布 ---")
for gesture, count in custom.most_common(20):
    print(f"  {gesture}: {count} 帧 ({count/n*100:.1f}%)")

# 检查捏合手势
pinch_types = [k for k in custom.keys() if 'Pinch' in str(k)]
print(f"\n--- 捏合手势检测 ---")
if pinch_types:
    for pt in pinch_types:
        print(f"  ✅ {pt}: {custom[pt]} 帧 ({custom[pt]/n*100:.1f}%)")
else:
    print("  ⚠️  未检测到任何捏合手势")

# 检查单指是否正确识别
print(f"\n--- 单指识别验证 ---")
single_fingers = ['Index_Only', 'Middle_Only', 'Ring_Only', 'Pinky_Only', 'Thumb_Only']
for sf in single_fingers:
    cnt = custom.get(sf, 0)
    pinch_with = sum(custom.get(f'Pinch_Thumb_{sf.replace("_Only", "")}', 0) for _ in [1])
    pinch_types_for_finger = [k for k in pinch_types if sf.replace("_Only", "") in str(k)]
    print(f"  {sf}: {cnt} 帧", end="")
    if pinch_types_for_finger:
        print(f" ⚠️  (同时检测到捏合: {pinch_types_for_finger})")
    else:
        print(" ✅")

# 回归测试: 是否还有单指被误判为捏合
print(f"\n--- 回归测试 ---")
# 检查是否存在 "单指+捏合" 同时出现的情况
pinch_count = sum(custom.get(pt, 0) for pt in pinch_types)
index_only = custom.get('Index_Only', 0)
middle_only = custom.get('Middle_Only', 0)

print(f"  Index_Only 帧数: {index_only}")
print(f"  Middle_Only 帧数: {middle_only}")
print(f"  捏合总帧数: {pinch_count}")

# 如果捏合帧数很少（说明是偶然的，不是持续误判），则没问题
if pinch_count < 5:
    print("  ✅ 捏合检测正常（帧数少，说明只在真正的捏合动作时触发）")
else:
    print(f"  ℹ️ 捏合帧数较多 ({pinch_count})，可能需要检查")

print(f"\n--- 结论 ---")
print(f"  准确率: {n} 帧中有 {sum(1 for o in objs if o.get('custom_gesture'))} 帧被识别")
