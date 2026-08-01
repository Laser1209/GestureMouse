---
title: GestureMouse 手势控制电脑 — 完整开发计划
date: 2026-08-01
tags:
  - project
  - development-plan
  - poc
status: approved
version: 1.0
---

# GestureMouse 手势控制电脑 —— 完整开发计划

## 0. 决策摘要

| 决策项 | 结论 | 理由 |
|---|---|---|
| 项目定位 | **技术可行性探索（POC / 演示 demo）** | 验证"手机摄像头 + 分布式推理 + 桌面叠层"方向是否成立 |
| 运行环境 | **纯本地** | 全部处理在本机完成，零云端依赖，数据不出设备 |
| 商业模式 | **非商业探索** | 不涉及商用授权考量，GPL 类依赖无冲突 |
| 开源计划 | **项目本体开源**，建议 MIT 或 Apache 2.0 | 与现有 GitHub 项目形成差异化，填补"分布式手势控制"生态空白 |
| 推理位置 | **PC 端推理** | PC 性能充裕，MediaPipe Python 官方 Task 成熟 |
| 视频传输 | **ADB 推流**（自研精简协议，借鉴 scrcpy 协议思路） | 免 Root、不独占摄像头通道、延迟 5-10ms、手机仍可本地预览 Overlay |
| 手部模型 | **MediaPipe Tasks Vision GestureRecognizer**（PC Python） | 官方维护、21 关键点 + 7 预定义手势、Apache 2.0，优于自训模型 |
| 拖尾渲染 | **PyQt5 透明置顶窗口**（QPainter） | 与 PC Server 同栈，开发快；分层窗口 + 鼠标透传满足叠层需求 |
| 鼠标注入 | **pynput（底层 SendInput）** | 日常办公/演示无检测问题 |
| 范围界定 | **MVP：固定 USB + ADB 推流单通道** | WiFi 局域网 / USB 共享网络 / 蓝牙、语音助手、自训练模型、多设备本轮全部不做 |

> 与两份文档的关系：原文档为「手机端侧推理 + TCP JSON 指令（WiFi/USB 共享网络/蓝牙）」
> 架构。本次按既定选型升级为「手机 USB 推视频流 → PC 推理 → PC 控制 + 回传关键点 → 手机渲染
> Overlay」。文档中的状态机、手势映射表、JSON 行协议、pynput、EMA/死区方案全部继承复用，
> 仅迁移运行位置并新增视频链路。

---

## 1. 项目定位

- **目标**：完成一个可演示的最小可用 demo，验证"用手机摄像头隔空控制电脑鼠标 + 注视轨迹拖尾
  视觉反馈"这一方向的可行性与体验，为后续开源推广提供依据。
- **纯本地约束**：手机推流、PC 推理、桌面渲染均在本地闭环，**断网状态下全链路可用**（列入
  阶段 5 验收项）。
- **非商业探索**：不追求商品化，优先快速验证、保持架构清晰、便于他人复现与参与。
- **开源愿景**：以 MIT / Apache 2.0 开源，让"分布式手势控制"成为一个可复用的开源方案。

---

## 2. 系统架构

### 2.1 总体架构图

```mermaid
graph TB
    subgraph "📱 Android 手机（USB 数据线）"
        A1["Camera2 API<br/>720p/30fps 采集"] --> A2["MediaCodec H.264 硬编<br/>Baseline/低延迟"]
        A2 --> A3["LocalServerSocket<br/>推流服务 :27183"]
        B1["预览 SurfaceView<br/>+ 骨骼 Overlay"]
        B2["KeypointClient<br/>adb reverse 回传接收"] --> B1
    end

    subgraph "💻 Windows 电脑"
        C1["adb forward 隧道<br/>接收 H.264 流"] --> C2["PyAV 解码<br/>h264→RGB 帧"]
        C2 --> C3["MediaPipe GestureRecognizer<br/>21 关键点 + 手势分类"]
        C3 --> C4["GestureMapper<br/>坐标映射+滤波+死区+状态机"]
        C4 --> C5["pynput<br/>鼠标注入"]
        C4 --> C6["KeypointServer :5100<br/>回传关键点(adb reverse)"]
        C4 --> C7["PyQt5 透明置顶窗口<br/>圆环光标 + 注视轨迹拖尾"]
    end

    A3 -- "adb forward<br/>H.264 流" --> C1
    C6 -- "adb reverse<br/>JSON 关键点" --> B2

    style A1 fill:#4CAF50,color:#fff
    style C3 fill:#2196F3,color:#fff
    style C5 fill:#FF9800,color:#fff
    style C7 fill:#9C27B0,color:#fff
```

### 2.2 数据流时序（单帧）

```mermaid
sequenceDiagram
    participant Cam as Camera2
    participant Enc as MediaCodec
    participant Tn as adb隧道
    participant Dec as PyAV
    participant MP as MediaPipe
    participant Map as GestureMapper
    participant OV as PyQt5 Overlay
    participant M as pynput
    participant R as KeypointServer

    Cam->>Enc: 一帧 YUV (实时)
    Enc->>Tn: H.264 Annex-B NAL
    Tn->>Dec: (USB 转发, ~2ms)
    Dec->>MP: RGB 帧 (BGR→RGB)
    MP->>MP: 推理 (~20ms)
    MP->>Map: 21关键点+手势
    Map->>Map: 平滑+死区+状态机
    Map->>OV: 光标坐标(实时)
    OV->>OV: 更新圆环+拖尾
    Map->>M: 鼠标指令
    Map->>R: JSON 关键点行
    R->>Tn: (adb reverse)
    Tn-->>Enc: 手机端收到关键点→渲染 Overlay
```

### 2.3 目录结构

```
GestureMouse/
├── android-app/                      # 推流 + 预览 + Overlay App（Kotlin）
│   ├── app/src/main/java/com/gesturemouse/
│   │   ├── MainActivity.kt           # UI + 连接管理
│   │   ├── cam/Camera2Streamer.kt    # 相机双输出(预览+编码)
│   │   ├── media/H264Encoder.kt      # MediaCodec 硬编封装
│   │   ├── tunnel/StreamServer.kt    # LocalServerSocket 推流
│   │   ├── tunnel/KeypointClient.kt  # adb reverse 关键点接收
│   │   └── overlay/SkeletonOverlayView.kt  # 21点骨骼绘制
├── pc/
│   ├── server/                       # PC 主服务（Python）
│   │   ├── main.py                   # 入口 + 线程编排
│   │   ├── adb_tunnel.py             # forward/reverse 管理
│   │   ├── video_decoder.py          # PyAV h264 解码
│   │   ├── hand_tracker.py           # MediaPipe 推理
│   │   ├── gesture_mapper.py         # 映射+滤波+死区+状态机
│   │   ├── mouse_controller.py       # pynput 注入
│   │   └── keypoint_server.py        # 关键点回传服务
│   └── overlay/
│       └── gaze_overlay.py           # PyQt5 圆环+拖尾窗口
├── config/
│   ├── gesture_map.json              # 自定义手势映射
│   └── overlay.json                  # 拖尾渲染参数
├── requirements.txt
├── README.md                         # 快速部署说明
├── LICENSE                           # MIT / Apache 2.0
└── DEVELOPMENT_PLAN.md
```

---

## 3. 视频流传输方案（ADB 推流）

### 3.1 方案对比与选型

| 维度 | ADB 推流（选定） | UVC 虚拟摄像头 | USB 网络共享 TCP |
|---|---|---|---|
| 免 Root | ✅ | 需 App 支持 | ✅ |
| 摄像头独占 | 否（手机可本地预览+Overlay） | 是（独占冲突） | 否 |
| 延迟 | 5-10ms | 30-60ms | 5-10ms |
| 帧率 | 30-60fps | 受 UVC 规格限制 | 30fps |
| 解码端集成 | 自定义协议 | DirectShow/OpenCV 直接 | 需自行推流 |
| 结论 | **推荐** | 备选 | 不用于视频 |

**选定原因**：ADB 推流是 scrcpy 验证过的成熟路径（USB 2.0 即可承载 720p@30fps ≈ 8Mbps），
且手机端摄像头不被独占，可同时完成本地预览与 Overlay 渲染，完美契合需求。

### 3.2 双向隧道设计

```mermaid
graph LR
    subgraph PC
        P1["本地 :27183 连接点"]
        P2["本地 :5100 服务端"]
    end
    subgraph 手机
        D1["LocalServerSocket :27183"]
        D2["连接 127.0.0.1:5100"]
    end
    P1 -- "adb forward tcp:27183 tcp:27183" --> D1
    D2 -- "adb reverse tcp:5100 tcp:5100" --> P2
```

- **上行（视频）**：手机 `LocalServerSocket` 监听 → PC 执行 `adb forward` 后连接，H.264 流单向流动
- **下行（关键点）**：PC `keypoint_server` 监听 127.0.0.1:5100 → 手机执行 `adb reverse` 后连接，
  PC 每帧推送一条 JSON 行
- 多设备时通过 `adb -s <serial>` 指定

### 3.3 推流协议（自研，仅借鉴 scrcpy 协议设计思路）

> 自研实现，不引用 scrcpy-server 代码，避免 GPL 传染，保持项目许可证干净。

```
连接建立后手机先发送：
  [1B 协议版本] [4B 宽] [4B 高] [4B 编码名长] [编码名 utf-8]
  [4B 长度][SPS+PPS 合并包]          ← MediaCodec BUFFER_FLAG_CODEC_CONFIG
之后每帧：
  [4B PTS(微秒)] [4B NAL长度] [NAL数据]   ← Annex-B 格式
```

**编码参数（低延迟优化）**：
- `video/avc`，720×1280 或 640×480，`COLOR_FormatSurface` 直通
- 码率 6-8Mbps，帧率 30fps，`KEY_I_FRAME_INTERVAL=1`
- `KEY_LOW_LATENCY=1`（API 30+），Baseline Profile 关闭 B 帧避免解码乱序

### 3.4 解码策略（PC）

- 首选 **PyAV**：`av.open(socket.makefile('rb'), format='h264')` 直接解 Annex-B，逐帧
  `frame.to_ndarray()` 得 BGR
- 兜底：`ffmpeg -i pipe:0 -f rawvideo -pix_fmt bgr24 pipe:1` 子进程管道
- 落帧策略：解码线程只保留最新帧供推理线程读取（`queue(maxsize=1)` 覆盖式），避免队列堆积
  导致延迟放大

---

## 4. 手部识别模型选型

| 方案 | 关键点 | 手势分类 | 维护度 | 许可 | 结论 |
|---|---|---|---|---|---|
| **MediaPipe GestureRecognizer**（选定） | 21 点 | 7 种预定义 | Google 官方 | Apache 2.0 | **推荐** |
| MediaPipe Hands（仅手部关键点） | 21 点 | 需自研几何判定 | Google 官方 | Apache 2.0 | 需自定义手势时的降级路径 |
| 自定义 CNN 模型 | 自定 | 自定 | 需训练数据+标注 | 自定 | 成本高，初期不采用 |

**选定理由**：与文档技术栈一致；PC 端 Python Task API 开箱即用，输出 `landmarks`（归一化
21 点）+ `gestures`（类别+置信度）+ `handedness`，满足 21 点骨骼回传与手势映射双重需求。

**性能预算**：CPU 推理 20-30ms/帧；必要时启用 GPU delegate 或降至 480p 输入压到 <15ms。
与视频解码、渲染并行管线，端到端目标 <80ms（USB 链路）。

---

## 5. 坐标映射算法（含屏幕比例适配）

### 5.1 控制点选取
- 默认取 **食指指尖（landmark 8）** 为光标控制点（与文档一致）；配置化可改为手腕（0 号）等

### 5.2 屏幕比例适配（aspect-fit）
```
k = min(W_screen / W_frame, H_screen / H_frame)
偏移 offset_x = (W_screen - W_frame·k) / 2
映射: P_screen.x = (x·W_frame·k) + offset_x
      P_screen.y = (y·H_frame·k) + offset_y
```
保证画面等比铺满屏幕、不畸变，圆环在屏幕上始终为正圆。提供「非等比拉伸」备选开关。

### 5.3 两种映射模式（核心需求）
- **绝对模式**（默认，文档逻辑）：归一化坐标直接映射到屏幕——手到画面边缘，光标到屏幕边缘
- **相对/增量模式**（需求"手移动多少，圆环同比例移动多少"）：
  ```
  ΔP = Δhand_norm × gain × k      (gain 默认 2.0，可调)
  P_cur = clamp(P_prev + ΔP, 屏幕范围)
  ```
  光标按物理位移比例滑动，适合"推圆环在桌面上滑"的直觉操控感

### 5.4 平滑与死区（继承文档）
- EMA 平滑 α=0.6；死区阈值 0.5%（滤手部自然抖动）
- 手持手机场景建议将死区提至 1%，并在相对模式下对 Δ 增加最小步长门槛

### 5.5 镜像与旋转校正
- 前置摄像头需镜像处理；`ImageReader` 输出按传感器方向旋转至竖屏坐标，否则 x 轴反向导致
  光标左右颠倒。此点列入验证清单

---

## 6. 鼠标事件注入方式（Windows API）

| 操作 | 实现 | 说明 |
|---|---|---|
| 移动 | `mouse.position = (x, y)` | pynput 底层 `SetCursorPos` |
| 单击 | `mouse.click(Button.left)` | 按下+释放 |
| 双击 | `mouse.click(Button.left, 2)` | |
| 右键 | `mouse.click(Button.right)` | |
| 拖拽 | `press → move… → release` | 三步协议 |
| 滚动 | `mouse.scroll(0, dy)` | 食指 Y 位移映射 |

- 首选 pynput（沿用文档）；备选 `ctypes` 直调 `user32.SendInput` 以去依赖
- **检测风险边界**（引用调研文档结论）：SendInput 事件带 `LLMHF_INJECTED` 标志，普通应用/
  办公/演示不受影响；**勿用于反作弊游戏**。项目定位为辅助输入工具而非反检测工具

---

## 7. 手势识别与状态机

### 7.1 手势→动作表（沿用文档 §7，PC 端判定）

| 手势 | 检测方式 | 鼠标动作 | 触发条件 | 持续行为 |
|---|---|---|---|---|
| ☝️ 仅食指伸直 | `Pointing_Up` | 移动光标 | 食指 TIP 实时映射 | 持续 move |
| 🤏 拇指+食指捏合 | 两指 TIP 距离 < 阈值 | 左键单击 | 捏合瞬间（状态跃迁） | 触发一次 |
| 🤏 持续捏合移动 | 捏合 + 持续 > 300ms | 拖拽 | 持续捏合中 | drag_move |
| ✌️ 食指+中指伸直并拢 | `Victory` + 距离判定 | 右键单击 | 两指并拢瞬间 | 触发一次 |
| 🖐️ 五指张开 | `Open_Palm` | 忽略 | 任意 | 不发送指令 |
| ✊ 握拳 | `Closed_Fist` | 双击 | 握拳瞬间 | 触发一次 |
| ⬆️⬇️ 食指垂直移动 | 食指 TIP Y 变化 | 滚动 | Y 变化量 ≥ 阈值 | 持续 scroll |

### 7.2 容错机制（防误触）
- **连续帧确认**：手势须连续 N=3 帧满足才算生效（瞬时事件）
- **阈值滞回**：捏合进入阈值 < 退出阈值（如进入 0.08，退出 0.12，归一化距离），避免临界抖动反复触发
- **超时复位**：手势保持超时（如 5s）自动回 IDLE，防卡死
- **置信度门槛**：分类置信度 ≥ 0.6 才采纳；低于阈值按"无手势"处理

### 7.3 状态机

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> POINTING: 食指伸直(连续3帧)
    POINTING --> IDLE: 收回/超时
    IDLE --> PINCHING: 两指距离<进入阈值
    PINCHING --> CLICK: 捏合瞬间(仅1次)
    CLICK --> PINCHING
    PINCHING --> DRAGGING: 持续>300ms
    DRAGGING --> PINCHING: 仍在捏合
    PINCHING --> IDLE: 松开(>退出阈值)
    IDLE --> RIGHT_CLICK: Victory并拢(连续3帧)
    RIGHT_CLICK --> IDLE
    IDLE --> DOUBLE: Closed_Fist(连续3帧)
    DOUBLE --> IDLE
    IDLE --> SCROLLING: 食指Y位移≥阈值
    SCROLLING --> IDLE: 位移恢复
```

### 7.4 自定义手势映射
`config/gesture_map.json`：
```json
{
  "gestures": [
    {"name": "Pointing_Up", "action": "move",        "enabled": true, "params": {"mode": "absolute"}},
    {"name": "pinch",       "action": "click",        "enabled": true, "params": {"button": "left", "enter": 0.08, "exit": 0.12}},
    {"name": "Closed_Fist", "action": "double_click", "enabled": true}
  ],
  "smoothing_alpha": 0.6,
  "dead_zone": 0.01,
  "rel_gain": 2.0
}
```
运行时热加载，无需重编译。

---

## 8. 拖尾渲染方案（PyQt5 透明置顶窗口）

### 8.1 窗口类型
- `Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput` +
  `setAttribute(WA_TranslucentBackground)`
- `WindowTransparentForInput` 保证鼠标事件穿透（点击不挡桌面操作）
- 覆盖整个虚拟桌面（`QApplication.desktop().screenGeometry()` 合并）

### 8.2 圆环光标
- 按 §5 坐标每帧更新；绘制同心圆环，半径 20-40px 可调
- **涟漪**：缓存的若干历史环位以指数扩散半径 + 衰减 alpha 重绘，形成"推动圆环带涟漪滑动"效果

### 8.3 注视轨迹拖尾（Gaze Trail）算法
```
维护时间戳点位队列 trail[]，长度按消散时间 T 折算
每帧(60fps QTimer)：
  trail.push((pos, t_now))
  清理 t_now - t > T 的旧点
  以时间为相位沿路径绘制多段线：
    片段透明度  = base_alpha × (1 - age/T)^2      # 非线性衰减
    片段线宽    = base_width × (1 - age/T)        # 渐细
    片段颜色    = 起始色 → 末端色 插值(HSV 渐变)
  附加：沿路径的移动"光脉冲"（相位 = t×速度），营造流动质感
```
- **参数化**（`config/overlay.json`）：`trail_color`（起始 RGB）、`trail_width`、`decay_time`
  （0.3-1.0s）、`ripple`（涟漪开关）、`pulse_speed`。运行时热更新
- 渲染线程与推理线程解耦：QTimer 只管读最新光标坐标绘制，不阻塞推理

### 8.4 附加调试窗口（可选）
独立 PyQt 窗口显示解码视频 + 21 点骨架 + 手势标签，便于标定与演示（可关闭）。

---

## 9. 手机端 UI 与电脑端叠加层设计

### 9.1 手机 App（推流 + 预览 + Overlay）

```
┌──────────────────────────────┐
│ 📹 预览区(SurfaceView+骨骼)   │  ← Overlay 实时绘制 21 点连线
│      连接状态 ●绿/●红         │
├──────────────────────────────┤
│ 推流参数: 720p | 30fps | 8M   │
│ Overlay 显示开关 [✅]          │
│ 镜像开关        [✅]          │
│ [▶ 开始推流]  [⏹ 停止]        │
├──────────────────────────────┤
│ 状态: 延迟 32ms | FPS 30      │  ← 由 PC 心跳回传
└──────────────────────────────┘
```

- Camera2 双输出（`SurfaceTexture` 预览 + `MediaCodec input Surface` 编码），零额外拷贝
- Overlay 用 `SkeletonOverlayView`（自定义 View，`onDraw` 按 PC 回传的 21 点连线段）叠加在预览上

### 9.2 PC 端叠加层
- 主叠层：圆环 + 注视轨迹拖尾（§8），始终置顶、鼠标透传
- 调试叠层（可选）：推理视频 + 骨架 + 帧率/延迟 HUD

### 9.3 状态同步
- PC 每 1s 通过下行通道回传心跳 JSON：`{"type":"heartbeat","delay_ms":32,"fps":30}`，手机端展示
- 断连处理：手机端指数退避重连（继承文档 §8.3）；PC 端超时 3s 判定离线，自动隐藏叠层

---

## 10. 分阶段开发计划

```mermaid
gantt
    title GestureMouse 开发计划（PC 端推理 + ADB 推流版）
    dateFormat YYYY-MM-DD
    axisFormat %m-%d
    section 阶段0 最小闭环验证
    跑通最小闭环(推流→解码→推理→移动+圆环) :2026-08-03, 1d
    ADB forward/reverse 连通验证 :2026-08-03, 2d
    MediaPipe PC 21点识别验证 :2026-08-03, 2d
    section 阶段1 视频链路
    手机 Camera2+MediaCodec 推流 :2026-08-05, 4d
    PC PyAV 解码管线 :2026-08-06, 4d
    阶段1验收:帧率/延迟达标 :milestone, 2026-08-10
    section 阶段2 推理与映射
    MediaPipe 接入+关键点回传 :2026-08-11, 4d
    坐标映射+平滑+死区+比例适配 :2026-08-12, 4d
    手机 Overlay 骨骼渲染 :2026-08-13, 4d
    section 阶段3 鼠标与状态机
    鼠标注入(移动/点击/拖拽/滚动) :2026-08-17, 3d
    手势状态机+容错机制 :2026-08-18, 4d
    自定义映射 JSON 配置 :2026-08-20, 2d
    section 阶段4 拖尾渲染
    圆环+涟漪+注视轨迹拖尾 :2026-08-24, 4d
    拖尾参数化与调试窗口 :2026-08-26, 3d
    section 阶段5 联调与交付
    端到端联调+延迟优化 :2026-08-28, 4d
    性能/温度/断连优化 :2026-08-30, 3d
    部署文档+使用手册+开源整理 :2026-09-01, 2d
```

**每阶段验收标准**：
- **阶段0**：最小闭环 1 天内跑通（手机推流 → PC 解码 → MediaPipe → 鼠标移动 + 圆环渲染）；
  ADB 双向隧道数据往返 <5ms；PC 端摄像头帧识别 21 点成功；透明窗口透传点击正常
- **阶段1**：手机推流 30fps，PC 解码端到端视频延迟 ≤50ms，画面无花屏
- **阶段2**：关键点回传后手机 Overlay 实时跟手；光标移动方向正确（含镜像校正）
- **阶段3**：7 种手势映射全部可用，误触率 <5%（连续操作 100 次统计）
- **阶段4**：拖尾流动、消散、参数调整实时生效；圆环平滑跟手无跳变
- **阶段5**：端到端延迟 ≤80ms；**断网状态下全链路可用**；连续运行 30 分钟手机温度 ≤45°C；
  文档与开源物料齐备

---

## 11. 关键技术风险与验证方法

### 11.1 风险矩阵

| 风险项 | 概率 | 影响 | 缓解措施 |
|---|---|---|---|
| H.264 流解码花屏（SPS/PPS/关键帧丢失） | 中 | 高 | 断流后重建连接；编码端每 1s 插 I 帧；解码端容忍丢帧 |
| MediaCodec 各机型延迟/参数差异 | 中 | 中 | 参数降级（降分辨率/码率）；Baseline profile 兜底 |
| MediaPipe PC 推理延迟超预算 | 中 | 中 | GPU delegate / 输入降 480p；流水线并行 |
| PyQt5 透明窗口性能/兼容 | 中 | 中 | 分层窗口 + 局部 update；低端机降帧渲染 |
| 前置摄像头镜像/旋转导致方向错乱 | 高 | 高 | 固定测试矩阵（常见机型逐项验证）；参数化旋向 |
| 手机过热降频 | 中 | 中 | 温控降帧/降码率；提示散热 |
| adb 多设备/端口冲突 | 低 | 中 | 指定 serial；端口可配 |
| 反作弊检测（LLMHF_INJECTED） | 低 | 高 | 项目定位辅助输入，禁用游戏场景 |

### 11.2 验证方法

| 指标 | 目标 | 方法 |
|---|---|---|
| 视频链路延迟 | ≤50ms | 手机端注入毫秒时间戳，PC 解码端差值统计 |
| 端到端延迟 | ≤80ms | 手机端高精度时间戳 + PC 侧流水线打点汇总 |
| 稳定帧率 | ≥30fps 连续 30min | 手机/PC 双端 FPS 日志 |
| 光标精度 | 网格标定误差 <2% 屏宽 | 打印棋盘格标定图，逐格验证映射 |
| 手势误触率 | <5% | 100 次循环操作统计 |
| 拖尾视觉 | 自然流动、无断点 | 主观验收 + 慢动作录像复核 |
| 温度 | ≤45°C@30min | 手机温度监控 |
| 纯本地验证 | 断网可用 | 断开网络全链路操作验证 |

---

## 12. 许可证与开源策略

### 12.1 依赖许可汇总

| 依赖 | 版本 | 用途 | 许可 |
|---|---|---|---|
| MediaPipe Tasks Vision | 0.10.x | 手势识别 | Apache 2.0 |
| PyAV（FFmpeg 绑定） | 13.x | 视频解码 | LGPL-2.1 |
| PyQt5 | 5.15.x | 拖尾渲染 | GPL-3.0 |
| pynput | 1.7+ | 鼠标控制 | LGPL-3.0 |
| Camera2 / MediaCodec / Kotlin | SDK | 推流与 UI | Apache 2.0 |

> 说明：本项目为开源项目，PyQt5 的 GPL-3.0 许可与项目开源无冲突；若未来希望依赖更宽松，
> 可平替为 API 兼容的 **PySide6（LGPL）**。

### 12.2 项目开源策略

- **项目许可证**：建议 **MIT**（或 Apache 2.0），与现有 GitHub 项目形成差异化，填补
  "分布式手势控制"开源生态空白
- **推流协议自研**：仅借鉴 scrcpy 协议设计思路，不引用其代码，避免 GPL 传染，保持
  项目许可证干净
- **开源交付物**（阶段 5 产出）：
  - 仓库结构：`android-app/`、`pc/`、`config/`、`docs/`
  - `README.md`：快速部署（电脑端 5 分钟 + 手机端编译指引）
  - `requirements.txt`：依赖清单
  - 使用手册 + 常见问题（继承附录 A 排查清单）
  - `LICENSE`

---

## 13. 技术栈清单

| 端 | 组件 | 版本 | 许可 |
|---|---|---|---|
| Android | Kotlin / Camera2 / MediaCodec | minSdk 26, target 34 | Apache 2.0 |
| Android | Jetpack Compose / LocalServerSocket | 随 Android Studio | Apache 2.0 |
| PC | Python | 3.8-3.12 | PSF |
| PC | mediapipe（Tasks） | 0.10.x | Apache 2.0 |
| PC | PyAV | 13.x | LGPL-2.1 |
| PC | PyQt5 | 5.15.x | GPL-3.0 |
| PC | pynput | 1.7+ | LGPL-3.0 |

---

%% 版本历史 %%
%%
 v1.0 - 初始版本：基于两份调研文档 + 选型确认（PC 端推理 / ADB 推流 / PyQt5 拖尾渲染），
       定位为纯本地、非商业、可开源的技术可行性探索（POC demo）
%%
