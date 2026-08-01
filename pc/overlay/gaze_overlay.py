import json
import os
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget


class GazeOverlay(QWidget):
    def __init__(self, cfg_path, state, stop_event=None):
        super().__init__()
        self._cfg_path = cfg_path
        self._state = state
        self._stop = stop_event
        self._ripples = []
        self._mtime = 0.0
        self._cfg = self._load()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setGeometry(self._desktop_geometry())
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(int(1000.0 / self._cfg.get("fps", 60)))

    def _load(self):
        with open(self._cfg_path, encoding="utf-8") as f:
            return json.load(f)

    def _reload(self):
        try:
            t = os.path.getmtime(self._cfg_path)
            if t != self._mtime:
                self._mtime = t
                self._cfg = self._load()
        except OSError:
            pass

    def _desktop_geometry(self):
        g = QGuiApplication.primaryScreen().availableGeometry()
        for s in QGuiApplication.screens():
            g = g.united(s.availableGeometry())
        return g

    def _tick(self):
        self._reload()
        if self._stop is not None and self._stop.is_set():
            QApplication.instance().quit()
            return
        self.update()

    def paintEvent(self, event):
        cfg = self._cfg
        now = time.monotonic()
        cursor, trail, visible = self._state.snapshot()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        decay = cfg.get("decay_time", 0.7)
        start_c = QColor(*cfg["trail_color_start"])
        end_c = QColor(*cfg["trail_color_end"])
        base_w = cfg.get("trail_width", 6)
        pulse = cfg.get("pulse_speed", 0)

        pts = [(x, y, t) for (x, y, t) in trail if now - t <= decay]
        for i in range(1, len(pts)):
            x0, y0, t0 = pts[i - 1]
            x1, y1, t1 = pts[i]
            age = now - t1
            f = 1.0 - age / decay
            if f <= 0:
                continue
            color = _lerp_color(start_c, end_c, f)
            color.setAlpha(int(255 * f * f))
            pen = QPen(color)
            pen.setWidthF(base_w * f)
            p.setPen(pen)
            p.drawLine(int(x0), int(y0), int(x1), int(y1))
            if pulse > 0:
                phase = ((now - t1) * pulse) % 1.0
                px = x0 + (x1 - x0) * phase
                py = y0 + (y1 - y0) * phase
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(color)
                p.drawEllipse(int(px), int(py), cfg["pulse_radius"], cfg["pulse_radius"])

        if cursor is not None:
            x, y = cursor
            self._ripples.append((x, y, now))
            r_time = cfg.get("ripple_time", 0.6)
            self._ripples = [r for r in self._ripples if now - r[2] <= r_time]
            if cfg.get("ripple", True):
                rings = cfg.get("ripple_rings", 5)
                for rx, ry, t in self._ripples:
                    prog = (now - t) / r_time
                    for i in range(rings):
                        frac = prog + i / rings
                        if frac >= 1:
                            continue
                        radius = cfg["ring_radius"] * (1 + frac * 2)
                        col = QColor(*cfg["ring_color"])
                        col.setAlpha(int(120 * (1 - frac)))
                        pen = QPen(col)
                        pen.setWidthF(cfg["ring_width"] * 0.6)
                        p.setPen(pen)
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        p.drawEllipse(
                            int(x - radius), int(y - radius),
                            int(radius * 2), int(radius * 2),
                        )
            r = cfg["ring_radius"]
            pen = QPen(QColor(*cfg["ring_color"]))
            pen.setWidth(cfg["ring_width"])
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(int(x - r), int(y - r), int(r * 2), int(r * 2))
        p.end()


def _lerp_color(a, b, f):
    return QColor(
        int(a.red() + (b.red() - a.red()) * f),
        int(a.green() + (b.green() - a.green()) * f),
        int(a.blue() + (b.blue() - a.blue()) * f),
    )
