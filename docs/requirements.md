---
title: GestureMouse 手势控制电脑鼠标 — 完整需求规格说明书
date: 2026-08-01
tags:
  - project
  - requirement
  - local-deployment
aliases:
  - GestureMouse PRD
  - 手势鼠标需求
status: draft
version: 2.0
---

# GestureMouse 手势控制电脑鼠标 · 完整需求规格说明书

## 0. 文档说明

<grid cols="2">
<column>

### 📖 如何阅读本文

- **想了解"这是什么"** → 阅读 §1 项目概述
- **想知道"怎么连接"** → 阅读 §3 连接方式详解
- **想了解"技术原理"** → 阅读 §4~§6 技术架构与检测机制
- **想知道"能做什么手势"** → 阅读 §7 手势映射表
- **想快速上手** → 阅读附录 A 快速部署指南

</column>
<column>

### 🗺️ 文档结构

本文档共分为以下部分：

1. 项目概述 — 是什么、解决什么问题
2. 系统架构 — 整体设计图
3. 连接方式详解 — WiFi/USB/蓝牙三种连接的完整说明
4. 手势检测原理 — MediaPipe 工作机制
5. 数据通信协议 — JSON 行协议规范
6. 手势映射与滤波 — 从识别结果到鼠标指令
7. 手势定义表 — 7 种手势对照表
8. 非功能需求 — 性能、兼容、可靠、安全
9. 技术栈与许可 — 所有依赖清单
10. UI 设计 — 界面布局与交互
11. 项目里程碑 — 分阶段交付计划

</column>
</grid>

---

## 1. 项目概述

### 1.1 一句话介绍

> **GestureMouse** 是一个让你用安卓手机的**前置摄像头**识别手势，通过网络远程控制电脑鼠标的**零付费、全开源**方案。

### 1.2 通俗解释版 🎯

想象一下：

- 你站在电脑前，**不碰鼠标**
- 伸出**食指** → 电脑上的光标跟着你的手指移动
- 用**拇指和食指捏合** → 相当于点击鼠标左键
- 伸出**食指和中指** → 相当于点击鼠标右键
- **五指握拳** → 相当于双击
- **食指上下移动** → 滚动页面

手机放在电脑旁边或用支架固定，摄像头对准你，就像一个「虚拟鼠标」。

### 1.3 专业解释版 🔬

GestureMouse 采用**端侧推理 + 边缘计算**架构：

1. **手机端**：基于 MediaPipe Tasks Vision 的 Gesture Recognizer Task，在 Android GPU（Adreno/Mali）上本地执行实时手势推理，输出 21 个手部关键点的三维坐标 + 7 种预定义手势分类结果。
2. **网络传输**：通过 TCP Socket（端口 9999）以 JSON 行协议传输归一化坐标和指令类型，采用 Channel.CONFLATED 背压策略避免指令堆积。
3. **电脑端**：Python Socket Server 解析 JSON 行，调用 pynput 库的 Controller API 执行鼠标移动/点击/滚动/拖拽操作。

端到端延迟由以下环节构成：
```
手机采集(5ms) → MediaPipe推理(15ms) → 映射处理(1ms) → 网络传输(2-5ms) → pynput执行(1ms)
总计: ≈ 24-32ms (局域网 WiFi)
```

### 1.4 与竞品对比

| 特性 | GestureMouse (本项目) | DroidCam | NeuralSync | 传统 USB 鼠标 |
|------|:----:|:----:|:----:|:----:|
| **费用** | 永久免费 | 付费订阅 | 付费订阅 | 一次性硬件 |
| **识别位置** | 手机本地 | 电脑端 | 云端 | 硬件级 |
| **网络依赖** | 局域网即可 | 需联网 | 需联网 | 无 |
| **手势自定义** | ✅ 任意 | ❌ 固定 | ❌ 有限 | N/A |
| **延迟** | ~30ms | ~80ms | ~100ms+ | <1ms |
| **需手机App** | ✅ 自己编译 | ✅ | ✅ | ❌ |
| **需Root** | ❌ | ❌ | ❌ | ❌ |

---

## 2. 系统架构

### 2.1 总体架构图

```mermaid
graph TB
    subgraph "📱 Android 手机 (vivo)"
        direction LR
        A1["🎥 前置摄像头<br/>CameraX API"] -- "YUV帧" --> A2
        A2["🤖 MediaPipe GPU 推理<br/>Gesture Recognizer"] -- "21关键点<br/>+ 手势分类" --> A3
        A3["🎯 GestureMapper<br/>坐标映射 + 平滑滤波<br/>+ 状态机"] -- "JSON指令" --> A4
        A4["📡 SocketClient<br/>TCP 发送"]
    end

    subgraph "💻 Windows / macOS / Linux 电脑"
        direction LR
        B1["📥 Python Socket Server<br/>监听 :9999"] -- "解析JSON" --> B2
        B2["🖱️ pynput<br/>鼠标控制"]
    end

    A4 -- "TCP Socket<br/>JSON 行协议" --> B1

    style A1 fill:#4CAF50,stroke:#2E7D32,color:#fff
    style A2 fill:#2196F3,stroke:#1565C0,color:#fff
    style A3 fill:#FF9800,stroke:#E65100,color:#fff
    style A4 fill:#9C27B0,stroke:#6A1B9A,color:#fff
    style B1 fill:#2196F3,stroke:#1565C0,color:#fff
    style B2 fill:#4CAF50,stroke:#2E7D32,color:#fff
```

### 2.2 数据流时序图

```mermaid
sequenceDiagram
    participant Cam as 前置摄像头
    participant MP as MediaPipe
    participant Mapper as GestureMapper
    participant Socket as SocketClient
    participant Net as TCP 网络
    participant Server as PC Server
    participant Mouse as pynput

    loop 每一帧 (~33ms @ 30fps)
        Cam->>MP: ImageProxy (YUV_420_888)
        MP->>MP: GPU 推理 (15ms)
        MP-->>Mapper: 21关键点 + 手势分类
        Mapper->>Mapper: 坐标归一化 + EMA平滑
        Mapper->>Mapper: 死区检测 + 状态机
        alt 手势有效
            Mapper-->>Socket: JSON 指令行
            Socket->>Net: TCP 发送
            Net->>Server: 接收 (2-5ms 局域网)
            Server->>Server: JSON 解析
            Server->>Mouse: pynput 调用
            Mouse->>Mouse: 执行鼠标操作 (1ms)
        else 手势无效
            Mapper->>Mapper: 丢弃/忽略
        end
    end
```

### 2.3 模块依赖关系图

```mermaid
graph TD
    subgraph AndroidApp ["Android App"]
        MainActivity["MainActivity.kt<br/>UI + CameraX绑定"]
        GestureHelper["GestureHelper.kt<br/>MediaPipe封装"]
        GestureMapper["GestureMapper.kt<br/>映射+滤波+状态机"]
        SocketClient["SocketClient.kt<br/>TCP客户端"]
    end

    subgraph PCServer ["PC Server"]
        ServerPy["server.py<br/>Socket+pynput"]
    end

    MainActivity -->|创建/调用| GestureHelper
    MainActivity -->|创建/调用| GestureMapper
    MainActivity -->|创建/调用| SocketClient
    GestureMapper -->|读取结果| GestureHelper
    GestureMapper -->|发送指令| SocketClient
    SocketClient -- "JSON行" -->|"TCP发送"| ServerPy

    style MainActivity fill:#FF5722,color:#fff
    style GestureHelper fill:#2196F3,color:#fff
    style GestureMapper fill:#FF9800,color:#fff
    style SocketClient fill:#9C27B0,color:#fff
    style ServerPy fill:#4CAF50,color:#fff
```

### 2.4 端到端延迟分解

```mermaid
pie title "总延迟 ≈ 30ms (WiFi 局域网)"
    "摄像头采集" : 5
    "MediaPipe 推理" : 15
    "映射+滤波" : 1
    "网络传输" : 5
    "pynput 执行" : 1
    "系统调度开销" : 3
```

<callout emoji="💡" background-color="light-blue">
**解读**：MediaPipe GPU 推理占了总延迟的一半左右，这也是为什么选择 GPU Delegate 的原因。在 Adreno 500+ 及更高版本的 vivo 手机上，推理时间可进一步压缩到 10ms 以内。
</callout>

---

## 3. 连接方式详解

> [!important] 本章详细说明三种连接方式的**完整操作步骤、技术原理、优缺点对比**。推荐顺序：WiFi > USB 共享网络 > 蓝牙（仅限兜底）

### 3.1 三种连接方式对比

| 维度 | ① WiFi 局域网 | ② USB 共享网络 | ③ 蓝牙 RFCOMM |
|------|:---:|:---:|:---:|
| **延迟** | 30-50ms | 5-10ms | 80-150ms |
| **稳定性** | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ |
| **操作复杂度** | 简单 | 中等 | 复杂 |
| **需硬件** | 路由器 | USB 数据线 | 蓝牙模组 |
| **手机自由度** | 高（5-10米） | 低（受线长限制） | 中（3-5米） |
| **是否推荐** | ✅ 首选 | ✅ 备选 | ⚠️ 兜底 |

### 3.2 方式一：WiFi 局域网连接（推荐）

#### 原理

手机和电脑连接到**同一个 WiFi 路由器**，手机通过该路由器的局域网 IP（如 `192.168.x.x`）访问电脑上的 Socket 服务器。

#### 操作步骤

```mermaid
flowchart LR
    A["📱 手机<br/>连入家里/办公室 WiFi"] --> B["💻 电脑<br/>连入同一 WiFi"]
    B --> C["💻 启动 PC Server<br/>显示电脑IP"]
    C --> D["📱 打开手机App<br/>填入电脑IP:9999"]
    D --> E["📱 点击连接<br/>发送 TCP SYN"]
    E --> F["💻 收到连接<br/>握手成功"]
    F --> G["✅ 就绪<br/>开始手势控制"]
```

#### 详细步骤

**第 1 步：确认手机和电脑在同一 WiFi**
- 手机：设置 → WLAN → 查看已连接的 WiFi 名称
- 电脑：右下角网络图标 → 查看已连接的 WiFi
- ⚠️ **注意**：不要连接「访客 WiFi」或「隔离 WiFi」，这些通常禁止设备间通信

**第 2 步：启动电脑端服务器**

```bash
cd pc-server
pip install -r requirements.txt
python server.py
```

启动后终端会显示：

```
============================================================
  GestureMouse PC Server 已启动
  监听地址: 0.0.0.0:9999
  请在手机App中填入电脑IP: 192.168.1.100:9999
  屏幕分辨率: (1920, 1080)
============================================================
```

记下这里显示的 **IP 地址**（如 `192.168.1.100`）和 **端口**（`9999`）。

**第 3 步：手机 App 连接**
- 打开 GestureMouse App
- 在「电脑 IP」输入框填入 `192.168.1.100`
- 在「端口」输入框填入 `9999`
- 点击「🔗 连接」按钮
- 状态指示灯变为 🟢 绿色 = 连接成功

#### 如果连接失败？

<grid cols="2">
<column>

**问题排查清单**

1. ✅ 手机和电脑在同一 WiFi？
2. ✅ 电脑防火墙是否放行了 Python？
3. ✅ 端口 9999 是否被占用？
4. ✅ 手机 IP 和电脑 IP 是否在同一网段？
   - 电脑 `cmd → ipconfig → IPv4 地址`
   - 手机 `设置 → WLAN → 点击已连接网络 → IP 地址`

</column>
<column>

**Windows 防火墙放行方法**

```powershell
# 方法1：控制面板
# Win+R → wf.msc → 入站规则 → 新建规则 → 端口 → TCP 9999

# 方法2：命令行
netsh advfirewall firewall add rule name="GestureMouse" dir=in action=allow protocol=TCP localport=9999
```

</column>
</grid>

### 3.3 方式二：USB 共享网络（备选）

#### 原理

通过 USB 数据线将手机连接到电脑，手机通过 USB 共享网络（Android Tethering）与电脑建立点对点网络连接，**不依赖任何 WiFi 路由器**。

```mermaid
flowchart TB
    subgraph "📱 手机"
        A["USB Tethering<br/>手机做网关<br/>192.168.42.x"]
    end
    subgraph "💻 电脑"
        B["USB 以太网接口<br/>192.168.42.y"]
    end
    A <-->|"USB 数据线"| B
    A -- "TCP Socket" --> B
```

#### 操作步骤

**第 1 步：USB 连接**
- 用 USB 数据线连接手机和电脑（建议用原装线，确保支持数据传输）
- 手机弹出「USB 连接方式」选择 → 选择「USB 共享网络」或「RNDIS」模式
- 电脑会检测到一个新的「以太网」网络接口

**第 2 步：确认网络**
- 手机：设置 → 网络 → 更多 → 网络共享 → 开启「USB 共享网络」
- 电脑：`cmd → ipconfig`，找到新增的 USB 以太网接口的 IP（通常是 `192.168.42.xxx`）

**第 3 步：启动服务器并连接**
- 在电脑上运行 `python server.py`，使用新接口的 IP
- 手机 App 填入这个新 IP 和 `9999` 端口

#### 优缺点

<callout emoji="✅" background-color="light-green">
**优点**
- 延迟极低（5-10ms），因为是有线连接
- 不受 WiFi 干扰，连接最稳定
- 不需要 WiFi 路由器
</callout>

<callout emoji="⚠️" background-color="light-yellow">
**缺点**
- 手机活动范围受 USB 线长限制（通常 1-2 米）
- 某些电脑/手机组合可能不兼容 RNDIS 驱动
- vivo 部分机型的 USB 共享网络路径可能不同
</callout>

### 3.4 方式三：蓝牙 RFCOMM 连接（兜底方案）

#### 原理

利用 Android 的 Bluetooth Socket API（RFCOMM 协议）建立手机与电脑之间的**虚拟串口连接**，将原本走 TCP 的数据流通过蓝牙通道传输。

```mermaid
flowchart TB
    subgraph "📱 手机"
        A["BluetoothSocket<br/>RFCOMM Channel<br/>UUID: 00001101-0000-1000-8000-00805F9B34FB"]
    end
    subgraph "💻 电脑"
        B["Python<br/>PyBluez / Win32 Bluetooth<br/>监听 RFCOMM"]
    end
    A <-->|"蓝牙 RFCOMM<br/>虚拟串口"| B
    A -- "JSON 行数据" --> B
```

#### 操作步骤

**第 1 步：配对蓝牙设备**
- 手机：设置 → 蓝牙 → 开启 → 配对电脑
- 电脑：系统托盘 → 蓝牙图标 → 添加设备 → 配对手机
- ⚠️ **必须先配对**，否则 RFCOMM 连接会被拒绝

**第 2 步：电脑端蓝牙服务器**
```bash
# Windows 需要额外安装 PyBluez
pip install pybluez

# 蓝牙版本的服务器（替换 server.py 中的 socket 部分）
# 使用 bluetooth.BluetoothSocket 替代 socket.socket
```

**第 3 步：手机 App 连接**
- 在 App 选择「蓝牙模式」而非「TCP 模式」
- 选择已配对的电脑蓝牙设备
- 建立 RFCOMM Socket 连接

#### 优缺点

<callout emoji="✅" background-color="light-green">
**优点**
- 不需要 WiFi，也不需要 USB 线
- 手机自由度较高（3-5 米）
</callout>

<callout emoji="⚠️" background-color="light-yellow">
**缺点**
- 延迟最高（80-150ms），且不稳定
- 配置最复杂（UUID 配对、蓝牙权限）
- Windows/macOS/Linux 的蓝牙 API 差异很大
- **仅作为 WiFi 不可用时的兜底方案**
</callout>

### 3.5 连接方式决策树

```mermaid
flowchart TD
    Start{开始} --> A{有WiFi吗？}
    A -->|有| B{手机在WiFi范围内？}
    A -->|无| C{有USB线吗？}
    B -->|是| D["✅ 方式一：WiFi 局域网"]
    B -->|否| C
    C -->|有| E{手机支持USB共享网络？}
    C -->|无| F{有蓝牙吗？}
    E -->|是| G["✅ 方式二：USB 共享网络"]
    E -->|否| F
    F -->|是| H["⚠️ 方式三：蓝牙 RFCOMM"]
    F -->|无| I["❌ 请先准备网络环境"]
    
    style D fill:#4CAF50,color:#fff
    style G fill:#4CAF50,color:#fff
    style H fill:#FF9800,color:#fff
    style I fill:#F44336,color:#fff
```

---

## 4. 手势检测原理

### 4.1 MediaPipe 工作机制（通俗解释版）🎯

把 MediaPipe 想象成一个**超级快的「看手大师」**：

1. **摄像头每秒拍 30 张手的照片**（30 FPS）
2. **MediaPipe 把每张照片拆成「骨架」**：它能在你的手上找到 **21 个固定的小点点**（叫「关键点」），比如指尖、关节、手腕
3. **每个小点点都有坐标**：比如食指指尖在画面的什么位置
4. **根据小点点的位置关系**，MediaPipe 判断你比的是什么手势（比如食指伸直+其他握拳 = 「指向」手势）

```
你比了一个「✌️耶」
     🖐️
    ┃  ┃     ← MediaPipe 在这里找到了 21 个关键点
    ┃  ┃     ← 它发现：食指伸直、中指伸直、其他弯曲
    ┃  ┃     ← 输出：手势 = "Victory"，21 个关键点坐标
    🤚🤚      ← 手腕的关键点
```

### 4.2 MediaPipe 工作机制（专业解释版）🔬

#### 两阶段检测架构

```mermaid
flowchart LR
    subgraph "第一阶段：手掌检测器"
        A1["输入图像<br/>640×480 RGB"] --> A2["轻量 CNN<br/>Palm Detector<br/>(约 0.5MB)"]
        A2 --> A3["手掌边界框<br/>含方向"]
    end
    
    subgraph "第二阶段：关键点回归器"
        B1["裁剪+放大<br/>手掌区域"] --> B2["精细 CNN<br/>Landmark Model<br/>(约 1.2MB)"]
        B2 --> B3["21 × 3D 坐标<br/>(x, y, z)"]
    end
    
    A3 --> B1
```

#### 21 个手部关键点定义

```mermaid
graph LR
    subgraph "手部关键点编号"
        direction TB
        Wrist[0: 手腕]
        Thumb[1-4: 拇指<br/>CMC/MCP/IP/TIP]
        Index[5-8: 食指<br/>MCP/PIP/DIP/TIP]
        Middle[9-12: 中指]
        Ring[13-16: 无名指]
        Pinky[17-20: 小指]
    end
    
    style Wrist fill:#F44336,color:#fff
    style Thumb fill:#FF9800,color:#fff
    style Index fill:#4CAF50,color:#fff
    style Middle fill:#2196F3,color:#fff
    style Ring fill:#9C27B0,color:#fff
    style Pinky fill:#00BCD4,color:#fff
```

<callout emoji="💡" background-color="light-blue">
**关键点坐标说明**：
- `x`：归一化到 [0.0, 1.0]，0 = 画面左边缘，1 = 画面右边缘
- `y`：归一化到 [0.0, 1.0]，0 = 画面上边缘，1 = 画面下边缘
- `z`：相对于手腕的深度，负值表示指尖靠近摄像头
</callout>

#### 7 种预定义手势

| 编号 | 手势名称 | MediaPipe 标签 | 视觉描述 |
|------|---------|---------------|---------|
| 0 | 握拳 | `Closed_Fist` | 五指全部弯曲 |
| 1 | 张开手掌 | `Open_Palm` | 五指全部伸直展开 |
| 2 | 指点/食指 | `Pointing_Up` | 仅食指伸直向上 |
| 3 | 耶/剪刀 | `Victory` | 食指+中指伸直 |
| 4 | 拇指向上 | `Thumb_Up` | 仅拇指向上伸直 |
| 5 | 拇指向下 | `Thumb_Down` | 仅拇指向下 |
| 6 | 请呼叫我 | `ILoveYou` | 拇指+食指+小指伸直 |

#### GPU 加速机制

```mermaid
flowchart TB
    subgraph "CPU 路径 (慢)"
        A1["CPU 推理<br/>约 30-50ms/帧"]
    end
    
    subgraph "GPU 路径 (快)"
        A2["GPU 推理<br/>Adreno GPU<br/>约 10-15ms/帧"]
    end
    
    Input["MPImage"] --> Decide{"Delegate 选择"}
    Decide -->|"检测到 GPU"| A2
    Decide -->|"无 GPU"| A1
    
    style A1 fill:#F44336,color:#fff
    style A2 fill:#4CAF50,color:#fff
```

MediaPipe 在初始化时会自动检测设备是否支持 GPU Delegate（通过 OpenCL）。vivo 手机通常搭载 Adreno 500+ GPU，完全支持。

---

## 5. 数据通信协议

### 5.1 传输层规范

| 属性 | 值 | 说明 |
|------|-----|------|
| 协议 | TCP | 可靠传输，保证数据有序到达 |
| 默认端口 | 9999 | 可通过命令行参数修改 |
| 编码 | UTF-8 | 跨平台兼容 |
| 消息分隔符 | `\n` (换行) | 每行一条完整指令 |
| 最大消息大小 | 65536 字节 | 单条指令远小于此 |
| 连接数 | 单客户端 | 只处理最后一个连接 |
| 服务端 Backlog | 8 | 同时等待队列长度 |

### 5.2 消息协议概览

```mermaid
graph TD
    subgraph "消息类型"
        direction LR
        M1["📦 move<br/>移动光标"]
        M2["📦 click<br/>单击"]
        M3["📦 right_click<br/>右键"]
        M4["📦 double_click<br/>双击"]
        M5["📦 scroll<br/>滚动"]
        M6["📦 drag_start<br/>拖拽开始"]
        M7["📦 drag_move<br/>拖拽移动"]
        M8["📦 drag_end<br/>拖拽结束"]
    end
    
    All[所有消息都是<br/>单行 JSON + \n] --> M1
    All --> M2
    All --> M3
    All --> M4
    All --> M5
    All --> M6
    All --> M7
    All --> M8
```

### 5.3 消息格式详解

#### 5.3.1 移动光标（高频，Conflated 丢弃策略）

```json
{"type":"move","x":0.452,"y":0.318}
```

| 字段 | 类型 | 范围 | 含义 |
|------|------|------|------|
| `type` | string | 固定 `"move"` | 指令类型标识 |
| `x` | float | [0.0, 1.0] | 归一化 X 坐标，0 = 屏幕最左 |
| `y` | float | [0.0, 1.0] | 归一化 Y 坐标，0 = 屏幕最上 |

#### 5.3.2 左键单击

```json
{"type":"click","button":"left"}
```

| 字段 | 类型 | 含义 |
|------|------|------|
| `type` | string | 固定 `"click"` |
| `button` | string | `"left"` 或 `"right"` |

#### 5.3.3 右键单击

```json
{"type":"right_click"}
```

#### 5.3.4 双击

```json
{"type":"double_click"}
```

#### 5.3.5 滚动

```json
{"type":"scroll","dx":0,"dy":-3}
```

| 字段 | 类型 | 含义 |
|------|------|------|
| `dx` | int | 水平滚动量（通常为 0） |
| `dy` | int | 垂直滚动量，正=向下，负=向上 |

#### 5.3.6 拖拽（三步协议）

```json
// 步骤1：按下左键
{"type":"drag_start"}

// 步骤2：移动（可多条）
{"type":"drag_move","x":0.501,"y":0.403}

// 步骤3：释放左键
{"type":"drag_end"}
```

### 5.4 消息时序（拖拽场景示例）

```mermaid
sequenceDiagram
    participant Phone as Android 手机
    participant Socket as TCP Socket
    participant Server as PC Server
    participant Mouse as pynput

    Note over Phone: 用户开始捏合（拖拽触发）
    Phone->>Socket: {"type":"drag_start"}\n
    Socket->>Server: 传输
    Server->>Mouse: mouse.press(Button.left)
    
    Note over Phone: 手指移动中
    loop 每一帧 (30fps)
        Phone->>Socket: {"type":"drag_move","x":0.45,"y":0.30}\n
        Socket->>Server: 传输
        Server->>Mouse: mouse.position = (864, 324)
    end
    
    Note over Phone: 用户松开（拖拽结束）
    Phone->>Socket: {"type":"drag_end"}\n
    Socket->>Server: 传输
    Server->>Mouse: mouse.release(Button.left)
```

---

## 6. 手势映射与滤波

### 6.1 映射处理流水线

```mermaid
flowchart LR
    A["MediaPipe 输出<br/>21关键点 + 手势"] --> B{坐标归一化}
    B --> C{EMA 平滑滤波}
    C --> D{死区检测}
    D --> E{状态机判定}
    E --> F{指令生成}
    F --> G["Socket 发送"]
    
    style A fill:#2196F3,color:#fff
    style B fill:#FF9800,color:#fff
    style C fill:#FF9800,color:#fff
    style D fill:#FF9800,color:#fff
    style E fill:#FF5722,color:#fff
    style F fill:#4CAF50,color:#fff
    style G fill:#9C27B0,color:#fff
```

### 6.2 平滑滤波算法

#### 指数移动平均 (EMA)

```
公式:
    smoothed(t) = α × raw(t) + (1 - α) × smoothed(t-1)

其中:
    raw(t)     = 当前帧的原始坐标
    smoothed(t-1) = 上一帧的平滑结果
    α (alpha)  = 平滑系数，默认 0.6
                 α → 1: 响应快但抖动多
                 α → 0: 响应慢但非常平滑
```

#### 不同 α 值的效果对比

```mermaid
graph TD
    subgraph "α = 0.3 (非常平滑)"
        A1["响应慢，无抖动"] --> B1["适合精确操作<br/>如绘图"]
    end
    
    subgraph "α = 0.6 (默认)"
        A2["平衡响应与平滑"] --> B2["通用场景推荐"]
    end
    
    subgraph "α = 0.8 (快速响应)"
        A3["响应快，有轻微抖动"] --> B3["适合快速移动<br/>如游戏"]
    end
    
    style B1 fill:#2196F3,color:#fff
    style B2 fill:#4CAF50,color:#fff
    style B3 fill:#FF9800,color:#fff
```

### 6.3 死区（Dead Zone）

```mermaid
flowchart TD
    subgraph "手机摄像头画面 (640×480)"
        subgraph "死区 (中心区域)"
            A["变化 < 0.5%<br/>→ 不移动鼠标"]
        end
        subgraph "有效区域 (外围)"
            B["变化 ≥ 0.5%<br/>→ 正常移动鼠标"]
        end
    end
    
    A --> C["👆 手指在中心<br/>不触发移动"]
    B --> D["👆 手指在外围<br/>正常控制光标"]
```

**死区的作用**：手持手机时，即使保持不动，手也会有微小的自然抖动。死区设置（默认 0.5%）确保只有**有意识的移动**才会控制光标。

### 6.4 手势状态机

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> POINTING: 食指伸直
    POINTING --> IDLE: 食指收回
    IDLE --> PINCHING: 拇指+食指捏合
    PINCHING --> CLICK_TRIGGER: 捏合瞬间<br/>触发单击
    CLICK_TRIGGER --> PINCHING: 继续保持
    PINCHING --> DRAGGING: 持续>300ms
    DRAGGING --> PINCHING: 仍在捏合
    PINCHING --> IDLE: 松开
    IDLE --> RIGHT_CLICK: 食指+中指并拢
    RIGHT_CLICK --> IDLE: 手势结束
    IDLE --> DOUBLE_CLICK: 握拳瞬间
    DOUBLE_CLICK --> IDLE: 手势结束
    IDLE --> SCROLLING: 食指垂直移动
    SCROLLING --> IDLE: 食指收回
    
    note right of CLICK_TRIGGER
        单击为瞬时事件
        只触发一次
    end note
    
    note right of DRAGGING
        拖拽为持续事件
        每帧发送 drag_move
    end note
```

---

## 7. 手势定义对照表

### 7.1 手势→鼠标动作完整映射

| # | 手势 | 检测方式 | 鼠标动作 | 触发条件 | 持续行为 |
|---|------|---------|----------|---------|---------|
| 1 | ☝️ 仅食指伸直 | MediaPipe: `Pointing_Up` | **移动光标** | 食指 TIP 坐标实时映射 | 持续发送 move |
| 2 | 🤏 拇指+食指捏合 | 两指 TIP 距离 < 阈值 | **左键单击** | 捏合瞬间（状态从非捏合→捏合） | 触发一次 |
| 3 | 🤏 持续捏合移动 | 捏合 + 持续 > 300ms | **拖拽** | 持续捏合中 | 发送 drag_move |
| 4 | ✌️ 食指+中指伸直并拢 | MediaPipe: `Victory` + 距离判定 | **右键单击** | 两指并拢瞬间 | 触发一次 |
| 5 | 🖐️ 五指张开 | MediaPipe: `Open_Palm` | **忽略** | 任何持续时间 | 不发送任何指令 |
| 6 | ✊ 握拳 | MediaPipe: `Closed_Fist` | **双击** | 握拳瞬间 | 触发一次 |
| 7 | 食指垂直移动 | 食指 TIP 的 Y 坐标变化 | **滚动** | Y 变化量 ≥ 阈值 | 持续发送 scroll |

### 7.2 手部几何检测图解

```mermaid
graph TD
    subgraph "捏合检测 (手势 #2)"
        direction LR
        I1["食指 TIP (8号点)"] -- "距离 < 阈值" --> I2["拇指 TIP (4号点)"]
        I1 & I2 --> I3["→ 判定为捏合"]
    end
    
    subgraph "食指+中指并拢检测 (手势 #4)"
        direction LR
        R1["食指 TIP (8号点)"] -- "距离 < 阈值" --> R2["中指 TIP (12号点)"]
        R1 & R2 --> R3["→ 判定为并拢"]
    end
    
    subgraph "滚动检测 (手势 #7)"
        direction LR
        S1["食指 TIP Y 坐标变化"] --> S2{"变化量 ≥ 阈值?"}
        S2 -->|"是"| S3["→ 映射为滚动量"]
        S2 -->|"否"| S4["→ 不触发"]
    end
```

---

## 8. 非功能需求

### 8.1 性能指标

| 指标 | 目标值 | 测量方法 |
|------|--------|---------|
| 端到端延迟 | ≤ 30ms | 示波器测手机动作 → 鼠标响应 |
| 手机端推理延迟 | ≤ 15ms/帧 | Logcat 打印每帧处理时间 |
| 电脑端执行延迟 | ≤ 5ms | Python 计时 pynput 调用耗时 |
| 稳定帧率 | ≥ 30 FPS | 连续运行 30 分钟不降到 25 FPS 以下 |
| 内存占用（手机） | ≤ 200MB | Android Studio Profiler 监控 |
| 内存占用（电脑） | ≤ 50MB | Python tracemalloc 监控 |
| 手机连续运行 | ≥ 30 分钟 | 温度不超过 45°C，不触发降频 |

### 8.2 平台兼容性

#### Android 端

| 项目 | 要求 |
|------|------|
| 最低系统版本 | Android 8.0 (API 26) |
| 目标系统版本 | Android 14 (API 34) |
| 最低 CPU | 八核 1.8GHz+ |
| GPU 要求 | Adreno 500+ / Mali G70+ / PowerVR GE8300+ |
| 摄像头 | 前置 720p+ |
| 存储空间 | ≥ 50MB 可用 |
| 网络 | WiFi / USB / 蓝牙 |

#### 电脑端

| 平台 | 最低版本 | 注意事项 |
|------|---------|---------|
| Windows | Windows 10 1809+ | 需安装 Python 3.8+ |
| macOS | macOS 11 Big Sur+ | ⚠️ 首次运行需：<br/>系统设置 → 隐私与安全性 → 辅助功能 → 添加终端权限 |
| Ubuntu | 20.04+ | 需 X11 或 Wayland；pynput 在 Wayland 下需额外配置 |
| Python | 3.8 ~ 3.12 | 3.13 可能存在 pynput 兼容问题 |

### 8.3 可靠性

| 场景 | 处理策略 |
|------|---------|
| WiFi 断开 | 指数退避重连：500ms → 1s → 2s → 4s → 5s（最大） |
| MediaPipe 初始化失败 | 显示错误提示对话框，不崩溃 |
| Socket 写入失败 | 自动关闭当前连接，重新进入重连循环 |
| 手机锁屏 | 支持前台服务保活（可选） |
| 电脑休眠 | 唤醒后需要重新连接 |
| 手势识别精度下降 | 动态调整置信度阈值或提示用户调整环境光 |

### 8.4 安全性

<callout emoji="🔒" background-color="light-yellow">
**安全模型**
</callout>

- **零云依赖**：所有处理在本地完成，**无任何数据上传互联网**
- **局域网通信**：Socket 仅在局域网内传输，不经过公网
- **最小权限**：
  - `CAMERA` — 仅用于手势识别，不录像不存储
  - `INTERNET` — 仅用于与电脑 Socket 通信
  - `ACCESS_NETWORK_STATE` — 检测网络连接状态
  - **不申请** `READ_EXTERNAL_STORAGE`、`WRITE_EXTERNAL_STORAGE` 等无关权限
- **不收集数据**：无任何统计分析、用户画像、行为追踪

---

## 9. 技术栈与许可

### 9.1 Android 端

| 依赖 | 版本 | 用途 | 许可 |
|------|------|------|------|
| Kotlin | 1.9.x | 开发语言 | Apache 2.0 |
| Jetpack Compose | 1.6.x | UI 框架 | Apache 2.0 |
| CameraX | 1.3.x | 摄像头采集 | Apache 2.0 |
| MediaPipe Tasks Vision | 0.10.x | 手势识别 | Apache 2.0 |
| Kotlin Coroutines | 1.7.x | 异步处理 | Apache 2.0 |
| Android Gradle Plugin | 8.2.x | 构建 | Apache 2.0 |
| minSdk | 26 | 最低版本 | - |
| targetSdk | 34 | 目标版本 | - |

### 9.2 电脑端

| 依赖 | 版本 | 用途 | 许可 |
|------|------|------|------|
| Python | 3.8+ | 开发语言 | PSF |
| pynput | 1.7+ | 鼠标/键盘控制 | LGPL-3.0 |

### 9.3 许可汇总

<callout emoji="✅" background-color="light-green">
**全部依赖均为宽松开源许可**

- Apache 2.0 — 可自由用于个人/商业项目，修改后需保留版权声明
- MIT — 最宽松的许可之一，几乎无限制
- LGPL-3.0 — 动态链接无传染性，可用于闭源项目
- PSF — Python 官方许可，类 BSD

**结论**：本项目及其所有依赖**可自由用于个人和商业用途，无 copyleft 传染风险**。
</callout>

---

## 10. 用户界面设计

### 10.1 主界面线框图

```
┌──────────────────────────────────────────────┐
│  ⚙️ GestureMouse                        [●🟢] │
├──────────────────────────────────────────────┤
│                                              │
│  ┌──────────────────────────────────────┐   │
│  │                                      │   │
│  │     📹 前置摄像头实时预览              │   │
│  │     (含 21 个手部关键点骨架 Overlay)    │   │
│  │                                      │   │
│  │        ╱╲  ☝️ Pointing_Up            │   │
│  │       ╱  ╲   置信度: 98%             │   │
│  │      ╱    ╲                          │   │
│  │                                     │   │
│  └──────────────────────────────────────┘   │
│                                              │
│  ┌──────────────────────────────────────┐   │
│  │ 🔗 连接设置                           │   │
│  │                                      │   │
│  │  连接方式:  [WiFi ▾]                  │   │
│  │  电脑 IP :  [192.168.1.100     ]    │   │
│  │  端口    :  [9999              ]    │   │
│  │                                      │   │
│  │  [ 🔌 连接 ]      状态: 🟢 已连接     │   │
│  └──────────────────────────────────────┘   │
│                                              │
│  ┌──────────────────────────────────────┐   │
│  │ 🎛️ 参数调节                           │   │
│  │                                      │   │
│  │  平滑系数 α    [══●═══════]  0.60    │   │
│  │  死区阈值      [═══●══════]  0.5%    │   │
│  │  检测置信度    [════●═════]  60%     │   │
│  │  最大手指数    [ 1  ▾]               │   │
│  │                                      │   │
│  │  [ 💾 保存设置 ]                      │   │
│  └──────────────────────────────────────┘   │
│                                              │
│  ┌──────────────────────────────────────┐   │
│  │ 👋 手势定义                    启用     │   │
│  │  ☝️ 移动光标                   ✅     │   │
│  │  🤏 左键单击                   ✅     │   │
│  │  ✌️ 右键单击                   ✅     │   │
│  │  ✊ 双击                       ✅     │   │
│  │  🖐️ 忽略（休息）               ✅     │   │
│  │  ⬆️⬇️ 滚动                   ✅     │   │
│  └──────────────────────────────────────┘   │
│                                              │
│  ┌──────────────────────────────────────┐   │
│  │  ℹ️ 状态栏                             │   │
│  │  延迟: 28ms | FPS: 30 | 电量: 85%     │   │
│  └──────────────────────────────────────┘   │
│                                              │
└──────────────────────────────────────────────┘
```

### 10.2 界面区域交互说明

| 区域 | 功能 | 交互 |
|------|------|------|
| **① 预览区** | 显示前置摄像头画面 + 手部骨架 + 当前手势标签 | 实时更新，不可交互 |
| **② 连接设置** | 选择连接方式、输入 IP 和端口、连接/断开 | 可交互 |
| **③ 参数调节** | 实时调整平滑系数、死区、置信度等 | 滑块拖拽 |
| **④ 手势定义** | 启用/禁用各手势 | 开关切换 |
| **⑤ 状态栏** | 显示延迟、帧率、电量等运行状态 | 只读 |

### 10.3 状态指示颜色

| 颜色 | 含义 | 状态 |
|------|------|------|
| 🟢 绿色 | 已连接，正常工作 | `connected` |
| 🟡 黄色 | 正在连接 / 重连中 | `connecting` |
| 🔴 红色 | 已断开 / 连接失败 | `disconnected` |
| ⚪ 灰色 | 未初始化 | `idle` |

---

## 11. 项目里程碑

```mermaid
gantt
    title GestureMouse 开发计划
    dateFormat YYYY-MM-DD
    axisFormat %m-%d
    
    section M1 基础框架
    PC 端 Socket 服务器 :done, 2026-07-28, 2026-07-30
    MediaPipe 手势识别封装 :done, 2026-07-29, 2026-07-31
    Socket 客户端 :done, 2026-07-30, 2026-07-31
    
    section M2 核心逻辑
    手势→指令映射 :active, 2026-08-01, 2026-08-02
    平滑滤波与状态机 :active, 2026-08-01, 2026-08-03
    
    section M3 Android 工程
    Gradle 配置 + Manifest :2026-08-03, 2026-08-04
    MainActivity + UI :2026-08-03, 2026-08-05
    CameraX 集成 :2026-08-04, 2026-08-06
    
    section M4 测试与交付
    端到端联调 :2026-08-06, 2026-08-07
    使用文档 :2026-08-07, 2026-08-08
    性能优化 :2026-08-08, 2026-08-09
```

---

## 附录 A：快速部署指南

### A.1 电脑端（5 分钟）

```bash
# 1. 进入项目目录
cd GestureMouse/pc-server

# 2. 创建虚拟环境（可选）
python -m venv venv
# Windows: venv\Scripts\activate
# macOS/Linux: source venv/bin/activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 启动服务器
python server.py

# 5. 记下显示的 IP 地址
# 例：请在手机App中填入电脑IP: 192.168.1.100:9999
```

### A.2 Android 端（10 分钟编译）

```
1. 安装 Android Studio（Hedgehog 或更新版本）
2. 打开 GestureMouse/android-app/ 目录
3. 等待 Gradle 同步完成（首次约 5-10 分钟）
4. 连接 vivo 手机 → 开启 USB 调试 → Run
5. 手机上打开 App → 填入电脑 IP → 连接
6. 手势控制开始！
```

### A.3 常见问题速查

| 问题 | 解决方案 |
|------|---------|
| 电脑端启动报 `ModuleNotFoundError` | 确认已激活虚拟环境，重新 `pip install -r requirements.txt` |
| 手机 App 连接不上 | 1. 确认同 WiFi<br/>2. 确认防火墙已放行<br/>3. 电脑 cmd 测 `ping <IP>` |
| 延迟很高 (>100ms) | 1. 检查 WiFi 信号<br/>2. 降低手机摄像头分辨率到 720p<br/>3. 关闭省电模式 |
| 光标抖动 | 增大平滑系数 α，或增大死区阈值 |
| 识别不到手势 | 1. 增加环境光<br/>2. 降低检测置信度阈值<br/>3. 确保手掌完整在画面内 |
| macOS 无法控制鼠标 | 系统设置 → 辅助功能 → 添加终端权限 |

---

## 附录 B：术语表

| 术语 | 全称 | 解释 |
|------|------|------|
| FPS | Frames Per Second | 每秒处理帧数 |
| EMA | Exponential Moving Average | 指数移动平均滤波 |
| GPU Delegate | - | MediaPipe 在 GPU 上运行推理的后端 |
| Landmark | - | 手部关键点（共 21 个） |
| TIP | - | 指尖关键点 |
| MCP/PIP/DIP | - | 掌指关节/近指关节/远指关节 |
| RNDIS | Remote Network Driver Interface Specification | USB 共享网络的驱动协议 |
| RFCOMM | Radio Frequency Communication | 蓝牙串口通信协议 |
| Channel.CONFLATED | - | Kotlin 协程通道的背压策略，新值覆盖旧值 |
| YOLO | You Only Look Once | 单阶段目标检测算法（MediaPipe 手掌检测基础） |

---

%% 隐藏批注区 %%
%%
 版本历史：
 v1.0 - 初始版本
 v2.0 - 重写：补充连接方式详解、检测机制、图表、双语解释
%%
