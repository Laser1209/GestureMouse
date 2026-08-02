# -*- coding: utf-8 -*-
"""Phase 1 验证 P1-V2：手机端 vs PC 端手势识别一致率对比。

用法：
  python tools/compare_gesture_log.py <phone_log.jsonl> <pc_metrics.csv> [--align-window-ms 200]

输入：
  phone_log.jsonl  手机端 HandTracker 日志（JSON Lines，每行 ts/frame_index/present/gesture/conf/latency_ms/hand_count）
  pc_metrics.csv   PC 端 main.py --metrics-out 输出（wall_ms,source_ts_ms,proc_ms,present,gesture,...）

输出：
  - 总帧数（手机/PC）
  - present 一致率（双方均检出/均未检出 占比对总数）
  - gesture 一致率（在 present 一致帧中，gesture 标签一致占比）
  - 各手势标签混淆矩阵
  - 延迟统计（手机端 latency_ms P50/P95）

对齐策略：以手机端 ts 为基准，在 PC 端按 wall_ms 最近邻匹配，时间窗默认 200ms。
"""
import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from bisect import bisect_left


def load_phone_log(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def load_pc_csv(path):
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    return rows


def nearest_align(phone_rows, pc_rows, window_ms=200):
    """以手机端 ts 为基准，在 PC 端 wall_ms 最近邻匹配。"""
    pc_times = [int(r["wall_ms"]) for r in pc_rows]
    aligned = []
    for pr in phone_rows:
        ts = int(pr["ts"])
        idx = bisect_left(pc_times, ts)
        best = None
        best_diff = None
        for cand in (idx - 1, idx):
            if 0 <= cand < len(pc_rows):
                diff = abs(pc_times[cand] - ts)
                if best_diff is None or diff < best_diff:
                    best_diff = diff
                    best = cand
        if best is not None and best_diff <= window_ms:
            aligned.append((pr, pc_rows[best]))
        else:
            aligned.append((pr, None))
    return aligned


def normalize_gesture(g):
    """归一化手势标签：None/空/"None"/"None_" 统一为 None。"""
    if g is None or g == "" or g == "None" or g == "none":
        return None
    return str(g)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phone_log")
    ap.add_argument("pc_csv")
    ap.add_argument("--align-window-ms", type=int, default=200,
                    help="时间对齐窗口（毫秒），默认 200")
    args = ap.parse_args()

    phone = load_phone_log(args.phone_log)
    pc = load_pc_csv(args.pc_csv)
    if not phone:
        print("ERROR: 手机端日志为空", file=sys.stderr)
        sys.exit(1)
    if not pc:
        print("ERROR: PC 端 CSV 为空", file=sys.stderr)
        sys.exit(1)

    print(f"手机端帧数: {len(phone)}")
    print(f"PC 端帧数: {len(pc)}")

    aligned = nearest_align(phone, pc, args.align_window_ms)
    matched = [(p, c) for p, c in aligned if c is not None]
    print(f"时间对齐成功: {len(matched)}/{len(phone)}（窗口 {args.align_window_ms}ms）")

    present_both = 0
    present_both_none = 0
    present_mismatch = 0
    gesture_match = 0
    gesture_mismatch = 0
    confusion = defaultdict(lambda: defaultdict(int))

    for p, c in matched:
        p_present = bool(p.get("present", False))
        c_present = bool(c.get("present", "0")) in (True, "1", 1, "True", "true")
        p_g = normalize_gesture(p.get("gesture"))
        c_g = normalize_gesture(c.get("gesture"))

        if p_present and c_present:
            present_both += 1
            if p_g == c_g:
                gesture_match += 1
            else:
                gesture_mismatch += 1
                confusion[c_g][p_g] += 1
        elif not p_present and not c_present:
            present_both_none += 1
        else:
            present_mismatch += 1
            confusion[c_g][p_g] += 1

    total = len(matched)
    present_consistent = present_both + present_both_none
    print(f"\n=== present 一致率 ===")
    print(f"双方均检出: {present_both}")
    print(f"双方均未检出: {present_both_none}")
    print(f"present 不一致: {present_mismatch}")
    print(f"present 一致率: {present_consistent}/{total} = {present_consistent/max(total,1)*100:.2f}%")

    print(f"\n=== gesture 一致率（仅双方均检出帧）===")
    gesture_total = gesture_match + gesture_mismatch
    print(f"gesture 一致: {gesture_match}")
    print(f"gesture 不一致: {gesture_mismatch}")
    print(f"gesture 一致率: {gesture_match}/{max(gesture_total,1)} = {gesture_match/max(gesture_total,1)*100:.2f}%")

    print(f"\n=== 混淆矩阵（行=PC 端, 列=手机端）===")
    all_labels = set()
    for cg, inner in confusion.items():
        if cg is not None:
            all_labels.add(cg)
        for pg in inner:
            if pg is not None:
                all_labels.add(pg)
    labels = sorted(all_labels, key=lambda x: (x is None, x))
    header = "PC\\Phone".ljust(16) + "".join((l or "None").ljust(16) for l in labels)
    print(header)
    for cg in labels:
        row = (cg or "None").ljust(16)
        for pg in labels:
            row += str(confusion[cg][pg]).ljust(16)
        print(row)

    print(f"\n=== 手机端延迟统计 ===")
    latencies = [int(p["latency_ms"]) for p in phone if "latency_ms" in p]
    if latencies:
        latencies.sort()
        n = len(latencies)
        p50 = latencies[n // 2]
        p95 = latencies[int(n * 0.95)]
        mean = statistics.mean(latencies)
        print(f"帧数: {n}")
        print(f"mean: {mean:.1f}ms")
        print(f"P50: {p50}ms")
        print(f"P95: {p95}ms")
        print(f"min: {latencies[0]}ms  max: {latencies[-1]}ms")

    print(f"\n=== 帧率统计（手机端）===")
    if len(phone) >= 2:
        t0 = int(phone[0]["ts"])
        t1 = int(phone[-1]["ts"])
        dur = (t1 - t0) / 1000.0
        if dur > 0:
            fps = (len(phone) - 1) / dur
            print(f"时长: {dur:.1f}s")
            print(f"平均帧率: {fps:.1f} fps")

    present_pass = present_consistent / max(total, 1) >= 0.95
    gesture_pass = gesture_match / max(gesture_total, 1) >= 0.95
    print(f"\n=== P1-V2 验收结论 ===")
    print(f"present 一致率 ≥95%: {'PASS' if present_pass else 'FAIL'} ({present_consistent/max(total,1)*100:.2f}%)")
    print(f"gesture 一致率 ≥95%: {'PASS' if gesture_pass else 'FAIL'} ({gesture_match/max(gesture_total,1)*100:.2f}%)")
    sys.exit(0 if (present_pass and gesture_pass) else 2)


if __name__ == "__main__":
    main()
