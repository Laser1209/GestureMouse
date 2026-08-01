import argparse
import ctypes
import json
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "server")
OVERLAY = os.path.join(ROOT, "overlay")
sys.path.insert(0, SERVER)
sys.path.insert(0, OVERLAY)

from adb_tunnel import AdbTunnel
from video_decoder import create_source
from hand_tracker import HandTracker
from gesture_mapper import GestureMapper
from mouse_controller import MouseController
from keypoint_server import KeypointServer
from cursor_state import CursorState
from gaze_overlay import GazeOverlay


import numpy as np


def rotate_cw(frame, deg):
    deg = deg % 360
    if deg == 90:
        return np.rot90(frame, k=-1)
    if deg == 180:
        return np.rot90(frame, k=2)
    if deg == 270:
        return np.rot90(frame, k=1)
    return frame


def screen_size():
    w = ctypes.windll.user32.GetSystemMetrics(0)
    h = ctypes.windll.user32.GetSystemMetrics(1)
    return w, h


def load_configs(config_dir):
    with open(os.path.join(config_dir, "gesture_map.json"), encoding="utf-8") as f:
        gmap = json.load(f)
    return gmap


def safe_model_path(path):
    import shutil

    path = os.path.abspath(path)
    try:
        path.encode("ascii")
        return path
    except UnicodeEncodeError:
        pass
    dst = os.path.join(
        os.environ.get("TEMP", "."), "gesturemouse_models", "gesture_recognizer.task"
    )
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst) or os.path.getmtime(path) != os.path.getmtime(dst):
        shutil.copy2(path, dst)
    print(f"模型路径含非 ASCII 字符，已复制至临时目录: {dst}")
    return dst


def apply_action(mouse, act):
    kind = act[0]
    if kind == "move":
        mouse.move(act[1], act[2])
    elif kind == "click":
        mouse.click(act[1])
    elif kind == "right_click":
        mouse.right_click()
    elif kind == "double_click":
        mouse.double_click()
    elif kind == "press":
        mouse.press(act[1])
    elif kind == "release":
        mouse.release(act[1])
    elif kind == "drag_start":
        mouse.drag_start()
    elif kind == "drag_move":
        mouse.drag_move(act[1], act[2])
    elif kind == "drag_end":
        mouse.drag_end()
    elif kind == "scroll":
        mouse.scroll(act[1], act[2])


def open_metrics(path):
    if not path:
        return None
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    f = open(path, "w", encoding="utf-8", newline="")
    f.write("wall_ms,source_ts_ms,proc_ms,present,gesture,state,cursor_x,cursor_y,actions\n")
    return f


def main():
    default_config = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "config"
    )
    default_model = os.path.join(SERVER, "..", "models", "gesture_recognizer.task")
    ap = argparse.ArgumentParser(description="GestureMouse PC Server")
    ap.add_argument("--source", choices=["adb", "webcam", "video"], default="webcam")
    ap.add_argument("--video", default=None)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--serial", default=None)
    ap.add_argument("--config-dir", default=default_config)
    ap.add_argument("--model", default=default_model)
    ap.add_argument("--keypoint-port", type=int, default=5100)
    ap.add_argument("--stream-port", type=int, default=27183)
    ap.add_argument("--no-overlay", action="store_true")
    ap.add_argument("--no-mouse", action="store_true")
    ap.add_argument("--mirror", action="store_true",
                    help="水平镜像画面（默认关闭，前摄不镜像）")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--show-window", action="store_true",
                    help="显示视频画面+骨骼网格窗口（调试用，与 --headless 互斥）")
    ap.add_argument("--frames", type=int, default=0)
    ap.add_argument("--metrics-out", default=None,
                    help="写入逐帧指标 CSV，用于稳定性/延迟/连续性测试")
    args = ap.parse_args()

    if args.headless and args.show_window:
        print("--headless 与 --show-window 互斥：headless 模式不创建窗口",
              file=sys.stderr)
        sys.exit(2)

    gmap_cfg = load_configs(args.config_dir)
    sw, sh = screen_size()
    mouse = None if args.no_mouse else MouseController()

    adb = None
    if args.source == "adb":
        adb = AdbTunnel(serial=args.serial)
        devs = adb.devices()
        if not devs:
            print("未检测到连接的设备，请通过 USB 连接手机并开启 USB 调试")
            sys.exit(1)
        print(f"已连接设备: {devs}")
        adb.reverse(args.keypoint_port, args.keypoint_port)

    source = create_source(
        args.source, adb=adb, video_path=args.video, camera_index=args.camera
    )
    source.start()
    if hasattr(source, "info") and source.info:
        fw, fh = source.info["width"], source.info["height"]
        rotation = source.info.get("rotation", 0)
    else:
        import cv2

        fw = int(source._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        fh = int(source._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        rotation = 0
    mirror = args.mirror
    if rotation in (90, 270):
        fw, fh = fh, fw
    print(f"视频源就绪: {args.source} {fw}x{fh}  屏幕: {sw}x{sh}  旋转: {rotation}°  镜像: {mirror}")

    tracker = HandTracker(safe_model_path(args.model))
    mapper = GestureMapper(gmap_cfg, (sw, sh), (int(fw), int(fh)))
    metrics = open_metrics(args.metrics_out)
    ks = KeypointServer(args.keypoint_port)
    ks.start()
    state = CursorState()
    video_window = None
    stop = threading.Event()

    def worker():
        nonlocal video_window
        try:
            frames = 0
            total_frames = 0
            hands = 0
            t0 = time.monotonic()
            while not stop.is_set():
                ok, frame, ts = source.read()
                if not ok:
                    break
                frame_t0 = time.perf_counter()
                if rotation:
                    frame = rotate_cw(frame, rotation)
                if mirror:
                    frame = frame[:, ::-1, :]
                hr = tracker.process(frame, ts)
                if hr.present:
                    hands += 1
                out = mapper.process(hr)
                proc_ms = (time.perf_counter() - frame_t0) * 1000.0
                # 动作必须先于 cursor 判断执行：无手时也有释放动作需要送达
                if mouse is not None:
                    for act in out.actions:
                        apply_action(mouse, act)
                if out.cursor is not None:
                    state.update(out.cursor)
                if out.keypoints:
                    ks.push(out.keypoints)
                if video_window is not None:
                    try:
                        video_window.update_signal.emit(frame, out.keypoints)
                    except RuntimeError:
                        # 窗口已被用户关闭销毁，停止投递
                        video_window = None
                if metrics is not None:
                    cx, cy = out.cursor if out.cursor is not None else ("", "")
                    acts = ";".join(a[0] for a in out.actions)
                    metrics.write(
                        f"{time.time() * 1000:.0f},{ts:.0f},{proc_ms:.2f},{int(hr.present)},"
                        f"{out.gesture_label},{mapper.state},{cx},{cy},{acts}\n"
                    )
                frames += 1
                total_frames += 1
                elapsed = time.monotonic() - t0
                if elapsed >= 1.0:
                    rate = frames / elapsed
                    det = hands / max(frames, 1) * 100
                    print(
                        f"FPS={rate:.1f} 手势={out.gesture_label} "
                        f"状态={mapper.state} 检测率={det:.0f}%"
                    )
                    frames = 0
                    hands = 0
                    t0 = time.monotonic()
                if args.frames and total_frames >= args.frames:
                    break
        except Exception as e:
            print(f"worker 异常: {e}")
        finally:
            stop.set()

    def heartbeat():
        while not stop.is_set():
            time.sleep(1.0)
            ks.push({"type": "heartbeat", "delay_ms": 0, "fps": 0})

    def stdin_watch():
        # 仅在交互式终端且 stdin 有效时等待 Enter；
        # 后台/重定向启动或 stdin 已 EOF 时跳过，避免进程立即退出
        try:
            if not sys.stdin.isatty():
                return
            if sys.stdin.read(1) == "":
                return
        except Exception:
            return
        stop.set()

    if not args.headless:
        from PyQt6.QtWidgets import QApplication

        app = QApplication(sys.argv)
        overlay = GazeOverlay(
            os.path.join(args.config_dir, "overlay.json"), state, stop
        )
        overlay.show()
        if args.show_window:
            from video_window import VideoWindow

            video_window = VideoWindow()
            video_window.show()
        threading.Thread(target=worker, daemon=True).start()
        threading.Thread(target=heartbeat, daemon=True).start()
        print("按 Enter 或 Ctrl+C 退出")
        threading.Thread(target=stdin_watch, daemon=True).start()
        app.exec()
    else:
        threading.Thread(target=worker, daemon=True).start()
        threading.Thread(target=heartbeat, daemon=True).start()
        while not stop.is_set():
            time.sleep(0.2)

    stop.set()
    source.stop()
    if adb is not None:
        adb.cleanup()
    ks.stop()
    if metrics is not None:
        metrics.close()
    print("已退出")


if __name__ == "__main__":
    main()
