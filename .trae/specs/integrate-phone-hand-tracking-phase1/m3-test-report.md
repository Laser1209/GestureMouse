---
title: M3 热测试门禁报告
date: 2026-08-02
version: 1.0
change_id: integrate-phone-hand-tracking-phase1
test_type: M3 go/no-go 门禁
status: 待执行
tags:
  - m3
  - 热测试
  - 门禁
  - phase1
---

# M3 热测试门禁报告

> [!danger] go/no-go 决策点
> 本报告为 Phase 1 的 M3 门禁验收。三项核心指标（温度 ≤43°C、帧率 ≥25fps、无崩溃）全部通过方可进入 Phase 2。任一不通过则暂停 Phase 2/3，回退方案 D 长期运行，并评估降分辨率推理（320×240）或方案 D 长期化。

## 测试环境

- **设备型号**: <填写，如 vivo V2516A>
- **Android 版本**: <填写>
- **室温**: <22-26°C，填写实测值>
- **初始电量**: <≥80%，填写实测值>
- **测试时长**: 30 分钟
- **测试日期**: <YYYY-MM-DD>
- **APK 版本**: debug build (Phase 1)

## 测试步骤

1. 手机充满电至 ≥80%，室温 22-26°C
2. 启动 App，点击「开始推流」
3. 手部持续置于前置摄像头视野内，做日常手势操作
4. 同时运行 PC 端 `python pc/server/main.py --source adb` 确认 H264 推流正常
5. 每 5 分钟记录电池温度、CPU 占用、帧率
6. 30 分钟结束记录最终状态

## 核心验收指标

| 验收项 | 通过标准 | 实测值 | 结论 |
|---|---|---|---|
| 推理延迟 P50 | ≤20ms | <填写> | <PASS/FAIL> |
| 推理延迟 P95 | ≤40ms（参考） | <填写> | <PASS/FAIL> |
| 帧率 | ≥25fps | <填写> | <PASS/FAIL> |
| 30min 最高温度 | ≤43°C | <填写> | <PASS/FAIL> |
| 30min 无崩溃/ANR | 无 | <填写> | <PASS/FAIL> |
| 30min 无明显降频 | 帧率无持续跌落 | <填写> | <PASS/FAIL> |
| H264 推流持续正常 | PC 端控制无中断 | <填写> | <PASS/FAIL> |

## 温度与帧率时间序列

| 时间点 | 电池温度 (°C) | CPU 占用 (%) | 帧率 (fps) | 备注 |
|---|---|---|---|---|
| 0min | <填写> | <填写> | <填写> | 启动 |
| 5min | <填写> | <填写> | <填写> | |
| 10min | <填写> | <填写> | <填写> | |
| 15min | <填写> | <填写> | <填写> | |
| 20min | <填写> | <填写> | <填写> | |
| 25min | <填写> | <填写> | <填写> | |
| 30min | <填写> | <填写> | <填写> | 结束 |

> [!info] 数据采集命令
> - 电池温度：`adb shell dumpsys battery | findstr temperature`
> - CPU 占用：`adb shell top -n 1 | findstr com.gesturemouse`
> - 帧率：解析手机端日志 `hand_tracker_*.log` 的 frame_index 时间序列

## 准确率对比（P1-V2 结果）

| 验收项 | 通过标准 | 实测值 | 结论 |
|---|---|---|---|
| present 一致率 | ≥95% | <填写> | <PASS/FAIL> |
| gesture 一致率 | ≥95% | <填写> | <PASS/FAIL> |

> 对比脚本：`python tools/compare_gesture_log.py <phone_log.jsonl> <pc_metrics.csv>`

## 日志与证据

- **手机端推理日志**: `cacheDir/hand_tracker_<timestamp>.log`（adb pull 取回）
- **PC 端 metrics CSV**: `python pc/server/main.py --source adb --metrics-out metrics/m3_test.csv`
- **logcat 抓取**: `adb logcat -v time > m3_logcat.txt`（过滤 HandTracker / AndroidRuntime / ANR）

## go/no-go 结论

> [!danger] 最终判定
> **结论**: <GO / NO-GO>

- [ ] **GO**: 全部指标通过，进入 Phase 2（双通道并存）
- [ ] **NO-GO**: 任一指标未通过，暂停 Phase 2/3

## 若 NO-GO：根因分析与降级方案

### 失败项
<列出未通过的指标及实测值>

### 根因分析
<分析失败原因，如：手机 NPU/GPU 性能不足、模型过大、散热差、Camera2 多 Surface 帧率分配等>

### 降级方案评估

| 降级方案 | 预期改善 | 实施成本 | 推荐 |
|---|---|---|---|
| 推理降分辨率 320×240 | 延迟降 30-40% | 低（仅改 ImageReader 尺寸） | <是/否> |
| 方案 D 长期化 | 无手机端推理开销 | 零（已实现） | <是/否> |
| 模型量化/裁剪 | 延迟降 20-30% | 中（需重新量化模型） | <是/否> |

## 后续行动

<若 GO：列出 Phase 2 启动事项；若 NO-GO：列出降级方案实施事项>
