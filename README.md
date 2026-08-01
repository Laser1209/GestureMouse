# GestureMouse 手势控制电脑

<p align="center">
  <img src="GM_LOGO.png" alt="GestureMouse Logo" width="220">
</p>

用安卓手机摄像头识别手势、通过 USB 远程控制电脑鼠标的开源方案。

## 定位

- **纯本地**：全部处理在本机完成，零云端依赖，数据不出设备
- **架构**：手机 USB 推视频流 → PC 推理 → PC 控制 + 回传关键点 → 手机渲染 21 点骨骼 Overlay
- **技术栈**：Android（Camera2 + MediaCodec H.264 硬编）+ Python（MediaPipe + PyAV + PyQt6 + pynput）

## 目录结构

```
android-app/                 # Android 推流 + 预览 + Overlay App
pc/server/                   # PC 主服务（解码 / 推理 / 映射 / 鼠标注入 / 关键点回传）
pc/overlay/                  # PyQt6 透明叠层（圆环光标 + 注视轨迹拖尾）
config/                      # 手势映射与叠层参数（JSON，运行时热加载）
pc/models/                   # MediaPipe 手势识别模型
```

## 快速开始（PC 端，webcam 兜底模式）

```bash
pip install -r requirements.txt
# 视频源：adb(手机推流) / webcam(本机摄像头) / video(视频文件)
python pc/server/main.py --source webcam
```

按 Enter 或 Ctrl+C 退出。

### 无界面自检

```bash
# 手势识别 + 状态机（传入样例图片）
python pc/server/selftest.py pointing_up.jpg victory.jpg

# 叠层渲染冒烟测试（合成光标轨迹，2.5s 自动退出）
python pc/overlay/smoke_test.py
```

## 配置

- `config/gesture_map.json`：手势→动作映射、平滑系数、死区、映射模式（absolute / relative）
- `config/overlay.json`：圆环、涟漪、注视轨迹拖尾的颜色/粗细/消散速度等参数，运行时实时生效

## 手势映射（默认）

| 手势 | 动作 |
|---|---|
| ☝️ 食指伸直 Pointing_Up | 移动光标 |
| 🤏 拇指+食指捏合 | 左键单击（按住 >300ms 进入拖拽） |
| ✌️ 食指+中指 Victory | 右键单击 |
| ✊ 握拳 Closed_Fist | 双击 |
| 👍/👎 Thumb_Up / Thumb_Down | 向上 / 向下滚动 |
| 🖐️ 五指张开 Open_Palm | 忽略（休息） |

## 文档

- `DEVELOPMENT_PLAN.md`：完整开发计划（架构、分阶段、风险与验证）
- `requirements.md`：需求规格说明书
- `手势控制电脑开源调研与落地分析.md`：开源社区调研与可行性分析

## 许可

项目本体 MIT 许可证。依赖均为宽松开源许可（Apache 2.0 / LGPL / GPL）。
