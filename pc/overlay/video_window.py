import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QPen
from PyQt6.QtWidgets import QWidget

# 骨骼连线定义，与 GestureMapper.CONNECTIONS 保持一致。
# 复制一份以避免 overlay 模块反向依赖 server 模块。
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]


class VideoWindow(QWidget):
    # 跨线程信号：worker 线程 emit 帧 + 关键点，主线程 paintEvent 绘制。
    # Qt 自动将 emit 排队到接收方所在线程，无需手动加锁。
    update_signal = pyqtSignal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GestureMouse - 画面与骨骼")
        self.resize(640, 360)
        self._frame = None
        self._keypoints = None
        self.update_signal.connect(self._on_update)

    def _on_update(self, frame, keypoints):
        self._frame = frame
        self._keypoints = keypoints
        self.update()

    def _letterbox(self, img_w, img_h):
        # 等比缩放，居中，保留黑边，避免画面拉伸变形。
        win_w = self.width()
        win_h = self.height()
        scale = min(win_w / img_w, win_h / img_h)
        draw_w = int(img_w * scale)
        draw_h = int(img_h * scale)
        ox = (win_w - draw_w) // 2
        oy = (win_h - draw_h) // 2
        return ox, oy, draw_w, draw_h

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
        # BGR -> RGB，确保内存连续以供 QImage 引用。
        rgb = np.ascontiguousarray(frame[:, :, ::-1])
        img = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888)
        ox, oy, draw_w, draw_h = self._letterbox(w, h)
        p.drawImage(ox, oy, img.scaled(draw_w, draw_h))

        kp = self._keypoints
        lx = kp.get("lx") if kp else None
        ly = kp.get("ly") if kp else None
        if lx and ly and len(lx) >= 21 and len(ly) >= 21:
            # 归一化坐标 -> letterbox 内像素坐标
            pts = [
                (ox + lx[i] * draw_w, oy + ly[i] * draw_h)
                for i in range(len(lx))
            ]
            # 先画连线（绿色），再画关键点（红色），保证点压在线之上
            pen = QPen(QColor(0, 255, 0), 2)
            p.setPen(pen)
            for a, b in HAND_CONNECTIONS:
                if a < len(pts) and b < len(pts):
                    p.drawLine(
                        int(pts[a][0]), int(pts[a][1]),
                        int(pts[b][0]), int(pts[b][1]),
                    )
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 80, 80))
            for x, y in pts:
                p.drawEllipse(int(x) - 3, int(y) - 3, 6, 6)

            # 顶部状态文本
            gesture = kp.get("gesture", "")
            conf = kp.get("conf", 0.0)
            state = kp.get("state", "")
            label = f"gesture={gesture} conf={conf:.2f} state={state}"
            p.setPen(QColor(255, 255, 0))
            p.drawText(ox + 4, oy + 16, label)
        p.end()
