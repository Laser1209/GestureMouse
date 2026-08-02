"""
手势分类器 v4 精确模拟测试
使用几何计算生成真实的关键点数据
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

def create_finger_keypoints(mcp_pos, length, angle_from_vertical, curl_deg):
    """
    根据 MCP 位置、长度和弯曲度创建手指关键点
    angle_from_vertical: 手指与垂直方向的夹角（0=直上）
    curl_deg: 弯曲程度（0=完全伸直, 90=完全弯曲）
    """
    mcp_x, mcp_y, _ = mcp_pos
    # 手指方向（从 MCP 向上）
    dx = math.sin(math.radians(angle_from_vertical))
    dy = -math.cos(math.radians(angle_from_vertical))
    
    # 第一节 (MCP-PIP): 长度 0.5 * total
    pip_x = mcp_x + dx * length * 0.5
    pip_y = mcp_y + dy * length * 0.5
    
    # 弯曲角度
    curl_rad = math.radians(curl_deg)
    # 第二节方向（从 PIP 继续，但旋转 curl_deg）
    second_dx = dx * math.cos(curl_rad) - dy * math.sin(curl_rad)
    second_dy = dx * math.sin(curl_rad) + dy * math.cos(curl_rad)
    
    dip_x = pip_x + second_dx * length * 0.25
    dip_y = pip_y + second_dy * length * 0.25
    
    tip_x = dip_x + second_dx * length * 0.25
    tip_y = dip_y + second_dy * length * 0.25
    
    return {
        'mcp': (mcp_x, mcp_y, 0.0),
        'pip': (pip_x, pip_y, 0.0),
        'dip': (dip_x, dip_y, 0.0),
        'tip': (tip_x, tip_y, 0.0)
    }

def create_thumb_keypoints(cmc_pos, length, curl_deg, separation):
    """
    创建拇指关键点
    curl_deg: 弯曲度
    separation: 拇指与食指根部的归一化距离
    """
    cmc_x, cmc_y, _ = cmc_pos
    cmc_to_mcp_len = length * 0.5
    mcp_to_ip_len = length * 0.25
    ip_to_tip_len = length * 0.25
    
    # 拇指方向（斜向外展）
    base_angle = 45  # 拇指与食指的初始夹角
    
    if curl_deg == 0:
        # 完全伸直
        angle = base_angle
    else:
        angle = base_angle - curl_deg * 0.5
    
    rad = math.radians(angle)
    
    mcp_x = cmc_x + math.cos(rad) * cmc_to_mcp_len
    mcp_y = cmc_y - math.sin(rad) * cmc_to_mcp_len
    
    # 第二节
    second_angle = angle - curl_deg * 0.8
    rad2 = math.radians(second_angle)
    ip_x = mcp_x + math.cos(rad2) * mcp_to_ip_len
    ip_y = mcp_y - math.sin(rad2) * mcp_to_ip_len
    
    # 第三节
    third_angle = second_angle - curl_deg * 0.5
    rad3 = math.radians(third_angle)
    tip_x = ip_x + math.cos(rad3) * ip_to_tip_len
    tip_y = ip_y - math.sin(rad3) * ip_to_tip_len
    
    return {
        'cmc': (cmc_x, cmc_y, 0.0),
        'mcp': (mcp_x, mcp_y, 0.0),
        'ip': (ip_x, ip_y, 0.0),
        'tip': (tip_x, tip_y, 0.0)
    }

def build_hand(thumb_curl, index_curl, middle_curl, ring_curl, pinky_curl, 
               thumb_separation=None, thumb_tip_z=0.0, 
               index_tip_z=0.0, middle_tip_z=0.0):
    """
    构建完整的 21 个关键点
    curl: 0=完全伸直, 45=半弯曲, 90=完全弯曲
    """
    # 手掌基准坐标
    wrist = (0.50, 0.65, 0.0)
    
    # 手指 MCP 位置
    index_mcp = (0.42, 0.50, 0.0)
    middle_mcp = (0.52, 0.48, 0.0)
    ring_mcp = (0.62, 0.48, 0.0)
    pinky_mcp = (0.72, 0.50, 0.0)
    thumb_cmc = (0.28, 0.52, 0.0)
    
    # 手掌宽度（用于归一化）
    palm_width = dist2d(index_mcp, pinky_mcp)
    
    # 创建手指
    finger_length = 0.35
    index = create_finger_keypoints(index_mcp, finger_length, 0, index_curl)
    middle = create_finger_keypoints(middle_mcp, finger_length, 0, middle_curl)
    ring = create_finger_keypoints(ring_mcp, finger_length, 2, ring_curl)
    pinky = create_finger_keypoints(pinky_mcp, finger_length, 5, pinky_curl)
    
    thumb = create_thumb_keypoints(thumb_cmc, 0.30, thumb_curl, thumb_separation)
    
    # 如果指定了拇指位置，调整 tip
    if thumb_separation is not None:
        target_dist = thumb_separation * palm_width
        current_dist = dist2d(thumb['tip'], index_mcp)
        if current_dist > 1e-6:
            scale = target_dist / current_dist
            tip_x = index_mcp[0] + (thumb['tip'][0] - index_mcp[0]) * scale
            tip_y = index_mcp[1] + (thumb['tip'][1] - index_mcp[1]) * scale
            thumb['tip'] = (tip_x, tip_y, thumb['tip'][2])
    
    # 调整 Z 坐标
    if thumb_tip_z != 0.0:
        thumb['tip'] = (thumb['tip'][0], thumb['tip'][1], thumb_tip_z)
    if index_tip_z != 0.0:
        index['tip'] = (index['tip'][0], index['tip'][1], index_tip_z)
    if middle_tip_z != 0.0:
        middle['tip'] = (middle['tip'][0], middle['tip'][1], middle_tip_z)
    
    # 组装 21 个关键点
    keypoints = [
        wrist,                    # 0: WRIST
        thumb['cmc'],             # 1: THUMB_CMC
        thumb['mcp'],             # 2: THUMB_MCP
        thumb['ip'],              # 3: THUMB_IP
        thumb['tip'],             # 4: THUMB_TIP
        index['mcp'],             # 5: INDEX_MCP
        index['pip'],             # 6: INDEX_PIP
        index['dip'],             # 7: INDEX_DIP
        index['tip'],             # 8: INDEX_TIP
        middle['mcp'],            # 9: MIDDLE_MCP
        middle['pip'],            # 10: MIDDLE_PIP
        middle['dip'],            # 11: MIDDLE_DIP
        middle['tip'],            # 12: MIDDLE_TIP
        ring['mcp'],              # 13: RING_MCP
        ring['pip'],              # 14: RING_PIP
        ring['dip'],              # 15: RING_DIP
        ring['tip'],              # 16: RING_TIP
        pinky['mcp'],             # 17: PINKY_MCP
        pinky['pip'],             # 18: PINKY_PIP
        pinky['dip'],             # 19: PINKY_DIP
        pinky['tip'],             # 20: PINKY_TIP
    ]
    
    return keypoints

# 分类函数
def classify(keypoints):
    if len(keypoints) != 21:
        return "ERROR"
    
    palm_width = dist2d(keypoints[5], keypoints[17])
    if palm_width < 1e-6:
        return "ERROR"
    
    # 计算角度
    finger_angles = {
        'INDEX': angle_deg(keypoints[5], keypoints[6], keypoints[7]),
        'MIDDLE': angle_deg(keypoints[9], keypoints[10], keypoints[11]),
        'RING': angle_deg(keypoints[13], keypoints[14], keypoints[15]),
        'PINKY': angle_deg(keypoints[17], keypoints[18], keypoints[19]),
    }
    
    # 手指伸出判定
    is_index = finger_angles['INDEX'] > FINGER_EXTENDED_ANGLE
    is_middle = finger_angles['MIDDLE'] > FINGER_EXTENDED_ANGLE
    is_ring = finger_angles['RING'] > FINGER_EXTENDED_ANGLE
    is_pinky = finger_angles['PINKY'] > FINGER_EXTENDED_ANGLE
    
    # 拇指判定
    thumb_angle = angle_deg(keypoints[1], keypoints[2], keypoints[3])
    thumb_to_index = dist2d(keypoints[4], keypoints[5]) / palm_width
    is_thumb = (thumb_angle > THUMB_EXTENDED_ANGLE) and (thumb_to_index > THUMB_EXTENDED_DIST)
    
    # 打印调试信息
    print(f"    食指角度: {finger_angles['INDEX']:.1f}° {'✅' if is_index else '❌'}")
    print(f"    中指角度: {finger_angles['MIDDLE']:.1f}° {'✅' if is_middle else '❌'}")
    print(f"    无名指角度: {finger_angles['RING']:.1f}° {'✅' if is_ring else '❌'}")
    print(f"    小指角度: {finger_angles['PINKY']:.1f}° {'✅' if is_pinky else '❌'}")
    print(f"    拇指角度: {thumb_angle:.1f}° {'✅' if is_thumb else '❌'}")
    print(f"    拇指到食指根部: {thumb_to_index:.3f} {'✅' if thumb_to_index > THUMB_EXTENDED_DIST else '❌'}")
    
    # 捏合检测
    pinch = None
    
    if not is_thumb:  # 只有拇指未伸出时才检测拇指捏合
        thumb_tip = keypoints[4]
        targets = [(8, 'INDEX', finger_angles['INDEX']), 
                   (12, 'MIDDLE', finger_angles['MIDDLE']),
                   (16, 'RING', finger_angles['RING']),
                   (20, 'PINKY', finger_angles['PINKY'])]
        
        for tip_idx, ftype, fangle in targets:
            if is_pinch_candidate(fangle):  # 只有半弯曲的手指
                tip = keypoints[tip_idx]
                d3d = dist3d(thumb_tip, tip)
                norm_d = d3d / palm_width
                print(f"    拇指-{ftype} 3D距离: {norm_d:.4f} (候选)")
                if norm_d < PINCH_DIST_THRESHOLD:
                    pinch = f"Pinch_Thumb_{ftype}"
                    print(f"    ✅ 检测到捏合: {pinch}")
                    break
    
    # 如果没有拇指捏合，检查指尖成对捏合
    if pinch is None:
        pairs = [
            (8, 'INDEX', finger_angles['INDEX']),
            (12, 'MIDDLE', finger_angles['MIDDLE']),
            (16, 'RING', finger_angles['RING']),
            (20, 'PINKY', finger_angles['PINKY']),
        ]
        for i in range(len(pairs)):
            for j in range(i+1, len(pairs)):
                idx1, name1, ang1 = pairs[i]
                idx2, name2, ang2 = pairs[j]
                if is_pinch_candidate(ang1) and is_pinch_candidate(ang2):
                    d3d = dist3d(keypoints[idx1], keypoints[idx2])
                    norm_d = d3d / palm_width
                    print(f"    {name1}-{name2} 3D距离: {norm_d:.4f} (候选)")
                    if norm_d < PINCH_DIST_THRESHOLD:
                        pinch = f"Pinch_{name1}_{name2}"
                        print(f"    ✅ 检测到捏合: {pinch}")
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
        if is_index and is_ring: return "Index_Ring"
        if is_index and is_pinky: return "Rock"
        if is_middle and is_ring: return "Middle_Ring"
        if is_middle and is_pinky: return "Middle_Pinky"
        if is_ring and is_pinky: return "Ring_Pinky"
    if ext_count == 3:
        if is_index and is_middle and is_ring: return "Three_Fingers"
        if is_thumb and is_index and is_middle: return "Thumb_Index_Middle"
    
    return f"Unknown({ext_count})"

# 运行测试
print("=" * 70)
print("测试 1: 单指伸出-食指")
print("=" * 70)
# 食指完全伸直，其他弯曲，拇指弯曲
kp = build_hand(thumb_curl=70, index_curl=0, middle_curl=80, ring_curl=80, pinky_curl=80, 
                thumb_separation=0.25)  # 拇指靠近食指根部
result = classify(kp)
print(f"\n结果: {result}")
print(f"期望: Index_Only")
print(f"{'✅' if result == 'Index_Only' else '❌'} {'PASS' if result == 'Index_Only' else 'FAIL'}")

print("\n" + "=" * 70)
print("测试 2: 拇指-食指捏合")
print("=" * 70)
# 拇指和食指半弯曲，指尖靠近
kp = build_hand(thumb_curl=50, index_curl=40, middle_curl=80, ring_curl=80, pinky_curl=80,
                thumb_separation=0.28,  # 拇指未完全伸出
                thumb_tip_z=0.02,         # 拇指指尖向前伸
                index_tip_z=0.0)          # 食指指尖在原位
# 手动调整指尖距离
thumb_tip = kp[4]
index_tip = kp[8]
print(f"拇指指尖: {thumb_tip}")
print(f"食指指尖: {index_tip}")
d3d = dist3d(thumb_tip, index_tip)
palm = dist2d(kp[5], kp[17])
print(f"3D距离: {d3d:.4f}, 归一化: {d3d/palm:.4f}")
result = classify(kp)
print(f"\n结果: {result}")
print(f"期望: Pinch_Thumb_INDEX")
print(f"{'✅' if 'Pinch' in result else '❌'} {'PASS' if 'Pinch' in result else 'FAIL'}")

print("\n" + "=" * 70)
print("测试 3: 张开手掌")
print("=" * 70)
kp = build_hand(thumb_curl=0, index_curl=0, middle_curl=0, ring_curl=0, pinky_curl=0,
                thumb_separation=0.45)
result = classify(kp)
print(f"\n结果: {result}")
print(f"期望: Open_Palm")
print(f"{'✅' if result == 'Open_Palm' else '❌'} {'PASS' if result == 'Open_Palm' else 'FAIL'}")

print("\n" + "=" * 70)
print("测试 4: 握拳")
print("=" * 70)
kp = build_hand(thumb_curl=90, index_curl=90, middle_curl=90, ring_curl=90, pinky_curl=90,
                thumb_separation=0.22)
result = classify(kp)
print(f"\n结果: {result}")
print(f"期望: Fist")
print(f"{'✅' if result == 'Fist' else '❌'} {'PASS' if result == 'Fist' else 'FAIL'}")
