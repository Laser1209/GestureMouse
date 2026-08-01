import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "overlay"))

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from cursor_state import CursorState
from gaze_overlay import GazeOverlay

CFG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "config",
    "overlay.json",
)


def main():
    app = QApplication(sys.argv)
    state = CursorState()
    stop = object()

    def feed():
        t = time.monotonic() % 4
        x = 200 + 700 * (0.5 + 0.5 * t)
        y = 200 + 400 * (0.5 + 0.5 * ((t * 1.7) % 1))
        state.update((x, y))

    overlay = GazeOverlay(CFG, state)
    overlay.show()
    timer = QTimer()
    timer.timeout.connect(feed)
    timer.start(16)

    def quit_app():
        print("overlay smoke test: 运行正常, 退出")
        app.quit()

    QTimer.singleShot(2500, quit_app)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
