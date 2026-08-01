# 测试报告模板

- 迭代: vX.Y
- 日期: YYYY-MM-DD
- 执行人: ________
- 基线 commit: ________（`git rev-parse HEAD`）

---

## 1. 测试环境

| 项 | 值 |
|---|---|
| 手机型号 / 系统 | |
| PC 环境 | |
| 视频源 / 分辨率 | adb / 1280x720 |
| 配置（gesture_map.json 摘要） | control_strategy=____, abs_gain=____, finger_confirm_frames=____ |
| 模型文件 | |

## 2. 运行命令

```bash
python pc/server/main.py --source adb --serial <SERIAL> --no-mouse --metrics-out metrics/run_XXXX.csv
python pc/server/analyze_metrics.py metrics/run_XXXX.csv
```

## 3. 自动化测试

```bash
python pc/server/test_mapper.py
```

结果: PASS=__ / FAIL=__（附完整输出截图或文本）

## 4. 实机指标（analyze_metrics 输出）

| 指标 | 目标 | 实测 | 是否达标 |
|---|---|---|---|
| FPS | ≥30 | | |
| 检测率 | ≥90% | | |
| 处理耗时 P50 | ≤50ms | | |
| 处理耗时 P95 | ≤50ms | | |
| 最大帧间跳变 | <120px | | |
| 位置中断时长 | <1s | | |
| 动作误触次数 | 0 | | |

## 5. 手势准确率（每种 100 次）

| 手势 | 期望动作 | 成功/100 | 准确率 | 误触描述 |
|---|---|---|---|---|
| 食指独伸 | 左键 | | | |
| 中指独伸 | 右键 | | | |
| 握拳 | 双击 | | | |
| 拇指朝上 | 上滚 | | | |
| 拇指朝下 | 下滚 | | | |
| 手掌移动 | 光标 | | | |

## 6. 稳定性测试（连续 10 分钟）

- 开始时间 / 结束时间: ____
- 光标异常抖动次数: ____
- 跟踪丢失次数及时长: ____
- 观察到的其他问题: ____

## 7. 问题记录

| 编号 | 现象 | 频率 | 疑似原因 | 处置 |
|---|---|---|---|---|
| | | | | |

## 8. 结论与建议

- 是否达标: ________
- 建议调整项（abs_gain / 阈值 / 平滑系数）: ________
