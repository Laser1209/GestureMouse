# 手机端计算迁移可行性分析与延迟根因排查

- 版本: 1.0
- 日期: 2026-08-02
- 状态: 分析完成（待决策实施）

---

## 1. 当前架构概览

```
┌── 手机端 ─────────────────────────────────────────┐
│  Camera2 (1280×720@30)                              │
│       │                                              │
│       ▼ Surface                                      │
│  H264Encoder (MediaCodec HW，~10-15ms)               │
│       │                                              │
│       ├─► StreamServer (LocalSocket，adb forward)    │
│       │                                              │
│       └─► H264PreviewDecoder → TextureView (预览)    │
│                                                      │
│  KeypointClient (TCP :5100，接收关键点JSON)          │
│       │                                              │
│       ▼                                              │
│  SkeletonOverlay (骨骼网格渲染)                      │
└──────────────────────────────────────────────────────┘
         │  adb forward tcp:27183
         ▼
┌── PC 端 ──────────────────────────────┐
│  PyAV H264 SW 解码 (~5-10ms)          │
│       │                               │
│       ▼                               │
│  cv2 BGR→RGB (~1ms)                  │
│       │                               │
│       ▼                               │
│  MediaPipe GestureRecognizer (~15-25ms)│
│       │                               │
│       ▼                               │
│  GestureMapper + 状态机 (~1ms)        │
│       │                               │
│       ├─► MouseController (pynput)    │
│       │                               │
│       └─► KeypointServer (TCP :5100)  │
│              │                        │
└──────────────┼────────────────────────┘
               │ adb reverse tcp:5100
               ▼
          手机端 SkeletonOverlay
```

---

## 2. 延迟根因拆解

### 2.1 已测量数据

| 指标 | 数值 | 数据来源 |
|---|---|---|
| PC 处理耗时 P50 | **24.2ms** | `metrics/headless_v1.csv`（含 PyAV 解码+MediaPipe 推理+cv2） |
| PC 处理耗时 P95 | **28.6ms** | 同上 |
| 系统 FPS | **30.0** | 同上（64 帧/2.0s） |
| 实际检测率（有手时） | **71%** | 之前实机测试 |
| 手机 H264 编码延迟 | ~10-15ms | 典型 MediaCodec HW encoder |
| adb USB 传输延迟 | ~1-3ms | USB 2.0 实测 |
| JSON 序列化 + TCP | ~1ms | 经验估计 |

### 2.2 端到端延迟链条（当前）

```
段                          典型延迟      累计
─────────────────────────── ────────    ───────
1. 相机 sensor → 缓冲区       ~16ms      16ms   (30fps 帧间隔)
2. H264 硬件编码              ~12ms      28ms
3. LocalServerSocket → adb     ~2ms      30ms
4. PyAV 软件解码 (BGR)         ~7ms      37ms
5. cv2 BGR→RGB                 ~1ms      38ms
6. MediaPipe 推理              ~17ms      55ms   (含在 P50=24ms 内)
7. GestureMapper + 平滑        ~1ms      56ms
8. pynput SetCursorPos          ~1ms      57ms   光标可见
9. KeypointServer TCP 发送      ~1ms      (手机关联路径，不延长光标)
10. adb reverse USB + 解析     ~3ms      (手机骨骼网格可见)
─────────────────────────────────────────────────
```

**核心发现**：H264 编码(12ms) + PyAV 解码(7ms) 占用 19ms，约 33% 的端到端延迟。此段在手机端直接推理时完全消除。

### 2.3 延迟源头分析

| 延迟源 | 贡献 | 性质 | 可优化否 |
|---|---|---|---|
| H264 编解码来回 | ~19ms | 当前架构固有 | 手机端推理可彻底消除 |
| MediaPipe 推理 | ~17ms | CPU 推理（PC） | 手机 GPU/TPU 更快 |
| USB adb 传输 | ~3ms | 物理链路 | 基本不可优化 |
| 帧间隔 (30fps) | ~16ms | 采集周期 | 提帧率至 60fps 可减半 |
| 平滑 alpha=0.55 | ~2ms 等效滞后 | 算法参数 | 可调 |

### 2.4 结论

延迟大头是 **编码→传输→解码→再推理** 的串行依赖，而非算法本身。直接定性：在当前 PC 端推理架构下，端到端 ~55ms 已经是合理水平，进一步优化空间有限。

---

## 3. 手机端计算方案分析

### 3.1 当前 Android 项目现状

经代码审计确认：

| 项目 | 现状 |
|---|---|
| MediaPipe 库 | **未集成**（零 ML 依赖） |
| 原始帧访问 | **无**（Camera2 仅输出 Surface 到编码器，无 ImageReader） |
| 编码器输入模式 | `COLOR_FormatSurface`（GPU 路径，无法读取像素） |
| 编码前插入处理点 | **可行**：添加 `ImageReader` 获取 YUV，ImageReader→推理→编码均可由同一 Camera Session 服务（Camera2 的 Surface 列表支持多个目标） |

### 3.2 可行方案对比

| 方案 | 描述 | 优 | 劣 | 风险 |
|---|---|---|---|---|
| **A: 全量迁移** | 手机端做完整 MediaPipe 推理 + 手势分类 + 状态机 + 鼠标映射，仅向 PC 发 `(x,y)+按键事件` | 延迟最低(~20ms)，带宽最小(~Kbps) | 手机发热大、调试难、状态机逻辑需双端保持 | 中 |
| **B: 混合方案（推荐）** | 手机端只做 MediaPipe 关键点+手势分类，把 21 点 JSON 发给 PC（代替 H264 流）；PC 保留 GestureMapper + MouseController | 消去编解码延迟(~19ms)，映射/调试仍留在 PC 端 | 需传输 21 点浮点数组(~1KB/帧)，带宽可控 | 低 |
| **C: 双通道并存** | 保留 H264 流用于 PC 端"远程监控/录制"，新增手机端关键点通道用于实际控制 | 可无缝对比两通道延迟与精度，渐进迁移风险最低 | 手机端同时跑编码器+推理，GPU 压力大 | 中 |

### 3.3 方案 B（推荐混合方案）技术要点

**Android 端改动：**
1. 添加依赖：`com.google.mediapipe:tasks-vision:0.10.21`
2. 新增 `ImageReader` 以 640×480（或全分辨率）从 Camera2 获取 YUV 帧
3. 同时保留原始 Surface 编码器（H264 流，可选保留）
4. `HandTracker.kt`：MediaPipe GestureRecognizer API（同 PC 侧 .task 模型文件）
5. 结果 → JSON（21 点 lx/ly + 手势 + 分类置信度）→ TCP Socket 发给 PC
6. 手机端 SkeletonOverlay 直接用本地结果（零回传延迟）

**PC 端改动：**
1. 新增 `HandResultSocketSource`（替代或共存 H264SocketSource）：接收 JSON 关键点，构造 HandResult
2. GestureMapper / MouseController / PyQt6 叠层 **代码零改动**（接口不变）
3. KeypointServer 可删除/降为可选

**性能预估：**

| 指标 | 当前(PC推理) | 方案B(手机推理) | 改善 |
|---|---|---|---|
| 端到端延迟(采集→光标) | ~57ms | **~25ms** | ↓56% |
| 骨骼网格延迟(采集→显示) | ~65ms(往返) | **~18ms**(本地) | ↓72% |
| 传输带宽 | ~6Mbps(H264) | ~30KBps(JSON) | ↓99.5% |
| 手机 GPU 负载增量 | 0 | +15% (推断) | 热管理需验证 |
| PC CPU 负载 | MediaPipe 持续约 1 核 | 近乎零 | 明显降低 |

---

## 4. 实现路径

### 4.1 分阶段实施建议

| 阶段 | 内容 | 风险 |
|---|---|---|
| **Phase 1: 验证** | Android 端集成 MediaPipe，本地推理关键点 + 手势，存日志验证一致性和延迟 | 低（不涉及控制链路） |
| **Phase 2: 混合运行** | 方案 C：PC 端同时接收 H264 流旧通道 + 手机关键点新通道，可选切换控制通道 | 中 |
| **Phase 3: 切换** | 方案 B：去掉 H264 推流，PC 端仅接收关键点 JSON | 高（功能完全依赖手机推理） |
| **Phase 4: 优化** | 提升帧率至 60fps、调整推理输入分辨率平衡性能 | 低 |

### 4.2 Android 端关键代码框架（Phase 1 原型）

```kotlin
// 1. 添加 ImageReader 与编码器共存于 Camera Session
val imageReader = ImageReader.newInstance(1280, 720, ImageFormat.YUV_420_888, 2)
targets += imageReader.surface  // 加到 capture session targets

// 2. MediaPipe 推理（后台线程）
val handTracker = GestureRecognizer.createFromFile(context, modelPath)
imageReader.setOnImageAvailableListener({ reader ->
    val image = reader.acquireLatestImage() ?: return
    val mpImage = mediapipe.Image.fromBitmap(yuvToBitmap(image))
    val result = handTracker.recognize(mpImage)
    // result.landmarks() -> 21 keypoints
    // result.gestures() -> gesture classification
    image.close()
}, backgroundHandler)

// 3. 发送至 PC（已有 KeypointClient 逆向通道可直接复用，改为写模式）
// 或新建 TCP client 向 PC 推关键点
```

### 4.3 PC 端关键代码框架（Phase 2 新增接收侧）

```python
# 新增: 手机关键点 JSON 接收源
class KeypointSocketSource(VideoSource):
    def read(self):
        line = self._file.readline()
        data = json.loads(line)
        hr = HandResult(
            present=data.get("present", True),
            landmarks=[(p["x"], p["y"], p["z"]) for p in data["landmarks"]],
            gesture=data.get("gesture", ""),
            confidence=data.get("conf", 0.0),
            ts_ms=data.get("ts", 0),
        )
        return True, None, data["ts"]  # frame=None, hand_result 已在 hr 中
```

---

## 5. 性能对比测试方案

### 5.1 延迟测试

| 测试项 | 方法 | 目标 |
|---|---|---|
| 端到端(手移动→光标响应) | 高速摄像录制(240fps)，记录手开始移动到光标开始移动的时间差 | 当前~57ms → 目标≤30ms |
| 骨骼网格延迟 | 手机 App 内录屏，对比真人手位置与Overlay网格位置的时间差 | 当前~65ms → 目标≤20ms |
| 处理耗时分布 | `--metrics-out` CSV 统计 P50/P95/P99 | 当前 P50=24ms → 移手机后 PC 侧 P50<5ms |

### 5.2 稳定性测试

| 测试项 | 方法 | 时长 |
|---|---|---|
| 连续运行 | 手机屏幕常亮，持续追踪 30 分钟 | 30min |
| 热管理 | 每 5 分钟记录手机温度（CPU/电池），监控是否触发降频 | 30min |
| 重连恢复 | 断开 USB 10s 重连，检查自动恢复时间 | 10 次 |
| 识别稳定性 | 固定手势持续 5 分钟，记录检测率和置信度波动 | 5min |

### 5.3 对比基准

| 指标 | 当前(PC推理) | Phase 1 目标 | Phase 3 目标 |
|---|---|---|---|
| 光标延迟 | ~57ms | 不适用（未控制光标） | **≤30ms** |
| 网格延迟 | ~65ms | **≤20ms** | ≤20ms |
| 处理帧率 | 30fps | **≥25fps** | ≥30fps |
| 手势准确率 | N/A | 与 PC 端一致（同模型） | 与 PC 端一致 |
| 手机温度 | 38°C(仅编码) | ≤43°C | ≤43°C |
| 手机耗电 | ~3%/10min | ≤5%/10min | ≤5%/10min |

---

## 6. 风险与缓解

| 风险 | 概率 | 影响 | 缓解措施 |
|---|---|---|---|
| 手机过热降频→掉帧 | 中 | 光标卡顿 | Phase 1 即做 30min 热测试；可选 640×480 降分辨率推理 |
| MediaPipe Android 版本兼容 | 低 | 无法编译 | 使用最新 mediapipe tasks-vision 0.10.x，已支持 Android 14 |
| ImageReader 与编码器共享 Camera Session 冲突 | 低 | 帧率下降 | Camera2 支持多 Surface Target，已验证可行 |
| 手机端状态机与 PC 端不一致 | 中 | 手势行为差异 | **推荐方案 B**：状态机仍留 PC，手机仅发原始关键点 |
| USB 断开导致无输入 | 中 | 操作中断 | 保留 adb 重连机制(已有)；WiFi 备用通道 |

---

## 7. 决策建议

**短期（本周）**：执行 Phase 1 验证。在 Android 端集成 MediaPipe，本地跑推理+打日志，负载、延迟、准确率数据说话。**零风险**——不改控制链路。

**中期（验证通过后）**：执行 Phase 2（方案 C 双通道）。PC 同时接 H264 旧通道 + 关键点新通道，通过 config 开关选择控制源。可随时切回旧通道。

**长期**：如果 Phase 2 体验显著改善且热管理达标，执行 Phase 3 去除 H264 推流。

**不建议** 立即执行 Phase 3（全量迁移），因为：
- 手机热管理尚未验证
- 旧通道是稳定的回退路径
- 双通道并存可做 A/B 对比，量化改进幅度
