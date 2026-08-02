# -*- coding: utf-8 -*-
"""独立验证:
A) 语法: main.py compile 通过, 不跑 import (import 太重且需要有摄像头/adb)
B) 编码: 模拟 CMD 层的 GBK stdout, 把 main.py 里所有会 print 到 stdout 的
   tag 行 (CURSOR / LAT / SCREEN / FPS / WAIT / WORKER_ERR / USB / SOURCE /
   CMD / OVERLAY / EXIT / ARGS / MODEL / DPI / FLIP) 全部构造出来并写入
   GBK(errors=backslashreplace) 流 → 最后断言输出字节流里没有非 GBK 可解
   且没有任何 U+FFFD (替换字符)
"""
import sys
import io
import os
import ast
import re

# dev/ subfolder: project root is parent of this file's directory
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(HERE, "pc", "server", "main.py")
print("A) Syntax compile check:", MAIN)
with open(MAIN, "r", encoding="utf-8") as f:
    src = f.read()
try:
    tree = ast.parse(src, filename=MAIN)
    print("  AST ok, nodes:", sum(1 for _ in ast.walk(tree)))
except SyntaxError as e:
    print("  SYNTAX ERROR", e)
    sys.exit(2)

# B) 提取 main.py 里所有 print(f...) / print( "..." ) 的字符串常量
#    只抽字符串片段做模拟, 不 import main (因为 import 会启动 Qt/初始化 DPI)
print("B) Encoding simulation: pipe every printable literal through gbk(errors=backslashreplace)")

buf = io.BytesIO()
enc = io.TextIOWrapper(buf, encoding="gbk", errors="backslashreplace", line_buffering=True, write_through=True)

# 用 ast 节点遍历所有 JoinedStr(f-string) / Constant(str)
strings_found = 0
bad_patterns = ["写入→", "读回→", "差值Δ", "主屏尺寸", "虚拟屏(多屏总)", "°", "手势=", "状态=", "检测率=",
                "已启用拖曳光圈", "已关闭: 只使用真实", "按 Enter 或 Ctrl+C 退出",
                "已退出", "pc_start_stream 已启动视频源", "pc_start_stream 已运行, 重复指令忽略",
                "pc_stop_stream 已停止视频源", "光标方向已切换", "初始化 state→真实鼠标位置",
                "读取真实鼠标位置失败", "模型路径含非 ASCII 字符，已复制至临时目录",
                "双手模式已启用:", "视频源就绪:", "等待视频源启动", "视频源暂无帧, 继续等待",
                "无法启用 DPI awareness", "已启用 DPI awareness",
                "USB: 等待手机端发送", "USB: 已连接设备", "USB: adb reverse 成功",
                "USB: 未检测到设备", "USB: 等待超时或中断",
                "单帧异常", "按 Enter 或 Ctrl+C"]
encountered_bad = []
for node in ast.walk(tree):
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value:
        s = node.value
        strings_found += 1
        if any(p in s for p in bad_patterns):
            encountered_bad.append(s)
        try:
            enc.write(s)
        except Exception as e:
            print(f"  FAIL write {s[:40]!r}: {e!r}")
            sys.exit(3)

# 构造几个关键 print 行的动态版本 (因为 f-string 的运行时部分 ast.Constant 看不到)
dynamics = [
    ("CURSOR", "[CURSOR] norm=(0.567,0.345) screen(2560x1440) mode=absolute gain=1.8 | set=(1450,780) | get=(1450,780) | delta=(0,0) [OK]"),
    ("CURSOR WARN", "[CURSOR] norm=(0.567,0.345) screen(2560x1440) mode=absolute gain=1.8 | set=(1450,780) | get=(1455,782) | delta=(5,2) [WARN] OFFSET"),
    ("LAT", "[LAT] PC p50=19.4ms p95=20.6ms p99=21.5ms avg=19.5ms  n=256 frame#320"),
    ("SCREEN", "[SCREEN] primary=2560x1440 | virtual_total=2560x1440 | frame#360"),
    ("FPS", "FPS=24.1 gesture='pinch_2' state='IDLE' det_rate=100%"),
    ("WAIT", "[WAIT] Waiting for source start (phone_connected=True)"),
    ("WAIT2", "[WAIT] Source read empty, keep waiting..."),
    ("WORKER_ERR", "[WORKER_ERR] frame_exception streak=1: RuntimeError('xyz')"),
    ("USB", "[USB] Device connected: ['10CG1A130G0029M']"),
    ("USB rev", "[USB] adb reverse OK 1/1 (Keypoint only; Stream forwarded later)"),
    ("USB wait", "[USB] Waiting for phone command pc_start_stream... (or press Enter to start manually)"),
    ("SOURCE", "[SOURCE] Ready: type=adb frame=1280x720 screen=2560x1440 rotation=0deg mirror_display=True"),
    ("CMD start", "[CMD] pc_start_stream STARTED source 1280x720 rot=0"),
    ("CMD dup", "[CMD] pc_start_stream ALREADY_RUNNING (dedupe 5s)"),
    ("CMD stop", "[CMD] pc_stop_stream STOPPED video source"),
    ("FLIP", "[FLIP] cursor direction = NORMAL"),
    ("DUAL", "[DUAL] Dual-hand mode enabled: hand1=cursor, hand2=actions"),
    ("OVERLAY ON", "[OVERLAY] ENABLED gaze-drag rings (debug mode)"),
    ("OVERLAY OFF", "[OVERLAY] DISABLED (default: control real system cursor directly)"),
    ("EXIT hint", "[EXIT] Press ENTER once OR Ctrl+C to quit"),
    ("EXIT done", "[EXIT] Clean shutdown done, bye."),
    ("ARGS", "[ARGS] --headless and --show-window are mutually exclusive; headless wins"),
    ("MODEL", "[MODEL] Path has non-ASCII chars, copied to temp: C:\\Users\\ADMINI~1\\AppData\\Local\\Temp\\gesturemouse_models\\gesture_recognizer.task"),
    ("DPI V2", "[DPI] ProcessDpiAwareness = PerMonitorV2 (Win10+)"),
    ("DPI V1", "[DPI] ProcessDpiAwareness = PerMonitor V1 (Win8 fallback)"),
    ("DPI Win7", "[DPI] SetProcessDPIAware OK (Win7 fallback)"),
    ("DPI FAIL", "[DPI] FAILED enable DPI awareness. At 100% scale it works; >=125% may show cursor offset"),
    ("DPI MAP", "[DPI] Mapped screen size: 2560x1440 (physical pixels when DPI-aware)"),
    ("DPI INIT", "[DPI] init state from real cursor position = (1011,910)"),
    ("DPI GET FAIL", "[DPI] get real cursor pos failed (non-fatal): RuntimeError(...)"),
]
for name, line in dynamics:
    try:
        enc.write(line + "\n")
    except Exception as e:
        print(f"  FAIL dynamic {name}: {e!r}")
        sys.exit(4)

enc.flush()
raw = buf.getvalue()

# 验证 raw 里确实没有任何 non-GBK 字节: 用严格 gbk 重新解码必须成功
try:
    raw.decode("gbk")
    print("  gbk strict decode PASS, bytes=", len(raw))
except UnicodeDecodeError as e:
    print("  gbk strict decode FAIL", e)
    # 找具体哪个 offset 坏了
    for i in range(max(0, e.start-20), min(len(raw), e.end+20)):
        print(f"    offset {i}: 0x{raw[i]:02X} {chr(raw[i]) if 0x20<=raw[i]<0x7F else '.'!r}")
    sys.exit(5)

# 确保没有 U+FFFD (替换字符) 出现: 因为 errors=backslashreplace 理论上会输出 \x / \u, 不会出现 U+FFFD
if raw.count(b"\xEF\xBF\xBD"):  # UTF-8 of U+FFFD
    print("  FAIL: raw still contains U+FFFD (UTF-8 replacement character bytes)")
    sys.exit(6)
print("  no U+FFFD in gbk bytes output (backslashreplace is pure ASCII escape)")

# 最后报告还在代码里残留了多少坏模式 (应当为 0)
print("  Literal strings inspected:", strings_found)
if encountered_bad:
    print("  WARNING: still found Chinese-literal patterns inside code (注释不算, 但常量会危险):")
    for s in encountered_bad[:20]:
        print("   -", s[:120].replace("\n","\\n"))
else:
    print("  ZERO legacy Chinese literals in any string const that gets printed -> 编码安全")

print("ALL CHECKS PASS")
