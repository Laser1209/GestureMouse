"""
双手分工映射器

第一只手 (position_hand): 控制光标位置
第二只手 (action_hand): 识别手势触发操作 (点击/双击/拖动/滚动等)
"""
import math
from dataclasses import dataclass, field
from typing import List, Optional

from hand_tracker import HandResult
from gesture_mapper import GestureMapper, MapperOutput


@dataclass
class DualHandOutput:
    cursor: object = None
    actions: list = field(default_factory=list)
    keypoints: dict = field(default_factory=dict)
    gesture_label: str = ""
    position_label: str = ""
    action_label: str = ""
    feedback: dict = field(default_factory=dict)


class DualHandMapper:
    """双手分工控制器：第一只手控位置，第二只手做操作"""

    # 第二只手的手势检测阈值
    PINCH_DIST_THRESHOLD = 0.12
    PINCH_MIN_ANGLE = 90.0
    PINCH_MAX_ANGLE = 130.0
    FINGER_EXTENDED_ANGLE = 150.0

    def __init__(self, cfg, screen_size, frame_size):
        self._cfg = cfg
        dual_cfg = cfg.get("dual_hand", {})
        self._enabled = dual_cfg.get("enabled", True)

        # 位置手用原有的 GestureMapper (只做位置控制，不做动作)
        # 用一份独立配置，关闭手势动作
        pos_cfg = dict(cfg)
        pos_cfg["control_strategy"] = "palm_finger"
        self._pos_mapper = GestureMapper(pos_cfg, screen_size, frame_size)

        # 动作映射表
        self._action_map = dual_cfg.get("action_map", {})
        self._finger_confirm_frames = cfg.get("finger_confirm_frames", 4)
        self._click_cooldown_ms = cfg.get("click_cooldown_ms", 450)
        self._scroll_interval_ms = cfg.get("scroll_interval_ms", 80)

        # 动作手状态
        self._action_counter = {}
        self._action_fired = {}
        self._last_action_ms = {}
        self._last_scroll_ms = 0.0
        self._held_left = False
        self._held_right = False
        self._dragging = False
        self._last_action_gesture = "none"
        # ====== 单指弯曲控制 (与 GestureMapper 相同的最后一批调整方案) ======
        self._bend_confirm_frames = cfg.get("bend_confirm_frames", 3)
        self._bend_scroll_iv = cfg.get("bend_scroll_interval_ms", 60)
        self._bend_scroll_step = cfg.get("bend_scroll_step", 3)
        self._bend_counter = {"index": 0, "middle": 0, "ring": 0, "pinky": 0}
        self._prev_bent = {"index": False, "middle": False, "ring": False, "pinky": False}
        self._last_bend_scroll_ms = 0.0

    @property
    def state(self):
        return self._pos_mapper.state

    def process(self, hands: List[HandResult]) -> DualHandOutput:
        """处理双手结果"""
        out = DualHandOutput()

        if not self._enabled or len(hands) == 0:
            # 无手时走单手逻辑 (释放按键等)
            if len(hands) == 0:
                single = self._pos_mapper.process(HandResult(present=False))
                out.cursor = single.cursor
                out.actions = single.actions
                out.keypoints = single.keypoints
                out.gesture_label = "no_hand"
                self._reset_action_state()
            return out

        if len(hands) == 1:
            # 只有一只手：走原有单手逻辑 (位置+动作)
            single = self._pos_mapper.process(hands[0])
            out.cursor = single.cursor
            out.actions = single.actions
            out.keypoints = single.keypoints
            out.gesture_label = single.gesture_label
            out.position_label = single.gesture_label
            out.action_label = "single_hand"
            out.feedback = single.feedback if hasattr(single, 'feedback') else {}
            return out

        # 双手模式：第一只手控位置，第二只手做操作
        position_hand = hands[0]
        action_hand = hands[1]

        # 第一只手：只控制光标位置
        pos_out = self._pos_mapper.process(position_hand)
        out.cursor = pos_out.cursor
        out.position_label = "tracking"

        now = action_hand.ts_ms
        states = self._pos_mapper._finger_states(action_hand.landmarks)
        raw_bent = {
            "index":  not states.get("index",  False),
            "middle": not states.get("middle", False),
            "ring":   not states.get("ring",   False),
            "pinky":  not states.get("pinky",  False),
        }
        confirmed_bent = {}
        for fn, bent in raw_bent.items():
            if bent:
                self._bend_counter[fn] = self._bend_counter.get(fn, 0) + 1
            else:
                self._bend_counter[fn] = 0
            confirmed_bent[fn] = self._bend_counter[fn] >= self._bend_confirm_frames

        bend_parts = []
        bend_actions = []
        for fname, button in (("index", "left"), ("middle", "right")):
            now_bent = confirmed_bent[fname]
            prev_bent = self._prev_bent[fname]
            if now_bent and not prev_bent:
                bend_actions.append(("press", button))
                if fname == "index":
                    self._held_left = True
                else:
                    self._held_right = True
                bend_parts.append(f"{fname}_bend→{button}_down")
            elif (not now_bent) and prev_bent:
                bend_actions.append(("release", button))
                if fname == "index":
                    self._held_left = False
                else:
                    self._held_right = False
                bend_parts.append(f"{fname}_straight→{button}_up")

        ring_bent = confirmed_bent["ring"]
        pinky_bent = confirmed_bent["pinky"]
        if (ring_bent or pinky_bent) and now - self._last_bend_scroll_ms >= self._bend_scroll_iv:
            dy = 0
            if ring_bent:
                dy += self._bend_scroll_step
                bend_parts.append("ring_bend→scroll_down")
            if pinky_bent:
                dy -= self._bend_scroll_step
                bend_parts.append("pinky_bend→scroll_up")
            if dy != 0:
                bend_actions.append(("scroll", 0, dy))
                self._last_bend_scroll_ms = now

        self._prev_bent = dict(confirmed_bent)

        if bend_actions:
            # 单指弯曲方案命中 (最高优先级)
            out.actions = bend_actions
            out.action_label = "+".join(bend_parts) if bend_parts else "bend_control"
            out.gesture_label = f"pos=tracking|act={out.action_label}"
        else:
            # 回退到旧的 action_map 方案 (保持兼容)
            action_gesture = self._detect_action_gesture(action_hand)
            out.action_label = action_gesture
            out.gesture_label = f"pos=tracking|act={action_gesture}"
            out.actions = self._map_action(action_gesture, now)

        # 构建双手关键点数据
        out.keypoints = {
            "type": "track",
            "hands": [
                {
                    "lx": [p[0] for p in position_hand.landmarks],
                    "ly": [p[1] for p in position_hand.landmarks],
                    "gesture": position_hand.gesture,
                    "conf": position_hand.confidence,
                    "label": "position",
                },
                {
                    "lx": [p[0] for p in action_hand.landmarks],
                    "ly": [p[1] for p in action_hand.landmarks],
                    "gesture": out.action_label,
                    "conf": action_hand.confidence,
                    "label": "action",
                },
            ],
            "gesture_label": out.gesture_label,
            "ts": position_hand.ts_ms,
        }

        pos_fb = pos_out.feedback if hasattr(pos_out, 'feedback') else {}
        out.feedback = {
            "state": "DUAL_TRACKING",
            "gesture": out.gesture_label,
            "cursor": (round(out.cursor[0]), round(out.cursor[1])) if out.cursor else None,
            "tracking_point": "大拇指指尖 (KP4)",
            "position_hand": pos_fb.get("state", "tracking"),
            "action_gesture": out.action_label,
            "finger_bent": confirmed_bent,
        }

        return out

    def _detect_action_gesture(self, hr: HandResult) -> str:
        """检测第二只手的手势，返回手势名称"""
        if not hr.present or len(hr.landmarks) < 21:
            return "none"

        lms = hr.landmarks
        states = self._pos_mapper._finger_states(lms)
        flags = self._pos_mapper._gesture_flags(hr, states)

        # 优先级检测
        if flags["fist"]:
            return "fist"
        if flags["open_palm"]:
            return "open_palm"
        if flags["index"]:
            return "index_only"
        if flags["middle"]:
            return "middle_only"
        if flags["thumb_up"]:
            return "thumb_up"
        if flags["thumb_down"]:
            return "thumb_down"

        # 捏合检测
        pinch = self._detect_pinch(lms, states)
        if pinch:
            return pinch

        return "none"

    def _detect_pinch(self, lms, states) -> Optional[str]:
        """检测拇指与其他手指的捏合"""
        thumb_tip = lms[4]
        palm_width = self._pos_mapper._dist(lms[5], lms[17])
        if palm_width < 1e-6:
            return None

        # 拇指不能完全伸直
        if states.get("thumb", False):
            return None

        # 检测拇指与各手指的捏合
        targets = [
            (8, "index", "pinch_thumb_index"),
            (12, "middle", "pinch_thumb_middle"),
            (16, "ring", "pinch_thumb_ring"),
            (20, "pinky", "pinch_thumb_pinky"),
        ]

        for tip_idx, finger_name, gesture_name in targets:
            # 目标手指应处于半弯曲状态
            if states.get(finger_name, False):
                continue  # 完全伸直，不是捏合

            tip = lms[tip_idx]
            d = self._pos_mapper._dist(thumb_tip, tip)
            norm_d = d / palm_width

            if norm_d < self.PINCH_DIST_THRESHOLD:
                return gesture_name

        return None

    def _map_action(self, gesture: str, now: float) -> list:
        """将手势映射为鼠标动作"""
        actions = []
        mapping = self._action_map.get(gesture)
        if not mapping:
            # 无映射时释放按住的键
            if gesture == "none" or gesture == "open_palm":
                if self._held_left:
                    actions.append(("release", "left"))
                    self._held_left = False
                if self._held_right:
                    actions.append(("release", "right"))
                    self._held_right = False
                if self._dragging:
                    actions.append(("drag_end",))
                    self._dragging = False
            return actions

        action_type = mapping.get("action", "")
        self._last_action_gesture = gesture

        if action_type == "left_click":
            if self._confirmed("left_click", True, self._finger_confirm_frames) and \
               self._cooldown_ready("left_click", now):
                actions.append(("click", "left"))
                self._action_fired["left_click"] = True

        elif action_type == "right_click":
            if self._confirmed("right_click", True, self._finger_confirm_frames) and \
               self._cooldown_ready("right_click", now):
                actions.append(("click", "right"))
                self._action_fired["right_click"] = True

        elif action_type == "double_click":
            if self._confirmed("double_click", True, self._finger_confirm_frames) and \
               self._cooldown_ready("double_click", now):
                actions.append(("double_click",))
                self._action_fired["double_click"] = True

        elif action_type == "drag":
            if not self._dragging:
                if self._confirmed("drag_start", True, self._finger_confirm_frames):
                    actions.append(("drag_start",))
                    self._dragging = True
                    self._action_fired["drag_start"] = True
            # 拖动期间保持，手势消失时结束

        elif action_type == "release":
            if self._held_left:
                actions.append(("release", "left"))
                self._held_left = False
            if self._held_right:
                actions.append(("release", "right"))
                self._held_right = False
            if self._dragging:
                actions.append(("drag_end",))
                self._dragging = False
            self._action_counter.clear()
            self._action_fired.clear()

        elif action_type == "scroll_up":
            if now - self._last_scroll_ms >= self._scroll_interval_ms:
                actions.append(("scroll", 0, -3))
                self._last_scroll_ms = now

        elif action_type == "scroll_down":
            if now - self._last_scroll_ms >= self._scroll_interval_ms:
                actions.append(("scroll", 0, 3))
                self._last_scroll_ms = now

        # 手势变化时重置确认计数
        if gesture != self._last_action_gesture:
            self._action_counter.clear()
            self._action_fired.clear()

        return actions

    def _confirmed(self, key, cond, frames):
        if cond:
            self._action_counter[key] = self._action_counter.get(key, 0) + 1
        else:
            self._action_counter[key] = 0
            self._action_fired[key] = False
        return self._action_counter[key] >= frames and not self._action_fired.get(key, False)

    def _cooldown_ready(self, key, now):
        last = self._last_action_ms.get(key, -1e9)
        if now - last < self._click_cooldown_ms:
            return False
        self._last_action_ms[key] = now
        return True

    def _reset_action_state(self):
        self._action_counter.clear()
        self._action_fired.clear()
        self._last_action_ms.clear()
        self._held_left = False
        self._held_right = False
        self._dragging = False
