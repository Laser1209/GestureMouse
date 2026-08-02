"""
手势分类器 v4 - 核心逻辑单元测试
直接验证规则逻辑，不依赖坐标生成
"""

# 常量
FINGER_EXTENDED_ANGLE = 150.0
THUMB_EXTENDED_ANGLE = 140.0
THUMB_EXTENDED_DIST = 0.35
PINCH_DIST_THRESHOLD = 0.12
PINCH_MIN_ANGLE = 100.0
PINCH_MAX_ANGLE = 145.0


def classify_by_rules(index_angle, middle_angle, ring_angle, pinky_angle,
                      thumb_angle, thumb_to_index_dist,
                      thumb_to_index_tip_3d=1.0, thumb_to_middle_tip_3d=1.0,
                      index_to_middle_tip_3d=1.0):
    """
    根据规则直接分类
    
    参数说明:
    - 各手指角度: MCP-PIP-DIP 夹角 (度)
    - thumb_angle: CMC-MCP-IP 夹角 (度)
    - thumb_to_index_dist: 拇指指尖到食指根部的归一化距离
    - thumb_to_index_tip_3d: 拇指指尖到食指指尖的 3D 归一化距离
    - thumb_to_middle_tip_3d: 拇指指尖到中指指尖的 3D 归一化距离
    - index_to_middle_tip_3d: 食指指尖到中指指尖的 3D 归一化距离
    """
    
    # 1. 手指伸出判定
    is_index = index_angle > FINGER_EXTENDED_ANGLE
    is_middle = middle_angle > FINGER_EXTENDED_ANGLE
    is_ring = ring_angle > FINGER_EXTENDED_ANGLE
    is_pinky = pinky_angle > FINGER_EXTENDED_ANGLE
    
    # 2. 拇指判定
    is_thumb = (thumb_angle > THUMB_EXTENDED_ANGLE) and (thumb_to_index_dist > THUMB_EXTENDED_DIST)
    
    # 3. 捏合检测
    pinch = None
    
    if not is_thumb:  # 关键：拇指未独立伸出时才检测捏合
        # 检测拇指捏合 - 食指
        if PINCH_MIN_ANGLE <= index_angle <= PINCH_MAX_ANGLE:  # 食指半弯曲
            if thumb_to_index_tip_3d < PINCH_DIST_THRESHOLD:
                pinch = "Pinch_Thumb_INDEX"
        
        # 检测拇指捏合 - 中指
        if pinch is None and PINCH_MIN_ANGLE <= middle_angle <= PINCH_MAX_ANGLE:
            if thumb_to_middle_tip_3d < PINCH_DIST_THRESHOLD:
                pinch = "Pinch_Thumb_MIDDLE"
    
    # 4. 检查指尖成对捏合
    if pinch is None:
        if (PINCH_MIN_ANGLE <= index_angle <= PINCH_MAX_ANGLE and
            PINCH_MIN_ANGLE <= middle_angle <= PINCH_MAX_ANGLE):
            if index_to_middle_tip_3d < PINCH_DIST_THRESHOLD:
                pinch = "Pinch_INDEX_MIDDLE"
    
    # 5. 返回结果
    if pinch:
        return pinch
    
    ext_count = sum([is_thumb, is_index, is_middle, is_ring, is_pinky])
    
    if ext_count == 0:
        return "Fist"
    if is_thumb and is_index and is_middle and is_ring and is_pinky:
        return "Open_Palm"
    if ext_count == 1:
        if is_index: return "Index_Only"
        if is_middle: return "Middle_Only"
        if is_ring: return "Ring_Only"
        if is_pinky: return "Pinky_Only"
        if is_thumb: return "Thumb_Only"
    if ext_count == 2:
        if is_index and is_middle: return "Victory"
        if is_thumb and is_index: return "Pinch_Open"
        if is_thumb and is_middle: return "Thumb_Middle"
        if is_thumb and is_ring: return "Thumb_Ring"
        if is_thumb and is_pinky: return "Call_Me"
    if ext_count == 3:
        if is_index and is_middle and is_ring: return "Three_Fingers"
        if is_thumb and is_index and is_middle: return "Thumb_Index_Middle"
    
    return f"Unknown({ext_count})"


# ==========================================
# 单元测试
# ==========================================
print("=" * 70)
print("手势分类器 v4 - 规则逻辑单元测试")
print("=" * 70)

tests = [
    # 测试 1: 单指伸出-食指 (核心回归测试)
    {
        'name': '单指伸出-食指',
        'angles': (180, 80, 80, 80),  # index伸, 其他弯
        'thumb': (120, 0.25),  # 拇指弯 (角度<140, 距离<0.35)
        'dists': (1.0, 1.0, 1.0),  # 指尖距离远
        'expected': 'Index_Only',
        'no_pinch': True  # 不应有捏合
    },
    # 测试 2: 单指伸出-中指
    {
        'name': '单指伸出-中指',
        'angles': (80, 180, 80, 80),
        'thumb': (120, 0.25),
        'dists': (1.0, 1.0, 1.0),
        'expected': 'Middle_Only',
        'no_pinch': True
    },
    # 测试 3: 拇指独立伸出
    {
        'name': '拇指独立伸出',
        'angles': (80, 80, 80, 80),
        'thumb': (170, 0.60),  # 拇指伸
        'dists': (1.0, 1.0, 1.0),
        'expected': 'Thumb_Only',
        'no_pinch': True
    },
    # 测试 4: 拇指-食指捏合 (关键测试)
    {
        'name': '拇指-食指捏合',
        'angles': (125, 80, 80, 80),  # index半弯 (125°)
        'thumb': (120, 0.25),  # 拇指弯 (未独立伸出)
        'dists': (0.05, 1.0, 1.0),  # 拇指-食指指尖距离近 (0.05 < 0.12)
        'expected': 'Pinch_Thumb_INDEX',
        'has_pinch': True
    },
    # 测试 5: 拇指-中指捏合
    {
        'name': '拇指-中指捏合',
        'angles': (80, 130, 80, 80),  # middle半弯
        'thumb': (120, 0.25),
        'dists': (1.0, 0.06, 1.0),  # 拇指-中指指尖距离近
        'expected': 'Pinch_Thumb_MIDDLE',
        'has_pinch': True
    },
    # 测试 6: 食指-中指捏合 (非拇指)
    {
        'name': '食指-中指捏合',
        'angles': (120, 125, 80, 80),  # index, middle 半弯
        'thumb': (120, 0.25),
        'dists': (1.0, 1.0, 0.07),  # index-middle 指尖距离近
        'expected': 'Pinch_INDEX_MIDDLE',
        'has_pinch': True
    },
    # 测试 7: 张开手掌
    {
        'name': '张开手掌',
        'angles': (180, 180, 180, 180),
        'thumb': (170, 0.50),
        'dists': (1.0, 1.0, 1.0),
        'expected': 'Open_Palm',
        'no_pinch': True
    },
    # 测试 8: 握拳
    {
        'name': '握拳',
        'angles': (80, 80, 80, 80),
        'thumb': (100, 0.20),
        'dists': (1.0, 1.0, 1.0),
        'expected': 'Fist',
        'no_pinch': True
    },
    # 测试 9: V手势
    {
        'name': 'V手势 (食指+中指)',
        'angles': (180, 180, 80, 80),
        'thumb': (120, 0.25),
        'dists': (1.0, 1.0, 1.0),
        'expected': 'Victory',
        'no_pinch': True
    },
    # 测试 10: 关键回归 - 单指伸出但指尖靠近拇指会如何?
    {
        'name': '回归测试: 单伸食指, 但指尖偶然靠近拇指',
        'angles': (180, 80, 80, 80),  # index伸 (180°)
        'thumb': (120, 0.25),  # 拇指弯
        'dists': (0.05, 1.0, 1.0),  # 偶然指尖距离近
        'expected': 'Index_Only',  # 应该是 Index_Only, 不是捏合
        'no_pinch': True
    },
]

passed = 0
failed = 0

for i, test in enumerate(tests):
    idx_ang, mid_ang, ring_ang, pinky_ang = test['angles']
    thumb_ang, thumb_dist = test['thumb']
    d1, d2, d3 = test['dists']
    
    result = classify_by_rules(
        idx_ang, mid_ang, ring_ang, pinky_ang,
        thumb_ang, thumb_dist,
        thumb_to_index_tip_3d=d1,
        thumb_to_middle_tip_3d=d2,
        index_to_middle_tip_3d=d3
    )
    
    expected = test['expected']
    correct = (result == expected)
    
    # 额外检查
    if test.get('no_pinch') and 'Pinch' in result:
        correct = False
        reason = f"不应有捏合但检测到"
    elif test.get('has_pinch') and 'Pinch' not in result:
        correct = False
        reason = f"应有捏合但未检测到"
    else:
        reason = ""
    
    if correct:
        passed += 1
        status = "✅ PASS"
    else:
        failed += 1
        status = "❌ FAIL"
        if not reason:
            reason = f"期望 '{expected}', 实际 '{result}'"
    
    print(f"\n测试 {i+1}: {test['name']}")
    print(f"  输入: 食指{idx_ang}°, 中指{mid_ang}°, 拇指{thumb_ang}°/dist={thumb_dist}")
    print(f"  结果: {result}")
    print(f"  期望: {expected}")
    print(f"  {status}")
    if failed > 0 and not correct:
        print(f"  原因: {reason}")

print("\n" + "=" * 70)
print(f"测试结果: {passed}/{len(tests)} 通过, {failed} 失败")
accuracy = passed / len(tests) * 100
print(f"准确率: {accuracy:.1f}%")
if accuracy >= 95:
    print("✅ 达到 95% 准确率目标！")
else:
    print("⚠️  未达到 95% 准确率目标")
