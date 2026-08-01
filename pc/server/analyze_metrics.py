# -*- coding: utf-8 -*-
"""逐帧指标 CSV 分析工具。

用法: python pc/server/analyze_metrics.py metrics/run_YYYYMMDD_HHMMSS.csv
输出: FPS / 检测率 / 处理耗时 P50/P95 / 位置连续性 / 动作统计
"""
import csv
import math
import statistics
import sys


def main():
    if len(sys.argv) < 2:
        print("用法: python pc/server/analyze_metrics.py <metrics.csv>")
        sys.exit(1)
    path = sys.argv[1]
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    if not rows:
        print("空文件")
        sys.exit(1)

    procs = []
    present_n = 0
    actions = {}
    cursors = []
    drops = 0
    prev_x = prev_y = None
    prev_ts = None
    max_jump = 0.0
    interrupted = 0.0
    total_ms = 0.0

    for r in rows:
        try:
            proc = float(r["proc_ms"])
            procs.append(proc)
        except ValueError:
            continue
        if r["present"] == "1":
            present_n += 1
        act = r["actions"].strip()
        if act:
            for a in act.split(";"):
                actions[a] = actions.get(a, 0) + 1
        cx, cy = r["cursor_x"], r["cursor_y"]
        ts = float(r["source_ts_ms"])
        if cx != "" and cy != "":
            cursors.append((float(cx), float(cy), ts))
        # 连续性: 相邻采样间隔
        if prev_ts is not None:
            gap = ts - prev_ts
            if gap > 1000:
                interrupted += 1
        prev_ts = ts

    # 相邻光标跳变
    for i in range(1, len(cursors)):
        dx = cursors[i][0] - cursors[i - 1][0]
        dy = cursors[i][1] - cursors[i - 1][1]
        jump = math.hypot(dx, dy)
        if jump > max_jump:
            max_jump = jump

    total = len(rows)
    elapsed_s = (rows[-1]["wall_ms"] and float(rows[-1]["wall_ms"]) - float(rows[0]["wall_ms"])) / 1000.0 or 1.0
    procs_sorted = sorted(procs)
    p50 = procs_sorted[int(len(procs_sorted) * 0.50)]
    p95 = procs_sorted[int(len(procs_sorted) * 0.95)]

    print(f"文件: {path}")
    print(f"帧数: {total}   时长: {elapsed_s:.1f}s")
    print(f"FPS: {total / max(elapsed_s, 0.001):.1f}")
    print(f"检测率(有手帧): {present_n / max(total, 1) * 100:.1f}%")
    print(f"处理耗时: P50={p50:.2f}ms  P95={p95:.2f}ms")
    print(f"位置连续性: 光标采样点={len(cursors)}  最大帧间跳变={max_jump:.0f}px  >1s中断次数={interrupted}")
    print("动作统计: " + (", ".join(f"{k}={v}" for k, v in sorted(actions.items())) or "无"))


if __name__ == "__main__":
    main()
