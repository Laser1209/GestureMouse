import os
import sys

from PyQt6.QtCore import QProcess
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QLabel,
    QMainWindow,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GestureMouse 电脑端")
        self.proc = None

        self.status = QLabel("未连接")
        self.status.setStyleSheet("font-size: 20px; font-weight: 600;")
        self.no_mouse = QCheckBox("仅测试连接，不控制鼠标")
        self.start_btn = QPushButton("开启连接")
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setEnabled(False)
        self.log = QTextEdit()
        self.log.setReadOnly(True)

        layout = QVBoxLayout()
        layout.addWidget(self.status)
        layout.addWidget(self.no_mouse)
        layout.addWidget(self.start_btn)
        layout.addWidget(self.stop_btn)
        layout.addWidget(self.log)
        root = QWidget()
        root.setLayout(layout)
        self.setCentralWidget(root)
        self.resize(560, 420)

        self.start_btn.clicked.connect(self.start_server)
        self.stop_btn.clicked.connect(self.stop_server)

    def start_server(self):
        if self.proc is not None:
            return
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(os.path.dirname(os.path.abspath(__file__)))
        args = ["main.py", "--source", "adb"]
        if self.no_mouse.isChecked():
            args.append("--no-mouse")
        self.proc.readyReadStandardOutput.connect(self.read_output)
        self.proc.readyReadStandardError.connect(self.read_output)
        self.proc.finished.connect(lambda *_: self.finished())
        self.proc.start(sys.executable, args)
        self.status.setText("正在连接手机...")
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)

    def stop_server(self):
        if self.proc is not None:
            self.proc.terminate()
            if not self.proc.waitForFinished(2000):
                self.proc.kill()

    def read_output(self):
        if self.proc is None:
            return
        data = bytes(self.proc.readAllStandardOutput()).decode("utf-8", errors="replace")
        data += bytes(self.proc.readAllStandardError()).decode("utf-8", errors="replace")
        if not data:
            return
        self.log.moveCursor(QTextCursor.MoveOperation.End)
        self.log.insertPlainText(data)
        self.log.moveCursor(QTextCursor.MoveOperation.End)
        if "已连接设备" in data:
            self.status.setText("已检测到手机")
        if "视频源就绪" in data:
            self.status.setText("视频已连接，正在识别")
        if "FPS=" in data:
            self.status.setText("运行中")

    def finished(self):
        self.status.setText("已停止")
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.proc = None


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
