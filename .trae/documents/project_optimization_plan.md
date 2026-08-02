# 手势控制电脑项目全方位优化计划（v2 更新版）

## 一、现状分析（基于最新代码扫描）

### 1.1 项目体积基准（2026-08-03 更新）
| 指标 | 数值 | 变化说明 |
|------|------|---------|
| 项目总体积（含build） | **204.17 MB** | docs/images已删除，减少约9MB |
| Android构建缓存 | 184.28 MB（.gradle 2.21MB + build 182.07MB）| 可重新生成 |
| 文档 | 0.12 MB | 仅剩md文档，图片已清理 |
| PC端核心代码+模型 | ~8.3 MB | |
| 纯净源码体积（不含build/cache）| **~19.9 MB** | 计算：204 - 184.3 |
| 模型文件存储 | 2份源码 × 8MB = 16 MB | pc/models/ + android-app/assets/ |

### 1.2 核心运行时引用链证据（必须保留）

**启动入口：**
- [启动电脑端.bat](file:///d:/手势控制电脑demo/启动电脑端.bat) / [启动电脑端.ps1](file:///d:/手势控制电脑demo/启动电脑端.ps1)

**bat脚本直接引用的文件：**
- `pc/server/main.py` → Python主入口
- `dev/_build_console_icon.py` → 构建控制台图标（被bat调用）
- `dev/_set_console_icon.py` → 设置窗口图标（被bat调用）
- `dev/logs/` → 日志输出目录（_last_run.log）
- `GM_LOGO.ico` → 控制台图标
- `GM_LOGO.png` → VideoWindow logo水印

**main.py 直接依赖（核心运行时）：**
- `pc/server/`: adb_tunnel.py, video_decoder.py, hand_tracker.py, gesture_mapper.py, dual_hand_mapper.py, mouse_controller.py, keypoint_server.py
- `pc/overlay/`: cursor_state.py, gaze_overlay.py（可选--overlay）, video_window.py（可选--show-window）
- `config/`: gesture_map.json, overlay.json
- `pc/models/gesture_recognizer.task` → MediaPipe模型文件

**Android端核心：**
- `android-app/app/src/main/` 下所有代码、资源、assets
- `android-app/app/build.gradle`, `build.gradle`, `settings.gradle`, `gradle.properties`

### 1.3 代码冗余分析
| 问题 | 位置 | 说明 |
|------|------|------|
| 重复的单指弯曲检测逻辑 | [gesture_mapper.py](file:///d:/手势控制电脑demo/pc/server/gesture_mapper.py) vs [dual_hand_mapper.py](file:///d:/手势控制电脑demo/pc/server/dual_hand_mapper.py) | `_confirmed()`, `_cooldown_ready()`, 弯曲状态机、手指角度计算完全重复 |
| 重复的骨骼连线定义 | [gesture_mapper.py:58-65](file:///d:/手势控制电脑demo/pc/server/gesture_mapper.py#L58-L65) vs [video_window.py:14-21](file:///d:/手势控制电脑demo/pc/overlay/video_window.py#L14-L21) | HAND_CONNECTIONS 完全重复定义 |
| 空兼容函数 | [gesture_mapper.py:804-808](file:///d:/手势控制电脑demo/pc/server/gesture_mapper.py#L804-L808) | `_process_palm_finger`, `_process_model_gesture` 仅调用self.process |
| 冗余注释块 | 多处Python文件 | 大段历史调试注释、编码修复根因分析（可精简为单行注释）|
| 废弃参数 | [main.py:188-191](file:///d:/手势控制电脑demo/pc/server/main.py#L188-L191) | `--mirror` 参数标记为废弃但仍在help中显示 |
| numpy顶层导入 | [main.py:26](file:///d:/手势控制电脑demo/pc/server/main.py#L26) | 仅lat统计分支使用，应延迟导入 |

### 1.4 独立工具/测试文件清单（引用链证据）

| 文件/目录 | 类型 | 引用状态 | 说明 |
|-----------|------|---------|------|
| `pc/server/test_*.py` | 单元测试 | 无运行时引用 | 开发测试用 |
| `pc/server/selftest.py` | 自测工具 | 无运行时引用 | 独立运行 |
| `pc/server/analyze_metrics.py` | 指标分析 | 无运行时引用 | 独立工具，命令行调用 |
| `pc/server/capture_stream.py` | 抓流工具 | 无运行时引用 | 独立调试工具 |
| `pc/server/diag_stream.py` | 诊断工具 | 无运行时引用 | 独立调试工具 |
| `pc/server/gui.py` | 独立GUI | 无运行时引用 | 看起来是旧版GUI启动器 |
| `pc/overlay/smoke_test.py` | 冒烟测试 | 无运行时引用 | 测试用 |
| `tools/` 整个目录 | 测试/验证 | 无运行时引用 | 各类test/verify/analyze脚本 |
| `metrics/` 整个目录 | 历史数据 | 无运行时引用 | 测试产生的csv/jsonl |
| `dev/_lat_*.bat`, `dev/_run_*.ps1`, `dev/_test_*.bat`, `dev/_validate_*.py` | 开发脚本 | 无运行时引用 | 除_build_console_icon.py和_set_console_icon.py外，其余均为开发调试用 |
| `docs/` 目录 | 文档 | 无运行时引用 | 开发文档 |
| `android-app/.gradle/` | Gradle缓存 | 可重新生成 | |
| `android-app/app/build/` | 构建产物 | 可重新生成 | 占182MB |
| `android-app/build_log.txt` | 构建日志 | 可重新生成 | |
| `__pycache__/`, `*.pyc` | Python缓存 | 可重新生成 | |

---

## 二、分层优化策略（核心原则：引用链为依据，不盲目删除）

### 清理分层策略：
1. **第一层（可直接删除/加入gitignore）**：构建缓存、__pycache__、*.pyc、build目录
2. **第二层（发布包排除，开发保留）**：test_*.py、tools/、metrics/、docs/、dev/下除核心2个脚本外的文件
3. **第三层（代码重构精简）**：重复代码合并、冗余删除、算法优化、延迟导入
4. **第四层（资源压缩）**：图片压缩、依赖精简、Android R8压缩

---

## 三、优化方案（按五大维度）

### 3.1 代码逻辑整合

#### 目标
消除重复代码，精简算法逻辑，降低维护成本，不影响功能。

#### 具体措施

1. **提取手势检测基类**
   - 新建 `pc/server/gesture_base.py`
   - 提取公共常量：FINGER_EXTENDED_ANGLE, THUMB_EXTENDED_ANGLE, PINCH_*阈值, CONNECTIONS
   - 提取公共方法：
     - 几何计算：`_dist()`, `_dist3d()`, `_angle_deg()`, `_hand_center()`, `_palm_width()`
     - 手指状态：`_finger_angles()`, `_finger_states()`, `_is_pinch_candidate()`, `_fist()`
     - 防抖确认：`_confirmed()`, `_cooldown_ready()`
     - **单指弯曲状态机**：提取为 `_process_bend_actions()` 公共方法（消除dual/single最核心重复）
   - GestureMapper 和 DualHandMapper 均继承该基类
   - video_window.py 从基类导入 CONNECTIONS 和 HAND_COLORS，消除重复定义

2. **移除冗余代码**
   - 删除 [gesture_mapper.py](file:///d:/手势控制电脑demo/pc/server/gesture_mapper.py) 中空的 `_process_palm_finger()` 和 `_process_model_gesture()` 兼容函数
   - 清理main.py中废弃的 `--mirror` 参数：保留解析兼容性但不显示在help中
   - 移除未使用的导入，清理冗余变量

3. **算法降阶与性能优化**
   - `_finger_angles()` 缓存复用：同一帧只计算一次，不重复调用
   - numpy延迟导入：从顶层import移到lat统计分支内（节省启动内存5-10MB）
   - apply_action函数优化：if-elif链改为字典分发（微优化，代码更整洁）
   - CONNECTIONS等常量定义为tuple而非list（微小性能提升）
   - 高频方法局部变量缓存：如self._sw, self._sh等实例属性在热点路径缓存为局部变量

4. **参数校验精简**
   - 合并重复的len(lms)边界检查
   - 统一palm_w除零保护逻辑
   - 移除冗余的None检查

#### 涉及文件
- 新建：`pc/server/gesture_base.py`
- 修改：`pc/server/gesture_mapper.py`
- 修改：`pc/server/dual_hand_mapper.py`
- 修改：`pc/server/main.py`
- 修改：`pc/overlay/video_window.py`

---

### 3.2 文件压缩与优化

#### 目标
在不损失功能的前提下，最小化发布包体积，清理构建产物。

#### 具体措施

1. **构建产物清理（第一层，最安全）**
   - 更新 `.gitignore`，确保以下内容不纳入版本：
     - `android-app/.gradle/`
     - `android-app/app/build/`
     - `**/__pycache__/`
     - `**/*.pyc`
     - `**/*.pyo`
     - `dev/logs/*.log`
     - `_last_run.log`
     - `.DS_Store`, `Thumbs.db`
   - 提供 `clean.bat` / `clean.ps1` 脚本一键清理缓存（可选）

2. **图片资源优化**
   - 无损压缩 `GM_LOGO.png`, `android-app/app/src/main/res/drawable-nodpi/gm_logo.png`（预计减少30-50%体积）
   - 优化 `GM_LOGO.ico`：检查是否包含冗余尺寸层，只保留必要尺寸
   - 注意：docs/images已删除，无需再处理

3. **Python代码精简（不改变逻辑）**
   - 移除代码中注释掉的旧代码块、临时调试print
   - 精简过长的多行注释：保留关键WHY注释，移除大段历史方案说明（可保留关键修复点的单行注释）
   - 统一代码格式：移除行尾空白，统一缩进（不做强制PEP8重排，避免大diff）
   - 重复字符串常量提取：如"left"/"right"/"scroll"/"press"/"release"等统一为模块级常量

4. **模型文件优化**
   - 评估：Android构建时自动从pc/models复制到assets，避免源码中存两份
   - 修改android-app/app/build.gradle，添加preBuild任务自动复制模型
   - 这样源码中只需保留pc/models/一份，android/assets/下的加入.gitignore
   - **风险提示**：此改动会改变Android构建流程，需测试确认

5. **启动脚本优化**
   - 精简bat/ps1中的冗余空行
   - 保留所有关键注释（特别是编码修复的核心原因说明，避免后人踩坑）
   - 确保dev/logs目录自动创建，不存在时不报错

#### 涉及文件
- 修改：`.gitignore`
- 修改（压缩）：`GM_LOGO.png`, `GM_LOGO.ico`, `android-app/app/src/main/res/drawable-nodpi/gm_logo.png`
- 修改：所有Python核心源码文件（仅精简注释/空行/重复代码）
- 修改：`启动电脑端.bat`, `启动电脑端.ps1`
- 修改：`android-app/app/build.gradle`（添加模型复制任务，可选）

---

### 3.3 静态资源与依赖优化

#### 目标
优化依赖和加载，提升启动速度，减少内存占用。

#### 具体措施

1. **依赖精简（谨慎评估）**
   - requirements.txt评估：
     - `mediapipe`：核心依赖，保留
     - `av`：视频解码用，保留
     - `PyQt6`：GUI依赖，**暂不改为可选**（因为默认模式2需要show-window）
     - `opencv-python`：评估改为 `opencv-python-headless`
       - 注意：headless版本不包含cv2.imshow等GUI函数，但本项目只用来读摄像头/处理帧，不用imshow
       - 预计减少安装体积30-50MB
       - **需测试**：确认hand_tracker.py和video_decoder.py在headless版本下正常工作
     - `numpy`：mediapipe依赖，保留
     - `pynput`：鼠标控制，保留
   - 建议：先测试opencv-python-headless兼容性，确认无误后再切换

2. **懒加载机制**
   - numpy延迟导入：main.py中从顶层移到lat统计使用处（仅开启--latency-stats时需要）
   - cv2延迟导入：hand_tracker.py和video_decoder.py中，模块首次使用时导入
   - PyQt6延迟导入：仅在非headless且需要GUI时导入（当前已做到在if not args.headless内导入，确认完善）
   - 确认模块级单例初始化：AdbTunnel、HandTracker等按需创建

3. **缓存策略优化**
   - 模型文件safe_model_path()逻辑保留并验证
   - 配置文件启动时一次加载，不重复读取
   - 帧缓冲deque(maxlen=1)逻辑确认正确，无其他队列积累问题

#### 涉及文件
- 修改：`requirements.txt`（opencv-python-headless待测试）
- 修改：`pc/server/main.py`（numpy延迟导入）
- 修改：`pc/server/hand_tracker.py`（cv2延迟导入）
- 修改：`pc/server/video_decoder.py`（cv2延迟导入确认）

---

### 3.4 轻量化技术落地

#### 目标
借鉴竞赛级精简技巧，在保证可读性和可维护性的前提下优化。

#### 具体措施

1. **Python微优化（保持可读性）**
   - MapperOutput、DualHandOutput添加 `__slots__`：减少dataclass内存占用
   - 热点路径局部变量缓存：如在process()方法开头将频繁访问的self.xxx缓存为局部变量
   - apply_action分发优化：if-elif改为字典映射（代码更简洁）
   - 避免热点路径中重复计算：如每帧都要用到的屏幕尺寸、归一化系数等预计算缓存

2. **Android端优化**
   - Kotlin代码：
     - 移除未使用的import
     - 统一日志tag：使用BuildConfig.DEBUG控制日志输出，release版自动关闭debug日志
   - 在android-app/app/build.gradle中配置：
     - buildTypes.release启用minifyEnabled true（R8代码压缩）
     - 启用shrinkResources true（资源压缩）
     - 添加proguard-rules.pro保留MediaPipe相关类（避免误删）
   - **注意**：R8压缩需充分测试，避免运行时类找不到异常

3. **不做过度混淆**
   - Python端不做编译/混淆：保留.py源码便于调试和问题排查
   - 不做极限代码压缩：保持代码可读性，便于后续维护
   - 错误信息保持可读：ASCII tag策略保留，便于排查问题

#### 涉及文件
- 修改：`pc/server/gesture_mapper.py`（__slots__, 局部变量缓存）
- 修改：`pc/server/dual_hand_mapper.py`（同上）
- 修改：`android-app/app/build.gradle`（启用R8压缩，配置proguard）
- 新建：`android-app/app/proguard-rules.pro`（MediaPipe keep规则）
- 修改：Android Kotlin文件（日志控制）

---

### 3.5 性能测试规范与验收

#### 目标
建立量化基准，确保优化不退化功能，数据说话。

#### 具体措施

1. **基准指标建立（优化前测量）**
   先测量以下指标作为基准线：
   - **体积指标**：
     - 纯净源码包大小（清理build/cache后，不含.git, .trae）
     - PC端核心目录大小
   - **启动性能**：
     - 模式2（USB+show-window，默认模式）从启动到显示[SOURCE]Ready的时间（3次平均）
     - Python进程初始内存占用（启动后稳定值）
   - **运行时性能**：
     - [LAT] p50/p95/p99延迟（运行30秒稳定后取数据）
     - FPS稳定值
     - det_rate检测率
     - 稳定运行5分钟后的内存占用（工作集）

2. **每轮优化后必做测试**
   - **功能冒烟测试**（核心手势全覆盖）：
     1. 光标移动平滑无明显延迟
     2. 食指弯曲→按住左键，伸直→释放
     3. 中指弯曲→按住右键，伸直→释放
     4. 无名指弯曲→持续向下滚动
     5. 小拇指弯曲→持续向上滚动
     6. 握拳→双击
     7. 张开手掌→强制释放所有按键
     8. USB连接/断开重连正常
     9. VideoWindow正常显示骨骼和状态
     10. 方向翻转功能正常
   - **性能对比**：记录上述体积/启动/延迟/FPS/内存指标与基准对比
   - **无功能退化原则**：任何指标变差超过5%需回退分析原因

3. **兼容性验证**
   - Windows编码兼容性：启动脚本在默认GBK CMD窗口无乱码
   - DPI缩放：100%/125%/150%缩放下光标无偏移
   - Android端：debug构建可正常安装运行（release构建启用R8后单独测试）

4. **交付物**
   - 优化分析报告：Markdown格式，包含所有量化数据前后对比表
   - 优化后的源码：纯净版本（不含build/cache）
   - 优化变更清单：逐项列出改了什么、为什么改、效果如何

---

## 四、实施步骤（按顺序执行，每步验证）

### 阶段一：基准测量 + 第一层清理
1. 记录基准性能指标（体积、启动时间、延迟、FPS、内存）
2. 更新.gitignore，清理build缓存、__pycache__
3. 清理后重新测量纯净源码体积

### 阶段二：代码重构整合（核心重复消除）
4. 新建gesture_base.py基类，提取公共方法
5. 修改GestureMapper继承基类，消除重复
6. 修改DualHandMapper继承基类，消除重复
7. 修改video_window.py从基类导入公共常量
8. 移除冗余函数、废弃参数、顶层numpy导入
9. **单元测试验证**：运行test_mapper.py、test_align.py确保逻辑正确
10. 功能冒烟测试：核心手势全部验证通过
11. 测量重构后代码体积和性能变化

### 阶段三：算法优化与微优化
12. 添加__slots__，局部变量缓存等微优化
13. apply_action字典分发优化
14. 角度计算缓存复用
15. 测试验证，性能对比

### 阶段四：资源与依赖优化
16. 图片无损压缩
17. Python代码精简：移除注释掉的代码块、冗余空行
18. 测试opencv-python-headless兼容性（如无问题则切换）
19. Android端配置R8压缩和日志控制
20. 启动脚本精简（保留关键注释）

### 阶段五：全面验证与交付
21. 完整功能回归测试（所有手势+USB+GUI+边缘情况）
22. 最终性能指标测量，与基准对比
23. 兼容性测试（编码、DPI）
24. 生成优化分析报告（含量化数据表）
25. 整理纯净源码包
26. 输出变更清单和优化手段说明

---

## 五、预期效果（基于更新后的基准）

| 指标 | 优化前（基准） | 优化后目标 | 提升比例 |
|------|---------------|-----------|---------|
| 纯净源码体积（不含build）| ~19.9 MB | ~12-14 MB | **缩减30-40%** |
| - 模型文件 | ~16 MB（2份）| ~8 MB（1份+构建复制）| 减少50% |
| - Python代码 | ~1.5 MB | ~1.2 MB | 减少20% |
| - 图片资源 | ~0.4 MB | ~0.2 MB | 减少50% |
| Python代码重复率 | ~20%（dual与single大量重复）| <5% | 消除核心重复 |
| 启动耗时 | 基准待测量 | 降低10-15% | 延迟导入优化 |
| 内存占用 | 基准待测量 | 降低5-10% | __slots__ + 按需导入 |
| 功能完整性 | 全部功能 | **100%保留** | 无功能退化 |

---

## 六、风险与注意事项（基于经验教训更新）

1. **引用链证据原则**：删除任何文件前必须确认无引用，不做"一刀切"删除
   - dev目录保留`_build_console_icon.py`、`_set_console_icon.py`和`logs/`目录
   - 工具/测试文件仅在"发布包"中排除，开发仓库保留便于调试
2. **功能完整性优先**：所有优化必须保证原有功能100%可用，手势识别准确率不下降
3. **编码安全铁律**：继续遵守纯ASCII输出原则，避免GBK乱码；所有print用ASCII tag
4. **DPI感知**：优化不影响DPI感知逻辑，坐标映射保持准确
5. **低延迟要求**：代码精简不能增加帧处理延迟，[LAT] p95需保持<80ms
6. **Android R8风险**：R8压缩需充分测试，先debug验证，再测release；添加必要的keep规则
7. **opencv-python-headless风险**：先测试兼容性，确认cv2.imread、摄像头读取等功能正常后再切换
8. **回滚方案**：每阶段作为一个独立commit，出现问题可快速回退到上一稳定阶段
9. **测试先行**：重构前后都运行test_mapper.py单元测试，基础逻辑不变

---

## 七、需用户确认事项

优化开始前，请确认以下决策：

1. **发布包vs开发仓库**：开发仓库保留tools/、test_*.py等开发工具文件（便于调试），仅在打包发布时排除，对吗？
2. **模型文件单份存储**：是否修改Android构建脚本自动复制模型，源码中只保留pc/models/一份？（会改变构建流程）
3. **opencv-python-headless**：是否同意测试并切换到headless版本减少依赖体积？
4. **Android R8压缩**：是否配置release构建启用R8代码/资源压缩？
5. **docs/目录**：开发文档是否保留在仓库中？（建议保留，仅发布包排除）
