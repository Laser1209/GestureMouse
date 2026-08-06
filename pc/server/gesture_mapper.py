"""
手势映射核心模块

功能:
1. 食指指尖跟踪 (keypoint 8), 动态平滑防抖
2. 捏合检测: 拇指-食指=左键, 食指-中指=右键, 200ms 防抖
3. 四方向滚动: 拇指上下左右, 动态速度+加速度
4. 交互区域自定义 (死角设置)
5. 镜像仅影响显示, 不影响坐标映射
"""
import math
import time
from dataclasses import dataclass, field
from typing import Optional, Tuple

from hand_tracker import HandResult

# ML 分类器 + 投票 (v6 新增)
from ml_classifier import MLGestureClassifier
from gesture_voter import GestureVoter
from quad_map import map_to_screen as quad_map_to_screen, inside_quad


@dataclass
class MapperOutput:
    cursor: object = None
    actions: list = field(default_factory=list)
    keypoints: dict = field(default_factory=dict)
    gesture_label: str = ""
    # 可视化反馈数据
    feedback: dict = field(default_factory=dict)


class GestureMapper:
    IDLE = "IDLE"
    TRACKING = "TRACKING"
    PINCH_LEFT = "PINCH_LEFT"
    PINCH_RIGHT = "PINCH_RIGHT"
    SCROLLING = "SCROLLING"
    DRAGGING = "DRAGGING"

    PALM_FINGER = "palm_finger"
    FINGERTIP = "fingertip"

    FINGER_JOINTS = {
        "thumb": (1, 2, 3, 4),
        "index": (5, 6, 7, 8),
        "middle": (9, 10, 11, 12),
        "ring": (13, 14, 15, 16),
        "pinky": (17, 18, 19, 20),
    }

    PALM_POINTS = (0, 5, 9, 13, 17)

    # ===== 对齐 Android GestureClassifier 的阈值常量 (v5 优化) =====
    FINGER_EXTENDED_ANGLE = 125.0   # 食指/中指/无名指/小指伸直角度阈值
    THUMB_EXTENDED_ANGLE = 155.0    # 拇指伸直角度阈值
    THUMB_EXTENDED_DIST = 0.35      # 拇指尖到食指根归一化距离阈值
    PINCH_MIN_ANGLE = 70.0          # 捏合候选最小角度
    PINCH_MAX_ANGLE = 150.0         # 捏合候选最大角度
    PINCH_DIST_THRESHOLD = 0.40     # 拇指捏合 3D 距离阈值(归一化)
    FINGER_PINCH_DIST_THRESHOLD = 0.15  # 非拇指捏合距离阈值(更严格)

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
        self._cp = cfg.get("control_point", 8)
        self._control_is_thumb = (self._cp == 4)
        self._strategy = cfg.get("control_strategy", self.FINGERTIP)
        self._alpha = cfg.get("smoothing_alpha", 0.65)
        self._position_alpha = cfg.get("position_alpha", 0.55)

        # 动态平滑参数 (低延迟 tuned: 慢速也能跟手, 不再积累 2-3 帧的历史拖影)
        ds_cfg = cfg.get("dynamic_smoothing", {})
        self._dynamic_smoothing = ds_cfg.get("enabled", True)
        self._fast_alpha = ds_cfg.get("fast_alpha", 0.92)          # 快速: 新坐标权重 92% (几乎只看最新)
        self._slow_alpha = ds_cfg.get("slow_alpha", 0.75)          # 慢速: 新坐标权重 75% (原 0.35 → EMA 时间常数 ~1/4)
        self._speed_threshold = ds_cfg.get("speed_threshold", 0.01)  # 切快速阈值从 0.03 降到 0.01, 轻微移动立刻跟手

        self._mode = cfg.get("mapping_mode", "absolute")
        self._gain = cfg.get("rel_gain", 2.0)
        self._dead = cfg.get("dead_zone", 0.005)
        # 镜像仅影响显示, 不影响坐标
        self._mirror_display_only = cfg.get("mirror_display_only", True)
        self._mirror_x = bool(cfg.get("mirror_x", False))
        # NOTE: abs_gain 默认 1.0 = 1:1 映射 (归一化 0~1 直接铺满整个屏幕)
        # 如果希望手势移动范围 > 屏幕 (像触控板加速) 再调到 1.2~1.8
        self._abs_gain = cfg.get("abs_gain", 1.0)

        self._gmap = cfg.get("gesture_map", {})
        self._finger_confirm_frames = cfg.get("finger_confirm_frames", 3)
        self._click_cooldown_ms = cfg.get("click_cooldown_ms", 300)
        self._click_debounce_ms = cfg.get("click_debounce_ms", 200)
        self._scroll_interval_ms = cfg.get("scroll_interval_ms", 50)
        self._finger_extend_ratio = cfg.get("finger_extend_ratio", 1.12)

        # 捏合检测配置
        pinch_cfg = cfg.get("pinch_detection", {})
        self._pinch_left_cfg = pinch_cfg.get("left_click", {})
        self._pinch_right_cfg = pinch_cfg.get("right_click", {})
        self._pinch_debounce_ms = pinch_cfg.get("debounce_ms", 200)
        self._pinch_hold_ms = pinch_cfg.get("hold_duration_ms", 150)

        # 滚动控制配置
        scroll_cfg = cfg.get("scroll_control", {})
        self._scroll_enabled = scroll_cfg.get("enabled", True)
        self._scroll_angle_range = scroll_cfg.get("angle_range_deg", 60)
        self._scroll_speed_min = scroll_cfg.get("speed_min", 1)
        self._scroll_speed_max = scroll_cfg.get("speed_max", 10)
        self._scroll_ramp_ms = scroll_cfg.get("acceleration_ramp_ms", 300)
        self._scroll_iv = scroll_cfg.get("interval_ms", 50)
        self._scroll_dir_cfg = {d: scroll_cfg.get(d, {}) for d in ("up", "down", "left", "right")}

        # 交互区域
        zone_cfg = cfg.get("interaction_zone", {})
        self._zone_enabled = zone_cfg.get("enabled", False)
        self._zone = (
            zone_cfg.get("x_min", 0.0),
            zone_cfg.get("y_min", 0.0),
            zone_cfg.get("x_max", 1.0),
            zone_cfg.get("y_max", 1.0),
        )

        # 状态
        self._state = self.IDLE
        self._smooth = None
        self._cursor = None
        self._last_nx = 0.0
        self._last_ny = 0.0
        self._prev_nx = 0.0
        self._prev_ny = 0.0
        # snap_targeting 状态 (alpha)
        snap = cfg.get("snap_targeting", {})
        self._snap_enabled = snap.get("enabled", True)
        self._quad_enabled = snap.get("quad_enabled", False)
        self._dead = float(snap.get("dead_zone", self._dead))
        self._last_dead_nx = None
        self._last_dead_ny = None
        self._last_cursor_abs = None
        q = snap.get("quad", {})
        self._quad_corners = [
            tuple(q.get("tl", [0.15, 0.15])),
            tuple(q.get("tr", [0.85, 0.15])),
            tuple(q.get("br", [0.85, 0.85])),
            tuple(q.get("bl", [0.15, 0.85])),
        ]
        self._dwell_enabled = snap.get("dwell_enabled", True)
        self._dwell_ms = int(snap.get("dwell_ms", 600))
        self._lock_radius_px = float(snap.get("lock_radius_px", 18))
        self._magnet_enabled = snap.get("magnet_enabled", False)
        self._magnet_grid_px = float(snap.get("magnet_grid_px", 4))
        self._last_target_cursor = None
        self._dwell_since = None
        self._dwell_fire = False
        # 校准模式抑制: 进入校准(设死点)时暂停所有鼠标动作, 避免自动点击误触屏幕元素
        self._suppress_actions = False
        self._counter = {}
        self._fired = {}
        self._last_click_ms = {}
        self._last_scroll_ts = 0.0
        self._scroll_start_ts = 0.0
        self._scroll_dir_current = None
        self._held_left = False
        self._held_right = False
        self._pinch_active = None  # "left" / "right" / None
        self._pinch_start_ts = 0.0
        self._last_pinch_release_ts = 0.0
        # ===== 单指弯曲控制 (食指弯→按住/释放，无名指/小拇指弯→持续滚动
        self._bend_confirm_frames = cfg.get("bend_confirm_frames", 3)
        self._scroll_iv_ring_pinky = cfg.get("bend_scroll_interval_ms", 60)  # 无名指/小拇指滚动节流
        self._bend_scroll_step = cfg.get("bend_scroll_step", 3)  # 无名指/小拇指单次滚动步数(正值向下滚动 dy>0 向下
        self._prev_finger_bent = {"index": False, "middle": False, "ring": False, "pinky": False}
        self._bend_counter = {"index": 0, "middle": 0, "ring": 0, "pinky": 0}
        self._last_bend_scroll_ts = 0.0
        self._update_mapping()

        # v6 ML 分类器 + 投票
        self._ml_classifier = MLGestureClassifier()
        self._gesture_voter = GestureVoter(window_size=5, confirm_frames=3)

    @property
    def state(self):
        return self._state

    def set_suppress_actions(self, on):
        """设置校准/设死点模式: 为 True 时暂停所有鼠标动作, 仅保留光标预览。"""
        self._suppress_actions = bool(on)
        if on:
            # 避免残留按住状态在校准结束后误放/误点
            self._dwell_fire = False
            self._dwell_since = None
            self._held_left = False
            self._held_right = False
            self._pinch_active = None

    def _update_mapping(self):
        self._k = min(self._sw / self._fw, self._sh / self._fh)
        self._ox = (self._sw - self._fw * self._k) / 2.0
        self._oy = (self._sh - self._fh * self._k) / 2.0

    def _to_screen(self, nx, ny):
        return (
            self._ox + nx * self._fw * self._k,
            self._oy + ny * self._fh * self._k,
        )

    def _dist(self, a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    def _dist3d(self, a, b):
        return math.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2 + (a[2]-b[2])**2)

    def _angle_deg(self, a, b, c):
        """计算三点夹角(度), b 为顶点。对齐 Android angleDeg"""
        v1x, v1y = a[0] - b[0], a[1] - b[1]
        v2x, v2y = c[0] - b[0], c[1] - b[1]
        dot = v1x * v2x + v1y * v2y
        m1 = math.hypot(v1x, v1y)
        m2 = math.hypot(v2x, v2y)
        if m1 < 1e-6 or m2 < 1e-6:
            return 0.0
        cos_v = max(-1.0, min(1.0, dot / (m1 * m2)))
        return math.degrees(math.acos(cos_v))

    def _finger_angles(self, lms):
        """计算四指 MCP-PIP-DIP 关节角度, 对齐 Android"""
        return {
            "index": self._angle_deg(lms[5], lms[6], lms[7]),
            "middle": self._angle_deg(lms[9], lms[10], lms[11]),
            "ring": self._angle_deg(lms[13], lms[14], lms[15]),
            "pinky": self._angle_deg(lms[17], lms[18], lms[19]),
        }

    def _is_pinch_candidate(self, angle):
        """半弯曲状态(90-130°)才是捏合候选, 对齐 Android isPinchCandidate"""
        return self.PINCH_MIN_ANGLE <= angle <= self.PINCH_MAX_ANGLE

    def _hand_center(self, lms):
        pts = [lms[i] for i in self.PALM_POINTS if i < len(lms)]
        if not pts:
            return lms[self._cp] if len(lms) > self._cp else (0.5, 0.5)
        return (
            sum(p[0] for p in pts) / len(pts),
            sum(p[1] for p in pts) / len(pts),
        )

    def _palm_width(self, lms):
        if len(lms) < 18:
            return 0.3
        return self._dist(lms[5], lms[17])

    def _finger_states(self, lms):
        """手指伸出判定, 对齐 Android GestureClassifier (关节角度法)

        食指/中指/无名指/小指: MCP-PIP-DIP 角度 > 135° 视为伸直
        拇指: 关节角度 > 130° 且 拇指尖到食指根归一化距离 > 0.35
        """
        states = {}
        if len(lms) < 21:
            return states
        palm_w = self._palm_width(lms)
        angles = self._finger_angles(lms)
        for name in ("index", "middle", "ring", "pinky"):
            states[name] = angles[name] > self.FINGER_EXTENDED_ANGLE
        thumb_angle = self._angle_deg(lms[1], lms[2], lms[3])
        norm_d = self._dist(lms[4], lms[5]) / palm_w if palm_w > 1e-6 else 0.0
        states["thumb"] = (thumb_angle > self.THUMB_EXTENDED_ANGLE) and (norm_d > self.THUMB_EXTENDED_DIST)
        return states

    def _finger_pattern(self, states, finger):
        others = [name for name in states if name != finger]
        return states.get(finger, False) and not any(states.get(name, False) for name in others)

    def _fist(self, states):
        fingers = ("index", "middle", "ring", "pinky")
        return states and not any(states.get(name, False) for name in fingers)

    # ===== 动态平滑 =====

    def _smooth_dynamic(self, nx, ny):
        """根据移动速度自适应调整平滑系数"""
        if self._smooth is None:
            self._smooth = (nx, ny)
            return self._smooth

        speed = math.hypot(nx - self._smooth[0], ny - self._smooth[1])
        if self._dynamic_smoothing:
            if speed > self._speed_threshold:
                alpha = self._fast_alpha
            else:
                alpha = self._slow_alpha
        else:
            alpha = self._position_alpha

        self._smooth = (
            alpha * nx + (1 - alpha) * self._smooth[0],
            alpha * ny + (1 - alpha) * self._smooth[1],
        )
        return self._smooth

    # ===== 坐标映射 =====

    def _apply_zone(self, nx, ny):
        """将归一化坐标映射到交互区域内"""
        if not self._zone_enabled:
            return nx, ny
        x_min, y_min, x_max, y_max = self._zone
        zone_w = x_max - x_min
        zone_h = y_max - y_min
        if zone_w < 1e-6 or zone_h < 1e-6:
            return nx, ny
        mapped_x = x_min + nx * zone_w
        mapped_y = y_min + ny * zone_h
        return mapped_x, mapped_y

    def _map_cursor(self, nx, ny):
        """归一化坐标 (nx, ny in [0,1]) → 屏幕像素坐标.

        正确的坐标映射:
          - 手势归一化坐标 [0,1] 直接代表用户的有效手势活动范围,
            应该线性铺满整个屏幕 [0, sw-1] x [0, sh-1].
          - 不再使用旧的 _to_screen() (它把视频画面 letterbox 到屏幕, 导致
            两侧/上下留出黑边偏移, 再叠加 abs_gain=1.8 就出现你看到的缩放关系).
          - relative 模式位移也基于屏幕宽高, 不再乘 fw*k (旧公式相对移动会很慢).
        """
        nx, ny = self._apply_zone(nx, ny)
        sw, sh = float(self._sw), float(self._sh)

        if self._mode == "relative":
            dx = nx - self._last_nx
            dy = ny - self._last_ny
            if math.hypot(dx, dy) < self._dead:
                dx = dy = 0.0
            # 归一化位移 * 屏幕尺寸 * 增益 = 像素位移 (旧的 fw*k 导致相对速度严重偏小)
            cur = self._cursor if self._cursor else (nx * sw, ny * sh)
            x = cur[0] + dx * sw * self._gain
            y = cur[1] + dy * sh * self._gain
            x = max(0.0, min(sw, x))
            y = max(0.0, min(sh, y))
            self._last_nx, self._last_ny = nx, ny
            return (x, y)

        # --- absolute 模式 ---
        # 1) 四边形控制区域: 手在四边形内 -> 映射到全屏 (可控性核心)
        if self._snap_enabled and self._quad_enabled:
            if inside_quad((nx, ny), self._quad_corners):
                x, y = quad_map_to_screen((nx, ny), self._quad_corners, sw, sh)
            else:
                # 手在四边形外: 保持上次光标, 不跳
                if self._last_cursor_abs is not None:
                    return self._last_cursor_abs
                x, y = nx * sw, ny * sh
        else:
            # 2) 无四边形: 1:1 全屏铺满
            x, y = nx * sw, ny * sh
            # 3) 可选 abs_gain: 以屏幕中心为锚放大
            if self._abs_gain and self._abs_gain != 1.0:
                x = sw / 2.0 + (x - sw / 2.0) * self._abs_gain
                y = sh / 2.0 + (y - sh / 2.0) * self._abs_gain
        # 4) 死区防抖 (absolute 模式补上): 归一化位移小于阈值则不动
        if self._dead > 0:
            if (self._last_dead_nx is not None and self._last_dead_ny is not None and
                    abs(nx - self._last_dead_nx) < self._dead and
                    abs(ny - self._last_dead_ny) < self._dead and
                    self._last_cursor_abs is not None):
                return self._last_cursor_abs
            self._last_dead_nx, self._last_dead_ny = nx, ny
        self._last_cursor_abs = (x, y)
        x = max(0.0, min(sw, x))
        y = max(0.0, min(sh, y))
        return (x, y)

    def _apply_targeting(self, nx, ny, cursor, now):
        """磁铁网格 + 停留自动点击 (左键)。返回可能被吸附后的 cursor。"""
        if not self._snap_enabled:
            self._dwell_since = None
            self._dwell_fire = False
            return cursor
        # 磁铁网格: 慢速时把光标吸附到细网格 (可选)
        if self._magnet_enabled and self._magnet_grid_px > 0:
            g = self._magnet_grid_px
            cursor = (round(cursor[0] / g) * g, round(cursor[1] / g) * g)
        # 停留检测: 光标在锁定半径内保持 dwell_ms 即触发左键
        if self._last_target_cursor is None:
            self._last_target_cursor = cursor
            self._dwell_since = now
        dist = math.hypot(cursor[0] - self._last_target_cursor[0],
                          cursor[1] - self._last_target_cursor[1])
        if dist <= self._lock_radius_px:
            if self._dwell_since is None:
                self._dwell_since = now
            if self._dwell_enabled and (now - self._dwell_since) >= self._dwell_ms:
                if not self._dwell_fire:
                    self._dwell_fire = True
                self._dwell_since = None  # 复位, 避免连续点击
        else:
            self._dwell_since = None
            self._last_target_cursor = cursor
        return cursor

    # ===== 捏合检测 =====

    def _detect_pinch(self, lms, states) -> Tuple[Optional[str], float]:
        """
        捏合检测。根据控制点是否为拇指, 采用不同策略:

        control_point == 4 (大拇指控光标):
          - 拇指不参与捏合 (专控位置, 避免点击时光标偏移)
          - 移除"拇指独立伸出"守卫 (拇指必须伸出以控光标)
          - 左键 = 食指+中指捏合
          - 右键 = 中指+无名指捏合

        control_point == 8 (食指控光标, 默认 / 对齐 Android):
          - 拇指独立伸出时不检测 (防单指误判)
          - 角度守卫: 目标手指半弯曲(90-130°)
          - 左键 = 拇指+食指
          - 右键 = 食指+中指
        """
        if len(lms) < 21:
            return None, 0.0

        palm_w = self._palm_width(lms)
        if palm_w < 1e-6:
            return None, 0.0

        angles = self._finger_angles(lms)

        if self._control_is_thumb:
            return self._detect_pinch_thumb_control(lms, angles, palm_w)
        else:
            return self._detect_pinch_android_align(lms, states, angles, palm_w)

    def _detect_pinch_thumb_control(self, lms, angles, palm_w) -> Tuple[Optional[str], float]:
        """大拇指控光标时的捏合检测: 食指+中指=左键, 中指+无名指=右键。拇指不参与, 无拇指独立伸出守卫。"""
        best_type = None
        best_d = float("inf")

        pairs = [
            (8, 12, "index", "middle", "left"),
            (12, 16, "middle", "ring", "right"),
        ]
        for idx1, idx2, f1, f2, mouse_btn in pairs:
            # v5: 至少一根手指角度 > 80° (不是完全卷曲)
            if angles.get(f1, 0) < 80.0 and angles.get(f2, 0) < 80.0:
                continue
            d = self._dist3d(lms[idx1], lms[idx2]) / palm_w
            if d < self.FINGER_PINCH_DIST_THRESHOLD and d < best_d:
                best_d = d
                best_type = mouse_btn

        if best_type is None:
            return None, 0.0
        area = max(0.0, 1.0 - best_d / self.FINGER_PINCH_DIST_THRESHOLD)
        return best_type, area

    def _detect_pinch_android_align(self, lms, states, angles, palm_w) -> Tuple[Optional[str], float]:
        """食指控光标时, 对齐 Android GestureClassifier v5。
        v5 改进: 不再要求拇指未伸出; 非拇指捏合增加角度守卫 + 更严格阈值。"""
        thumb_tip = lms[4]
        best_type = None
        best_d = float("inf")

        # === 拇指与各手指 (始终检测, 不要求拇指未伸出) ===
        for tip_idx, fname in [(8, "index"), (12, "middle"), (16, "ring"), (20, "pinky")]:
            d = self._dist3d(thumb_tip, lms[tip_idx]) / palm_w
            if d < self.PINCH_DIST_THRESHOLD and d < best_d:
                best_d = d
                best_type = "thumb_" + fname

        # === 非拇指成对 (v5: 角度守卫 + 严格阈值) ===
        pair_targets = [
            (8, 12, "index", "middle"),
            (8, 16, "index", "ring"),
            (8, 20, "index", "pinky"),
            (12, 16, "middle", "ring"),
            (12, 20, "middle", "pinky"),
            (16, 20, "ring", "pinky"),
        ]
        for idx1, idx2, f1, f2 in pair_targets:
            # 至少一根手指角度 > 80° (不是完全卷曲)
            if angles.get(f1, 0) < 80.0 and angles.get(f2, 0) < 80.0:
                continue
            d = self._dist3d(lms[idx1], lms[idx2]) / palm_w
            if d < self.FINGER_PINCH_DIST_THRESHOLD and d < best_d:
                best_d = d
                best_type = f1 + "_" + f2

        if best_type is None:
            return None, 0.0
        area = max(0.0, 1.0 - best_d / self.PINCH_DIST_THRESHOLD)
        if best_type == "thumb_index":
            return "left", area
        if best_type == "index_middle":
            return "right", area
        return None, 0.0

    def _check_pinch_exit(self, lms) -> bool:
        """检查当前捏合是否已释放 (exit 阈值 = enter × 1.5, 避免抖动)"""
        if self._pinch_active is None:
            return True
        palm_w = self._palm_width(lms)
        if palm_w < 1e-6:
            return True
        exit_th_thumb = self.PINCH_DIST_THRESHOLD * 1.5
        exit_th_finger = self.FINGER_PINCH_DIST_THRESHOLD * 1.5
        if self._pinch_active == "left":
            d = self._dist3d(lms[4], lms[8]) / palm_w
            return d > exit_th_thumb  # 拇指-食指使用 thumb 阈值
        if self._pinch_active == "right":
            d = self._dist3d(lms[8], lms[12]) / palm_w
            return d > exit_th_finger  # 食指-中指使用 finger 阈值
        return True

    # ===== 四方向滚动 =====

    def _detect_scroll_direction(self, lms, states) -> Optional[str]:
        """检测拇指方向, 返回 "up"/"down"/"left"/"right"/None"""
        if not states.get("thumb", False):
            return None
        if self._fist(states):
            return None
        # 至少两指蜷曲
        curled = [n for n in ("index", "middle", "ring", "pinky")
                  if not states.get(n, False)]
        if len(curled) < 2:
            return None

        thumb_tip = lms[4]
        thumb_mcp = lms[2]
        wrist = lms[0]
        palm = self._hand_center(lms)

        # 拇指尖相对于掌心的方向向量
        dx = thumb_tip[0] - palm[0]
        dy = thumb_tip[1] - palm[1]
        angle = math.degrees(math.atan2(-dy, dx))  # 屏幕坐标系 y 翻转

        # 四方向判定 (±45° 范围)
        if 45 <= angle <= 135:
            direction = "up"
        elif -45 <= angle <= 45:
            direction = "right"
        elif -135 <= angle < -45:
            direction = "down"
        else:
            direction = "left"

        # 检查是否启用
        dir_cfg = self._scroll_dir_cfg.get(direction, {})
        if not dir_cfg.get("enabled", True):
            return None

        return direction

    def _calc_scroll_speed(self, lms, direction, now) -> int:
        """
        动态滚动速度: 与拇指倾斜角度成比例
        角度范围 0-60° → 速度 0-100%
        加速度控制: 开始滚动后 300ms 内线性加速
        """
        thumb_tip = lms[4]
        palm = self._hand_center(lms)
        dy = abs(thumb_tip[1] - palm[1])
        dx = abs(thumb_tip[0] - palm[0])

        # 倾斜角度 (0=完全水平/垂直, 60=最大偏转)
        if direction in ("up", "down"):
            tilt = math.degrees(math.atan2(dx, max(dy, 1e-6)))
        else:
            tilt = math.degrees(math.atan2(dy, max(dx, 1e-6)))

        # 角度映射到速度比例 (0-60° → 0-1)
        speed_ratio = max(0.0, min(1.0, (self._scroll_angle_range - tilt) / self._scroll_angle_range))

        # 加速度控制
        elapsed = now - self._scroll_start_ts
        ramp = min(1.0, elapsed / self._scroll_ramp_ms) if self._scroll_ramp_ms > 0 else 1.0

        speed = int(self._scroll_speed_min + 
                    (self._scroll_speed_max - self._scroll_speed_min) * speed_ratio * ramp)
        return max(self._scroll_speed_min, speed)

    # ===== 确认与防抖 =====

    def _confirmed(self, key, cond, frames):
        if cond:
            self._counter[key] = self._counter.get(key, 0) + 1
        else:
            self._counter[key] = 0
            self._fired[key] = False
        return self._counter[key] >= frames and not self._fired.get(key, False)

    def _cooldown_ready(self, key, now, cooldown_ms=None):
        cd = cooldown_ms or self._click_cooldown_ms
        last = self._last_click_ms.get(key, -1e9)
        if now - last < cd:
            return False
        self._last_click_ms[key] = now
        return True

    def _debounce_ready(self, now):
        """捏合防抖: 释放后需等待 debounce_ms 才能再次触发"""
        return now - self._last_pinch_release_ts >= self._pinch_debounce_ms

    # ===== 主处理流程 =====

    def _gesture_flags(self, hr, states):
        lms = hr.landmarks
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

    def _thumb_direction(self, lms, states, up=True):
        if not states.get("thumb", False):
            return False
        if self._fist(states):
            return False
        curled = [n for n in ("index", "middle", "ring", "pinky") if not states.get(n, False)]
        if len(curled) < 2:
            return False
        thumb_tip = lms[4]
        wrist = lms[0]
        palm = self._hand_center(lms)
        if up:
            return thumb_tip[1] < palm[1] - 0.05 and thumb_tip[1] < wrist[1] - 0.03
        return thumb_tip[1] > wrist[1] + 0.02 and thumb_tip[1] > palm[1] + 0.05

    def process(self, hr: HandResult) -> MapperOutput:
        out = MapperOutput()

        if not hr.present:
            self._state = self.IDLE
            self._smooth = None
            self._cursor = None
            self._counter.clear()
            self._fired.clear()
            self._last_click_ms.clear()
            self._pinch_active = None
            self._scroll_dir_current = None
            self._gesture_voter.reset()  # v6: 手消失时重置投票状态
            if self._held_left:
                out.actions.append(("release", "left"))
                self._held_left = False
            if self._held_right:
                out.actions.append(("release", "right"))
                self._held_right = False
            out.gesture_label = "no_hand"
            out.feedback = {"state": "IDLE", "gesture": "none"}
            return out

        lms = hr.landmarks
        now = hr.ts_ms

        if len(lms) <= self._cp:
            return out

        # v6 ML 手势分类 + 滑动窗口投票
        ml_gesture = self._ml_classifier.predict(lms)
        stable_gesture = self._gesture_voter.vote(ml_gesture)

        # 指尖跟踪 (control_point, 默认 4 = 大拇指指尖)
        fingertip = lms[self._cp]
        nx, ny = self._smooth_dynamic(fingertip[0], fingertip[1])
        cursor = self._map_cursor(nx, ny)
        cursor = self._apply_targeting(nx, ny, cursor, now)
        out.cursor = cursor
        self._state = self.TRACKING
        self._last_nx, self._last_ny = nx, ny

        states = self._finger_states(lms)
        actions = out.actions

        # ===== 单指弯曲控制 (最高优先级)
        #   中指弯曲 → 单击右键 (边沿触发)
        #   无名指弯曲 → 持续向下滚动 (节流)
        #   小拇指弯曲 → 持续向上滚动 (节流)
        # states[name] == True 表示 伸直, False 表示 弯曲
        raw_bent = {
            "index":  not states.get("index",  False),
            "middle": not states.get("middle", False),
            "ring":   not states.get("ring",   False),
            "pinky":  not states.get("pinky",  False),
        }
        confirmed_bent = {}
        for fname, bent in raw_bent.items():
            if bent:
                self._bend_counter[fname] = self._bend_counter.get(fname, 0) + 1
            else:
                self._bend_counter[fname] = 0
            confirmed_bent[fname] = self._bend_counter[fname] >= self._bend_confirm_frames

        # 中指弯曲 -> 所在位置单击右键 (边沿触发)
        if confirmed_bent["middle"] and not self._prev_finger_bent["middle"]:
            actions.append(("click", "right"))

        # 无名指 / 小拇指: 持续触发 (节流)
        ring_bent  = confirmed_bent["ring"]
        pinky_bent = confirmed_bent["pinky"]
        if (ring_bent or pinky_bent) and now - self._last_bend_scroll_ts >= self._scroll_iv_ring_pinky:
            dy = 0
            if ring_bent:
                dy += self._bend_scroll_step
            if pinky_bent:
                dy -= self._bend_scroll_step
            if dy != 0:
                actions.append(("scroll", 0, dy))
                self._state = self.SCROLLING
                self._last_bend_scroll_ts = now

        # 保存已确认的弯曲状态, 用于下次边沿检测
        self._prev_finger_bent = dict(confirmed_bent)

        # 停留自动点击 (左键), 仅在无按住/无滚动时触发
        if self._dwell_fire and not self._held_left and not self._held_right \
                and not any(confirmed_bent.values()):
            actions.append(("click", "left"))
            self._dwell_fire = False

        # ===== 捏合检测 / 滚动 (仅当食指/中指/无名指/小拇指都未弯曲时, 保留原有方案作备用)
        pinch_bypass = (self._held_left or self._held_right or ring_bent or pinky_bent)

        if not pinch_bypass:
            if self._pinch_active is not None:
                # 检查当前捏合是否释放
                if self._check_pinch_exit(lms):
                    self._last_pinch_release_ts = now
                    if self._pinch_active == "left" and self._held_left:
                        actions.append(("release", "left"))
                        self._held_left = False
                    elif self._pinch_active == "right" and self._held_right:
                        actions.append(("release", "right"))
                        self._held_right = False
                    self._pinch_active = None
                    self._state = self.TRACKING
            else:
                # 检测新捏合
                pinch_type, area = self._detect_pinch(lms, states)
                contact_min = self._pinch_left_cfg.get("contact_area_min", 0.30)

                if pinch_type and area >= contact_min and self._debounce_ready(now):
                    if pinch_type == "left":
                        if self._confirmed("pinch_left", True, self._finger_confirm_frames):
                            if not self._held_left:
                                actions.append(("press", "left"))
                                self._held_left = True
                                self._pinch_active = "left"
                                self._pinch_start_ts = now
                                self._state = self.DRAGGING
                                self._fired["pinch_left"] = True
                    elif pinch_type == "right":
                        if self._confirmed("pinch_right", True, self._finger_confirm_frames):
                            if self._cooldown_ready("pinch_right", now, self._click_cooldown_ms):
                                actions.append(("click", "right"))
                                self._held_right = True
                                self._pinch_active = "right"
                                self._pinch_start_ts = now
                                self._state = self.PINCH_RIGHT
                                self._fired["pinch_right"] = True
                else:
                    self._counter["pinch_left"] = 0
                    self._counter["pinch_right"] = 0
                    self._fired["pinch_left"] = False
                    self._fired["pinch_right"] = False

        # ===== 四方向滚动 (仅当无名指/小拇指都没弯时, 保留原拇指方向滚动备用)
        if not pinch_bypass and self._scroll_enabled and self._pinch_active is None:
            scroll_dir = self._detect_scroll_direction(lms, states)
            if scroll_dir:
                if self._scroll_dir_current != scroll_dir:
                    self._scroll_dir_current = scroll_dir
                    self._scroll_start_ts = now

                if now - self._last_scroll_ts >= self._scroll_iv:
                    speed = self._calc_scroll_speed(lms, scroll_dir, now)
                    dir_cfg = self._scroll_dir_cfg.get(scroll_dir, {})
                    dx = dir_cfg.get("dx", 0) * speed
                    dy = dir_cfg.get("dy", 0) * speed
                    actions.append(("scroll", dx, dy))
                    self._last_scroll_ts = now
                    self._state = self.SCROLLING
            else:
                self._scroll_dir_current = None

        # ===== 张开手掌释放 (与单指弯曲不冲突, 保留兜底)
        flags = self._gesture_flags(hr, states)
        if flags["open_palm"]:
            if self._held_left:
                actions.append(("release", "left"))
                self._held_left = False
            if self._held_right:
                actions.append(("release", "right"))
                self._held_right = False
            self._pinch_active = None

        # ===== 反馈数据: 同时显示单指弯曲状态
        active_gestures = []
        # 单指弯曲状态优先显示
        if confirmed_bent["middle"]:  active_gestures.append("中指弯(单击右键)")
        if confirmed_bent["ring"]:    active_gestures.append("无名指弯(下滚)")
        if confirmed_bent["pinky"]:   active_gestures.append("小拇指弯(上滚)")
        if self._pinch_active == "left":      active_gestures.append("左键拖动")
        if self._pinch_active == "right":     active_gestures.append("右键点击")
        if self._scroll_dir_current:          active_gestures.append(f"滚动:{self._scroll_dir_current}")
        if not active_gestures:               active_gestures.append("跟踪中")

        out.gesture_label = f"[{stable_gesture or ml_gesture}] " + "+".join(active_gestures)

        tracking_point_name = (f"大拇指指尖 (KP{self._cp})"
                               if self._control_is_thumb
                               else f"食指指尖 (KP{self._cp})")
        # 新的单指弯曲控制说明
        help_texts = [
            f"{('大拇指' if self._control_is_thumb else '食指')} 移动 → 光标",
            "食指+拇指 捏合 → 按住左键拖动, 松开抬起",
            "中指 弯曲 → 单击右键",
            "无名指 弯曲 → 持续向下滚动",
            "小拇指 弯曲 → 持续向上滚动",
            "光标停留 → 自动左键点击",
        ]

        out.feedback = {
            "state": self._state,
            "gesture": out.gesture_label,
            "ml_raw": ml_gesture,
            "ml_stable": stable_gesture,
            "cursor": (round(cursor[0]), round(cursor[1])) if cursor else None,
            # 调试: 映射前的归一化坐标 (0~1) + 屏幕尺寸, 便于查缩放/偏移问题
            "raw_norm_point": (round(nx, 4), round(ny, 4)),
            "screen_size": (self._sw, self._sh),
            "mapping_mode": self._mode,
            "abs_gain": self._abs_gain,
            "tracking_point": tracking_point_name,
            "control_point_kp": self._cp,
            "help_texts": help_texts,
            "pinch_active": self._pinch_active,
            "scroll_direction": self._scroll_dir_current,
            "finger_states": states,
            "finger_bent": confirmed_bent,
        }

        out.keypoints = self._build_keypoints(hr, states=states, mode=self._strategy)
        self._cursor = cursor
        # 校准/设死点模式: 丢弃所有鼠标动作, 仅保留光标预览, 避免自动点击误触屏幕
        if self._suppress_actions:
            out.actions.clear()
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

    # ===== 兼容旧策略 =====

    def _process_palm_finger(self, hr, out):
        return self.process(hr)

    def _process_model_gesture(self, hr, out):
        return self.process(hr)
