---
title: 手机端手势追踪集成 Phase 1 Spec
date: 2026-08-02
version: 1.0
status: 待评审
change_id: integrate-phone-hand-tracking-phase1
based_on: .trae/documents/手势控制电脑项目方案实施计划.md
milestone: M2（开发）+ M3（热测试门禁）
tags:
  - spec
  - phase1
  - 手机端推理
  - mediapipe
---

# 手机端手势追踪集成 Phase 1 Spec

## Why

当前架构中手机端仅作摄像头采集与 H264 编码，所有计算（解码、MediaPipe 推理、手势映射、鼠标控制）集中在 PC 端，导致端到端延迟约 57ms，其中 H264 编解码往返占用 19ms（33%），且 PC 持续占用 1-2 个 CPU 核与约 350MB 内存。Phase 1 在手机端集成 MediaPipe 手势识别，本地产出 21 关键点 + 手势分类，验证手机端推理的延迟、准确率与热管理可行性，为终态方案 B（手机推理 + PC 控制）建立 go/no-go 决策依据。

> [!important] 零风险约束
> Phase 1 不动控制链路。手机端仅做推理 + 写日志，不向 PC 发送数据，不影响现有 H264 推流与 PC 端控制。手机端推理与 PC 控制完全解耦。H264 推流通道保持原样运行。

## What Changes

- 新增 Android 依赖 `com.google.mediapipe:tasks-vision:0.10.21`
- 新增 `ImageReader`（640×480 YUV_420_888）作为 Camera2 Session 的附加 Surface Target，与现有 H264 编码器 Surface 并存
- 新建 `HandTracker.kt`：加载 `gesture_recognizer.task` 模型，接收 ImageReader YUV 帧，调用 `GestureRecognizer.recognizeForVideo()` 产出 21 关键点 + 手势分类 + 置信度
- 部署 `gesture_recognizer.task` 模型文件至 `android-app/app/src/main/assets/`（从 `pc/models/` 复制，确保与 PC 端同源）
- 修改 `MainActivity.kt`：组装 ImageReader + HandTracker，推理结果仅写日志文件，不发送网络
- 修改 `Camera2Streamer.kt`：构造函数新增 `imageReader` 参数，`createSession()` targets 列表追加 ImageReader Surface
- 新增推理日志格式：每帧记录 `present/gesture/conf/latency_ms/ts/frame_index` 至日志文件
- 不改动：H264Encoder、StreamServer、KeypointClient、PC 端全部代码

## Impact

- **Affected specs**: 无（首个 spec）
- **Affected code**:
  - Android: `android-app/app/build.gradle`（依赖）
  - Android: `android-app/app/src/main/java/com/gesturemouse/cam/Camera2Streamer.kt`（多 Surface）
  - Android: `android-app/app/src/main/java/com/gesturemouse/MainActivity.kt`（组装）
  - Android: `android-app/app/src/main/java/com/gesturemouse/media/HandTracker.kt`（新建）
  - Android: `android-app/app/src/main/assets/gesture_recognizer.task`（部署）
- **PC 端代码**: 零改动（Phase 1 不涉及 PC 端）
- **依赖增量**: MediaPipe tasks-vision 0.10.21，APK 体积增量约 8-12MB

## ADDED Requirements

### Requirement: 手机端手势关键点推理

系统 SHALL 在手机端本地运行 MediaPipe GestureRecognizer，从 Camera2 ImageReader 获取 YUV 帧，产出 21 个手部关键点（归一化坐标 lx/ly/lz）+ 手势分类名 + 分类置信度，每帧记录至日志文件。

#### Scenario: 单手在画面中

- **WHEN** 用户单手置于手机前置摄像头视野内
- **THEN** HandTracker 在每帧推理后输出 present=true、21 个归一化关键点坐标、手势分类名（如 "Thumb_Up"）、置信度（0.0-1.0）
- **AND** 该帧记录写入日志文件，含 timestamp、frame_index、latency_ms

#### Scenario: 无手在画面中

- **WHEN** 用户手部离开摄像头视野
- **THEN** HandTracker 输出 present=false，手势为空，置信度为 0
- **AND** 该帧记录写入日志文件

#### Scenario: 推理异常

- **WHEN** MediaPipe 推理抛出异常（如模型加载失败、输入格式错误）
- **THEN** 异常被捕获并记录至日志，不崩溃 App，不中断 H264 推流
- **AND** 后续帧继续尝试推理

### Requirement: ImageReader 与编码器共享 Camera Session

系统 SHALL 将 ImageReader Surface 与 H264 编码器 Surface 同时加入 Camera2 capture session 的 targets 列表，两个 Surface 各自接收帧，互不干扰。

#### Scenario: 双 Surface 共存

- **WHEN** Camera2Streamer.createSession() 被调用且传入 imageReader
- **THEN** capture session 的 targets 列表包含 encoder.inputSurface 与 imageReader.surface
- **AND** H264 编码器持续接收 1280×720 帧并推流（行为与改动前一致）
- **AND** ImageReader 持续接收 640×480 YUV 帧供推理使用

#### Scenario: ImageReader 未传入

- **WHEN** Camera2Streamer 构造时 imageReader 参数为 null
- **THEN** targets 列表仅含 encoder.inputSurface（向后兼容，行为与改动前完全一致）

### Requirement: 推理线程隔离

系统 SHALL 在独立后台线程运行 MediaPipe 推理，与相机回调线程、编码器线程、UI 线程隔离，避免推理耗时阻塞帧采集或编码。

#### Scenario: 推理耗时阻塞隔离

- **WHEN** 单帧推理耗时超过帧间隔（如 33ms @ 30fps）
- **THEN** 相机帧采集与 H264 编码不受影响，继续按原帧率运行
- **AND** ImageReader 通过 `acquireLatestImage()` 丢弃积压帧，仅推理最新帧

### Requirement: 推理日志记录

系统 SHALL 将每帧推理结果写入日志文件，格式为可解析的结构化文本（一行一帧），含字段：timestamp、frame_index、present、gesture、conf、latency_ms、hand_count。

#### Scenario: 日志写入

- **WHEN** 推理完成一帧
- **THEN** 一行日志写入 `app cache dir/hand_tracker_<yyyyMMdd_HHmmss>.log`
- **AND** 日志行可被 PC 端脚本解析（CSV 或 JSON Lines 格式）

### Requirement: 模型文件部署一致性

系统 SHALL 使用与 PC 端 `pc/models/gesture_recognizer.task` 完全相同的模型文件，确保手机端与 PC 端分类结果同源。

#### Scenario: 模型部署

- **WHEN** APK 构建时
- **THEN** `gesture_recognizer.task` 文件位于 `android-app/app/src/main/assets/`
- **AND** 文件内容与 `pc/models/gesture_recognizer.task` 二进制一致（同 MD5）

## MODIFIED Requirements

### Requirement: Camera2Streamer 相机会话管理

Camera2Streamer 的构造函数与 createSession 方法 SHALL 新增可选的 imageReader 参数，支持将 ImageReader Surface 加入 capture session targets，同时保持现有 encoder Surface 行为不变。

#### Scenario: 向后兼容

- **WHEN** 现有调用方不传入 imageReader（默认 null）
- **THEN** Camera2Streamer 行为与改动前完全一致（仅 encoder Surface）

#### Scenario: 新增 ImageReader

- **WHEN** 调用方传入 imageReader
- **THEN** capture session 同时服务 encoder 与 imageReader 两个 Surface
- **AND** captureRequest 的 target 同时包含两者

## REMOVED Requirements

无。Phase 1 不移除任何现有功能。

---

## 验收门禁（M3 热测试）

> [!danger] go/no-go 决策点
> M3 是整个项目计划的关键门禁。以下三项全部通过方可进入 Phase 2；任一不通过则暂停 Phase 2/3，回退方案 D 长期运行，并评估降分辨率推理（320×240）或方案 D 长期化。

| 验收项 | 通过标准 | 测试方法 |
|---|---|---|
| 推理准确率 | 与 PC 端同帧对比一致性 ≥95% | 同场景手机+PC 双端日志对比 |
| 推理延迟 | P50 ≤20ms | 手机日志 latency_ms 统计 |
| 热管理 | 30min 连续运行温度 ≤43°C，无降频 | 每 5 分钟记录电池/温度 |
| 帧率稳定性 | ≥25fps | 日志 frame_index 时间序列 |
| H264 推流不受影响 | PC 端 `--source adb` 控制行为与 Phase 1 前一致 | 实机回归测试 |
| 无崩溃 | 30min 无崩溃、无 ANR | logcat 监控 |
