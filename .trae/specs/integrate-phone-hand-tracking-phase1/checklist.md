---
title: 手机端手势追踪集成 Phase 1 验收清单
date: 2026-08-02
version: 1.0
change_id: integrate-phone-hand-tracking-phase1
based_on: spec.md
tags:
  - checklist
  - phase1
  - 验收
---

# Phase 1 验收清单

> [!important] 使用说明
> 实施完成后，逐项核验。每项通过则勾选 `[x]`。任一不通过，在 tasks.md 新增修复任务，修复后重新核验该检查点。

## 开发完整性

- [x] `android-app/app/build.gradle` dependencies 含 `com.google.mediapipe:tasks-vision:0.10.21`（第 37 行，依赖解析含 tasks-core/guava/protobuf）
- [x] `./gradlew :app:assembleDebug` 全程编译通过，无 error（BUILD SUCCESSFUL in 18s，APK 打包成功）
- [x] `Camera2Streamer.kt` 构造函数含可选参数 `imageReader: ImageReader? = null`（最后一个参数，私有字段 _imageReader）
- [x] `Camera2Streamer.createSession()` targets 列表条件追加 imageReader surface（第 81 行 `_imageReader?.surface?.let { targets += it }`）
- [x] `imageReader == null` 时 Camera2Streamer 行为与改动前完全一致（?. 链与 if 守卫双重保证，向后兼容）
- [x] `HandTracker.kt` 文件存在于 `android-app/app/src/main/java/com/gesturemouse/media/`（171 行）
- [x] `HandTracker.init` 从 assets 加载 `gesture_recognizer.task` 并构造 GestureRecognizer（BaseOptions.setModelAssetPath，numHands=1, runningMode=VIDEO）
- [x] `HandTracker.recognize()` 返回 `HandResult` data class（含 present/keypoints/gesture/conf/latencyMs）
- [x] `HandTracker.recognize()` 推理异常被 try-catch 捕获，不抛出，不崩溃（init/recognize/close 全覆盖）
- [x] `gesture_recognizer.task` 存在于 `android-app/app/src/main/assets/`（8373440 字节）
- [x] `gesture_recognizer.task` 与 `pc/models/gesture_recognizer.task` 的 MD5 一致（4DBF485C473207651100A1895343F35A）
- [x] `MainActivity.kt` 创建 ImageReader（640×480 YUV_420_888, maxImages=2）（行 166）
- [x] `MainActivity.kt` 创建独立 HandlerThread 运行推理（线程名 "hand-tracker"）（行 168-169）
- [x] `MainActivity.kt` ImageReader 回调使用 `acquireLatestImage()` 丢弃积压帧（行 175）
- [x] `MainActivity.kt` 构造 Camera2Streamer 时传入 imageReader（行 230 `imageReader = imageReader`）
- [x] `MainActivity.kt` onPause/onDestroy 释放 ImageReader、HandTracker、HandlerThread（stop() 行 256-265）
- [x] 推理日志写入 `cacheDir/hand_tracker_<yyyyMMdd_HHmmss>.log`（行 170-172）
- [x] 日志格式为 JSON Lines，每行字段：ts, frame_index, present, gesture, conf, latency_ms, hand_count（行 184-196）

## 零风险约束验证

- [x] H264Encoder 代码零改动（git diff 确认 H264Encoder.kt 无变更）
- [x] StreamServer 代码零改动（git diff 确认 StreamServer.kt 无变更）
- [x] KeypointClient 代码零改动（git diff 确认 KeypointClient.kt 无变更）
- [x] PC 端代码零改动（git diff 确认 pc/ 目录无变更）
- [x] 手机端推理结果不发送任何网络数据（仅写本地 cacheDir 日志，KeypointClient 调用未变）
- [x] H264 推流通道行为与改动前一致（实机验证：编码输出持续，HandTracker 与推流并存无干扰，PID 7183 存活无崩溃）

## M3 热测试门禁（go/no-go）

- [ ] 推理准确率：手机端与 PC 端同场景对比一致率 ≥95%
- [ ] 推理延迟 P50 ≤20ms（手机日志 latency_ms 统计）
- [ ] 30min 连续运行温度 ≤43°C（每 5 分钟记录，取最大值）
- [ ] 30min 连续运行帧率 ≥25fps（日志 frame_index 时间序列计算）
- [ ] 30min 无崩溃、无 ANR（logcat 监控确认）
- [ ] 30min 无明显降频（帧率时间序列无持续跌落）
- [ ] H264 推流在 30min 测试中持续正常（PC 端控制无中断）
- [ ] M3 测试报告输出至 `.trae/specs/integrate-phone-hand-tracking-phase1/m3-test-report.md`

## 文档与回滚

- [ ] 计划文档 `手势控制电脑项目方案实施计划.md` 中 Phase 1 状态更新为「已完成」
- [ ] M3 测试报告含 go/no-go 结论
- [ ] 若 M3 不通过：记录失败项、根因分析、降级方案（320×240 推理 / 方案 D 长期化）评估
