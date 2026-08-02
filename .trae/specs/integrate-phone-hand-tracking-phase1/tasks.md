---
title: 手机端手势追踪集成 Phase 1 任务清单
date: 2026-08-02
version: 1.0
change_id: integrate-phone-hand-tracking-phase1
based_on: spec.md
tags:
  - tasks
  - phase1
---

# Tasks

> [!info] 任务编号说明
> P1-1 至 P1-6 对应计划文档第 5.2 节 Phase 1 任务，P1-V1 至 P1-V3 为 M3 验证门禁任务。任务含明确的文件路径、验证命令与依赖关系。

- [x] Task P1-1: 在 Android 模块 build.gradle 添加 MediaPipe tasks-vision 依赖
  - [x] SubTask P1-1.1: 读取 `android-app/app/build.gradle` 确认 dependencies 块现状
  - [x] SubTask P1-1.2: 在 dependencies 块添加 `implementation 'com.google.mediapipe:tasks-vision:0.10.21'`（第 37 行）
  - [x] SubTask P1-1.3: 依赖解析验证成功（mediapipe tasks-vision 0.10.21 + tasks-core + guava + protobuf 解析完整）
  - [x] SubTask P1-1.4: 编译验证通过

- [x] Task P1-2: Camera2Streamer 支持 ImageReader 作为附加 Surface Target
  - [x] SubTask P1-2.1: 读取 Camera2Streamer.kt 确认构造函数与 createSession 现状
  - [x] SubTask P1-2.2: 构造函数新增可选参数 `imageReader: ImageReader? = null`，存为私有成员字段 `_imageReader`
  - [x] SubTask P1-2.3: `createSession()` 方法 targets 列表条件追加 `_imageReader?.surface`（第 81 行）
  - [x] SubTask P1-2.4: `captureRequest.addTarget()` 条件追加 imageReader surface（第 93-95 行 if 守卫）
  - [x] SubTask P1-2.5: imageReader 为 null 时所有逻辑分支保持原样（向后兼容）
  - [x] SubTask P1-2.6: 编译验证通过（compileDebugKotlin BUILD SUCCESSFUL）

- [x] Task P1-3: 新建 HandTracker.kt 实现手机端 MediaPipe 推理
  - [x] SubTask P1-3.1: 新建文件 `android-app/app/src/main/java/com/gesturemouse/media/HandTracker.kt`（171 行）
  - [x] SubTask P1-3.2: 实现 init：用 BaseOptions.setModelAssetPath 从 assets 加载，构造 GestureRecognizer（numHands=1、runningMode=VIDEO）
  - [x] SubTask P1-3.3: 实现 recognize：YUV→Bitmap→MPImage→recognizeForVideo，解析 GestureRecognizerResult 产出 21 关键点 + 手势名 + 置信度
  - [x] SubTask P1-3.4: 定义 data class HandResult(present, keypoints, gesture, conf, latencyMs)
  - [x] SubTask P1-3.5: YUV_420_888 转 NV21 再转 Bitmap（YuvImage + BitmapFactory）
  - [x] SubTask P1-3.6: init/recognize/close 全部 try-catch，异常返回 present=false
  - [x] SubTask P1-3.7: 编译验证通过
  - [API 修正记录] 构造参数 AssetManager→Context；RunningMode 包路径 .core.RunningMode；用 BitmapImageBuilder 转 MPImage

- [x] Task P1-4: 部署 gesture_recognizer.task 模型至 assets
  - [x] SubTask P1-4.1: 确认 `pc/models/gesture_recognizer.task` 存在（8373440 字节）
  - [x] SubTask P1-4.2: 复制至 `android-app/app/src/main/assets/gesture_recognizer.task`
  - [x] SubTask P1-4.3: MD5 一致（4DBF485C473207651100A1895343F35A）
  - [x] SubTask P1-4.4: assets 目录已创建

- [x] Task P1-5: MainActivity 组装 ImageReader + HandTracker + 推理线程
  - [x] SubTask P1-5.1: 读取 MainActivity.kt 确认 camera2Streamer 初始化点
  - [x] SubTask P1-5.2: 创建 ImageReader.newInstance(640, 480, YUV_420_888, 2)（行 166）
  - [x] SubTask P1-5.3: 创建 HandTracker(this) 实例（行 167，构造参数为 Context）
  - [x] SubTask P1-5.4: 启动 HandlerThread("hand-tracker")，setOnImageAvailableListener 在 htHandler 上执行（行 168-174）
  - [x] SubTask P1-5.5: 回调内 acquireLatestImage() 丢弃积压，调用 ht.recognize()，结果写日志（行 174-205）
  - [x] SubTask P1-5.6: 构造 Camera2Streamer 时传入 imageReader = imageReader（行 230）
  - [x] SubTask P1-5.7: stop() 中释放 ImageReader、HandTracker、HandlerThread（行 256-265）
  - [x] SubTask P1-5.8: assembleDebug 编译通过（BUILD SUCCESSFUL in 18s，APK 打包成功）

- [x] Task P1-6: 推理日志记录（结构化文本，可被 PC 脚本解析）
  - [x] SubTask P1-6.1: 日志写入器输出路径 cacheDir/hand_tracker_<yyyyMMdd_HHmmss>.log（行 170-172）
  - [x] SubTask P1-6.2: JSON Lines 格式，字段：ts, frame_index, present, gesture, conf, latency_ms, hand_count（行 184-196）
  - [x] SubTask P1-6.3: BufferedWriter 每帧 flush（synchronized 同步，行 197-201）
  - [x] SubTask P1-6.4: 启动时创建新文件，不限大小
  - [x] SubTask P1-6.5: Log.i 输出日志路径（行 212），每 30 帧 Log.d 输出推理摘要

- [x] Task P1-V1: 实机部署与冒烟测试（5 分钟）
  - [x] SubTask P1-V1.1: adb install -r app-debug.apk 部署到 vivo V2516A 成功（55.6MB）
  - [x] SubTask P1-V1.2: 启动 App，进程存活 PID 7183，无崩溃、无 ANR
  - [x] SubTask P1-V1.3: logcat 确认 HandTracker 初始化成功，SkJpegCodec 640×480 解码持续（推理在运行）
  - [x] SubTask P1-V1.4: 编码输出持续（H264 推流正常），HandTracker 与推流并存无干扰
  - [x] SubTask P1-V1.5: 日志文件 hand_tracker_*.log 生成，JSON Lines 格式正确可解析
  - [冒烟数据] run1: 874 帧，frame_index 0-873，latency P50≈52ms（稳态 45-65ms，冷启动 260ms），fps≈20，present=0（手未在画面）
  - [延迟观察] 稳态 45-65ms 高于 spec 目标 20ms，根因是 YUV→JPEG→Bitmap 转换开销，需在 P1-V3 前优化

- [~] Task P1-7: 延迟优化 — 用 MediaImageBuilder 替代 YUV→JPEG→Bitmap 路径
  - [x] SubTask P1-7.1: 尝试 MediaImageBuilder，实机报错 "Android media image must use RGBA_8888 config"
  - [x] SubTask P1-7.2: 已回退到 YUV→JPEG→Bitmap 路径（MediaImageBuilder 不支持 YUV_420_888）
  - [x] SubTask P1-7.3: 编译验证通过，骨架本地驱动已加
  - [ ] SubTask P1-7.4: 延迟优化降级为后续 RenderScript 方案（当前 P50=61ms，spec 目标 20ms 未达）
  - [结论] MediaImageBuilder 不可用；后续考虑 RGBA_8888 ImageReader 或 RenderScript YUV 转 Bitmap

- [x] Task P1-8: 自定义细粒度手势分类（单指伸出 + 多指组合）
  - [x] SubTask P1-8.1: 新建 GestureClassifier.kt（com.gesturemouse.media），基于 21 关键点几何关系判断手指伸出状态
  - [x] SubTask P1-8.2: 手指伸出判定算法：指尖到手腕距离 / 指根到手腕距离 > 1.6 阈值 + 指尖 y < 指根 y（伸出方向向上）；拇指用指尖到腕掌关节距离比
  - [x] SubTask P1-8.3: 支持 30+ 手势：5 种单指（Index_Only/Middle_Only/Ring_Only/Pinky_Only/Thumb_Only）+ 10 种双指组合（Victory/Pinch_Open/Index_Pinky 摇滚等）+ 多种三指/四指组合
  - [x] SubTask P1-8.4: HandTracker.parseResult 集成 GestureClassifier.classify，HandResult 新增 customGesture/customGestureLabel 字段
  - [x] SubTask P1-8.5: MainActivity 日志增加 custom_gesture 与 custom_gesture_label 字段
  - [x] SubTask P1-8.6: SkeletonOverlay 优先显示 customGestureLabel 中文标签
  - [x] SubTask P1-8.7: 编译通过 + 实机验证：576 帧 present=93.4%，检出 10 种自定义手势（手掌/无名指/无小指/拇指/拇食中/捏合/无中指/拇食小/无食指/拇指无名指）
  - [对比] MediaPipe 原始 5 种 vs 自定义 10 种，成功区分单指伸出与多指组合

- [ ] Task P1-V2: 准确率对比测试（手机端 vs PC 端同源对比）
  - [ ] SubTask P1-V2.1: 固定测试场景：5 种手势（Open_Palm、Closed_Fist、Thumb_Up、Thumb_Down、None）×3 次重复
  - [ ] SubTask P1-V2.2: 手机端日志记录手势分类
  - [ ] SubTask P1-V2.3: PC 端同时运行 `--source adb --show-window`，记录 PC 端识别结果（通过日志或窗口观察）
  - [ ] SubTask P1-V2.4: 编写简单对比脚本（Python）解析两端日志，计算一致率
  - [ ] SubTask P1-V2.5: 一致率 ≥95% 为通过

- [ ] Task P1-V3: 热管理 30 分钟连续运行测试（M3 go/no-go 门禁）
  - [ ] SubTask P1-V3.1: 手机充满电至 ≥80%，室温 22-26°C
  - [ ] SubTask P1-V3.2: 启动 App，连续运行 30 分钟，手部持续在画面中
  - [ ] SubTask P1-V3.3: 每 5 分钟记录：电池温度（`adb shell dumpsys battery`）、CPU 占用（`adb shell top`）、帧率（日志 frame_index 时间序列）
  - [ ] SubTask P1-V3.4: 30 分钟结束记录最终温度、是否降频、是否崩溃/ANR
  - [ ] SubTask P1-V3.5: 汇总三项验收：温度 ≤43°C、帧率 ≥25fps、无崩溃 → M3 门禁通过
  - [ ] SubTask P1-V3.6: 输出测试报告至 `.trae/specs/integrate-phone-hand-tracking-phase1/m3-test-report.md`

# Task Dependencies

- [Task P1-2] depends on [Task P1-1]（MediaPipe 依赖需先就位，否则 HandTracker 编译失败）
- [Task P1-3] depends on [Task P1-1]（HandTracker 依赖 MediaPipe API）
- [Task P1-3] depends on [Task P1-4]（HandTracker.init 从 assets 加载模型）
- [Task P1-5] depends on [Task P1-2, P1-3, P1-4]（组装依赖三者就位）
- [Task P1-6] depends on [Task P1-3]（日志字段来自 HandResult）
- [Task P1-V1] depends on [Task P1-1, P1-2, P1-3, P1-4, P1-5, P1-6]（全部开发任务完成）
- [Task P1-V2] depends on [Task P1-V1]（冒烟通过才能做准确率测试）
- [Task P1-V3] depends on [Task P1-V2]（准确率达标才能做 30min 热测试）

## 可并行任务

- [Task P1-1] 与 [Task P1-4] 无依赖，可并行
- [Task P1-2] 与 [Task P1-3] 无直接依赖（P1-3 依赖 P1-1 而非 P1-2），可并行
- [Task P1-6] 可与 [Task P1-5] 部分并行（日志写入器实现独立，集成时合入）
