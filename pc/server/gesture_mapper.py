import math
import time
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
        self._alpha = cfg["smoothing_alpha"]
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
        self._last_nx = 0.0
        self._last_ny = 0.0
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

    def process(self, hr):
        out = MapperOutput()
        if not hr.present:
            self._state = self.IDLE
            self._smooth = None
            self._cursor = None
            self._pinch = False
            self._drag_sent = False
            out.gesture_label = "no_hand"
            return out

        lms = hr.landmarks
        gesture = hr.gesture
        now = hr.ts_ms
        out.gesture_label = gesture or "unknown"
        if len(lms) <= self._cp:
            return out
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
                if self._point_gap >= self._gmap.get("point_hold_frames", 5):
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
            out.keypoints = {
                "type": "track",
                "gesture": gesture,
                "conf": hr.confidence,
                "lx": [p[0] for p in lms],
                "ly": [p[1] for p in lms],
                "lz": [p[2] for p in lms],
                "state": self._state,
                "ts": now,
            }
        return out
