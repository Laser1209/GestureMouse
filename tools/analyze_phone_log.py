# -*- coding: utf-8 -*-
"""Phase 1 冒烟测试日志分析"""
import json
import sys
from collections import Counter

path = sys.argv[1] if len(sys.argv) > 1 else "metrics/phase1_smoke/run_latest.jsonl"
with open(path, encoding="utf-8") as f:
    raw = f.read()
# 兼容换行丢失的情况：按 } { 分割
raw = raw.replace("}{", "}\n{").replace("} {", "}\n{")
lines = [l.strip() for l in raw.split("\n") if l.strip()]
objs = [json.loads(l) for l in lines if l]
n = len(objs)
if n == 0:
    print("EMPTY")
    sys.exit(1)
fi0 = objs[0]["frame_index"]
fi1 = objs[-1]["frame_index"]
print(f"frame_count={n}")
print(f"frame_index_range={fi0}-{fi1}")
lats = sorted([o["latency_ms"] for o in objs if o["latency_ms"] < 250])
ln = len(lats)
if ln > 0:
    p50 = lats[ln // 2]
    p95 = lats[int(ln * 0.95)]
    mean = sum(lats) / ln
    print(f"latency_P50={p50}ms P95={p95}ms mean={mean:.1f}ms min={lats[0]}ms max={lats[-1]}ms")
ts0, ts1 = objs[0]["ts"], objs[-1]["ts"]
dur = (ts1 - ts0) / 1000.0
if dur > 0:
    print(f"duration={dur:.1f}s fps={(n-1)/dur:.1f}")
present = sum(1 for o in objs if o["present"])
print(f"present_frames={present}/{n} ({present/max(n,1)*100:.1f}%)")
gestures = Counter(o["gesture"] for o in objs if o["present"] and o["gesture"])
print(f"gestures={dict(gestures)}")
custom = Counter(o.get("custom_gesture") for o in objs if o["present"] and o.get("custom_gesture"))
print(f"custom_gestures={dict(custom)}")
custom_labels = Counter(o.get("custom_gesture_label") for o in objs if o["present"] and o.get("custom_gesture_label"))
print(f"custom_labels={dict(custom_labels)}")
