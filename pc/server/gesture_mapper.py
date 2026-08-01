import math
from dataclasses import dataclass, field

from hand_tracker import HandResult


@dataclass
class MapperOutput:
    cursor: object = None
    actions: list = field(default_factory=list)
    keypoints: dict = field(default_factory=dict)
    gesture_label: str = ""


class GestureMapper:
    IDLE = "IDLE"
    POINTING = "POINTING"
    PINCHING = "PINCHING"
    DRAGGING = "DRAGGING"
    SCROLLING = "SCROLLING"

    MODEL_GESTURE = "model_gesture"
    PALM_FINGER = "palm_finger"

    FINGER_JOINTS = {
        "thumb": (1, 2, 3, 4),
        "index": (5, 6, 7, 8),
        "middle": (9, 10, 11, 12),
        "ring": (13, 14, 15, 16),
        "pinky": (17, 18, 19, 20),
    }

    PALM_POINTS = (0, 5, 9, 13, 17)

    CONNECTIONS = [
        (0, 1), (1, 2), (2, 3), (3, 4),
        (0, 5), (5, 6), (6, 7), (7, 8),
        (5, 9), (9, 10), (10, 11), (11, 12),
        (9, 13), (13, 14), (14, 15), (15, 16),
        (13, 17), (17, 18), (18, 19), (19, 20),
        (0, 17),
    ]

    def __init__(self, cfg, screen_size, frame_size):
        self._cfg = cfg
        self._sw, self._sh = screen_size
        self._fw, self._fh = frame_size
        self._cp = cfg["control_point"]
        self._strategy = cfg.get("control_strategy", self.PALM_FINGER)
        self._alpha = cfg["smoothing_alpha"]
        self._position_alpha = cfg.get("position_alpha", self._alpha)
        self._mode = cfg.get("mapping_mode", "absolute")
        self._gain = cfg.get("rel_gain", 2.0)
        self._dead = cfg.get("dead_zone", 0.008)
        # 前摄原始帧与手机预览互为镜像：用户按预览/网格瞄准时，光标
        # 也要用镜像后的坐标，否则方向相反。mirror_x=true 即映射前翻转 nx。
        self._mirror_x = bool(cfg.get("mirror_x", False))
        # absolute 模式灵敏度：>1 放大（手移动更小距离覆盖更广屏幕），以屏幕中心为基准。
        self._abs_gain = cfg.get("abs_gain", 1.0)
        self._gmap = cfg["gesture_map"]
        self._point_gap = 0
        self._finger_confirm_frames = cfg.get("finger_confirm_frames", 4)
        self._click_cooldown_ms = cfg.get("click_cooldown_ms", 450)
        self._scroll_interval_ms = cfg.get("scroll_interval_ms", 80)
        self._finger_extend_ratio = cfg.get("finger_extend_ratio", 1.12)
        self._state = self.IDLE
        self._state_ts = 0.0
        self._smooth = None
        self._cursor = None
        self._pinch = False
        self._drag_sent = False
        self._counter = {}
        self._fired = {}
        self._last_move_emit = 0.0
        self._scroll_acc = 0.0
        self._last_scroll = 0.0
        self._last_click_ms = {}
        self._last_nx = 0.0
        self._last_ny = 0.0
        self._held_left = False
        self._held_right = False
        self._update_mapping()

    @property
    def state(self):
        return self._state

    def _update_mapping(self):
        self._k = min(self._sw / self._fw, self._sh / self._fh)
        self._ox = (self._sw - self._fw * self._k) / 2.0
        self._oy = (self._sh - self._fh * self._k) / 2.0

    def _to_screen(self, nx, ny):
        return (
            self._ox + nx * self._fw * self._k,
            self._oy + ny * self._fh * self._k,
        )

    def _pinch_dist(self, lms):
        if len(lms) < 9:
            return 1.0
        t = lms[4]
        i = lms[8]
        return math.hypot(t[0] - i[0], t[1] - i[1])

    def _dist(self, a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    def _hand_center(self, lms):
        pts = [lms[i] for i in self.PALM_POINTS if i < len(lms)]
        if not pts:
            return lms[self._cp]
        return (
            sum(p[0] for p in pts) / len(pts),
            sum(p[1] for p in pts) / len(pts),
        )

    def _finger_states(self, lms):
        wrist = lms[0]
        states = {}
        for name, (mcp, pip, _, tip) in self.FINGER_JOINTS.items():
            if tip >= len(lms):
                states[name] = False
                continue
            if name == "thumb":
                # 拇指短，用 MCP->TIP 与 MCP->PIP 的相对长度判断伸直
                states[name] = self._dist(lms[mcp], lms[tip]) > self._dist(lms[mcp], lms[pip]) * 1.5
            else:
                states[name] = self._dist(wrist, lms[tip]) > self._dist(wrist, lms[pip]) * self._finger_extend_ratio
        return states

    def _finger_pattern(self, states, finger):
        others = [name for name in states if name != finger]
        return states.get(finger, False) and not any(states.get(name, False) for name in others)

    def _fist(self, states):
        # 握拳判定：仅看四指（拇指天然难完全蜷入，允许伸出）
        fingers = ("index", "middle", "ring", "pinky")
        return states and not any(states.get(name, False) for name in fingers)

    def _thumb_direction(self, lms, states, up=True):
        if not states.get("thumb", False):
            return False
        # 握拳优先判定为双击，不参与滚动
        if self._fist(states):
            return False
        # 至少两指蜷曲（不是张开手掌），避免五指张开时误判滚动
        curled = [n for n in ("index", "middle", "ring", "pinky")
                  if not states.get(n, False)]
        if len(curled) < 2:
            return False
        thumb_tip = lms[4]
        wrist = lms[0]
        palm = self._hand_center(lms)
        if up:
            return thumb_tip[1] < palm[1] - 0.05 and thumb_tip[1] < wrist[1] - 0.03
        return thumb_tip[1] > wrist[1] + 0.02 and thumb_tip[1] > palm[1] + 0.05

    def _gesture_flags(self, hr, states):
        lms = hr.landmarks
        # 模型分类优先（Thumb_Up/Down 是可靠分类）；几何判定作为模型分类失效时的兜底。
        # 两者冲突时（如模型报 Thumb_Up 但几何看起来像握拳），以模型分类为准。
        geom_fist = self._fist(states)
        fist = hr.gesture == "Closed_Fist" or (geom_fist and hr.gesture not in ("Thumb_Up", "Thumb_Down"))
        thumb_up = hr.gesture == "Thumb_Up" or (self._thumb_direction(lms, states, up=True) and not fist)
        thumb_down = hr.gesture == "Thumb_Down" or (self._thumb_direction(lms, states, up=False) and not fist)
        return {
            "index": self._finger_pattern(states, "index"),
            "middle": self._finger_pattern(states, "middle"),
            "thumb_up": thumb_up,
            "thumb_down": thumb_down,
            "fist": fist,
            "open_palm": hr.gesture == "Open_Palm" or all(states.values()),
        }

    def _smooth_pos(self, nx, ny):
        if self._smooth is None:
            self._smooth = (nx, ny)
        else:
            a = self._alpha
            self._smooth = (
                a * nx + (1 - a) * self._smooth[0],
                a * ny + (1 - a) * self._smooth[1],
            )
        return self._smooth

    def _smooth_hand_pos(self, nx, ny):
        if self._smooth is None:
            self._smooth = (nx, ny)
        else:
            a = self._position_alpha
            self._smooth = (
                a * nx + (1 - a) * self._smooth[0],
                a * ny + (1 - a) * self._smooth[1],
            )
        return self._smooth

    def _map_cursor(self, nx, ny):
        if self._mode == "relative":
            dx = nx - self._last_nx
            dy = ny - self._last_ny
            if math.hypot(dx, dy) < self._dead:
                dx = dy = 0.0
            cur = self._cursor if self._cursor else self._to_screen(nx, ny)
            x = cur[0] + dx * self._fw * self._k * self._gain
            y = cur[1] + dy * self._fh * self._k * self._gain
            x = max(0.0, min(float(self._sw), x))
            y = max(0.0, min(float(self._sh), y))
            self._last_nx, self._last_ny = nx, ny
            return (x, y)
        if self._mirror_x:
            nx = 1.0 - nx
        x, y = self._to_screen(nx, ny)
        if self._abs_gain and self._abs_gain != 1.0:
            x = self._sw / 2.0 + (x - self._sw / 2.0) * self._abs_gain
            y = self._sh / 2.0 + (y - self._sh / 2.0) * self._abs_gain
        x = max(0.0, min(float(self._sw), x))
        y = max(0.0, min(float(self._sh), y))
        return (x, y)

    def _confirmed(self, key, cond, frames):
        if cond:
            self._counter[key] = self._counter.get(key, 0) + 1
        else:
            self._counter[key] = 0
            self._fired[key] = False
        return self._counter[key] >= frames and not self._fired.get(key, False)

    def _cooldown_ready(self, key, now):
        last = self._last_click_ms.get(key, -1e9)
        if now - last < self._click_cooldown_ms:
            return False
        self._last_click_ms[key] = now
        return True

    def _process_palm_finger(self, hr, out):
        lms = hr.landmarks
        now = hr.ts_ms
        states = self._finger_states(lms)
        flags = self._gesture_flags(hr, states)
        palm = self._hand_center(lms)
        nx, ny = self._smooth_hand_pos(palm[0], palm[1])
        cursor = self._map_cursor(nx, ny)
        out.cursor = cursor
        self._state = self.POINTING
        self._last_nx, self._last_ny = nx, ny

        actions = out.actions
        # 食指独伸/中指独伸 = 按住；张开手掌 = 取消（释放全部按键）
        open_palm = flags["open_palm"]
        if open_palm:
            if self._held_left:
                actions.append(("release", "left"))
                self._held_left = False
            if self._held_right:
                actions.append(("release", "right"))
                self._held_right = False
        elif flags["index"]:
            if not self._held_left:
                actions.append(("press", "left"))
                self._held_left = True
        elif flags["middle"]:
            if not self._held_right:
                actions.append(("press", "right"))
                self._held_right = True
        # 按下后不因识别抖动而释放：除非张开手掌，否则保持按住状态

        if self._confirmed("fist_double", flags["fist"], self._finger_confirm_frames) and self._cooldown_ready("fist_double", now):
            actions.append(("double_click",))
            self._fired["fist_double"] = True

        if flags["thumb_up"] and now - self._last_scroll >= self._scroll_interval_ms:
            actions.append(("scroll", 0, self._gmap["Thumb_Up"].get("dy", -3)))
            self._last_scroll = now
            self._state = self.SCROLLING
        elif flags["thumb_down"] and now - self._last_scroll >= self._scroll_interval_ms:
            actions.append(("scroll", 0, self._gmap["Thumb_Down"].get("dy", 3)))
            self._last_scroll = now
            self._state = self.SCROLLING

        active = [name for name, value in flags.items() if value]
        out.gesture_label = "+".join(active) if active else "hand_move"
        out.keypoints = self._build_keypoints(hr, states=states, mode=self.PALM_FINGER)
        self._cursor = cursor
        return out

    def _build_keypoints(self, hr, states=None, mode=None):
        lms = hr.landmarks
        return {
            "type": "track",
            "gesture": hr.gesture,
            "conf": hr.confidence,
            "lx": [p[0] for p in lms],
            "ly": [p[1] for p in lms],
            "lz": [p[2] for p in lms],
            "finger_states": states or {},
            "mode": mode or self._strategy,
            "state": self._state,
            "ts": hr.ts_ms,
        }

    def process(self, hr):
        out = MapperOutput()
        if not hr.present:
            self._state = self.IDLE
            self._smooth = None
            self._cursor = None
            self._pinch = False
            self._drag_sent = False
            self._counter.clear()
            self._fired.clear()
            self._last_click_ms.clear()
            self._last_scroll = 0.0
            # 手丢失时释放所有按住键，防止按键卡死
            if self._held_left:
                out.actions.append(("release", "left"))
                self._held_left = False
            if self._held_right:
                out.actions.append(("release", "right"))
                self._held_right = False
            out.gesture_label = "no_hand"
            return out

        lms = hr.landmarks
        gesture = hr.gesture
        now = hr.ts_ms
        out.gesture_label = gesture or "unknown"
        if len(lms) <= self._cp:
            return out

        if self._strategy == self.PALM_FINGER:
            return self._process_palm_finger(hr, out)

        return self._process_model_gesture(hr, out)

    def _process_model_gesture(self, hr, out):
        lms = hr.landmarks
        gesture = hr.gesture
        now = hr.ts_ms
        out.gesture_label = gesture or "unknown"
        pinched = self._pinch_dist(lms) < self._gmap["pinch"]["enter"]
        unpinched = self._pinch_dist(lms) > self._gmap["pinch"]["exit"]

        cp = lms[self._cp]
        nx, ny = self._smooth_pos(cp[0], cp[1])
        cursor = self._map_cursor(nx, ny)
        self._last_nx, self._last_ny = nx, ny

        actions = out.actions

        if self._state == self.IDLE:
            if gesture == "Pointing_Up" and self._gmap["Pointing_Up"]["enabled"]:
                self._state = self.POINTING
                self._state_ts = now
                self._point_gap = 0
            elif pinched and self._gmap["pinch"]["enabled"]:
                self._state = self.PINCHING
                self._state_ts = now
                self._pinch = True
                actions.append(("click", self._gmap["pinch"]["button"]))
            elif self._confirmed("double", gesture == "Closed_Fist",
                                 self._gmap["Closed_Fist"]["confirm_frames"]):
                actions.append(("double_click",))
                self._fired["double"] = True
            elif self._confirmed("right", gesture == "Victory",
                                 self._gmap["Victory"]["confirm_frames"]):
                actions.append(("right_click",))
                self._fired["right"] = True
            else:
                s = self._gmap["Thumb_Up"]
                if gesture == "Thumb_Up" and s["enabled"]:
                    self._state = self.SCROLLING
                    self._state_ts = now
                    self._scroll_dir = ("scroll", 0, s["dy"])
                    self._scroll_iv = s["interval_ms"]
                else:
                    d = self._gmap["Thumb_Down"]
                    if gesture == "Thumb_Down" and d["enabled"]:
                        self._state = self.SCROLLING
                        self._state_ts = now
                        self._scroll_dir = ("scroll", 0, d["dy"])
                        self._scroll_iv = d["interval_ms"]

        elif self._state == self.POINTING:
            if gesture != "Pointing_Up":
                # 容错：允许连续若干帧丢失分类而不退出，避免识别抖动导致光标频繁停动
                self._point_gap += 1
                if self._point_gap >= self._cfg.get("point_hold_frames", 5):
                    self._state = self.IDLE
            else:
                self._point_gap = 0
                if pinched and self._gmap["pinch"]["enabled"]:
                    self._state = self.PINCHING
                    self._state_ts = now
                    self._pinch = True
                    actions.append(("click", self._gmap["pinch"]["button"]))
                else:
                    actions.append(("move", cursor[0], cursor[1]))
                    out.cursor = cursor

        elif self._state == self.PINCHING:
            if unpinched:
                self._state = self.IDLE
                self._pinch = False
                self._drag_sent = False
            elif now - self._state_ts > self._gmap["pinch"]["drag_hold_ms"]:
                self._state = self.DRAGGING
                if not self._drag_sent:
                    actions.append(("drag_start",))
                    self._drag_sent = True
                out.cursor = cursor

        elif self._state == self.DRAGGING:
            if unpinched:
                self._state = self.IDLE
                self._pinch = False
                self._drag_sent = False
                actions.append(("drag_end",))
            else:
                actions.append(("drag_move", cursor[0], cursor[1]))
                out.cursor = cursor

        elif self._state == self.SCROLLING:
            if gesture != "Thumb_Up" and gesture != "Thumb_Down":
                self._state = self.IDLE
            elif now - self._last_scroll >= self._scroll_iv:
                actions.append(self._scroll_dir)
                self._last_scroll = now

        self._cursor = out.cursor if out.cursor is not None else self._cursor

        if lms:
            out.keypoints = self._build_keypoints(hr, mode=self.MODEL_GESTURE)
        return out
