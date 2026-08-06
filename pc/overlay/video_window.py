"""
PC 端视频窗口 + 骨架渲染 + 实时状态反馈

低延迟策略:
- render_signal 会自动丢旧帧 —— worker 每 33ms (30fps) 时基, 中间没到时间就直接 drop 掉, 永远只画最新那 1 帧, 不阻塞主线程也不累积.
- 显示不影响主跟随, 鼠标移动手势识别/识别/控制 (手势控制.
"""
from collections import deque
import math
import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QPointF
from PyQt6.QtGui import QColor, QImage, QPainter, QPen, QFont, QBrush, QPolygonF, QPixmap, QIcon
from PyQt6.QtWidgets import QWidget

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]

HAND_COLORS = [
    QColor(48, 255, 48),
    QColor(48, 144, 255),
]
HAND_POINT_COLORS = [
    QColor(255, 255, 0),
    QColor(0, 255, 255),
]


class VideoWindow(QWidget):
    update_signal = pyqtSignal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GestureMouse - 实时监控")
        self.resize(960, 540)
        self._frame = None
        self._keypoints = None
        self._mirror_display = True
        self._interaction_zone = None  # (x_min, y_min, x_max, y_max) 归一化
        self._calib_mode = False
        self._recording_anchors = False
        self._anchor_index = 0
        self._anchors = []            # 已录入锚点 (视频原始归一化坐标, 已去镜像)
        self._calib_callbacks = {}    # {"on_save": fn, "on_control_point": fn}
        self._control_point = 4
        self._control_point_options = [4, 8, 12, 16, 20]
        self._anchor_hold_since = None
        self._anchor_hold_pos = None
        self._fps = 0.0
        self._frame_count = 0
        self._logo_pixmap = None  # LOGO 水印 (可空, 不存在则完全不绘制)
        # 接收端丢帧: worker 发得再快, render 队列永远只留最新 1 帧; 旧的直接丢.
        self._latest = deque(maxlen=1)
        self._fps_timer = QTimer(self)
        self._fps_timer.timeout.connect(self._update_fps)
        self._fps_timer.start(1000)
        self._render_timer = QTimer(self)
        # 渲染时基锁定 30ms = 33 FPS (用户预览够用, 省 CPU/GPU).
        # 真实鼠标跟随在 worker 线程独立跑, 不受这个渲染 FPS 影响.
        self._render_timer.timeout.connect(self._flush_latest)
        self._render_timer.start(30)
        self.update_signal.connect(self._on_update)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_logo(self, logo_path):
        """挂载 LOGO:
        - 成功: 任务栏/Alt+Tab 显示这个图标, 画面左上角加半透明水印
        - 失败 (文件不存在/损坏/非图片): 静默跳过, 不影响主功能
        """
        if not logo_path:
            return "skip: empty path"
        pm = QPixmap(logo_path)
        if pm.isNull():
            return f"skip: QPixmap null (file missing or invalid: {logo_path})"
        self._logo_pixmap = pm
        try:
            self.setWindowIcon(QIcon(pm))
        except Exception:
            pass
        return f"ok: loaded logo {pm.width()}x{pm.height()}"

    def set_mirror_display(self, enabled):
        self._mirror_display = enabled

    def set_interaction_zone(self, zone):
        self._interaction_zone = zone

    def set_calibration_callbacks(self, on_save=None, on_control_point=None,
                                  on_calib_toggle=None):
        self._calib_callbacks["on_save"] = on_save
        self._calib_callbacks["on_control_point"] = on_control_point
        self._calib_callbacks["on_calib_toggle"] = on_calib_toggle

    def set_control_point(self, kp):
        self._control_point = int(kp)

    def set_control_point_options(self, options):
        self._control_point_options = list(options)

    def _update_fps(self):
        self._fps = self._frame_count
        self._frame_count = 0

    def _on_update(self, frame, keypoints):
        # 接收端异步 + 只保留最新: 旧帧直接被 deque maxlen=1 丢掉.
        self._latest.append((frame, keypoints))

    def _flush_latest(self):
        if not self._latest:
            return
        frame, keypoints = self._latest.pop()
        self._frame = frame
        self._keypoints = keypoints
        self._frame_count += 1
        if self._calib_mode and self._recording_anchors:
            self._maybe_capture_anchor(self._frame, self._keypoints)
        self.update()

    def _control_point_display(self, kp, ox, oy, draw_w, draw_h):
        """返回当前跟踪点的手势显示坐标。无手/越界返回 None。"""
        if not kp:
            return None
        hands = kp.get("hands")
        if isinstance(hands, list) and hands:
            lx = hands[0].get("lx", [])
            ly = hands[0].get("ly", [])
        else:
            lx = kp.get("lx", [])
            ly = kp.get("ly", [])
        if len(lx) <= self._control_point:
            return None
        x = lx[self._control_point]
        y = ly[self._control_point]
        if self._mirror_display:
            x = 1.0 - x
        return (ox + x * draw_w, oy + y * draw_h)

    def _maybe_capture_anchor(self, frame, keypoints):
        """跟踪点在某位置停留 ~1s 则记录该锚点并推进到下一个。"""
        if frame is None or keypoints is None:
            return
        import time as _t
        now = _t.monotonic()
        h, w = frame.shape[:2]
        ox, oy, draw_w, draw_h = self._letterbox(w, h)
        disp = self._control_point_display(keypoints, ox, oy, draw_w, draw_h)
        if disp is None:
            self._anchor_hold_since = None
            return
        if self._anchor_hold_since is None:
            self._anchor_hold_since = now
            self._anchor_hold_pos = disp
            return
        moved = math.hypot(disp[0] - self._anchor_hold_pos[0],
                           disp[1] - self._anchor_hold_pos[1])
        if moved > 4:
            self._anchor_hold_since = now
            self._anchor_hold_pos = disp
            return
        if now - self._anchor_hold_since >= 1.0:
            # 反推视频原始归一化坐标: 先减掉 letterbox 黑边偏移 (ox/oy), 再除 draw 尺寸
            raw_x = (disp[0] - ox) / draw_w
            raw_y = (disp[1] - oy) / draw_h
            if self._mirror_display:
                raw_x = 1.0 - raw_x
            self._anchors.append((raw_x, raw_y))
            self._anchor_index += 1
            self._anchor_hold_since = None
            self._anchor_hold_pos = None
            if self._anchor_index >= 4:
                self._recording_anchors = False

    def _letterbox(self, img_w, img_h):
        win_w = self.width()
        win_h = self.height()
        # 左侧 70% 显示视频, 右侧 30% 显示状态面板
        video_w = int(win_w * 0.70)
        scale = min(video_w / img_w, win_h / img_h)
        draw_w = int(img_w * scale)
        draw_h = int(img_h * scale)
        ox = (video_w - draw_w) // 2
        oy = (win_h - draw_h) // 2
        return ox, oy, draw_w, draw_h

    def _draw_hand(self, p, lx, ly, ox, oy, draw_w, draw_h, hand_idx):
        if not lx or not ly or len(lx) < 21:
            return
        color_idx = min(hand_idx, len(HAND_COLORS) - 1)
        line_color = HAND_COLORS[color_idx]
        point_color = HAND_POINT_COLORS[color_idx]

        pts = []
        for i in range(len(lx)):
            x = lx[i]
            if self._mirror_display:
                x = 1.0 - x
            pts.append((ox + x * draw_w, oy + ly[i] * draw_h))

        pen = QPen(line_color, 2)
        p.setPen(pen)
        for a, b in HAND_CONNECTIONS:
            if a < len(pts) and b < len(pts):
                p.drawLine(int(pts[a][0]), int(pts[a][1]),
                           int(pts[b][0]), int(pts[b][1]))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(point_color)
        for x, y in pts:
            p.drawEllipse(int(x) - 3, int(y) - 3, 6, 6)

        # 高亮跟踪点 (从全局 feedback 读取 control_point_kp, 默认为 KP4=大拇指指尖)
        global_kp = self._keypoints
        global_fb = global_kp.get("feedback", {}) if isinstance(global_kp, dict) else {}
        cp = global_fb.get("control_point_kp", 4)
        if isinstance(cp, int) and 0 <= cp < len(pts):
            p.setBrush(QColor(255, 100, 255))
            p.drawEllipse(int(pts[cp][0]) - 6, int(pts[cp][1]) - 6, 12, 12)

    def _draw_status_panel(self, p, kp, win_w, win_h):
        """右侧状态面板"""
        panel_x = int(win_w * 0.70)
        panel_w = win_w - panel_x
        p.fillRect(panel_x, 0, panel_w, win_h, QColor(30, 30, 35))

        p.setPen(QColor(255, 255, 255))
        font_title = QFont("Consolas", 11, QFont.Weight.Bold)
        p.setFont(font_title)
        p.drawText(panel_x + 10, 25, "=== 系统状态 ===")

        font_body = QFont("Consolas", 9)
        p.setFont(font_body)

        y = 50
        line_h = 20

        feedback = kp.get("feedback", {}) if kp else {}

        p.setPen(QColor(100, 255, 100))
        p.drawText(panel_x + 10, y, f"FPS: {self._fps}")
        y += line_h

        gesture_label = kp.get("gesture_label", "") if kp else ""
        p.setPen(QColor(255, 255, 0))
        p.drawText(panel_x + 10, y, f"手势: {gesture_label}")
        y += line_h

        p.setPen(QColor(200, 200, 200))
        tracking_text = feedback.get("tracking_point", "大拇指指尖 (KP4)") if feedback else "大拇指指尖 (KP4)"
        p.drawText(panel_x + 10, y, f"跟踪: {tracking_text}")
        y += line_h

        cursor = feedback.get("cursor") if feedback else None
        if cursor:
            p.drawText(panel_x + 10, y, f"光标: ({cursor[0]}, {cursor[1]})")
        else:
            p.drawText(panel_x + 10, y, "光标: ---")
        y += line_h

        state = feedback.get("state", "IDLE") if feedback else "IDLE"
        state_colors = {
            "TRACKING": QColor(100, 255, 100),
            "PINCH_LEFT": QColor(255, 150, 50),
            "PINCH_RIGHT": QColor(255, 100, 100),
            "SCROLLING": QColor(100, 200, 255),
            "IDLE": QColor(150, 150, 150),
            "DRAGGING": QColor(255, 100, 200),
        }
        p.setPen(state_colors.get(state, QColor(200, 200, 200)))
        p.drawText(panel_x + 10, y, f"状态: {state}")
        y += line_h * 2

        p.setPen(QColor(255, 255, 255))
        p.drawText(panel_x + 10, y, "--- 手指状态 ---")
        y += line_h

        finger_states = feedback.get("finger_states", {}) if feedback else {}
        finger_names = {"thumb": "拇指", "index": "食指", "middle": "中指", "ring": "无名指", "pinky": "小指"}
        for fname, display in finger_names.items():
            is_ext = finger_states.get(fname, False)
            color = QColor(100, 255, 100) if is_ext else QColor(100, 100, 100)
            p.setPen(color)
            status = "伸出" if is_ext else "弯曲"
            p.drawText(panel_x + 10, y, f"  {display}: {status}")
            y += line_h

        y += line_h
        p.setPen(QColor(180, 180, 255))
        p.drawText(panel_x + 10, y, "--- 操作说明 ---")
        y += line_h
        p.setPen(QColor(200, 200, 200))
        helps = feedback.get("help_texts") if feedback else None
        if not helps:
            helps = [
                "拇指移动 → 光标",
                "食指+中指 → 左键",
                "中指+无名指 → 右键",
                "握拳 → 双击",
                "拇指方向 → 滚动",
                "张开手掌 → 释放",
            ]
        for h in helps:
            p.drawText(panel_x + 10, y, f"  {h}")
            y += line_h

        scroll_dir = feedback.get("scroll_direction") if feedback else None
        if scroll_dir:
            y += line_h
            p.setPen(QColor(100, 200, 255))
            p.drawText(panel_x + 10, y, f"滚动: {scroll_dir}")
            y += line_h

        # ========== 连接 / 同步状态 ==========
        y += line_h
        p.setPen(QColor(255, 255, 255))
        p.drawText(panel_x + 10, y, "--- 连接状态 ---")
        y += line_h
        pc_state = feedback.get("pc_state", "IDLE") if feedback else "IDLE"
        pc_state_color = {
            "STREAMING": QColor(100, 255, 100),
            "WAIT_STREAM": QColor(255, 200, 80),
            "CONNECTED": QColor(100, 200, 255),
            "IDLE": QColor(150, 150, 150),
        }.get(pc_state, QColor(200, 200, 200))
        p.setPen(pc_state_color)
        pc_label = {
            "STREAMING": "✅ PC 推流中",
            "WAIT_STREAM": "⏳ 等待手机推流指令",
            "CONNECTED": "📶 手机已连接",
            "IDLE": "💤 空闲",
        }.get(pc_state, pc_state)
        p.drawText(panel_x + 10, y, f"PC: {pc_label}")
        y += line_h

        phone_ok = feedback.get("phone_connected", False) if feedback else False
        age = feedback.get("phone_hb_age_sec", -1.0) if feedback else -1.0
        dev = feedback.get("device_serial", "") if feedback else ""
        if phone_ok:
            p.setPen(QColor(100, 255, 100))
            p.drawText(panel_x + 10, y, f"📱 手机已连接 ({age}s)")
        else:
            p.setPen(QColor(255, 100, 100))
            p.drawText(panel_x + 10, y, "📱 手机未连接")
        y += line_h
        if dev:
            p.setPen(QColor(180, 180, 200))
            p.drawText(panel_x + 10, y, f"  设备: {dev}")
            y += line_h

    def _draw_interaction_zone(self, p, ox, oy, draw_w, draw_h):
        if not self._interaction_zone:
            return
        x_min, y_min, x_max, y_max = self._interaction_zone
        if self._mirror_display:
            x_min, x_max = 1.0 - x_max, 1.0 - x_min
        rect_x = ox + x_min * draw_w
        rect_y = oy + y_min * draw_h
        rect_w = (x_max - x_min) * draw_w
        rect_h = (y_max - y_min) * draw_h
        pen = QPen(QColor(255, 100, 100, 180), 2, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(int(rect_x), int(rect_y), int(rect_w), int(rect_h))

    def _draw_calibration_overlay(self, p, ox, oy, draw_w, draw_h):
        labels = ["TL", "TR", "BR", "BL"]
        for i, (ax, ay) in enumerate(self._anchors):
            sx = ox + (ax if not self._mirror_display else 1.0 - ax) * draw_w
            sy = oy + ay * draw_h
            p.setBrush(QColor(100, 200, 255))
            p.setPen(QPen(QColor(255, 255, 255), 1))
            p.drawEllipse(int(sx) - 8, int(sy) - 8, 16, 16)
            p.drawText(int(sx) - 12, int(sy) - 12, labels[i])
        if self._recording_anchors and self._anchor_index < 4:
            p.setPen(QColor(255, 255, 0))
            p.drawText(ox + 10, oy + 30,
                       f"[校准] 把跟踪点移到 <<{labels[self._anchor_index]}>> 位置并停留 1 秒")
        if len(self._anchors) == 4:
            pts = []
            for ax, ay in self._anchors:
                sx = ox + (ax if not self._mirror_display else 1.0 - ax) * draw_w
                sy = oy + ay * draw_h
                pts.append((int(sx), int(sy)))
            p.setPen(QPen(QColor(100, 255, 100, 180), 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolygon(QPolygonF([QPointF(x, y) for (x, y) in pts]))

    def _draw_logo_watermark(self, p, win_w, win_h):
        """左上角 LOGO 水印 (alpha=0.82, 不挡骨架/面板, 保持原图比例)"""
        logo = self._logo_pixmap
        if logo is None or logo.isNull():
            return
        target_max_h = min(max(96, int(win_h * 0.18)), 180)
        ratio = logo.width() / logo.height()
        h = target_max_h
        w = max(1, int(h * ratio))
        pad = 16
        p.save()
        try:
            p.setOpacity(0.82)
            p.drawPixmap(pad, pad, w, h, logo)
        finally:
            p.restore()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), Qt.GlobalColor.black)

        frame = self._frame
        if frame is None:
            p.setPen(QColor(200, 200, 200))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "等待画面...")
            p.end()
            return

        h, w = frame.shape[:2]
        # 显示镜像 (仅画面, 不影响坐标)
        if self._mirror_display:
            display_frame = frame[:, ::-1, :]
        else:
            display_frame = frame
        rgb = np.ascontiguousarray(display_frame[:, :, ::-1])
        img = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888)
        ox, oy, draw_w, draw_h = self._letterbox(w, h)
        p.drawImage(ox, oy, img.scaled(draw_w, draw_h))

        kp = self._keypoints

        # 交互区域
        self._draw_interaction_zone(p, ox, oy, draw_w, draw_h)

        if self._calib_mode:
            self._draw_calibration_overlay(p, ox, oy, draw_w, draw_h)

        # 骨架渲染
        if kp:
            if "hands" in kp:
                hands_data = kp["hands"]
                for i, hand_kp in enumerate(hands_data):
                    self._draw_hand(p, hand_kp.get("lx"), hand_kp.get("ly"),
                                   ox, oy, draw_w, draw_h, i)
            else:
                self._draw_hand(p, kp.get("lx"), kp.get("ly"),
                               ox, oy, draw_w, draw_h, 0)

        # 状态面板
        win_w = self.width()
        win_h = self.height()
        self._draw_status_panel(p, kp, win_w, win_h)

        # 左上角 LOGO 水印 (保留, 不画居中欢迎页大LOGO)
        self._draw_logo_watermark(p, win_w, win_h)

        p.end()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space:
            self._calib_mode = not self._calib_mode
            if not self._calib_mode:
                self._recording_anchors = False
            else:
                self._recording_anchors = True
                self._anchor_index = len(self._anchors)
            cb = self._calib_callbacks.get("on_calib_toggle")
            if cb:
                cb(self._calib_mode)
            self.update()
        elif event.key() == Qt.Key.Key_Return and self._calib_mode:
            self._save_calibration()
        else:
            super().keyPressEvent(event)

    def _save_calibration(self):
        cb = self._calib_callbacks.get("on_save")
        if cb and len(self._anchors) == 4:
            cb(self._anchors)
