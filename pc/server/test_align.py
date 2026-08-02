# -*- coding: utf-8 -*-
"""对齐验证测试: 验证 PC 端 gesture_mapper 的手指判定与捏合检测与 Android 一致

用法: python pc/server/test_align.py
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gesture_mapper import GestureMapper

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONFIG = os.path.join(ROOT, "config", "gesture_map.json")

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def make_finger(mcp, angle_deg, seg_len=0.04):
    """构造 PIP, DIP, TIP, 使 MCP-PIP-DIP 夹角为 angle_deg

    MCP-PIP 固定向上; PIP-DIP 从向上旋转 (180-angle_deg) 度
    angle_deg=180: 伸直(PIP-DIP 向上)
    angle_deg=110: 半弯曲(PIP-DIP 偏右上)
    angle_deg=60:  全弯曲(PIP-DIP 偏右)
    """
    pip = (mcp[0], mcp[1] - seg_len, 0.0)
    theta = math.radians(180.0 - angle_deg)
    dx = seg_len * math.sin(theta)
    dy = -seg_len * math.cos(theta)
    dip = (pip[0] + dx, pip[1] + dy, 0.0)
    tip = (dip[0] + dx, dip[1] + dy, 0.0)
    return pip, dip, tip


def make_thumb(cmc, angle_deg, seg_len=0.04):
    """构造拇指 2(MCP), 3(IP), 4(TIP), 使 1-2-3 夹角为 angle_deg

    1→2 方向向右; 2→3 从向右旋转 (180-angle_deg) 度
    angle_deg=180: 伸直(2→3 向右, 与 1→2 同向)
    angle_deg=100: 半弯曲(2→3 偏下)
    """
    mcp = (cmc[0] + seg_len, cmc[1], 0.0)
    theta = math.radians(180.0 - angle_deg)
    dx = seg_len * math.cos(theta)
    dy = seg_len * math.sin(theta)
    ip = (mcp[0] + dx, mcp[1] + dy, 0.0)
    tip = (ip[0] + dx, ip[1] + dy, 0.0)
    return mcp, ip, tip


def make_hand(index_angle=180, middle_angle=60, ring_angle=60, pinky_angle=60,
              thumb_angle=180, thumb_tip_override=None):
    """构造 21 关键点

    *_angle: MCP-PIP-DIP 夹角 (180=伸直, 110=半弯曲, 60=全弯曲)
    thumb_angle: 拇指 1-2-3 夹角 (180=伸直)
    thumb_tip_override: 自定义拇指尖位置
    """
    lms = [(0.0, 0.0, 0.0)] * 21
    # 腕
    lms[0] = (0.5, 0.7, 0.0)
    # 掌根
    lms[5] = (0.55, 0.55, 0.0)   # 食指根
    lms[9] = (0.50, 0.54, 0.0)   # 中指根
    lms[13] = (0.45, 0.55, 0.0)  # 无名指根
    lms[17] = (0.40, 0.57, 0.0)  # 小指根

    # 四指
    for name, root_idx, ang in [("index", 5, index_angle),
                                 ("middle", 9, middle_angle),
                                 ("ring", 13, ring_angle),
                                 ("pinky", 17, pinky_angle)]:
        pip, dip, tip = make_finger(lms[root_idx], ang)
        lms[root_idx + 1] = pip
        lms[root_idx + 2] = dip
        lms[root_idx + 3] = tip

    # 拇指 1,2,3,4 (CMC 在食指根右侧)
    lms[1] = (0.62, 0.53, 0.0)
    mcp, ip, tip = make_thumb(lms[1], thumb_angle)
    lms[2] = mcp
    lms[3] = ip
    lms[4] = thumb_tip_override if thumb_tip_override else tip

    return lms


def main():
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    m = GestureMapper(cfg, (1707, 960), (1280, 720))

    print("=== 测试1: 食指单独伸出 (拇指独立伸出) ===")
    lms = make_hand(index_angle=180, thumb_angle=180)
    states = m._finger_states(lms)
    angles = m._finger_angles(lms)
    print(f"  states: {states}")
    angles_fmt = {k: f"{v:.1f}" for k, v in angles.items()}
    print(f"  angles: {angles_fmt}")
    check("食指伸直 index=True", states.get("index") == True, f"angle={angles['index']:.1f}")
    check("拇指独立伸出 thumb=True", states.get("thumb") == True, f"thumb={states.get('thumb')}")
    pinch, area = m._detect_pinch(lms, states)
    check("拇指独立伸出时不触发捏合", pinch is None, f"pinch={pinch}")

    print("\n=== 测试2: 拇指-食指捏合 (半弯曲+近距离) ===")
    # 食指半弯曲(110°), 拇指弯曲(angle<130)且指尖靠近食指尖
    lms = make_hand(index_angle=110, thumb_angle=100)
    # 拇指尖靠近食指尖
    lms[8] = (0.60, 0.50, 0.0)  # 食指尖
    lms[4] = (0.61, 0.50, 0.0)  # 拇指尖(极近)
    states = m._finger_states(lms)
    angles = m._finger_angles(lms)
    print(f"  states: {states}")
    print(f"  index_angle={angles['index']:.1f} thumb={states.get('thumb')}")
    check("拇指弯曲 thumb=False", states.get("thumb") == False)
    check("食指半弯曲候选(90-130)", m._is_pinch_candidate(angles["index"]), f"angle={angles['index']:.1f}")
    pinch, area = m._detect_pinch(lms, states)
    check("拇指-食指捏合 → left", pinch == "left", f"pinch={pinch} area={area:.2f}")

    print("\n=== 测试3: 食指-中指捏合 (半弯曲+近距离) ===")
    lms = make_hand(index_angle=110, middle_angle=110, thumb_angle=100)
    lms[8] = (0.60, 0.50, 0.0)   # 食指尖
    lms[12] = (0.605, 0.50, 0.0) # 中指尖(靠近食指尖)
    lms[4] = (0.70, 0.45, 0.0)   # 拇指远离
    states = m._finger_states(lms)
    angles = m._finger_angles(lms)
    print(f"  states: {states}")
    print(f"  index_angle={angles['index']:.1f} middle_angle={angles['middle']:.1f}")
    check("食指半弯曲候选", m._is_pinch_candidate(angles["index"]), f"angle={angles['index']:.1f}")
    check("中指半弯曲候选", m._is_pinch_candidate(angles["middle"]), f"angle={angles['middle']:.1f}")
    pinch, area = m._detect_pinch(lms, states)
    check("食指-中指捏合 → right", pinch == "right", f"pinch={pinch} area={area:.2f}")

    print("\n=== 测试4: 食指伸直时不触发捏合 (角度守卫) ===")
    lms = make_hand(index_angle=180, thumb_angle=100)
    lms[8] = (0.60, 0.50, 0.0)
    lms[4] = (0.61, 0.50, 0.0)  # 拇指靠近食指尖
    states = m._finger_states(lms)
    angles = m._finger_angles(lms)
    check("食指伸直不是候选", not m._is_pinch_candidate(angles["index"]), f"angle={angles['index']:.1f}")
    pinch, _ = m._detect_pinch(lms, states)
    check("食指伸直时即使靠近也不触发", pinch is None, f"pinch={pinch}")

    print("\n=== 测试5: 手指完全弯曲时不触发捏合 (角度守卫) ===")
    lms = make_hand(index_angle=60, thumb_angle=100)
    lms[8] = (0.60, 0.50, 0.0)
    lms[4] = (0.61, 0.50, 0.0)
    states = m._finger_states(lms)
    angles = m._finger_angles(lms)
    check("食指全弯曲不是候选", not m._is_pinch_candidate(angles["index"]), f"angle={angles['index']:.1f}")
    pinch, _ = m._detect_pinch(lms, states)
    check("食指全弯曲时不触发", pinch is None, f"pinch={pinch}")

    print(f"\n结果: PASS={PASS} FAIL={FAIL}")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
