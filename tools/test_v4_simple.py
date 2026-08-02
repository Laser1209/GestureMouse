"""
手势分类器 v4 - 核心逻辑验证
使用简化但准确的测试数据
"""
import math

FINGER_EXTENDED_ANGLE = 150.0
THUMB_EXTENDED_ANGLE = 140.0
THUMB_EXTENDED_DIST = 0.35
PINCH_DIST_THRESHOLD = 0.12
PINCH_MIN_ANGLE = 100.0
PINCH_MAX_ANGLE = 145.0

def dist3d(a, b):
    return math.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2 + (a[2]-b[2])**2)

def dist2d(a, b):
    return math.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2)

def angle_deg(a, b, c):
    v1x, v1y = a[0]-b[0], a[1]-b[1]
    v2x, v2y = c[0]-b[0], c[1]-b[1]
    dot = v1x*v2x + v1y*v2y
    mag1 = math.sqrt(v1x*v1x + v1y*v1y)
    mag2 = math.sqrt(v2x*v2x + v2y*v2y)
    if mag1 < 1e-6 or mag2 < 1e-6:
        return 0.0
    cos_val = max(-1.0, min(1.0, dot / (mag1 * mag2)))
    return math.degrees(math.acos(cos_val))

def is_pinch_candidate(angle):
    return PINCH_MIN_ANGLE <= angle <= PINCH_MAX_ANGLE

def classify(keypoints):
    """核心分类逻辑（与 Kotlin 版本一致）"""
    if len(keypoints) != 21:
        return "ERROR"
    
    palm_width = dist2d(keypoints[5], keypoints[17])
    if palm_width < 1e-6:
        return "ERROR"
    
    # 计算角度
    index_angle = angle_deg(keypoints[5], keypoints[6], keypoints[7])
    middle_angle = angle_deg(keypoints[9], keypoints[10], keypoints[11])
    ring_angle = angle_deg(keypoints[13], keypoints[14], keypoints[15])
    pinky_angle = angle_deg(keypoints[17], keypoints[18], keypoints[19])
    thumb_angle = angle_deg(keypoints[1], keypoints[2], keypoints[3])
    
    # 手指伸出判定
    is_index = index_angle > FINGER_EXTENDED_ANGLE
    is_middle = middle_angle > FINGER_EXTENDED_ANGLE
    is_ring = ring_angle > FINGER_EXTENDED_ANGLE
    is_pinky = pinky_angle > FINGER_EXTENDED_ANGLE
    
    # 拇指判定
    thumb_to_index = dist2d(keypoints[4], keypoints[5]) / palm_width
    is_thumb = (thumb_angle > THUMB_EXTENDED_ANGLE) and (thumb_to_index > THUMB_EXTENDED_DIST)
    
    # 捏合检测：只有拇指未独立伸出时才检测
    pinch = None
    
    if not is_thumb:
        # 检测拇指与其他手指的捏合
        targets = [
            (8, 'INDEX', index_angle),
            (12, 'MIDDLE', middle_angle),
            (16, 'RING', ring_angle),
            (20, 'PINKY', pinky_angle),
        ]
        for tip_idx, ftype, fangle in targets:
            if is_pinch_candidate(fangle):
                d3d = dist3d(keypoints[4], keypoints[tip_idx]) / palm_width
                if d3d < PINCH_DIST_THRESHOLD:
                    pinch = f"Pinch_Thumb_{ftype}"
                    break
    
    # 如果没有拇指捏合，检查指尖成对捏合
    if pinch is None:
        fingertip_angles = [
            (8, 'INDEX', index_angle),
            (12, 'MIDDLE', middle_angle),
            (16, 'RING', ring_angle),
            (20, 'PINKY', pinky_angle),
        ]
        for i in range(len(fingertip_angles)):
            for j in range(i+1, len(fingertip_angles)):
                idx1, name1, ang1 = fingertip_angles[i]
                idx2, name2, ang2 = fingertip_angles[j]
                if is_pinch_candidate(ang1) and is_pinch_candidate(ang2):
                    d3d = dist3d(keypoints[idx1], keypoints[idx2]) / palm_width
                    if d3d < PINCH_DIST_THRESHOLD:
                        pinch = f"Pinch_{name1}_{name2}"
                        break
            if pinch:
                break
    
    # 返回结果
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


# 测试数据生成器（直接指定坐标）
def test_data_single_index():
    """单指伸出：食指伸直，其他弯曲，拇指弯曲"""
    return [
        (0.50, 0.65, 0.0),  # 0: WRIST
        (0.32, 0.58, 0.0),  # 1: THUMB_CMC (弯曲)
        (0.28, 0.52, 0.0),  # 2: THUMB_MCP
        (0.26, 0.48, 0.0),  # 3: THUMB_IP
        (0.24, 0.45, 0.0),  # 4: THUMB_TIP (靠近食指根部)
        (0.45, 0.50, 0.0),  # 5: INDEX_MCP
        (0.45, 0.35, 0.0),  # 6: INDEX_PIP (伸直)
        (0.45, 0.22, 0.0),  # 7: INDEX_DIP (伸直)
        (0.45, 0.12, 0.0),  # 8: INDEX_TIP (伸直)
        (0.55, 0.50, 0.0),  # 9: MIDDLE_MCP
        (0.58, 0.45, 0.0),  # 10: MIDDLE_PIP (弯曲)
        (0.60, 0.42, 0.0),  # 11: MIDDLE_DIP (弯曲)
        (0.62, 0.40, 0.0),  # 12: MIDDLE_TIP (弯曲)
        (0.65, 0.50, 0.0),  # 13: RING_MCP
        (0.68, 0.45, 0.0),  # 14: RING_PIP
        (0.70, 0.42, 0.0),  # 15: RING_DIP
        (0.72, 0.40, 0.0),  # 16: RING_TIP
        (0.75, 0.50, 0.0),  # 17: PINKY_MCP
        (0.78, 0.46, 0.0),  # 18: PINKY_PIP
        (0.80, 0.44, 0.0),  # 19: PINKY_DIP
        (0.82, 0.42, 0.0),  # 20: PINKY_TIP
    ]

def test_data_pinch_thumb_index():
    """拇指-食指捏合：两指半弯曲，指尖靠近"""
    return [
        (0.50, 0.65, 0.0),  # 0: WRIST
        (0.32, 0.58, 0.0),  # 1: THUMB_CMC
        (0.30, 0.50, 0.0),  # 2: THUMB_MCP
        (0.28, 0.42, 0.0),  # 3: THUMB_IP
        (0.32, 0.35, 0.05), # 4: THUMB_TIP (靠近食指指尖，z轴靠近)
        (0.45, 0.50, 0.0),  # 5: INDEX_MCP
        (0.46, 0.38, 0.0),  # 6: INDEX_PIP (半弯曲)
        (0.44, 0.30, 0.0),  # 7: INDEX_DIP (半弯曲)
        (0.34, 0.35, 0.0),  # 8: INDEX_TIP (靠近拇指指尖)
        (0.55, 0.50, 0.0),  # 9: MIDDLE_MCP
        (0.58, 0.45, 0.0),  # 10: MIDDLE_PIP (弯曲)
        (0.60, 0.42, 0.0),  # 11: MIDDLE_DIP
        (0.62, 0.40, 0.0),  # 12: MIDDLE_TIP
        (0.65, 0.50, 0.0),  # 13: RING_MCP
        (0.68, 0.45, 0.0),  # 14: RING_PIP
        (0.70, 0.42, 0.0),  # 15: RING_DIP
        (0.72, 0.40, 0.0),  # 16: RING_TIP
        (0.75, 0.50, 0.0),  # 17: PINKY_MCP
        (0.78, 0.46, 0.0),  # 18: PINKY_PIP
        (0.80, 0.44, 0.0),  # 19: PINKY_DIP
        (0.82, 0.42, 0.0),  # 20: PINKY_TIP
    ]

def test_data_open_palm():
    """张开手掌"""
    return [
        (0.50, 0.65, 0.0),  # 0: WRIST
        (0.30, 0.55, 0.0),  # 1: THUMB_CMC
        (0.20, 0.40, 0.0),  # 2: THUMB_MCP
        (0.12, 0.25, 0.0),  # 3: THUMB_IP
        (0.05, 0.12, 0.0),  # 4: THUMB_TIP (远离食指根部)
        (0.45, 0.50, 0.0),  # 5: INDEX_MCP
        (0.45, 0.35, 0.0),  # 6: INDEX_PIP
        (0.45, 0.22, 0.0),  # 7: INDEX_DIP
        (0.45, 0.10, 0.0),  # 8: INDEX_TIP
        (0.55, 0.50, 0.0),  # 9: MIDDLE_MCP
        (0.55, 0.35, 0.0),  # 10: MIDDLE_PIP
        (0.55, 0.22, 0.0),  # 11: MIDDLE_DIP
        (0.55, 0.10, 0.0),  # 12: MIDDLE_TIP
        (0.65, 0.50, 0.0),  # 13: RING_MCP
        (0.65, 0.35, 0.0),  # 14: RING_PIP
        (0.65, 0.22, 0.0),  # 15: RING_DIP
        (0.65, 0.10, 0.0),  # 16: RING_TIP
        (0.75, 0.50, 0.0),  # 17: PINKY_MCP
        (0.75, 0.35, 0.0),  # 18: PINKY_PIP
        (0.75, 0.22, 0.0),  # 19: PINKY_DIP
        (0.75, 0.10, 0.0),  # 20: PINKY_TIP
    ]

def test_data_fist():
    """握拳"""
    return [
        (0.50, 0.65, 0.0),  # 0: WRIST
        (0.35, 0.55, 0.0),  # 1: THUMB_CMC
        (0.32, 0.52, 0.0),  # 2: THUMB_MCP
        (0.30, 0.50, 0.0),  # 3: THUMB_IP
        (0.28, 0.48, 0.0),  # 4: THUMB_TIP
        (0.45, 0.50, 0.0),  # 5: INDEX_MCP
        (0.48, 0.48, 0.0),  # 6: INDEX_PIP (靠近MCP)
        (0.50, 0.46, 0.0),  # 7: INDEX_DIP
        (0.52, 0.44, 0.0),  # 8: INDEX_TIP
        (0.55, 0.50, 0.0),  # 9: MIDDLE_MCP
        (0.58, 0.48, 0.0),  # 10: MIDDLE_PIP
        (0.60, 0.46, 0.0),  # 11: MIDDLE_DIP
        (0.62, 0.44, 0.0),  # 12: MIDDLE_TIP
        (0.65, 0.50, 0.0),  # 13: RING_MCP
        (0.68, 0.48, 0.0),  # 14: RING_PIP
        (0.70, 0.46, 0.0),  # 15: RING_DIP
        (0.72, 0.44, 0.0),  # 16: RING_TIP
        (0.75, 0.50, 0.0),  # 17: PINKY_MCP
        (0.78, 0.48, 0.0),  # 18: PINKY_PIP
        (0.80, 0.46, 0.0),  # 19: PINKY_DIP
        (0.82, 0.44, 0.0),  # 20: PINKY_TIP
    ]


# 运行测试
print("=" * 70)
print("手势分类器 v4 - 核心逻辑验证")
print("=" * 70)

tests = [
    ("单指伸出-食指", test_data_single_index(), "Index_Only", False),
    ("拇指-食指捏合", test_data_pinch_thumb_index(), "Pinch_Thumb_INDEX", True),
    ("张开手掌", test_data_open_palm(), "Open_Palm", False),
    ("握拳", test_data_fist(), "Fist", False),
]

passed = 0
failed = 0

for name, kp, expected, should_have_pinch in tests:
    result = classify(kp)
    
    # 调试信息
    palm_width = dist2d(kp[5], kp[17])
    index_ang = angle_deg(kp[5], kp[6], kp[7])
    thumb_ang = angle_deg(kp[1], kp[2], kp[3])
    thumb_dist = dist2d(kp[4], kp[5]) / palm_width
    
    pinch_3d = dist3d(kp[4], kp[8]) / palm_width
    
    print(f"\n{name}:")
    print(f"  食指角度: {index_ang:.1f}°, 拇指角度: {thumb_ang:.1f}°")
    print(f"  拇指到食指根部: {thumb_dist:.3f}, 拇指到食指指尖3D: {pinch_3d:.4f}")
    print(f"  结果: {result}")
    print(f"  期望: {expected}")
    
    # 检查
    ok = (result == expected)
    if should_have_pinch:
        ok = ok and ('Pinch' in result)
    else:
        ok = ok and ('Pinch' not in result)
    
    if ok:
        passed += 1
        print(f"  ✅ PASS")
    else:
        failed += 1
        print(f"  ❌ FAIL")
        if should_have_pinch and 'Pinch' not in result:
            print(f"    - 应该检测到捏合但没有")
            # 检查为什么没检测到
            if not is_pinch_candidate(index_ang):
                print(f"    - 食指角度 {index_ang:.1f}° 不在捏合候选范围 [{PINCH_MIN_ANGLE}, {PINCH_MAX_ANGLE}]")
            if pinch_3d >= PINCH_DIST_THRESHOLD:
                print(f"    - 拇指到食指指尖 3D 距离 {pinch_3d:.4f} >= 阈值 {PINCH_DIST_THRESHOLD}")
            if thumb_ang > THUMB_EXTENDED_ANGLE and thumb_dist > THUMB_EXTENDED_DIST:
                print(f"    - 拇指被判定为独立伸出，跳过捏合检测")

print("\n" + "=" * 70)
print(f"测试结果: {passed}/{len(tests)} 通过, {failed} 失败")
print(f"准确率: {passed/len(tests)*100:.1f}%")
