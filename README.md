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

## 手势映射（默认 palm_finger 策略）

| 手势 | 动作 |
|---|---|
| 🖐️ 手掌整体（掌心位置） | 移动光标 |
| ☝️ 仅食指伸直 | 按住左键 |
| 🖕 仅中指伸直 | 按住右键 |
| ✊ 握拳（四指攥起） | 双击 |
| 👍 拇指朝上 | 向上滚动 |
| 👎 拇指朝下 | 向下滚动 |
| 🖐️ 五指全部张开 | 释放所有按住的键（取消） |

> 食指/中指为"按下-保持-释放"语义：保持手势时按键持续按住，只有张开手掌（或手离开画面）才释放。
> 旧策略（模型分类驱动：Pointing_Up 移动 / 捏合点击 / Victory 右键）可通过 `config/gesture_map.json` 的 `control_strategy: "model_gesture"` 回退启用。

## 测试

```bash
# 单元测试（手势映射 / 连续性 / 防抖 / 回退）
python pc/server/test_mapper.py

# 实机指标采集（生成 CSV）
python pc/server/main.py --source adb --serial <SERIAL> --no-overlay --no-mouse --metrics-out metrics/run.csv

# 指标分析（FPS / 延迟 P50 P95 / 连续性 / 动作统计）
python pc/server/analyze_metrics.py metrics/run.csv
```

## 文档

- `DEVELOPMENT_PLAN.md`：完整开发计划（架构、分阶段、风险与验证）
- `requirements.md`：需求规格说明书
- `手势控制电脑开源调研与落地分析.md`：开源社区调研与可行性分析
- `docs/HAND_TRACKING_SYSTEM_FIX.md`：手跟踪系统修复方案（问题分析 / 调研 / 设计 / 测试）
- `docs/TEST_REPORT_TEMPLATE.md`：测试报告模板
- `docs/REVISION_GUIDE.md`：版本控制、回退与可回溯操作指南

## 许可

项目本体 MIT 许可证。依赖均为宽松开源许可（Apache 2.0 / LGPL / GPL）。
