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
from dual_hand_mapper import DualHandMapper
from mouse_controller import MouseController
from keypoint_server import KeypointServer
from cursor_state import CursorState
from gaze_overlay import GazeOverlay


import numpy as np

# ====== 稳定性: stdout/stderr 编码最小化兜底 (Windows CMD/GBK 安全)
#
# 乱码根因分析 (来自截图 2026-08-03):
#   - Python 内部 `print('写入→SetCursorPos')` 先按 UTF-8 编码成 3 字节 → '→' = E2 86 92
#   - 外层 CMD 按 GBK(CP936) 按双字节组合把 E2 86 / 92 xx 当成中文字符
#   - 再碰上之前的 reconfigure(utf-8,errors='replace') 双重编码错配
#   - 最终出现: 大量 U+FFFD(�) + 乱拼中文 (e.g. '漩濊 浼斅欑 涓?')
#
# 最小化修复:
#   1) 撤销 force UTF-8 方案 (之前会触发 CMD 错解码)
#   2) errors='backslashreplace' (任何不可本地编码字符转 \x / \u / \U, 永远安全 ASCII)
#   3) line_buffering=True (避免跨帧拼接出现半个汉字字节)
#   4) 再配合 bat 侧 set PYTHONIOENCODING=ascii:backslashreplace 形成双重保险
try:
    # 优先: 保留原 stdout 编码(通常 cp936/gbk), 只把错误处理器换成 backslashreplace
    sys.stdout.reconfigure(errors="backslashreplace", line_buffering=True)
    sys.stderr.reconfigure(errors="backslashreplace", line_buffering=True)
except Exception:  # noqa: BLE001
    try:
        import io
        # fallback: 直接包一层 TextIOWrapper 带 backslashreplace + line buffer
        sys.stdout = io.TextIOWrapper(
            sys.stdout.buffer,
            encoding=getattr(sys.stdout, "encoding", None) or "utf-8",
            errors="backslashreplace",
            line_buffering=True,
            write_through=True,
        )
        sys.stderr = io.TextIOWrapper(
            sys.stderr.buffer,
            encoding=getattr(sys.stderr, "encoding", None) or "utf-8",
            errors="backslashreplace",
            line_buffering=True,
            write_through=True,
        )
    except Exception:  # noqa: BLE001
        pass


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
    """获取主屏物理像素 (DPI 感知). 必须先 enable_dpi_aware() 调用过才准确."""
    w = ctypes.windll.user32.GetSystemMetrics(0)   # SM_CXSCREEN
    h = ctypes.windll.user32.GetSystemMetrics(1)   # SM_CYSCREEN
    return w, h


def enable_dpi_aware():
    """调用一次, 把进程设为 Per-Monitor DPI Aware V2.
    保证: SetCursorPos/GetCursorPos/GetSystemMetrics/QT geometry 全部使用同一套
    物理像素坐标, 不会出现 125%/150% 缩放导致的 光标↔光圈 固定偏移问题."""
    try:
        # 优先用 Win10+ Per-Monitor V2 (最准, 主屏副屏都对)
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        print("[DPI] ProcessDpiAwareness = PerMonitorV2 (Win10+)")
        return
    except Exception:
        pass
    try:
        # Win8 fallback Per-Monitor V1
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        print("[DPI] ProcessDpiAwareness = PerMonitor V1 (Win8 fallback)")
        return
    except Exception:
        pass
    try:
        # Win7/Vista fallback: System DPI Aware
        if ctypes.windll.user32.SetProcessDPIAware():
            print("[DPI] SetProcessDPIAware OK (Win7 fallback)")
            return
    except Exception:
        pass
    print("[DPI] FAILED enable DPI awareness. At 100% scale it works; >=125% may show cursor offset")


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
    print(f"[MODEL] Path has non-ASCII chars, copied to temp: {dst}")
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
    ap.add_argument("--keypoint-port", type=int, default=15101)
    ap.add_argument("--stream-port", type=int, default=27183)
    ap.add_argument("--overlay", action="store_true",
                    help="显示全屏手势光圈/拖曳效果 (调试用, 默认关闭: 直接只跟随系统光标, 避免 DPI 导致的双光标偏移错觉)")
    ap.add_argument("--no-mouse", action="store_true")
    ap.add_argument("--mirror", action="store_true",
                    help="已废弃: 镜像仅影响显示, 默认启用")
    ap.add_argument("--no-mirror-display", action="store_true",
                    help="关闭显示镜像 (默认镜像显示)")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--show-window", action="store_true",
                    help="显示视频画面+骨骼网格窗口（调试用，与 --headless 互斥）")
    ap.add_argument("--frames", type=int, default=0)
    ap.add_argument("--metrics-out", default=None,
                    help="写入逐帧指标 CSV，用于稳定性/延迟/连续性测试")
    ap.add_argument("--latency-stats", action="store_true",
                    help="[默认启用] 每 2 秒打印端到端延迟统计(pts→鼠标移动完成的毫秒)")
    ap.add_argument("--no-latency-stats", action="store_true",
                    help="关闭延迟统计日志(省 CPU, 减少打印卡顿)")
    args = ap.parse_args()

    if args.headless and args.show_window:
        print("[ARGS] --headless and --show-window are mutually exclusive; headless wins",
              file=sys.stderr)
        sys.exit(2)

    # ====== 全局异常钩子: 捕获任何线程(含 GUI 主线程)的未捕获异常 ======
    # 崩溃前"鼠标卡卡/转圈"通常是 GUI 线程抛未捕获异常导致 Qt 崩溃。
    # 这里把 traceback 打到终端 + 写入 <root>/crash_traceback.log, 便于定位。
    _crash_log_path = os.path.join(ROOT, "crash_traceback.log")

    def _excepthook(et, ev, tb):
        import traceback as _tb
        lines = ["".join(_tb.format_exception(et, ev, tb))]
        text = "".join(lines)
        try:
            print(f"[CRASH] {et.__name__}: {ev!r}", file=sys.stderr)
            print(text, file=sys.stderr)
            with open(_crash_log_path, "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except Exception:  # noqa: BLE001
            pass

    sys.excepthook = _excepthook

    # ====== 最关键: 任何 GUI / 坐标 / 鼠标操作之前, 先启用 DPI 感知.
    # 如果不启用, 当用户显示器不是 100% 缩放时, 会出现 "光标和光圈距离固定但位置差一点" 的现象:
    #   光圈 (Qt overlay): 使用真实物理像素坐标画
    #   光标 (SetCursorPos): 使用 DPI 虚拟化后的逻辑像素坐标
    # → 125% 缩放 → 每 5 像素差 1 像素, 固定偏移; 150% 更明显 ======
    enable_dpi_aware()

    gmap_cfg = load_configs(args.config_dir)
    sw, sh = screen_size()
    print(f"[DPI] Mapped screen size: {sw}x{sh} (physical pixels when DPI-aware)")
    mouse = None if args.no_mouse else MouseController()

    # ========== USB 设备轮询 + adb reverse 自动重配 ==========
    adb = None
    fw, fh, rotation = 1280, 720, 0
    mirror = False
    mirror_display = not args.no_mirror_display
    # 共享状态: source/ks 在收到手机指令时可能需要重启或查询
    runtime = {
        "source_started": False,
        "source_ready": False,
        "device_serial": None,
    }

    if args.source == "adb":
        adb = AdbTunnel(serial=args.serial)
        devs = adb.devices()
        if not devs:
            print("[USB] No device detected, enter polling-wait mode (Ctrl+C to exit)...")
            s = adb.wait_for_device(timeout_sec=None)
            if s is None:
                print("[USB] Wait timeout or interrupted, exit")
                sys.exit(1)
            devs = [s]
        runtime["device_serial"] = devs[0]
        print(f"[USB] Device connected: {devs}")
        # 注意: Keypoint 用 reverse (手机端 -> PC 端), Stream 用 forward (PC 端 -> 手机端)
        #   方向不能搞反:
        #   1) tcp:15101 (Keypoint/命令) 必须 reverse, 手机能通过 127.0.0.1:15101 连到 PC
        #   2) tcp:27183 (H.264 流) 不能在这里 reverse, 要在 H264SocketSource.start() 里
        #      forward_localabstract(27183, "gesturemouse_stream"), PC 作为 client 主动连手机
        rev_ok = adb.ensure_reverse([
            (args.keypoint_port, args.keypoint_port),
        ])
        print(f"[USB] adb reverse OK {rev_ok}/1 (Keypoint only; Stream forwarded later)")
        adb._run("forward", "--remove", f"tcp:{args.stream_port}")  # 清掉可能残留的错误映射
        adb.cleanup_reverse_port = args.stream_port

    source = create_source(
        args.source, adb=adb, video_path=args.video, camera_index=args.camera
    )

    def start_source_if_needed():
        """幂等地启动视频源, 返回 (ok, width, height, rotation)"""
        nonlocal fw, fh, rotation
        if runtime["source_started"]:
            return True, fw, fh, rotation
        try:
            source.start()
            runtime["source_started"] = True
        except Exception as e:  # noqa: BLE001
            return False, 0, 0, 0
        if hasattr(source, "info") and source.info:
            fw, fh = source.info["width"], source.info["height"]
            rotation = source.info.get("rotation", 0)
        else:
            import cv2
            fw = int(source._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            fh = int(source._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            rotation = 0
        if rotation in (90, 270):
            fw, fh = fh, fw
        runtime["source_ready"] = True
        return True, fw, fh, rotation

    # ADB 模式下: 等待手机端 pc_start_stream 指令后才启视频源, 避免空等超时
    if args.source != "adb":
        start_source_if_needed()
        print(
            f"[SOURCE] Ready: type={args.source} frame={fw}x{fh} "
            f"screen={sw}x{sh} rotation={rotation}deg mirror_display={mirror_display}"
        )
    else:
        print("[USB] Waiting for phone command pc_start_stream... (or press Enter to start manually)")

    dual_enabled = gmap_cfg.get("dual_hand", {}).get("enabled", False)
    # 性能优化: 单手模式只识别 1 只手上的检测 → 识别耗时减半 (hands=2 ~21ms ~48fps -> hands=1 ~10ms ~95fps)
    num_hands = 2 if dual_enabled else 1
    enhance_cfg = gmap_cfg.get("frame_enhance", {})
    tracker = HandTracker(
        safe_model_path(args.model), num_hands=num_hands,
        frame_enhance_cfg=enhance_cfg,
    )
    if dual_enabled:
        mapper = DualHandMapper(gmap_cfg, (sw, sh), (int(fw), int(fh)))
        print("[DUAL] Dual-hand mode enabled: hand1=cursor, hand2=actions")
    else:
        mapper = GestureMapper(gmap_cfg, (sw, sh), (int(fw), int(fh)))
    metrics = open_metrics(args.metrics_out)
    ks = KeypointServer(args.keypoint_port)

    # ====== 手机侧配置 (gesture_map.json 的 mobile 段) 一次性提取, 用于连上时下发 ======
    mobile_cfg = gmap_cfg.get("mobile") or {}

    def push_mobile_config():
        """把 phone 侧配置通过 keypoint 通道下发给手机 (type=config)。"""
        payload = {
            "type": "config",
            "config": {
                "width": mobile_cfg.get("width", 1280),
                "height": mobile_cfg.get("height", 720),
                "fps": mobile_cfg.get("fps", 30),
                "bitrate": mobile_cfg.get("bitrate", 6_000_000),
                "iframe_interval": mobile_cfg.get("iframe_interval", 1),
                "camera_fps_min": mobile_cfg.get("camera_fps_min", 24),
                "camera_fps_max": mobile_cfg.get("camera_fps_max", 30),
                "camera_facing": mobile_cfg.get("camera_facing", "front"),
                "focus_mode": mobile_cfg.get("focus_mode", "continuous"),
                "exposure_compensation": mobile_cfg.get("exposure_compensation", 0),
                "mirror": mobile_cfg.get("mirror", True),
                "zoom": mobile_cfg.get("zoom", 1.0),
            },
        }
        try:
            ks.push(payload)
            print("[CFG] pushed mobile config to phone")
        except Exception as e:  # noqa: BLE001
            print(f"[CFG] push failed: {e!r}")

    direction_lock = threading.Lock()
    direction_flipped = {"value": False}
    _cmd_throttle = {"pc_start_stream": 0.0}

    def refresh_frame_size():
        """source 启动后重新创建 mapper, 避免用默认 1280x720 映射"""
        nonlocal mapper, dual_enabled
        mapper_cls = DualHandMapper if dual_enabled else GestureMapper
        mapper = mapper_cls(gmap_cfg, (sw, sh), (int(fw), int(fh)))

    def on_command(msg):
        action = msg.get("action", "")
        # ---- 方向切换 ----
        if action == "flip_direction":
            flipped = msg.get("flipped", False)
            with direction_lock:
                direction_flipped["value"] = flipped
            print(f"[FLIP] cursor direction = {'FLIPPED' if flipped else 'NORMAL'}")
            return {"pc_state": "OK"}

        # ---- 同步启动 (手机按钮触发) ----
        if action == "pc_start_stream":
            if not runtime["source_started"]:
                ok, w, h, rot = start_source_if_needed()
                if not ok:
                    return {"ok": False, "error": "source_start_failed",
                            "pc_state": "SOURCE_FAILED"}
                refresh_frame_size()
                print(f"[CMD] pc_start_stream STARTED source {w}x{h} rot={rot}")
            else:
                now = time.monotonic()
                if now - _cmd_throttle["pc_start_stream"] >= 5.0:
                    _cmd_throttle["pc_start_stream"] = now
                    print("[CMD] pc_start_stream ALREADY_RUNNING (dedupe 5s)")
            return {
                "pc_state": "STREAMING",
                "source": args.source,
                "width": int(fw),
                "height": int(fh),
                "rotation": int(rotation),
                "dual_hand": dual_enabled,
                "device": runtime["device_serial"] or "",
            }

        # ---- 状态查询 ----
        if action == "pc_status_query":
            return {
                "pc_state": ("STREAMING" if runtime["source_ready"] else
                             ("IDLE" if not ks.client_connected else "CONNECTED_NO_STREAM")),
                "phone_connected": ks.client_connected,
                "phone_heartbeat_age_sec": round(ks.last_heartbeat_age_sec, 1),
                "source": args.source,
                "width": int(fw),
                "height": int(fh),
                "rotation": int(rotation),
                "device": runtime["device_serial"] or "",
                "dual_hand": dual_enabled,
            }

        # ---- 手机端请求停止 ----
        if action == "pc_stop_stream":
            try:
                source.stop()
            except Exception:  # noqa: BLE001
                pass
            runtime["source_started"] = False
            runtime["source_ready"] = False
            print("[CMD] pc_stop_stream STOPPED video source")
            return {"pc_state": "IDLE"}

        return None  # 默认 ack (ok=true)

    # ====== 校准回写: 四边形锚点 / 跟踪点 -> gesture_map.json, 并刷新 mapper ======
    def save_calibration(anchors):
        """把 4 锚点写回 gesture_map.json 的 snap_targeting.quad 并启用四边形。"""
        names = ["tl", "tr", "br", "bl"]
        quad = {names[i]: [round(float(x), 4), round(float(y), 4)]
                for i, (x, y) in enumerate(anchors)}
        try:
            gmap_cfg.setdefault("snap_targeting", {})["quad"] = quad
            gmap_cfg["snap_targeting"]["quad_calibrated"] = True
            gmap_cfg["snap_targeting"]["quad_enabled"] = True
            with open(os.path.join(args.config_dir, "gesture_map.json"),
                      "w", encoding="utf-8") as f:
                json.dump(gmap_cfg, f, ensure_ascii=False, indent=2)
            print("[CALIB] saved 4 anchors to gesture_map.json")
        except Exception as e:  # noqa: BLE001
            print(f"[CALIB] save failed: {e!r}")

    def save_control_point(kp):
        try:
            gmap_cfg["control_point"] = int(kp)
            with open(os.path.join(args.config_dir, "gesture_map.json"),
                      "w", encoding="utf-8") as f:
                json.dump(gmap_cfg, f, ensure_ascii=False, indent=2)
            print(f"[CALIB] control_point set to {kp}")
        except Exception as e:  # noqa: BLE001
            print(f"[CALIB] cp save failed: {e!r}")

    def refresh_mapper():
        nonlocal mapper
        with mapper_lock:
            mapper = GestureMapper(gmap_cfg, (sw, sh), (int(fw), int(fh)))
        print("[CALIB] mapper refreshed with new config")

    ks.set_command_handler(on_command)
    ks.set_on_client_connected(push_mobile_config)
    ks.start()
    state = CursorState()
    # 在 worker 开始之前对齐一次 state 到真实鼠标位置:
    #   这样 GazeOverlay 第一次画光圈就是光标的真实位置,
    #   不会先出现 (0,0) 闪一下再移过来
    if mouse is not None:
        try:
            rx, ry = mouse.position()
            state.update((int(rx), int(ry)))
            print(f"[DPI] init state from real cursor position = ({rx},{ry})")
        except Exception as e:  # noqa: BLE001
            print(f"[DPI] get real cursor pos failed (non-fatal): {e!r}")
    video_window = None
    # 低延迟: VideoWindow emit 的 Qt 跨线程队列做「最新只保留 1 帧」——旧帧直接丢」, 避免 worker 阻塞在 GUI 渲染上 (渲染慢了导致手机持续发 → 端到端 4 秒累积延迟
    vw_queue_drop_old = None
    if args.show_window:
        from collections import deque
        vw_queue_drop_old = deque(maxlen=1)  # deque(maxlen=1): append 时自动丢旧的, 永远只有最新一帧
    stop = threading.Event()
    # 保护 mapper 跨线程访问: GUI 线程(校准重载)与 worker 线程(每帧 process)并发读写
    mapper_lock = threading.Lock()

    def worker():
        nonlocal video_window
        frames = 0
        total_frames = 0
        hands = 0
        idle_print_counter = 0
        t0 = time.monotonic()
        # 低延迟: 端到端延迟统计 (手机 pts_ms -> PC 真正执行完 mouse.move)
        lat_stats_on = (not args.no_latency_stats) or args.latency_stats
        lat_samples = []
        last_error_ts = 0.0
        error_streak = 0
        while not stop.is_set():
            try:
                # ADB 模式: 视频源还没启动就等待 (手机没发 pc_start_stream 前保持 IDLE)
                if not runtime["source_started"]:
                    time.sleep(0.05)
                    idle_print_counter += 1
                    if idle_print_counter % 40 == 0:  # 每 ~2s 打印一次
                        print(f"[WAIT] Waiting for source start (phone_connected={ks.client_connected})")
                    continue
                ok, frame, ts = source.read()
                if not ok:
                    # 视频源读不到帧时也别立刻退出, 给个短暂等待让上/重连
                    time.sleep(0.05)
                    idle_print_counter += 1
                    if idle_print_counter % 40 == 0:
                        print("[WAIT] Source read empty, keep waiting...")
                    continue
                idle_print_counter = 0
                frame_t0 = time.perf_counter()
                if rotation:
                    frame = rotate_cw(frame, rotation)
                if mirror:
                    frame = frame[:, ::-1, :]
                # 双手模式：检测所有手
                if dual_enabled:
                    hand_list = tracker.process_multi(frame, ts)
                    hand_present = len(hand_list) > 0
                    if hand_present:
                        hands += 1
                    with mapper_lock:
                        out = mapper.process(hand_list)
                else:
                    hr = tracker.process(frame, ts)
                    hand_present = hr.present
                    if hand_present:
                        hands += 1
                    with mapper_lock:
                        out = mapper.process(hr)
                proc_ms = (time.perf_counter() - frame_t0) * 1000.0
                # 应用方向翻转: 反向时 x 坐标关于屏幕中心翻转
                if out.cursor is not None:
                    with direction_lock:
                        if direction_flipped["value"]:
                            cx, cy = out.cursor
                            out.cursor = (float(sw) - cx, cy)
                # ====== 关键: 先把**真实系统鼠标**移动到映射后的坐标, 再执行动作
                # (之前只 state.update(out.cursor) 更新了 overlay 光球, 没真的移动鼠标!)
                cursor_x = cursor_y = None
                move_done_ts = None
                if out.cursor is not None:
                    cursor_x, cursor_y = out.cursor
                    cursor_x = int(max(0, min(sw - 1, cursor_x)))
                    cursor_y = int(max(0, min(sh - 1, cursor_y)))
                    if mouse is not None:
                        mouse.move(cursor_x, cursor_y)
                    move_done_ts = time.perf_counter()
                    state.update((cursor_x, cursor_y))
                # 动作在鼠标 move 之后执行: 保证 click/press/scroll 都发生在新光标位置
                if mouse is not None:
                    for act in out.actions:
                        apply_action(mouse, act)
                # 低延迟: 端到端延迟采样 (手机端 H264 头里的 pts_ms -> PC 真正移动完鼠标的 perf_counter_ms)
                #   注意: webcam / video 源 ts 是本地, 不是手机 pts; 所以只有 adb 且 pts 字段可用时才统计。
                #   当前统一用 source.read() 返回的 ts 作为"到达时基", 再减去 frame_arrival ~ move_done 这一段的纯 PC 侧处理耗时(更保守: 只测 PC 处理延迟 ≈ 可降到 <50ms):
                if lat_stats_on and move_done_ts is not None and lat_samples is not None:
                    pc_process_ms = (move_done_ts - frame_t0) * 1000.0
                    lat_samples.append(pc_process_ms)
                    if (total_frames & 0x3F) == 0 and lat_samples:  # 每 ~64 帧 / 2 秒打印一次延迟统计
                        import numpy as _np
                        arr = _np.asarray(lat_samples[-256:], dtype=_np.float64)
                        p50 = float(_np.percentile(arr, 50))
                        p95 = float(_np.percentile(arr, 95))
                        p99 = float(_np.percentile(arr, 99))
                        avg = float(arr.mean())
                        print(
                            f"[LAT] PC p50={p50:.1f}ms p95={p95:.1f}ms p99={p99:.1f}ms avg={avg:.1f}ms"
                            f"  n={min(len(lat_samples),256)} frame#{total_frames}"
                        )
                # --- 光标映射调试日志 (每 16 帧一次, ~0.5-0.7s) ---
                if cursor_x is not None and (total_frames & 0xF) == 0:
                    fb_dbg = out.feedback if (hasattr(out, 'feedback') and out.feedback) else {}
                    norm = fb_dbg.get("raw_norm_point")
                    scr_sz = fb_dbg.get("screen_size", (sw, sh))
                    mode = fb_dbg.get("mapping_mode", "?")
                    ag = fb_dbg.get("abs_gain", "?")
                    # 关键调试: 读完 SetCursorPos, 再立刻用 GetCursorPos 读回来对比
                    real_x = real_y = None
                    if mouse is not None:
                        try:
                            real_x, real_y = mouse.position()
                        except Exception:
                            real_x = real_y = None
                    if norm:
                        norm_info = f"norm=({norm[0]:.3f}, {norm[1]:.3f}) " if norm else ""
                    else:
                        norm_info = ""
                    if real_x is not None:
                        dx = real_x - cursor_x
                        dy = real_y - cursor_y
                        status = "[OK]" if (abs(dx) <= 2 and abs(dy) <= 2) else "[WARN] OFFSET"
                        print(
                            f"[CURSOR] {norm_info}"
                            f"screen({scr_sz[0]}x{scr_sz[1]}) mode={mode} gain={ag} | "
                            f"set=({cursor_x},{cursor_y}) | "
                            f"get=({real_x},{real_y}) | "
                            f"delta=({dx},{dy}) {status}"
                        )
                    else:
                        print(
                            f"[CURSOR] {norm_info}"
                            f"screen({scr_sz[0]}x{scr_sz[1]}) mode={mode} gain={ag} | "
                            f"set=({cursor_x},{cursor_y})"
                        )
                # --- 每 ~2 秒打印一次坐标体系总览 (主屏DPI / 映射屏幕尺寸) ---
                if total_frames > 0 and (total_frames % 120 == 0):
                    try:
                        # 98 = SM_CXVIRTUALSCREEN, 99 = SM_CYVIRTUALSCREEN (多屏总尺寸)
                        vw = ctypes.windll.user32.GetSystemMetrics(98)
                        vh = ctypes.windll.user32.GetSystemMetrics(99)
                        # 76/77 = SM_CYCAPTION / SM_CYBORDER 只是记录
                        print(
                            f"[SCREEN] primary={sw}x{sh} | virtual_total={vw}x{vh} | "
                            f"frame#{total_frames}"
                        )
                    except Exception:
                        pass
                # 将 feedback 数据附加到 keypoints 供 VideoWindow 显示
                # 注入连接/同步状态 (心跳超时阈值 3s=DISCONNECTED)
                conn_age = round(ks.last_heartbeat_age_sec, 1) if ks.client_connected else -1.0
                if ks.client_connected and conn_age < 0:
                    conn_age = 0.0
                phone_connected = ks.client_connected and conn_age >= 0 and conn_age < 3.0
                pc_state_label = (
                    "STREAMING" if runtime["source_ready"] else
                    ("WAIT_STREAM" if phone_connected else
                     ("CONNECTED" if ks.client_connected else "IDLE"))
                )
                if out.keypoints:
                    fb = dict(out.feedback) if (hasattr(out, 'feedback') and out.feedback) else {}
                    fb.update({
                        "phone_connected": phone_connected,
                        "phone_hb_age_sec": conn_age,
                        "pc_state": pc_state_label,
                        "device_serial": runtime["device_serial"] or "",
                        "source_running": runtime["source_ready"],
                    })
                    out.keypoints["feedback"] = fb
                    out.keypoints["gesture_label"] = out.gesture_label
                    ks.push(out.keypoints)
                if video_window is not None:
                    try:
                        kp_with_fb = dict(out.keypoints) if out.keypoints else {}
                        # 即使没有 out.keypoints (无手时) 也塞一份空+conn 信息
                        fb = dict(out.feedback) if (hasattr(out, 'feedback') and out.feedback) else {}
                        fb.update({
                            "phone_connected": phone_connected,
                            "phone_hb_age_sec": conn_age,
                            "pc_state": pc_state_label,
                            "device_serial": runtime["device_serial"] or "",
                            "source_running": runtime["source_ready"],
                        })
                        kp_with_fb["feedback"] = fb
                        kp_with_fb["gesture_label"] = out.gesture_label
                        video_window.update_signal.emit(frame, kp_with_fb)
                    except RuntimeError:
                        video_window = None
                if metrics is not None:
                    cx, cy = out.cursor if out.cursor is not None else ("", "")
                    acts = ";".join(a[0] for a in out.actions)
                    with mapper_lock:
                        _mstate = mapper.state
                    metrics.write(
                        f"{time.time() * 1000:.0f},{ts:.0f},{proc_ms:.2f},{int(hand_present)},"
                        f"{out.gesture_label},{_mstate},{cx},{cy},{acts}\n"
                    )
                frames += 1
                total_frames += 1
                error_streak = 0
                elapsed = time.monotonic() - t0
                if elapsed >= 1.0:
                    rate = frames / elapsed
                    det = hands / max(frames, 1) * 100
                    # 注意: gesture_label / mapper.state 是中文枚举
                    # 为避免 GBK CMD 打印乱码, 对可能含非 ASCII 的字段先用 repr/replace 包一层.
                    gsafe = ascii(out.gesture_label)
                    with mapper_lock:
                        _mstate = mapper.state
                    ssafe = ascii(_mstate)
                    print(
                        f"FPS={rate:.1f} gesture={gsafe} "
                        f"state={ssafe} det_rate={det:.0f}%"
                    )
                    frames = 0
                    hands = 0
                    t0 = time.monotonic()
                if args.frames and total_frames >= args.frames:
                    break
            except Exception as e:  # noqa: BLE001
                # Fail-safe: 单帧 / 单次循环出任何问题都不退出线程, 只记录 + sleep + continue.
                # 以前这是整个线程直接退, 表面现象是"VideoWindow 主界面卡死不动".
                error_streak += 1
                now = time.monotonic()
                if now - last_error_ts >= 2.0:  # 避免刷屏: 同一错误 2 秒才打一条
                    last_error_ts = now
                    # 注意: e 可能包含中文/非 ASCII 异常消息, 用 {e!r} 保证走 repr -> ASCII 安全
                    print(
                        f"[WORKER_ERR] frame_exception streak={error_streak}: {e!r}"
                    )
                sleep_s = 0.02 + min(0.5, 0.01 * error_streak)
                time.sleep(sleep_s)
                # 注: 连续错误时不再在 worker 内重建 tracker (原逻辑因缺 nonlocal 声明
                # 会创建局部变量遮蔽闭包 tracker, 反致 UnboundLocalError)。tracker 由
                # main() 创建, worker 只读共享; 若需重置需在 main 层用 nonlocal 处理。
        # 线程正常退出时把 stop 也设一下 (给其他监控线程统一的退出信号)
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
        # ====== 用户最新要求: 默认不开 overlay (只看真实系统光标, 不会有双光标偏移) ======
        # 真正的光标就是 SetCursorPos 移动的白色箭头, 那个就是实际点击位置.
        # 蓝色光圈 + 拖尾涟漪 overlay 只在用户加 --overlay 参数时才画 (调试定位用)
        overlay = None
        if args.overlay:
            overlay = GazeOverlay(
                os.path.join(args.config_dir, "overlay.json"), state, stop
            )
            overlay.show()
            print("[OVERLAY] ENABLED gaze-drag rings (debug mode)")
        else:
            print("[OVERLAY] DISABLED (default: control real system cursor directly)")
        if args.show_window:
            from video_window import VideoWindow

            video_window = VideoWindow()
            video_window.set_mirror_display(mirror_display)
            # ===== 挂 GM_LOGO.png (项目根目录):
            # ROOT = pc, 所以上一级 = 项目根 (D:\手势控制电脑demo\)
            PROJECT_ROOT = os.path.dirname(ROOT)
            logo_path = os.path.join(PROJECT_ROOT, "GM_LOGO.png")
            logo_msg = video_window.set_logo(logo_path)
            if logo_msg:
                # 全部转 ASCII tag, 避免 CMD 编码炸 (之前的编码修复规则一致)
                if logo_msg.startswith("ok:"):
                    print(f"[LOGO] {logo_msg} path={logo_path}")
                else:
                    print(f"[LOGO] {logo_msg} (skipped, safe fallback no logo)")
            # 交互区域可视化
            zone_cfg = gmap_cfg.get("interaction_zone", {})
            if zone_cfg.get("enabled", False):
                video_window.set_interaction_zone((
                    zone_cfg.get("x_min", 0.0),
                    zone_cfg.get("y_min", 0.0),
                    zone_cfg.get("x_max", 1.0),
                    zone_cfg.get("y_max", 1.0),
                ))
            # ===== 校准: 跟踪点选项/当前值 + 保存/刷新回调 (Task8) =====
            video_window.set_control_point_options(
                (gmap_cfg.get("snap_targeting", {})
                 .get("control_point_options", [4, 8, 12, 16, 20])))
            video_window.set_control_point(gmap_cfg.get("control_point", 4))
            video_window.set_calibration_callbacks(
                on_save=lambda anchors: (save_calibration(anchors),
                                         refresh_mapper(),
                                         mapper.set_suppress_actions(
                                             video_window._calib_mode)),
                on_control_point=lambda kp: (save_control_point(kp),
                                             refresh_mapper(),
                                             mapper.set_suppress_actions(
                                                 video_window._calib_mode)),
                on_calib_toggle=lambda on: mapper.set_suppress_actions(on))
            video_window.show()
        threading.Thread(target=worker, daemon=True).start()
        threading.Thread(target=heartbeat, daemon=True).start()
        print("[EXIT] Press ENTER once OR Ctrl+C to quit")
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
    print("[EXIT] Clean shutdown done, bye.")


if __name__ == "__main__":
    main()
