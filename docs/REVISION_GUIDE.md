# 版本控制与回溯操作指南

## 1. 提交规范

- 提交信息格式：`<type>: <中文描述>`，type ∈ {feat, fix, docs, test, refactor, perf}
- 示例：`fix: 掌心位置控制替代食指分类，提升光标连续性`
- 每次迭代必须：
  1. 先运行 `python pc/server/test_mapper.py` 且全部通过
  2. 提交代码与测试数据：`git add -A; git commit -m "fix: ..."`
  3. 打标签：`git tag vX.Y`
- 禁止：`git commit --amend`、`git push -f`（保持历史可追溯）

## 2. 当前版本标签

```bash
git tag v1.0-palm-finger-baseline    # 本方案实施基线（实施前状态）
git tag v1.1-palm-finger-impl        # 本方案代码完成（实施后）
```

## 3. 回退到上一稳定版本

### 3.1 功能开关回退（推荐，不改代码）

编辑 `config/gesture_map.json`：

```json
{ "control_strategy": "model_gesture" }
```

重启 `main.py` 即恢复旧的手势状态机行为（Pointing_Up 移动 / pinch 点击 / Victory 右键 / Closed_Fist 双击 / Thumb 滚动）。

### 3.2 Git 回退（需要还原代码时）

```bash
# 查看历史
git log --oneline
# 临时切回旧版本
git checkout v1.0-palm-finger-baseline
# 或基于旧版本开新分支继续开发
git checkout -b fix/rollback-from-v1.1 v1.0-palm-finger-baseline
```

## 4. 测试数据归档

- 每轮实机测试的 CSV 保存于 `metrics/`，命名 `run_YYYYMMDD_HHMMSS.csv`，不覆盖旧文件
- 分析结果附加在 `docs/TEST_REPORT_YYYYMMDD.md`（复制 `docs/TEST_REPORT_TEMPLATE.md` 填写）
- 关键决策记录在 `docs/HAND_TRACKING_SYSTEM_FIX.md` 的"待办/变更记录"小节

## 5. 代码快照

重大算法变更前，先执行：

```bash
git add -A
git commit -m "chore: 变更前快照 - <说明>"
git tag <snapshot-name>
```

这样任何一次改动都可以通过 tag 找回。

## 6. 变更记录（CHANGELOG）

| 日期 | 版本 | 变更 | 验证 |
|---|---|---|---|
| 2026-08-02 | v1.1 | 新增 palm_finger 策略（掌心控制 + 手指几何识别）、metrics 输出、单元测试 | 22/22 PASS |
| 2026-08-02 | v1.0 | 基线（本次修复前状态） | - |
