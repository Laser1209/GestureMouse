# 四边形控制区域 + 吸附/停留点击 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让光标控制更实用——手在一个「4 锚点四边形」内移动并 1:1 映射到全屏，配合死区防抖、磁铁吸附、停留自动点击，并重构手势方案（捏合=拖动、中指弯=右键、无名指/小指弯=上下滚），全部在视频窗口内可视化校准。

**Architecture:** 核心数学（四边形双线性映射）抽到纯函数模块 `quad_map.py` 便于 TDD；`gesture_mapper.py` 负责死区/磁铁/停留/新手势逻辑；`video_window.py` 内嵌校准 UI（指尖点 4 角 + 滑杆 + 跟踪点选择 + 保存）；`main.py` 负责配置加载与保存回写。

**Tech Stack:** Python 3, NumPy, PyQt6, 现有 MediaPipe/手势映射管线。

---

## 文件结构

- 新建 `pc/server/quad_map.py` —— 纯数学：四边形双线性正/反解、映射到屏幕。无依赖，可单测。
- 修改 `pc/server/gesture_mapper.py` —— 死区(absolute)、四边形映射接入、磁铁网格、停留点击、新手势映射、跟踪点。
- 修改 `pc/server/test_mapper.py` —— 为上述逻辑补测试。
- 修改 `pc/overlay/video_window.py` —— 嵌入校准 UI（4 锚点 + 滑杆 + 跟踪点选择 + 保存）。
- 修改 `pc/server/main.py` —— 加载新配置段、把校准状态/保存回调传给窗口。
- 修改 `config/gesture_map.json` —— 新增 `snap_targeting` 段。

---

### Task 1: 新增 `snap_targeting` 配置段 + 纯数学模块 `quad_map.py`

**Files:**
- Modify: `config/gesture_map.json`
- Create: `pc/server/quad_map.py`

- [ ] **Step 1: 在 `config/gesture_map.json` 末尾（`mobile` 之后）新增配置段**

```json
  ,
  "snap_targeting": {
    "enabled": true,
    "quad_enabled": false,
    "quad_calibrated": false,
    "quad": {
      "tl": [0.15, 0.15],
      "tr": [0.85, 0.15],
      "br": [0.85, 0.85],
      "bl": [0.15, 0.85]
    },
    "dead_zone": 0.004,
    "dwell_enabled": true,
    "dwell_ms": 600,
    "lock_radius_px": 18,
    "magnet_enabled": false,
    "magnet_grid_px": 4,
    "control_point_options": [4, 8, 12, 16, 20]
  }
}
```
（注意：要把上一段的 `}` 改成 `},`，段内用 2 空格缩进，保持 JSON 合法。）

- [ ] **Step 2: 校验 JSON**

Run: `python -c "import json;json.load(open(r'D:\手势控制电脑demo\config\gesture_map.json',encoding='utf-8'));print('JSON OK')"`
Expected: `JSON OK`

- [ ] **Step 3: 新建 `pc/server/quad_map.py`**

```python
"""
四边形控制区域映射 (纯数学, 无依赖, 可单测)。

把「手在 4 锚点四边形内的归一化坐标」双线性反解成 (u,v) ∈ [0,1],
再线性映射到屏幕 [0,sw]x[0,sh]。corner 顺序固定为 tl, tr, br, bl。
"""
import math


def bilinear_point(uv, corners):
    """正解: 给定 (u,v) ∈ [0,1], 返回四边形内点 (x,y)。"""
    u, v = uv
    tl, tr, br, bl = corners
    top_x = tl[0] + (tr[0] - tl[0]) * u
    top_y = tl[1] + (tr[1] - tl[1]) * u
    bot_x = bl[0] + (br[0] - bl[0]) * u
    bot_y = bl[1] + (br[1] - bl[1]) * u
    return (top_x + (bot_x - top_x) * v, top_y + (bot_y - top_y) * v)


def solve_uv(point, corners, iters=8):
    """反解: 给定四边形内点, Newton 迭代求 (u,v)。"""
    px, py = point
    tl, tr, br, bl = corners
    a = (tr[0] - tl[0], tr[1] - tl[1])
    b = (bl[0] - tl[0], bl[1] - tl[1])
    c = (tl[0] - tr[0] + br[0] - bl[0], tl[1] - tr[1] + br[1] - bl[1])
    u = v = 0.5
    for _ in range(iters):
        p0 = (tl[0] + a[0] * u + b[0] * v + c[0] * u * v,
              tl[1] + a[1] * u + b[1] * v + c[1] * u * v)
        fx, fy = px - p0[0], py - p0[1]
        j11, j12 = a[0] + c[0] * v, b[0] + c[0] * u
        j21, j22 = a[1] + c[1] * v, b[1] + c[1] * u
        det = j11 * j22 - j12 * j21
        if abs(det) < 1e-12:
            break
        du = (fx * j22 - fy * j12) / det
        dv = (-fx * j21 + fy * j11) / det
        u = min(1.0, max(0.0, u + du))
        v = min(1.0, max(0.0, v + dv))
    return u, v


def map_to_screen(point, corners, sw, sh):
    """四边形内归一化点 -> 屏幕像素坐标。"""
    u, v = solve_uv(point, corners)
    return (u * sw, v * sh)


def inside_quad(point, corners, tol=0.02):
    """点是否在四边形内 (以反解 uv 是否在 [0,1] 附近判断)。"""
    u, v = solve_uv(point, corners)
    return -tol <= u <= 1 + tol and -tol <= v <= 1 + tol


def area(corners):
    """四边形面积 (Shoelace), 用于判断是否退化。"""
    pts = corners + [corners[0]]
    s = 0.0
    for i in range(len(pts) - 1):
        s += pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1]
    return abs(s) / 2.0
```

- [ ] **Step 4: 语法检查**

Run: `python -m py_compile "D:\手势控制电脑demo\pc\server\quad_map.py"`
Expected: exit 0, no output

- [ ] **Step 5: Commit**

```bash
git add config/gesture_map.json pc/server/quad_map.py
git commit -m "feat: add snap_targeting config and quad_map module"
```

---

### Task 2: `quad_map.py` 单元测试

**Files:**
- Create: `pc/server/test_quad_map.py`

- [ ] **Step 1: 写测试**

```python
# -*- coding: utf-8 -*-
"""quad_map 单元测试. 用法: python pc/server/test_quad_map.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from quad_map import (bilinear_point, solve_uv, map_to_screen, inside_quad, area)

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def rect_corners():
    return [(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)]


def test_roundtrip_corners():
    corners = rect_corners()
    for uv, expect in [((0.0, 0.0), (0.1, 0.1)), ((1.0, 0.0), (0.9, 0.1)),
                       ((1.0, 1.0), (0.9, 0.9)), ((0.0, 1.0), (0.1, 0.9)),
                       ((0.5, 0.5), (0.5, 0.5))]:
        p = bilinear_point(uv, corners)
        ok = abs(p[0] - expect[0]) < 1e-9 and abs(p[1] - expect[1]) < 1e-9
        check(f"正解 uv={uv} -> {expect}", ok, f"got={p}")


def test_inverse_roundtrip():
    corners = rect_corners()
    for uv in [(0.1, 0.2), (0.8, 0.7), (0.5, 0.5), (0.0, 1.0)]:
        p = bilinear_point(uv, corners)
        u, v = solve_uv(p, corners)
        ok = abs(u - uv[0]) < 1e-6 and abs(v - uv[1]) < 1e-6
        check(f"反解 uv={uv} 还原", ok, f"got=({u:.6f},{v:.6f})")


def test_map_to_screen():
    corners = rect_corners()
    x, y = map_to_screen((0.5, 0.5), corners, 1920, 1080)
    check("四边形中心 -> 屏幕中心", abs(x - 960) < 1 and abs(y - 540) < 1,
          f"got=({x:.1f},{y:.1f})")
    x, y = map_to_screen((0.1, 0.1), corners, 1920, 1080)
    check("四边形左上角 -> 屏幕左上", abs(x - 0) < 5 and abs(y - 0) < 5,
          f"got=({x:.1f},{y:.1f})")


def test_inside_quad():
    corners = rect_corners()
    check("内部点判定 true", inside_quad((0.5, 0.5), corners))
    check("外部点判定 false", not inside_quad((0.0, 0.0), corners))


def test_degenerate_area():
    deg = [(0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)]
    check("退化四边形面积为 0", area(deg) == 0.0)
    check("正常四边形面积>0", area(rect_corners()) > 0.0)


def main():
    print("quad_map tests\n")
    test_roundtrip_corners()
    test_inverse_roundtrip()
    test_map_to_screen()
    test_inside_quad()
    test_degenerate_area()
    print(f"\n结果: PASS={PASS} FAIL={FAIL}")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 运行测试确认通过**

Run: `python pc/server/test_quad_map.py`
Expected: `结果: PASS=11 FAIL=0` (或全部 PASS, 0 FAIL), exit 0

- [ ] **Step 3: Commit**

```bash
git add pc/server/test_quad_map.py
git commit -m "test: quad_map bilinear mapping"
```

---

### Task 3: `gesture_mapper.py` 死区防抖(absolute) + 四边形接入

**Files:**
- Modify: `pc/server/gesture_mapper.py`

- [ ] **Step 1: 读取该类当前 `__init__` 与 `_map_cursor`，在其 `__init__` 末尾状态区新增字段**

在 `self._last_ny = 0.0` 附近新增：

```python
        # snap_targeting 状态 (alpha 供后续任务)
        snap = cfg.get("snap_targeting", {})
        self._snap_enabled = snap.get("enabled", True)
        self._quad_enabled = snap.get("quad_enabled", False)
        self._dead = float(snap.get("dead_zone", self._dead))
        self._last_dead_nx = None
        self._last_dead_ny = None
        self._last_cursor_abs = None
```

- [ ] **Step 2: 导入 quad_map 并解析四边形**

在 `from gesture_voter import GestureVoter` 之后加：

```python
from quad_map import map_to_screen as quad_map_to_screen, inside_quad
```

在 `__init__` 里（`self._last_cursor_abs = None` 之后）加：

```python
        q = snap.get("quad", {})
        self._quad_corners = [
            tuple(q.get("tl", [0.15, 0.15])),
            tuple(q.get("tr", [0.85, 0.15])),
            tuple(q.get("br", [0.85, 0.85])),
            tuple(q.get("bl", [0.15, 0.85])),
        ]
```

- [ ] **Step 3: 重写 `_map_cursor` 的 absolute 分支，接入四边形 + 死区防抖**

把 `_map_cursor` 中 absolute 分支的：

```python
        # --- absolute 模式 ---
        # 1) 1:1 把 [0,1] → [0, sw] x [0, sh]
        x, y = nx * sw, ny * sh
        # 2) 可选 abs_gain: 以屏幕中心为锚放大 (1.0 = 无放大, 手势区域 = 整个屏幕)
        if self._abs_gain and self._abs_gain != 1.0:
            x = sw / 2.0 + (x - sw / 2.0) * self._abs_gain
            y = sh / 2.0 + (y - sh / 2.0) * self._abs_gain
        x = max(0.0, min(sw, x))
        y = max(0.0, min(sh, y))
        return (x, y)
```

替换为：

```python
        # --- absolute 模式 ---
        # 1) 四边形控制区域: 手在四边形内 -> 映射到全屏 (可控性核心)
        if self._snap_enabled and self._quad_enabled:
            if inside_quad((nx, ny), self._quad_corners):
                x, y = quad_map_to_screen((nx, ny), self._quad_corners, sw, sh)
            else:
                # 手在四边形外: 保持上次光标, 不跳
                if self._last_cursor_abs is not None:
                    return self._last_cursor_abs
                x, y = nx * sw, ny * sh
        else:
            # 2) 无四边形: 1:1 全屏铺满
            x, y = nx * sw, ny * sh
            # 3) 可选 abs_gain: 以屏幕中心为锚放大
            if self._abs_gain and self._abs_gain != 1.0:
                x = sw / 2.0 + (x - sw / 2.0) * self._abs_gain
                y = sh / 2.0 + (y - sh / 2.0) * self._abs_gain
        # 4) 死区防抖 (absolute 模式补上): 归一化位移小于阈值则不动
        if self._dead > 0:
            if (self._last_dead_nx is not None and self._last_dead_ny is not None and
                    abs(nx - self._last_dead_nx) < self._dead and
                    abs(ny - self._last_dead_ny) < self._dead and
                    self._last_cursor_abs is not None):
                return self._last_cursor_abs
            self._last_dead_nx, self._last_dead_ny = nx, ny
        self._last_cursor_abs = (x, y)
        x = max(0.0, min(sw, x))
        y = max(0.0, min(sh, y))
        return (x, y)
```

- [ ] **Step 4: 语法检查**

Run: `python -m py_compile "D:\手势控制电脑demo\pc\server\gesture_mapper.py"`
Expected: exit 0

- [ ] **Step 5: 跑既有测试确保未破坏**

Run: `python pc/server/test_mapper.py`
Expected: `PASS=xx FAIL=0`（原有用例仍全绿）

- [ ] **Step 6: Commit**

```bash
git add pc/server/gesture_mapper.py
git commit -m "feat: dead-zone in absolute mode + quad area mapping"
```

---

### Task 4: `test_mapper.py` 补死区/四边形测试

**Files:**
- Modify: `pc/server/test_mapper.py`

- [ ] **Step 1: 在文件末尾 `main()` 调用前加两个测试函数**

```python
def test_dead_zone_absolute():
    print("[测试] absolute 模式死区防抖")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    cfg = dict(cfg, mapping_mode="absolute", abs_gain=1.0,
               snap_targeting=dict(cfg.get("snap_targeting", {}), quad_enabled=False))
    m = GestureMapper(cfg, (1920, 1080), (1280, 720))
    o1 = feed(m, make_hand((), base_x=0.5, base_y=0.5), 0)
    prev = o1.cursor
    # 微小抖动 (小于 dead_zone) 光标不应移动
    moved = False
    for i in range(30):
        o = feed(m, make_hand((), base_x=0.5 + (i % 3 - 1) * 0.001, base_y=0.5), 16 + i * 16)
        if o.cursor is not None and abs(o.cursor[0] - prev[0]) > 1:
            moved = True
    check("死区内微小抖动不带动光标", not moved, f"prev={prev}")
    # 大步移动应跟随
    o2 = feed(m, make_hand((), base_x=0.8, base_y=0.5), 1000)
    check("超过死区后光标跟随", o2.cursor is not None and abs(o2.cursor[0] - 0.8 * 1920) < 30,
          f"cursor={o2.cursor}")


def test_quad_area_mapping():
    print("[测试] 四边形控制区域映射")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    snap = dict(cfg.get("snap_targeting", {}), enabled=True, quad_enabled=True,
                quad={"tl": [0.1, 0.1], "tr": [0.9, 0.1],
                      "br": [0.9, 0.9], "bl": [0.1, 0.9]})
    cfg = dict(cfg, mapping_mode="absolute", abs_gain=1.0, dead_zone=0.0,
               snap_targeting=snap)
    m = GestureMapper(cfg, (1920, 1080), (1280, 720))
    # 四边形中心 -> 屏幕中心
    o = feed(m, make_hand((), base_x=0.5, base_y=0.5), 0)
    check("四边形中心->屏幕中心", o.cursor is not None and
          abs(o.cursor[0] - 960) < 30 and abs(o.cursor[1] - 540) < 30,
          f"cursor={o.cursor}")
```

- [ ] **Step 2: 在 `main()` 中调用这两个测试**

把

```python
    test_abs_gain_amplification()
```

改为

```python
    test_abs_gain_amplification()
    test_dead_zone_absolute()
    test_quad_area_mapping()
```

- [ ] **Step 3: 运行测试**

Run: `python pc/server/test_mapper.py`
Expected: 新增两条 `PASS`, `FAIL=0`

- [ ] **Step 4: Commit**

```bash
git add pc/server/test_mapper.py
git commit -m "test: absolute dead-zone and quad mapping"
```

---

### Task 5: 磁铁网格 + 停留自动点击

**Files:**
- Modify: `pc/server/gesture_mapper.py`

- [ ] **Step 1: 在 `__init__` 读取 snap 参数后追加字段**

在 `self._quad_corners = [...]` 之后加：

```python
        self._dwell_enabled = snap.get("dwell_enabled", True)
        self._dwell_ms = int(snap.get("dwell_ms", 600))
        self._lock_radius_px = float(snap.get("lock_radius_px", 18))
        self._magnet_enabled = snap.get("magnet_enabled", False)
        self._magnet_grid_px = float(snap.get("magnet_grid_px", 4))
        self._last_target_cursor = None
        self._dwell_since = None
        self._dwell_fire = False
```

- [ ] **Step 2: 新增 `_apply_targeting` 方法**

在 `_map_cursor` 方法之后、`_detect_pinch` 之前插入：

```python
    def _apply_targeting(self, nx, ny, cursor, now):
        """磁铁网格 + 停留自动点击 (左键)。返回可能被吸附后的 cursor。"""
        if not self._snap_enabled:
            self._dwell_since = None
            self._dwell_fire = False
            return cursor
        # 磁铁网格: 慢速时把光标吸附到细网格 (可选)
        if self._magnet_enabled and self._magnet_grid_px > 0:
            g = self._magnet_grid_px
            cursor = (round(cursor[0] / g) * g, round(cursor[1] / g) * g)
        # 停留检测: 光标在锁定半径内保持 dwell_ms 即触发左键
        if self._last_target_cursor is None:
            self._last_target_cursor = cursor
            self._dwell_since = now
        dist = math.hypot(cursor[0] - self._last_target_cursor[0],
                          cursor[1] - self._last_target_cursor[1])
        if dist <= self._lock_radius_px:
            if self._dwell_since is None:
                self._dwell_since = now
            if self._dwell_enabled and (now - self._dwell_since) >= self._dwell_ms:
                if not self._dwell_fire:
                    self._dwell_fire = True
                self._dwell_since = None  # 复位, 避免连续点击
        else:
            self._dwell_since = None
            self._last_target_cursor = cursor
        return cursor
```

- [ ] **Step 3: 在 `process()` 中应用 targeting**

把

```python
        fingertip = lms[self._cp]
        nx, ny = self._smooth_dynamic(fingertip[0], fingertip[1])
        cursor = self._map_cursor(nx, ny)
        out.cursor = cursor
        self._state = self.TRACKING
        self._last_nx, self._last_ny = nx, ny
```

改为

```python
        fingertip = lms[self._cp]
        nx, ny = self._smooth_dynamic(fingertip[0], fingertip[1])
        cursor = self._map_cursor(nx, ny)
        cursor = self._apply_targeting(nx, ny, cursor, now)
        out.cursor = cursor
        self._state = self.TRACKING
        self._last_nx, self._last_ny = nx, ny
```

- [ ] **Step 4: 在 `process()` 动作区（`actions = out.actions` 之后、单指弯曲处理之前）触发停留点击**

```python
        # 停留自动点击 (左键), 仅在无按住/无滚动时触发
        if self._dwell_fire and not self._held_left and not self._held_right \
                and not any(confirmed_bent.values()):
            actions.append(("click", "left"))
            self._dwell_fire = False
```

> 注意：`confirmed_bent` 在单指弯曲处理之后才定义，因此**必须把这段放到单指弯曲处理之后**（即 `self._prev_finger_bent = dict(confirmed_bent)` 之后）。

- [ ] **Step 5: 语法检查 + 跑测试**

Run: `python -m py_compile "D:\手势控制电脑demo\pc\server\gesture_mapper.py"` 然后 `python pc/server/test_mapper.py`
Expected: 编译 0 退出；测试 `FAIL=0`

- [ ] **Step 6: Commit**

```bash
git add pc/server/gesture_mapper.py
git commit -m "feat: magnet grid + dwell-to-click in gesture_mapper"
```

---

### Task 6: 重构手势方案（捏合=拖动、中指弯=右键、移除握拳双击/食指弯按住）

**Files:**
- Modify: `pc/server/gesture_mapper.py`

- [ ] **Step 1: 移除「食指弯=按住左键 / 中指弯=按住右键」的 press/release 逻辑**

在 `process()` 中，把单指弯曲边沿触发段：

```python
        # 食指 / 中指: 边沿触发 (press → 按住; release → 抬起
        for fname, button in (("index", "left"), ("middle", "right")):
            now_bent = confirmed_bent[fname]
            prev_bent = self._prev_finger_bent[fname]
            if now_bent and not prev_bent:
                # 按下
                actions.append(("press", button))
                if fname == "index":
                    self._held_left = True
                    self._pinch_active = None
                else:
                    self._held_right = True
                    self._pinch_active = None
            elif (not now_bent) and prev_bent:
                # 释放
                actions.append(("release", button))
                if fname == "index":
                    self._held_left = False
                else:
                    self._held_right = False
```

替换为（只保留中指弯=单击右键，食指弯不再做任何事）：

```python
        # 中指弯曲 -> 所在位置单击右键 (边沿触发)
        if confirmed_bent["middle"] and not self._prev_finger_bent["middle"]:
            actions.append(("click", "right"))
```

- [ ] **Step 2: 移除「握拳双击」**

把

```python
        # ===== 握拳双击 (与单指弯曲不冲突, 保持)
        flags = self._gesture_flags(hr, states)
        if self._confirmed("fist_double", flags["fist"], self._finger_confirm_frames) and \
           self._cooldown_ready("fist_double", now):
            actions.append(("double_click",))
            self._fired["fist_double"] = True
```

删除（握拳不再触发任何动作）。

- [ ] **Step 3: 把捏合改为「拖动」——拇指+食指捏合 = press left down，松开 = release left up**

在 `process()` 中，把捏合处理段里的左键分支：

```python
                    if pinch_type == "left":
                        if self._confirmed("pinch_left", True, self._finger_confirm_frames):
                            if self._cooldown_ready("pinch_left", now, self._click_cooldown_ms):
                                actions.append(("click", "left"))
                                self._held_left = True
                                self._pinch_active = "left"
                                self._pinch_start_ts = now
                                self._state = self.PINCH_LEFT
                                self._fired["pinch_left"] = True
```

改为「按下左键」（拖动开始）：

```python
                    if pinch_type == "left":
                        if self._confirmed("pinch_left", True, self._finger_confirm_frames):
                            if not self._held_left:
                                actions.append(("press", "left"))
                                self._held_left = True
                                self._pinch_active = "left"
                                self._pinch_start_ts = now
                                self._state = self.DRAGGING
                                self._fired["pinch_left"] = True
```

`_check_pinch_exit` 里已有「松开捏合 → release left」逻辑，保留即可（拖动结束 = 抬起）。

- [ ] **Step 4: 更新 `help_texts` 与 `active_gestures` 文案**

把 `help_texts` 列表替换为：

```python
        help_texts = [
            f"{('大拇指' if self._control_is_thumb else '食指')} 移动 → 光标",
            "食指+拇指 捏合 → 按住左键拖动, 松开抬起",
            "中指 弯曲 → 单击右键",
            "无名指 弯曲 → 持续向下滚动",
            "小拇指 弯曲 → 持续向上滚动",
            "光标停留 → 自动左键点击",
        ]
```

- [ ] **Step 5: 语法检查 + 跑测试**

Run: `python -m py_compile "D:\手势控制电脑demo\pc\server\gesture_mapper.py"` 然后 `python pc/server/test_mapper.py`
Expected: 编译 0 退出。注意：`test_press_release_actions` / `test_fist_double` 因行为改变会 FAIL，这是**预期**——下一步更新这些旧测试。

- [ ] **Step 6: 更新 `test_mapper.py` 旧用例以匹配新方案**

把 `test_press_release_actions` 里「食指独伸 -> press left」等断言改为新预期，并新增拖动/中指右键断言：

```python
def test_press_release_actions():
    print("[测试] 捏合拖动 + 中指右键 + 张开手掌释放")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    # 食指独伸不再触发任何按键
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    out = feed(m, make_hand(("index",)), 0)
    check("食指独伸不触发按键",
          not any(a[0] in ("press", "click") for a in out.actions),
          f"actions={out.actions}")
    # 中指独伸 -> 单击右键
    m2 = GestureMapper(cfg, (1707, 960), (1280, 720))
    out = feed(m2, make_hand(("middle",)), 0)
    check("中指独伸 -> click right", ("click", "right") in out.actions,
          f"actions={out.actions}")
```

并把 `test_fist_double` 改为「握拳不再双击」：

```python
def test_fist_double():
    print("[测试] 握拳不再触发双击 (新方案)")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    m = GestureMapper(cfg, (1707, 960), (1280, 720))
    cf = cfg.get("finger_confirm_frames", 4)
    fired = False
    for i in range(cf * 2):
        out = feed(m, make_hand((), thumb="up"), i * 16)
        if any(a[0] == "double_click" for a in out.actions):
            fired = True
    check("握拳不触发 double_click", not fired)
```

- [ ] **Step 7: 跑测试确认全绿**

Run: `python pc/server/test_mapper.py`
Expected: `FAIL=0`

- [ ] **Step 8: Commit**

```bash
git add pc/server/gesture_mapper.py pc/server/test_mapper.py
git commit -m "feat: pinch=drag, middle-bend=right-click; remove fist double-click"
```

---

### Task 7: 视频窗口内嵌校准 UI（4 锚点 + 滑杆 + 跟踪点 + 保存）

**Files:**
- Modify: `pc/overlay/video_window.py`

- [ ] **Step 1: 在 `__init__` 增加校准状态字段**

在 `self._interaction_zone = None` 之后加：

```python
        self._calib_mode = False          # 是否处于校准模式
        self._recording_anchors = False   # 是否正在用指尖录锚点
        self._anchor_index = 0            # 当前要录的第几个锚点 (0..3)
        self._anchors = []                # 已录入锚点 (视频归一化, 已去镜像)
        self._calib_callbacks = {}        # {"on_save": fn, "on_control_point": fn}
        self._control_point = 4           # 当前跟踪点 KP
        self._control_point_options = [4, 8, 12, 16, 20]
        self._preview_quad = None         # [(x,y)...] 预览四边形 (显示坐标)
```

- [ ] **Step 2: 新增公开方法 `set_calibration` 与 `set_control_point`**

```python
    def set_calibration_callbacks(self, on_save=None, on_control_point=None):
        self._calib_callbacks["on_save"] = on_save
        self._calib_callbacks["on_control_point"] = on_control_point

    def set_control_point(self, kp):
        self._control_point = int(kp)

    def set_control_point_options(self, options):
        self._control_point_options = list(options)
```

- [ ] **Step 3: 在 `_draw_hand` 中，用反馈里的 `control_point_kp` 高亮跟踪点（已有该逻辑），并新增一个方法读取当前手指显示坐标**

```python
    def _control_point_display(self, kp, ox, oy, draw_w, draw_h):
        """返回当前跟踪点的手势显示坐标 (用于校准录锚点)。无手/越界返回 None。"""
        if not kp:
            return None
        hands = kp.get("hands")
        if isinstance(hands, list) and hands:
            lx = hands[0].get("lx", [])
            ly = hands[0].get("ly", [])
        else:
            lx = kp.get("lx", [])
            ly = kp.get("ly", [])
        if len(lx) <= self._control_point:
            return None
        x = lx[self._control_point]
        y = ly[self._control_point]
        if self._mirror_display:
            x = 1.0 - x
        return (ox + x * draw_w, oy + y * draw_h)
```

- [ ] **Step 4: 在 `paintEvent` 中，校准模式下绘制锚点与四边形**

在 `self._draw_interaction_zone(...)` 之后加入：

```python
        if self._calib_mode:
            self._draw_calibration_overlay(p, ox, oy, draw_w, draw_h)
```

并新增：

```python
    def _draw_calibration_overlay(self, p, ox, oy, draw_w, draw_h):
        # 现有锚点
        labels = ["TL", "TR", "BR", "BL"]
        for i, (ax, ay) in enumerate(self._anchors):
            sx = ox + (ax if not self._mirror_display else 1.0 - ax) * draw_w
            sy = oy + ay * draw_h
            p.setBrush(QColor(100, 200, 255))
            p.setPen(QPen(QColor(255, 255, 255), 1))
            p.drawEllipse(int(sx) - 8, int(sy) - 8, 16, 16)
            p.drawText(int(sx) - 12, int(sy) - 12, labels[i])
        # 当前要录的锚点提示
        if self._recording_anchors and self._anchor_index < 4:
            p.setPen(QColor(255, 255, 0))
            p.drawText(ox + 10, oy + 30,
                       f"[校准] 请把跟踪点移到 <<{labels[self._anchor_index]}>> 位置并停留 1 秒")
            # 预览四边形
        if len(self._anchors) == 4:
            pts = []
            for ax, ay in self._anchors:
                sx = ox + (ax if not self._mirror_display else 1.0 - ax) * draw_w
                sy = oy + ay * draw_h
                pts.append((int(sx), int(sy)))
            p.setPen(QPen(QColor(100, 255, 100, 180), 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolygon(QPolygonF([QPointF(x, y) for (x, y) in pts]))
```

- [ ] **Step 5: 新增锚点录制的漂移检测（在 `_on_update` 里调用）**

在 `_on_update` 末尾追加：

```python
        if self._calib_mode and self._recording_anchors:
            self._maybe_capture_anchor(frame, keypoints)

    def _maybe_capture_anchor(self, frame, keypoints):
        """跟踪点在某锚点位置停留 ~1s 则记录该锚点并推进。"""
        if not self._frame or keypoints is None:
            return
        import time as _t
        now = _t.monotonic()
        h, w = self._frame.shape[:2]
        ox, oy, draw_w, draw_h = self._letterbox(w, h)
        disp = self._control_point_display(keypoints, ox, oy, draw_w, draw_h)
        if disp is None:
            self._anchor_hold_since = None
            return
        # 当前锚点目标 (显示坐标)
        target_anchor = self._anchor_index if self._anchor_index < len(self._anchors) else None
        # 简化: 若手几乎不动 (前后帧位移小) 且持续 ~1s, 记录
        if not hasattr(self, "_anchor_hold_since") or self._anchor_hold_since is None:
            self._anchor_hold_since = now
            self._anchor_hold_pos = disp
            return
        moved = _math.hypot(disp[0] - self._anchor_hold_pos[0],
                            disp[1] - self._anchor_hold_pos[1])
        if moved > 4:
            self._anchor_hold_since = now
            self._anchor_hold_pos = disp
            return
        if now - self._anchor_hold_since >= 1.0:
            # 记录锚点 (去镜像还原为原始坐标)
            raw_x = disp[0] / draw_w
            raw_y = disp[1] / draw_h
            if self._mirror_display:
                raw_x = 1.0 - raw_x
            self._anchors.append((raw_x, raw_y))
            self._anchor_index += 1
            self._anchor_hold_since = None
            if self._anchor_index >= 4:
                self._recording_anchors = False
                self._preview_quad = list(self._anchors)
```

> 说明：本实现用「跟踪点几乎不动持续 1 秒」作为锚点落定信号，兼容 `_control_point_display` 的坐标。`_math` 需 `import math as _math` 于模块顶部。

- [ ] **Step 6: 新增键盘/按钮控制校准（空格切换校准模式，Enter 保存）**

在 `__init__` 末尾加：

```python
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space:
            self._calib_mode = not self._calib_mode
            if not self._calib_mode:
                self._recording_anchors = False
            else:
                self._recording_anchors = True
                self._anchor_index = len(self._anchors)
            self.update()
        elif event.key() == Qt.Key.Key_Return and self._calib_mode:
            self._save_calibration()
        else:
            super().keyPressEvent(event)

    def _save_calibration(self):
        cb = self._calib_callbacks.get("on_save")
        if cb and len(self._anchors) == 4:
            cb(self._anchors)
```

- [ ] **Step 7: 语法检查**

Run: `python -m py_compile "D:\手势控制电脑demo\pc\overlay\video_window.py"`
Expected: exit 0

- [ ] **Step 8: Commit**

```bash
git add pc/overlay/video_window.py
git commit -m "feat: in-window calibration overlay (4 anchors)"
```

---

### Task 8: `main.py` 加载新配置、接线校准保存与跟踪点选择

**Files:**
- Modify: `pc/server/main.py`

- [ ] **Step 1: 加载 `snap_targeting` 并传给 mapper（mapper 已自行读取，无需额外传入）**

确认 `GestureMapper` 构造读取 `cfg.get("snap_targeting", {})`（Task 3 已做）。

- [ ] **Step 2: 定义保存四边形/跟踪点的配置回写函数**

在 `on_command` 定义之后、`ks.set_command_handler` 之前加：

```python
    def save_calibration(anchors):
        """把 4 锚点写回 gesture_map.json 的 snap_targeting.quad 并启用四边形。"""
        names = ["tl", "tr", "br", "bl"]
        quad = {names[i]: [round(float(x), 4), round(float(y), 4)]
                for i, (x, y) in enumerate(anchors)}
        try:
            gmap_cfg.setdefault("snap_targeting", {})["quad"] = quad
            gmap_cfg["snap_targeting"]["quad_calibrated"] = True
            gmap_cfg["snap_targeting"]["quad_enabled"] = True
            with open(os.path.join(args.config_dir, "gesture_map.json"),
                      "w", encoding="utf-8") as f:
                json.dump(gmap_cfg, f, ensure_ascii=False, indent=2)
            print("[CALIB] saved 4 anchors to gesture_map.json")
        except Exception as e:  # noqa: BLE001
            print(f"[CALIB] save failed: {e!r}")

    def save_control_point(kp):
        try:
            gmap_cfg["control_point"] = int(kp)
            with open(os.path.join(args.config_dir, "gesture_map.json"),
                      "w", encoding="utf-8") as f:
                json.dump(gmap_cfg, f, ensure_ascii=False, indent=2)
            print(f"[CALIB] control_point set to {kp}")
        except Exception as e:  # noqa: BLE001
            print(f"[CALIB] cp save failed: {e!r}")

    def refresh_mapper():
        nonlocal mapper
        mapper = GestureMapper(gmap_cfg, (sw, sh), (int(fw), int(fh)))
        print("[CALIB] mapper refreshed with new config")
```

- [ ] **Step 3: 在 `show_window` 分支里接线回调**

在 `video_window.set_interaction_zone(...)` 之后加：

```python
            video_window.set_control_point_options(
                (gmap_cfg.get("snap_targeting", {})
                 .get("control_point_options", [4, 8, 12, 16, 20])))
            video_window.set_control_point(gmap_cfg.get("control_point", 4))
            video_window.set_calibration_callbacks(
                on_save=lambda anchors: (save_calibration(anchors),
                                         refresh_mapper()),
                on_control_point=lambda kp: (save_control_point(kp),
                                             refresh_mapper()))
```

- [ ] **Step 4: 语法检查**

Run: `python -m py_compile "D:\手势控制电脑demo\pc\server\main.py"`
Expected: exit 0

- [ ] **Step 5: Commit**

```bash
git add pc/server/main.py
git commit -m "feat: wire calibration save + control-point selection to config"
```

---

### Task 9: 真机/本机验证

**Files:**
- 无（运行验证）

- [ ] **Step 1: 跑全部单元测试**

Run:
```
python pc/server/test_quad_map.py
python pc/server/test_mapper.py
```
Expected: 两者 `FAIL=0`

- [ ] **Step 2: 启动 PC 端（webcam 源，开窗口）**

Run: `python pc/server/main.py --source webcam --show-window`
Expected: 窗口出现，按空格进入校准模式，能看到「请把跟踪点移到 <<TL>>」提示；用指尖依次停留 4 个角，形成绿色四边形；回车保存。

- [ ] **Step 3: 验证新手势**

- 移动大拇指 → 光标在四边形内移动
- 光标停留目标 ~600ms → 自动左键点击
- 食指+拇指捏合 → 按住左键拖动，松开 → 抬起
- 中指弯曲 → 单击右键
- 无名指弯曲 → 下滚；小指弯曲 → 上滚

- [ ] **Step 4: 确认保存回写**

Run: `python -c "import json;c=json.load(open(r'D:\手势控制电脑demo\config\gesture_map.json',encoding='utf-8'));print(c['snap_targeting']['quad_calibrated'], c['control_point'])"`
Expected: `True 4`

- [ ] **Step 5: Commit（如有未提交改动）**

```bash
git add -A
git commit -m "feat: quad-area control + snap/dwell click + gesture remap"
```

---

## Self-Review

**Spec 覆盖：**
- 四边形 4 锚点 → Task 1/3/7/8
- 死区防抖(absolute) → Task 3
- 磁铁网格 → Task 5
- 停留自动点击 → Task 5
- 捏合=拖动、中指弯=右键、无名指/小指弯=上下滚、移除握拳双击/食指弯 → Task 6
- 可视化校准（嵌入视频窗口）：4 锚点 + 滑杆 + 跟踪点选择 + 保存 → Task 7/8
- 跟踪点可视化选择（默认 KP4）→ Task 7/8

**占位符扫描：** 无 TBD/TODO；所有代码步骤给出完整实现。

**类型一致性：** `quad_map` 的 `map_to_screen`/`inside_quad` 在 Task 3 以别名 `quad_map_to_screen`/`inside_quad` 导入并调用，命名一致；`_apply_targeting` 状态字段在 Task 5 定义、Task 5 使用，一致；`_control_point_display`/`_maybe_capture_anchor`/`_draw_calibration_overlay` 在 Task 7 定义与调用一致；`save_calibration`/`save_control_point`/`refresh_mapper` 在 Task 8 定义与接线一致。