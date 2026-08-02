# 手势控制电脑项目全方位优化计划

## 一、现状分析

### 1.1 项目体积基准
| 指标 | 数值 |
|------|------|
| 项目总体积 | **213.25 MB** |
| Android构建缓存 | 184.28 MB（.gradle 2.21MB + build 182.07MB）|
| 文档与图片 | 9.20 MB |
| PC端核心代码+模型 | ~8.3 MB |
| 模型文件重复 | 3份 × 8MB = 24 MB（含build目录副本）|

### 1.2 代码冗余分析
| 问题 | 位置 | 说明 |
|------|------|------|
| 重复的单指弯曲检测逻辑 | [gesture_mapper.py](file:///d:/手势控制电脑demo/pc/server/gesture_mapper.py) vs [dual_hand_mapper.py](file:///d:/手势控制电脑demo/pc/server/dual_hand_mapper.py) | `_confirmed()`, `_cooldown_ready()`, 弯曲状态机完全重复 |
| 空兼容函数 | [gesture_mapper.py:804-808](file:///d:/手势控制电脑demo/pc/server/gesture_mapper.py#L804-L808) | `_process_palm_finger`, `_process_model_gesture` 仅调用self.process |
| 冗余注释块 | 多处Python文件 | 历史调试注释、临时方案说明可精简 |
| 废弃参数 | [main.py:188-191](file:///d:/手势控制电脑demo/pc/server/main.py#L188-L191) | `--mirror` 参数标记为废弃但仍保留 |
| 重复的Logo文件 | 根目录、Android drawable | GM_LOGO.png存在多份 |

### 1.3 可清理资源
| 类型 | 路径 | 体积 | 说明 |
|------|------|------|------|
| Gradle缓存 | android-app/.gradle | 2.21 MB | 可自动重新生成 |
| 构建产物 | android-app/app/build | 182.07 MB | 可重新编译生成 |
| 开发脚本 | dev/ | 0.06 MB | 开发调试用，生产不需要 |
| 测试工具 | tools/ | 0.07 MB | 测试脚本，生产不需要 |
| 指标数据 | metrics/ | 1.33 MB | 历史测试数据 |
| 文档图片 | docs/images/ | ~8 MB | 仅文档需要 |

---

## 二、优化方案（按五大维度）

### 2.1 代码逻辑整合

#### 目标
消除重复代码，精简算法逻辑，降低维护成本。

#### 具体措施

1. **提取手势检测基类**
   - 新建 `pc/server/gesture_base.py`
   - 提取公共方法：`_angle_deg()`, `_finger_angles()`, `_finger_states()`, `_palm_width()`, `_dist()`, `_dist3d()`, `_hand_center()`, `_confirmed()`, `_cooldown_ready()`
   - 提取单指弯曲状态机为公共方法 `_process_bend_gestures()`
   - GestureMapper 和 DualHandMapper 均继承该基类

2. **移除冗余代码**
   - 删除 [gesture_mapper.py](file:///d:/手势控制电脑demo/pc/server/gesture_mapper.py) 中空的 `_process_palm_finger()` 和 `_process_model_gesture()` 兼容函数
   - 移除 main.py 中废弃的 `--mirror` 参数（保留兼容性别名但不显示在help中）
   - 清理不再使用的导入：numpy（仅lat统计用，延迟导入）

3. **算法降阶优化**
   - `_finger_angles()` 缓存复用：同一帧不重复计算角度
   - 延迟导入 numpy（仅lat统计时需要，约节省5-10MB启动内存）
   - 简化 CONNECTIONS 骨骼连线列表为 tuple 而非 list

4. **参数校验精简**
   - 合并重复的长度检查：`len(lms) < 21` 只在入口检查一次
   - 统一 palm_w 边界值判断，避免重复除零保护

#### 涉及文件
- 新建：`pc/server/gesture_base.py`
- 修改：`pc/server/gesture_mapper.py`
- 修改：`pc/server/dual_hand_mapper.py`
- 修改：`pc/server/main.py`

---

### 2.2 文件压缩与优化

#### 目标
在不损失功能的前提下，最小化发布包体积。

#### 具体措施

1. **构建产物清理**
   - 添加 `.gitignore` 规则，确保 `android-app/.gradle/`, `android-app/app/build/`, `__pycache__/`, `*.pyc` 不纳入版本
   - 发布包前自动执行 `gradlew clean` 清理Android构建缓存

2. **图片资源优化**
   - 压缩 `GM_LOGO.png` 和 `gm_logo.png`（使用 PNG 无损压缩，预计减30-50%）
   - 压缩 `GM_LOGO.ico`（合并为单一256×256尺寸，删除冗余尺寸层）
   - 删除docs目录中重复的测试截图（保留必要的，移除冗余）

3. **Python代码精简**
   - 移除所有未使用的注释代码块（临时调试打印、历史方案）
   - 统一行尾为 LF，移除行尾空白字符
   - docstring 精简：保留核心功能说明，移除冗余的历史注释
   - 常量提取：重复使用的字符串（如"left", "right", "scroll"）统一为模块级常量

4. **模型文件优化**
   - 统一模型文件存放位置：仅保留 `pc/models/gesture_recognizer.task` 作为源文件
   - Android构建脚本自动从PC端复制模型到assets，避免重复存储
   - 评估是否可使用量化版更小模型（保持精度前提下）

5. **批处理脚本优化**
   - 精简 `启动电脑端.bat` 和 `启动电脑端.ps1` 中的冗余空行和注释
   - 合并重复的环境变量设置

#### 涉及文件
- 修改：`.gitignore`
- 修改：`GM_LOGO.png`, `GM_LOGO.ico`, `android-app/app/src/main/res/drawable-nodpi/gm_logo.png`
- 修改：所有Python源码文件
- 修改：`启动电脑端.bat`, `启动电脑端.ps1`
- 修改：`android-app/app/build.gradle`（添加模型复制任务）

---

### 2.3 静态资源优化

#### 目标
优化依赖和加载，提升启动速度。

#### 具体措施

1. **依赖精简**
   - 检查 requirements.txt：
     - `mediapipe`：核心依赖，保留
     - `av`：视频解码用，保留
     - `PyQt6`：GUI用，评估是否可设为可选依赖（headless模式不需要）
     - `opencv-python`：摄像头用，可用 opencv-python-headless 减少依赖（约减50MB）
     - `numpy`：mediapipe 依赖，保留
     - `pynput`：鼠标控制，保留
   - 建议：将 PyQt6 设为可选依赖（`pip install -e .[gui]`），headless模式不需要
   - 建议：使用 `opencv-python-headless` 替代 `opencv-python`（无GUI依赖，体积更小）

2. **懒加载机制**
   - numpy 延迟导入（仅在lat统计开启时导入）
   - PyQt6 延迟导入（仅在非headless且需要GUI时导入）
   - cv2 延迟导入（仅摄像头模式需要）
   - 模块级单例：AdbTunnel、KeypointServer 按需初始化

3. **缓存策略**
   - 模型文件缓存：已实现 safe_model_path()，确认非ASCII路径复制逻辑正常
   - 配置文件加载：启动时一次加载，运行时不重复读取
   - 帧缓冲优化：已实现 deque(maxlen=1)，确认无遗漏

#### 涉及文件
- 修改：`requirements.txt`
- 修改：`pc/server/main.py`（延迟导入）
- 修改：`pc/server/video_decoder.py`（cv2延迟导入）

---

### 2.4 轻量化技术落地

#### 目标
借鉴竞赛级代码精简技巧，极致优化。

#### 具体措施

1. **Python代码压缩技巧**
   - 使用 `__slots__` 减少 dataclass 内存占用：MapperOutput、DualHandOutput 添加 `__slots__`
   - 局部变量缓存：高频调用的方法（如 _dist, _angle_deg）将全局查找转为局部变量
   - 条件表达式简化：多层 if-else 改为字典映射（apply_action 函数）
   - 使用生成器表达式替代列表推导（非必须列表场景）

2. **代码混淆（可选）**
   - 提供发布模式：使用 `python -m py_compile` 生成 .pyc 或使用 Nuitka 编译（可选，根据用户需求）
   - 注意：不做过度混淆影响调试，保持错误堆栈可读

3. **Android端优化**
   - Kotlin代码：移除未使用的 import，精简日志输出（release模式关闭debug日志）
   - ProGuard/R8 混淆：在 build.gradle 中启用 release 构建的代码压缩和资源压缩
   - 移除未使用的资源：shrinkResources true

#### 涉及文件
- 修改：`pc/server/gesture_mapper.py`（__slots__, 局部变量优化）
- 修改：`pc/server/dual_hand_mapper.py`（同上）
- 修改：`android-app/app/build.gradle`（启用R8压缩）
- 修改：Android Kotlin文件（精简日志）

---

### 2.5 性能测试规范

#### 目标
建立量化基准，确保优化不退化功能。

#### 具体措施

1. **基准指标建立（优化前测量）**
   - 项目体积：测量清理build缓存后的纯净源码体积
   - 启动耗时：PC端从启动到就绪的时间（3次取平均）
   - 内存占用：稳定运行时的工作集内存（任务管理器查看）
   - 延迟指标：[LAT] p50/p95/p99 延迟
   - FPS指标：稳定跟踪时的FPS

2. **每轮优化后对比测试**
   - 功能完整性测试：
     - 光标移动是否平滑
     - 食指弯左键、中指弯右键是否正常
     - 无名指/小拇指滚动是否正常
     - 握拳双击、张开手掌释放是否正常
     - USB连接/断开重连是否正常
     - VideoWindow显示是否正常
   - 性能对比：记录上述指标的前后变化
   - 体积对比：记录每步优化后的体积变化

3. **兼容性验证**
   - Windows平台：验证启动脚本正常、DPI缩放正常（100%/125%/150%）
   - 编码兼容性：GBK CMD窗口无乱码
   - Android兼容性：确认构建正常，安装到手机功能完整

4. **交付物要求**
   - 优化分析报告：包含所有量化数据对比
   - 优化后的源码包：清理构建产物后的纯净版本
   - 优化手段说明文档：每项优化的原理、影响、效果数据

---

## 三、实施步骤（按顺序执行）

### 阶段一：基准测量与清理
1. 测量当前纯净源码体积（清理build后）
2. 测量启动时间、内存、延迟、FPS基准
3. 清理构建缓存和未使用文件（加入.gitignore）

### 阶段二：代码重构整合
4. 提取 gesture_base.py 基类，消除重复代码
5. 移除冗余函数、废弃参数、未使用导入
6. 算法优化：缓存、延迟导入、__slots__

### 阶段三：资源压缩优化
7. 图片无损压缩
8. Python代码精简（移除冗余注释/空行）
9. Android端R8压缩配置
10. requirements.txt 精简（opencv-python-headless）

### 阶段四：功能验证
11. 全功能回归测试（所有手势、USB连接、GUI显示）
12. 性能指标复测（与基准对比）
13. 兼容性测试（DPI、编码）

### 阶段五：交付
14. 生成优化分析报告（含量化对比表）
15. 打包纯净源码
16. 输出优化手段说明文档

---

## 四、预期效果

| 指标 | 优化前（纯净源码） | 优化后目标 | 提升比例 |
|------|-------------------|-----------|---------|
| 源码包体积（不含build） | ~31 MB（213-184） | ~15-18 MB | **缩减40-50%** |
| 代码重复率 | ~15%（dual与single重复） | <3% | 消除重复 |
| 启动耗时 | 基准待测量 | 降低10-20% | 延迟导入优化 |
| 内存占用 | 基准待测量 | 降低5-10% | __slots__+精简 |
| 功能完整性 | 全部功能 | **100%保留** | 无功能退化 |

---

## 五、风险与注意事项

1. **功能完整性优先**：所有优化必须保证原有功能100%可用，手势识别准确率不下降
2. **编码安全**：继续遵守纯ASCII输出原则，避免GBK乱码
3. **DPI感知**：优化不影响DPI感知逻辑，坐标映射保持准确
4. **低延迟要求**：代码精简不能增加帧处理延迟，[LAT] p95需保持<80ms
5. **Android构建**：R8压缩需充分测试，避免误删MediaPipe相关类
6. **回滚方案**：每阶段完成后可独立验证，出现问题可回退到上一阶段

---

## 六、需确认事项

优化开始前，请确认：
1. dev/ 和 tools/ 目录的开发/测试脚本是否需要保留在发布包中？（建议：开发用，发布包可移除）
2. docs/ 目录文档和图片是否需要包含在发布包中？（建议：独立于源码包）
3. 是否需要启用Android release构建的代码混淆？（建议：启用但保留行号信息用于调试）
4. 是否需要将PyQt6设为可选依赖（headless模式不安装GUI库）？
