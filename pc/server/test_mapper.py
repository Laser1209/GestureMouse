# -*- coding: utf-8 -*-
"""GestureMapper palm_finger 策略单元测试。

用法: python pc/server/test_mapper.py
通过真实几何构造 21 关键点（腕-掌-指），验证:
  - 掌心整体位置 -> 光标连续性（含抖动/短时丢失）
  - 单指弯曲点击（中指弯曲=单击右键）
  - 握拳不再触发双击（新方案）
  - 拇指上/下滚动
  - 确认帧 + 冷却时间防抖
  - model_gesture 旧策略回退路径
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))

from hand_tracker import HandResult  # noqa: E402
from gesture_mapper import GestureMapper  # noqa: E402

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


def make_hand(extended=(), thumb="neutral", base_x=0.5, base_y=0.5):
    """构造 21 关键点。extended: 伸出的手指名集合; thumb: up/down/neutral"""
    lms = [(0.0, 0.0, 0.0)] * 21
    wx, wy = base_x, base_y + 0.22          # 0 腕
    lms[0] = (wx, wy, 0.0)
    palm_y = base_y + 0.06
    roots = {
        "thumb": (base_x + 0.10, palm_y + 0.10),
        "index": (base_x + 0.07, palm_y),
        "middle": (base_x + 0.03, palm_y - 0.02),
        "ring": (base_x - 0.01, palm_y),
        "pinky": (base_x - 0.05, palm_y + 0.03),
    }
    joints = {"thumb": (1, 2, 3, 4), "index": (5, 6, 7, 8), "middle": (9, 10, 11, 12),
              "ring": (13, 14, 15, 16), "pinky": (17, 18, 19, 20)}
    for name, (mcp, pip, dip, tip) in joints.items():
        rx, ry = roots[name]
        lms[mcp] = (rx, ry, 0.0)
        if name == "thumb":
            if thumb == "up":
                lms[pip] = (rx + 0.04, ry - 0.06, 0.0)
                lms[dip] = (rx + 0.07, ry - 0.10, 0.0)
                lms[tip] = (rx + 0.10, ry - 0.14, 0.0)
            elif thumb == "down":
                lms[pip] = (rx - 0.03, ry + 0.06, 0.0)
                lms[dip] = (rx - 0.05, ry + 0.10, 0.0)
                lms[tip] = (rx - 0.08, ry + 0.13, 0.0)
            else:  # 蜷曲
                lms[pip] = (rx + 0.01, ry + 0.02, 0.0)
                lms[dip] = (rx + 0.0, ry + 0.03, 0.0)
                lms[tip] = (rx - 0.01, ry + 0.03, 0.0)
            continue
        if name in extended:
            # 伸直: 指节向上
            lms[pip] = (rx, ry - 0.09, 0.0)
            lms[dip] = (rx, ry - 0.14, 0.0)
            lms[tip] = (rx, ry - 0.19, 0.0)
        else:
            # 蜷曲: 指尖回落到掌心附近
            lms[pip] = (rx, ry - 0.02, 0.0)
            lms[dip] = (rx + 0.01, ry + 0.01, 0.0)
            lms[tip] = (rx, ry + 0.05, 0.0)
    # 掌根点（0,5,9,13,17）参与掌心均值
    return lms


def hr(lms, ts, gesture="", conf=0.9, present=True):
    return HandResult(present=present, landmarks=lms, gesture=gesture,
                      confidence=conf, ts_ms=float(ts))


def wait(frames):
    """连续若干帧同手势以过确认帧"""
    out = []
    for _ in range(frames):
        out.append(True)
    return out


def feed(mapper, lms, ts, gesture=""):
    return mapper.process(hr(lms, ts, gesture))


def test_palm_continuity():
    print("[测试] 掌心整体位置 -> 光标连续性")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    # 线性映射测试: 禁用四边形/死区, 只验证掌心移动的连续性
    cfg = dict(cfg,
               snap_targeting=dict(cfg.get("snap_targeting", {}),
                                   enabled=False, quad_enabled=False,
                                   dead_zone=0.0))
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    mirror = cfg.get("mirror_x", False)
    xs = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
    prev_x = None
    ok = True
    for i, x in enumerate(xs):
        out = feed(m, make_hand((), base_x=x, base_y=0.5), i * 33)
        if out.cursor is None:
            ok = False
            break
        if prev_x is not None:
            # mirror_x=true 时原始帧 x 增大 => 光标 x 减小（与镜像预览一致）
            expect_right = (x > xs[i - 1]) != mirror
            moved_right = out.cursor[0] > prev_x
            if expect_right != moved_right:
                ok = False
            if abs(out.cursor[0] - prev_x) > 400:  # 单帧跳变过大 = 不连续
                ok = False
        prev_x = out.cursor[0]
    check("掌心移动时每帧都有光标(move)", ok, f"prev={prev_x}")
    # 抖动注入
    m2 = GestureMapper(cfg, (1707, 960), (1280, 720))
    jumps = 0
    prev = None
    for i in range(200):
        noise = (i % 5 - 2) * 0.004
        out = m2.process(hr(make_hand((), base_x=0.5 + noise, base_y=0.5), i * 16))
        if out.cursor is None:
            continue
        if prev is not None and abs(out.cursor[0] - prev[0]) > 120:
            jumps += 1
        prev = out.cursor
    check("抖动注入 200 帧无大幅跳变", jumps == 0, f"jumps={jumps}")


def test_press_release_actions():
    print("[测试] 中指右键 + 张开手掌释放 + 手丢失释放")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    cf = cfg.get("finger_confirm_frames", 3)
    # 食指独伸不再触发任何按键
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    out = feed(m, make_hand(("index",)), 0)
    check("食指独伸不触发按键",
          not any(a[0] in ("press", "click") for a in out.actions),
          f"actions={out.actions}")
    # 中指弯曲 -> 单击右键 (需连续确认帧)
    m2 = GestureMapper(cfg, (1707, 960), (1280, 720))
    for i in range(cf):
        out = feed(m2, make_hand(("index", "ring", "pinky"), thumb="up"), i * 16)
    check("中指弯曲 -> click right", ("click", "right") in out.actions,
          f"actions={out.actions}")
    # 张开手掌 -> 释放
    m3 = GestureMapper(cfg, (1707, 960), (1280, 720))
    m3._held_left = True
    out = feed(m3, make_hand(("index", "middle", "ring", "pinky"), thumb="up"), 100)
    check("张开手掌 -> release left", ("release", "left") in out.actions,
          f"actions={out.actions}")


def test_fist_double():
    print("[测试] 握拳不再触发双击 (新方案)")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    cf = cfg.get("finger_confirm_frames", 3)
    fired = False
    for i in range(cf * 2):
        out = feed(m, make_hand((), thumb="up"), i * 16)
        if any(a[0] == "double_click" for a in out.actions):
            fired = True
    check("握拳不触发 double_click", not fired)


def test_thumb_scroll():
    print("[测试] 拇指上下滚动")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    # 几何路径: 拇指朝上/朝下 + 至少两指蜷曲（非握拳、非张开手掌）
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    up = feed(m, make_hand(("ring", "pinky"), thumb="up"), 100)
    check("拇指朝上(几何) -> 向上滚动", "scroll" in [a[0] for a in up.actions])
    m2 = GestureMapper(cfg, (1707, 960), (1280, 720))
    down = feed(m2, make_hand(("ring", "pinky"), thumb="down"), 100)
    check("拇指朝下(几何) -> 向下滚动", "scroll" in [a[0] for a in down.actions])
    m3 = GestureMapper(cfg, (1707, 960), (1280, 720))
    out = feed(m3, make_hand((), thumb="neutral"), 100)
    check("拇指蜷曲 -> 不滚动", "scroll" not in [a[0] for a in out.actions])
    # 滚动靠几何判定(拇指朝上/下 + 至少两指蜷曲), 不依赖 gesture 标签
    m4 = GestureMapper(cfg, (1707, 960), (1280, 720))
    out = feed(m4, make_hand(("ring", "pinky"), thumb="up"), 100)
    check("拇指朝上(几何) -> 向上滚动", "scroll" in [a[0] for a in out.actions])
    m5 = GestureMapper(cfg, (1707, 960), (1280, 720))
    out = feed(m5, make_hand(("ring", "pinky"), thumb="down"), 100)
    check("拇指朝下(几何) -> 向下滚动", "scroll" in [a[0] for a in out.actions])
    # 握拳(四指蜷曲+拇指外伸) 不再双击, 也不滚动
    m6 = GestureMapper(cfg, (1707, 960), (1280, 720))
    cf = cfg.get("finger_confirm_frames", 3)
    for i in range(cf):
        out = feed(m6, make_hand((), thumb="up"), 100 + i * 16)
    acts = [a[0] for a in out.actions]
    check("握拳+拇指外伸 -> 不双击且不滚动",
          "double_click" not in acts and "scroll" not in acts, f"actions={acts}")


def test_open_palm_no_press():
    print("[测试] 五指张开不误触按下")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    any_press = False
    for i in range(20):
        out = feed(m, make_hand(("index", "middle", "ring", "pinky"), thumb="up"), i * 16)
        if any(a[0] == "press" for a in out.actions):
            any_press = True
    check("五指张开无 press 误触", not any_press)


def test_no_hand_resets():
    print("[测试] 手丢失后状态复位")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    cf = cfg.get("finger_confirm_frames", 4)
    for i in range(cf):
        feed(m, make_hand(("index",)), i * 16)
    out = m.process(hr([], 10000, present=False))
    check("无手时状态为 IDLE", m.state == m.IDLE)
    check("无手时不输出光标", out.cursor is None)
    check("计数器已清空", len(m._counter) == 0 and len(m._fired) == 0)


def test_model_gesture_fallback():
    print("[测试] model_gesture 旧策略回退")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    cfg2 = dict(cfg, control_strategy="model_gesture")
    m = GestureMapper(cfg2, (1707, 960), (1280, 720))
    out = feed(m, make_hand((), base_x=0.5, base_y=0.5), 0)
    check("model_gesture process 不抛异常", out is not None)
    check("model_gesture 输出光标", out.cursor is not None)
    check("model_gesture 关键点带 mode", out.keypoints.get("mode") == "model_gesture",
          f"mode={out.keypoints.get('mode')}")


def test_abs_gain_amplification():
    print("[测试] abs_gain 灵敏度放大")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    # 线性放大测试: 禁用四边形/死区, 否则四边形映射会归一化掉 gain 差异
    cfg = dict(cfg,
               snap_targeting=dict(cfg.get("snap_targeting", {}),
                                   enabled=False, quad_enabled=False,
                                   dead_zone=0.0))
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    m2 = GestureMapper(dict(cfg, abs_gain=1.0), (1707, 960), (1280, 720))
    out = feed(m, make_hand((), base_x=0.2, base_y=0.5), 0)
    out2 = feed(m2, make_hand((), base_x=0.2, base_y=0.5), 0)
    d1 = abs(out.cursor[0] - 1707 / 2)
    d2 = abs(out2.cursor[0] - 1707 / 2)
    check("abs_gain>1 时位移更大", d1 > d2 * 1.5, f"d1={d1:.0f} d2={d2:.0f}")


def test_dead_zone_absolute():
    print("[测试] absolute 模式死区防抖")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    cfg = dict(cfg, mapping_mode="absolute", abs_gain=1.0,
               snap_targeting=dict(cfg.get("snap_targeting", {}), quad_enabled=False))
    m = GestureMapper(cfg, (1920, 1080), (1280, 720))
    o1 = feed(m, make_hand((), base_x=0.5, base_y=0.5), 0)
    prev = o1.cursor
    moved = False
    for i in range(30):
        o = feed(m, make_hand((), base_x=0.5 + (i % 3 - 1) * 0.001, base_y=0.5), 16 + i * 16)
        if o.cursor is not None and abs(o.cursor[0] - prev[0]) > 1:
            moved = True
    check("死区内微小抖动不带动光标", not moved, f"prev={prev}")
    o2 = feed(m, make_hand((), base_x=0.8, base_y=0.5), 1000)
    # control_point=4(拇指) 控制: 超过死区后光标应明显向手的新位置跟随
    check("超过死区后光标跟随", o2.cursor is not None and o2.cursor[0] > prev[0] + 100,
          f"cursor={o2.cursor} prev={prev}")


def test_quad_area_mapping():
    print("[测试] 四边形控制区域映射")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    snap = dict(cfg.get("snap_targeting", {}), enabled=True, quad_enabled=True,
                quad={"tl": [0.1, 0.1], "tr": [0.9, 0.1],
                      "br": [0.9, 0.9], "bl": [0.1, 0.9]})
    cfg = dict(cfg, mapping_mode="absolute", abs_gain=1.0, dead_zone=0.0,
               snap_targeting=snap)
    m = GestureMapper(cfg, (1920, 1080), (1280, 720))
    # control_point=4(拇指) 控制: 拇指尖归一化坐标 = (base_x+0.09, base_y+0.19)
    # 选 base 使拇指尖落在四边形中心 (0.5, 0.5), 期望映射到屏幕中心
    o = feed(m, make_hand((), base_x=0.41, base_y=0.31), 0)
    check("四边形中心->屏幕中心", o.cursor is not None and
          abs(o.cursor[0] - 960) < 30 and abs(o.cursor[1] - 540) < 30,
          f"cursor={o.cursor}")


def test_suppress_actions_during_calib():
    print("[测试] 校准模式抑制鼠标动作")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    # 正常模式: 中指弯曲应产生右键点击
    out = None
    for i in range(cfg.get("finger_confirm_frames", 3)):
        out = feed(m, make_hand(("index", "ring", "pinky"), thumb="up"), i * 16)
    check("正常模式中指弯 -> click right", ("click", "right") in out.actions,
          f"actions={out.actions}")
    # 进入校准(抑制)模式后: 同样手势不应产生任何动作
    m.set_suppress_actions(True)
    out2 = None
    for i in range(cfg.get("finger_confirm_frames", 3)):
        out2 = feed(m, make_hand(("index", "ring", "pinky"), thumb="up"), 100 + i * 16)
    check("校准模式抑制 -> 无任何动作", len(out2.actions) == 0,
          f"actions={out2.actions}")
    # 退出抑制后: 先张开手掌复位状态, 再重新弯曲中指应恢复右键点击
    m.set_suppress_actions(False)
    for i in range(cfg.get("finger_confirm_frames", 3)):
        feed(m, make_hand(("index", "middle", "ring", "pinky"), thumb="up"), 200 + i * 16)
    out3 = None
    for i in range(cfg.get("finger_confirm_frames", 3)):
        out3 = feed(m, make_hand(("index", "ring", "pinky"), thumb="up"), 300 + i * 16)
    check("退出校准恢复 -> 又有右键点击", ("click", "right") in out3.actions,
          f"actions={out3.actions}")


def main():
    print(f"配置: {CONFIG}\n")
    test_palm_continuity()
    test_press_release_actions()
    test_fist_double()
    test_thumb_scroll()
    test_open_palm_no_press()
    test_no_hand_resets()
    test_model_gesture_fallback()
    test_abs_gain_amplification()
    test_dead_zone_absolute()
    test_quad_area_mapping()
    test_suppress_actions_during_calib()
    print(f"\n结果: PASS={PASS} FAIL={FAIL}")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
