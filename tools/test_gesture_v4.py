"""
手势分类器 v4 模拟测试
验证捏合检测 + 单指不回归的核心逻辑
"""
import math
from dataclasses import dataclass
from typing import Optional, Tuple, List, Dict

# 常量定义（与 Kotlin 代码保持一致）
FINGER_EXTENDED_ANGLE = 150.0
THUMB_EXTENDED_ANGLE = 140.0
THUMB_EXTENDED_DIST = 0.35
PINCH_DIST_THRESHOLD = 0.12
PINCH_MIN_ANGLE = 100.0
PINCH_MAX_ANGLE = 145.0

# 手指类型枚举
class FingerType:
    THUMB = "THUMB"
    INDEX = "INDEX"
    MIDDLE = "MIDDLE"
    RING = "RING"
    PINKY = "PINKY"

@dataclass
class PinchInfo:
    finger1: str
    finger2: str
    norm_dist: float

@dataclass
class FingerState:
    thumb: bool
    index: bool
    middle: bool
    ring: bool
    pinky: bool
    pinch: Optional[PinchInfo] = None
    
    @property
    def extended_count(self):
        return sum([self.thumb, self.index, self.middle, self.ring, self.pinky])

# 3D 距离计算
def dist3d(a: Tuple, b: Tuple) -> float:
    dx, dy, dz = a[0]-b[0], a[1]-b[1], a[2]-b[2]
    return math.sqrt(dx*dx + dy*dy + dz*dz)

# 2D 距离计算
def dist2d(a: Tuple, b: Tuple) -> float:
    dx, dy = a[0]-b[0], a[1]-b[1]
    return math.sqrt(dx*dx + dy*dy)

# 计算三点夹角（度）
def angle_deg(a: Tuple, b: Tuple, c: Tuple) -> float:
    v1x, v1y = a[0]-b[0], a[1]-b[1]
    v2x, v2y = c[0]-b[0], c[1]-b[1]
    dot = v1x*v2x + v1y*v2y
    mag1 = math.sqrt(v1x*v1x + v1y*v1y)
    mag2 = math.sqrt(v2x*v2x + v2y*v2y)
    if mag1 < 1e-6 or mag2 < 1e-6:
        return 0.0
    cos_val = max(-1.0, min(1.0, dot / (mag1 * mag2)))
    return math.degrees(math.acos(cos_val))

# 判断是否为捏合候选（半弯曲）
def is_pinch_candidate(angle: float) -> bool:
    return PINCH_MIN_ANGLE <= angle <= PINCH_MAX_ANGLE

# 检测拇指捏合
def detect_thumb_pinch(keypoints: List[Tuple], palm_width: float, 
                        is_thumb_extended: bool, finger_angles: Dict[str, float]) -> Optional[PinchInfo]:
    if palm_width < 1e-6:
        return None
    # 关键：拇指必须未独立伸出
    if is_thumb_extended:
        return None
    
    thumb_tip = keypoints[4]
    pinch_targets = [
        (8, FingerType.INDEX, finger_angles.get(FingerType.INDEX, 0)),
        (12, FingerType.MIDDLE, finger_angles.get(FingerType.MIDDLE, 0)),
        (16, FingerType.RING, finger_angles.get(FingerType.RING, 0)),
        (20, FingerType.PINKY, finger_angles.get(FingerType.PINKY, 0)),
    ]
    
    best_pinch = None
    min_dist = float('inf')
    
    for tip_idx, finger_type, angle in pinch_targets:
        if not is_pinch_candidate(angle):
            continue
        tip = keypoints[tip_idx]
        d3d = dist3d(thumb_tip, tip)
        norm_dist = d3d / palm_width
        if norm_dist < PINCH_DIST_THRESHOLD and norm_dist < min_dist:
            min_dist = norm_dist
            best_pinch = PinchInfo(FingerType.THUMB, finger_type, norm_dist)
    
    return best_pinch

# 检测指尖成对捏合
def detect_finger_pair_pinch(keypoints: List[Tuple], palm_width: float,
                              finger_angles: Dict[str, float]) -> Optional[PinchInfo]:
    if palm_width < 1e-6:
        return None
    
    fingertips = {
        FingerType.INDEX: (8, finger_angles.get(FingerType.INDEX, 0)),
        FingerType.MIDDLE: (12, finger_angles.get(FingerType.MIDDLE, 0)),
        FingerType.RING: (16, finger_angles.get(FingerType.RING, 0)),
        FingerType.PINKY: (20, finger_angles.get(FingerType.PINKY, 0)),
    }
    
    finger_pairs = [
        (FingerType.INDEX, FingerType.MIDDLE),
        (FingerType.INDEX, FingerType.RING),
        (FingerType.INDEX, FingerType.PINKY),
        (FingerType.MIDDLE, FingerType.RING),
        (FingerType.MIDDLE, FingerType.PINKY),
        (FingerType.RING, FingerType.PINKY),
    ]
    
    best_pinch = None
    min_dist = float('inf')
    
    for f1, f2 in finger_pairs:
        idx1, ang1 = fingertips[f1]
        idx2, ang2 = fingertips[f2]
        if not is_pinch_candidate(ang1) or not is_pinch_candidate(ang2):
            continue
        
        tip1, tip2 = keypoints[idx1], keypoints[idx2]
        d3d = dist3d(tip1, tip2)
        norm_dist = d3d / palm_width
        if norm_dist < PINCH_DIST_THRESHOLD and norm_dist < min_dist:
            min_dist = norm_dist
            best_pinch = PinchInfo(f1, f2, norm_dist)
    
    return best_pinch

# 主分类函数
def classify_fingers(keypoints: List[Tuple]) -> FingerState:
    if len(keypoints) != 21:
        raise ValueError("需要 21 个关键点")
    
    palm_width = dist2d(keypoints[5], keypoints[17])
    if palm_width < 1e-6:
        return FingerState(False, False, False, False, False)
    
    # 计算各手指关节角度
    finger_angles = {
        FingerType.INDEX: angle_deg(keypoints[5], keypoints[6], keypoints[7]),
        FingerType.MIDDLE: angle_deg(keypoints[9], keypoints[10], keypoints[11]),
        FingerType.RING: angle_deg(keypoints[13], keypoints[14], keypoints[15]),
        FingerType.PINKY: angle_deg(keypoints[17], keypoints[18], keypoints[19]),
    }
    
    index_angle = finger_angles[FingerType.INDEX]
    middle_angle = finger_angles[FingerType.MIDDLE]
    ring_angle = finger_angles[FingerType.RING]
    pinky_angle = finger_angles[FingerType.PINKY]
    
    # 手指伸出判定
    is_index = index_angle > FINGER_EXTENDED_ANGLE
    is_middle = middle_angle > FINGER_EXTENDED_ANGLE
    is_ring = ring_angle > FINGER_EXTENDED_ANGLE
    is_pinky = pinky_angle > FINGER_EXTENDED_ANGLE
    
    # 拇指判定
    thumb_angle = angle_deg(keypoints[1], keypoints[2], keypoints[3])
    thumb_tip_to_index_root = dist2d(keypoints[4], keypoints[5])
    norm_dist = thumb_tip_to_index_root / palm_width
    is_thumb = (thumb_angle > THUMB_EXTENDED_ANGLE) and (norm_dist > THUMB_EXTENDED_DIST)
    
    # 捏合检测
    pinch = detect_thumb_pinch(keypoints, palm_width, is_thumb, finger_angles)
    if pinch is None:
        pinch = detect_finger_pair_pinch(keypoints, palm_width, finger_angles)
    
    return FingerState(is_thumb, is_index, is_middle, is_ring, is_pinky, pinch)

# 分类手势
def classify(keypoints: List[Tuple]) -> str:
    fingers = classify_fingers(keypoints)
    
    # 捏合优先
    if fingers.pinch:
        p = fingers.pinch
        f1, f2 = p.finger1, p.finger2
        if f1 == FingerType.THUMB or f2 == FingerType.THUMB:
            other = f2 if f1 == FingerType.THUMB else f1
            pinch_names = {
                FingerType.INDEX: "Pinch_Thumb_Index",
                FingerType.MIDDLE: "Pinch_Thumb_Middle",
                FingerType.RING: "Pinch_Thumb_Ring",
                FingerType.PINKY: "Pinch_Thumb_Pinky",
            }
            return pinch_names.get(other, "Unknown_Pinch")
        else:
            sorted_fingers = sorted([f1, f2])
            pair_map = {
                (FingerType.INDEX, FingerType.MIDDLE): "Pinch_Index_Middle",
                (FingerType.INDEX, FingerType.RING): "Pinch_Index_Ring",
                (FingerType.INDEX, FingerType.PINKY): "Pinch_Index_Pinky",
                (FingerType.MIDDLE, FingerType.RING): "Pinch_Middle_Ring",
                (FingerType.MIDDLE, FingerType.PINKY): "Pinch_Middle_Pinky",
                (FingerType.RING, FingerType.PINKY): "Pinch_Ring_Pinky",
            }
            return pair_map.get(tuple(sorted_fingers), "Unknown_Pinch")
    
    # 单指
    if fingers.extended_count == 1:
        if fingers.index: return "Index_Only"
        if fingers.middle: return "Middle_Only"
        if fingers.ring: return "Ring_Only"
        if fingers.pinky: return "Pinky_Only"
        if fingers.thumb: return "Thumb_Only"
    
    # 多指
    if fingers.extended_count == 0:
        return "Fist"
    if fingers.thumb and fingers.index and fingers.middle and fingers.ring and fingers.pinky:
        return "Open_Palm"
    if fingers.extended_count == 2:
        if fingers.index and fingers.middle: return "Victory"
        if fingers.thumb and fingers.index: return "Pinch_Open"
        if fingers.thumb and fingers.middle: return "Thumb_Middle"
        if fingers.thumb and fingers.ring: return "Thumb_Ring"
        if fingers.thumb and fingers.pinky: return "Call_Me"
        if fingers.index and fingers.ring: return "Index_Ring"
        if fingers.index and fingers.pinky: return "Rock"
        if fingers.middle and fingers.ring: return "Middle_Ring"
        if fingers.middle and fingers.pinky: return "Middle_Pinky"
        if fingers.ring and fingers.pinky: return "Ring_Pinky"
    if fingers.extended_count == 3:
        if fingers.index and fingers.middle and fingers.ring: return "Three_Fingers"
        if fingers.thumb and fingers.index and fingers.middle: return "Thumb_Index_Middle"
    
    return f"Unknown ({fingers.extended_count} fingers)"

# ==========================================
# 测试用例生成器
# ==========================================
def create_hand_keypoints(hand_config: dict) -> List[Tuple]:
    """
    创建 21 个关键点的模拟数据
    hand_config 格式:
    {
        'thumb': 'extended' | 'half' | 'curl',
        'index': 'extended' | 'half' | 'curl',
        'middle': 'extended' | 'half' | 'curl',
        'ring': 'extended' | 'half' | 'curl',
        'pinky': 'extended' | 'half' | 'curl',
        'thumb_to_index_dist': float  # 拇指指尖到食指根部的归一化距离
        'thumb_to_index_tip_dist': float  # 拇指指尖到食指指尖的 3D 归一化距离
    }
    """
    # 基础手掌坐标（归一化 0-1）
    # x: 0=左, 1=右；y: 0=上, 1=下；z: 0=表面, 负=靠近摄像头
    base_keypoints = [
        (0.50, 0.65, 0.00),  # 0: WRIST
        (0.30, 0.55, 0.00),  # 1: THUMB_CMC
        (0.20, 0.45, 0.00),  # 2: THUMB_MCP
        (0.12, 0.35, 0.00),  # 3: THUMB_IP
        (0.08, 0.28, 0.00),  # 4: THUMB_TIP
        (0.45, 0.50, 0.00),  # 5: INDEX_MCP
        (0.45, 0.35, 0.00),  # 6: INDEX_PIP
        (0.45, 0.22, 0.00),  # 7: INDEX_DIP
        (0.45, 0.12, 0.00),  # 8: INDEX_TIP
        (0.55, 0.48, 0.00),  # 9: MIDDLE_MCP
        (0.55, 0.30, 0.00),  # 10: MIDDLE_PIP
        (0.55, 0.16, 0.00),  # 11: MIDDLE_DIP
        (0.55, 0.06, 0.00),  # 12: MIDDLE_TIP
        (0.65, 0.48, 0.00),  # 13: RING_MCP
        (0.65, 0.32, 0.00),  # 14: RING_PIP
        (0.65, 0.20, 0.00),  # 15: RING_DIP
        (0.65, 0.10, 0.00),  # 16: RING_TIP
        (0.75, 0.50, 0.00),  # 17: PINKY_MCP
        (0.75, 0.38, 0.00),  # 18: PINKY_PIP
        (0.75, 0.28, 0.00),  # 19: PINKY_DIP
        (0.75, 0.18, 0.00),  # 20: PINKY_TIP
    ]
    
    palm_width = dist2d(base_keypoints[5], base_keypoints[17])
    kp = list(base_keypoints)
    
    # 处理拇指
    thumb_state = hand_config.get('thumb', 'curl')
    if thumb_state == 'extended':
        # 拇指完全伸出
        kp[1] = (0.30, 0.55, 0.00)
        kp[2] = (0.18, 0.42, 0.00)
        kp[3] = (0.08, 0.28, 0.00)
        kp[4] = (0.02, 0.18, 0.00)  # 拇指指尖远离食指根部
    elif thumb_state == 'half':
        # 拇指半弯曲
        kp[1] = (0.30, 0.55, 0.00)
        kp[2] = (0.20, 0.48, 0.00)
        kp[3] = (0.15, 0.42, 0.00)
        kp[4] = (0.12, 0.38, 0.00)  # 拇指指尖靠近食指
    else:  # curl
        # 拇指弯曲
        kp[1] = (0.32, 0.55, 0.00)
        kp[2] = (0.28, 0.50, 0.00)
        kp[3] = (0.25, 0.48, 0.00)
        kp[4] = (0.22, 0.46, 0.00)
    
    # 如果指定了拇指到食指根部的距离
    thumb_to_index_dist = hand_config.get('thumb_to_index_dist', None)
    if thumb_to_index_dist is not None:
        # 调整拇指指尖位置以匹配距离
        target_dist = thumb_to_index_dist * palm_width
        current_dist = dist2d(kp[4], kp[5])
        if current_dist > 1e-6:
            scale = target_dist / current_dist
            kp[4] = (
                kp[5][0] + (kp[4][0] - kp[5][0]) * scale,
                kp[5][1] + (kp[4][1] - kp[5][1]) * scale,
                kp[4][2]
            )
    
    # 如果指定了拇指到食指指尖的 3D 距离（用于捏合检测）
    thumb_to_tip_dist = hand_config.get('thumb_to_tip_dist', None)
    if thumb_to_tip_dist is not None:
        target_dist = thumb_to_tip_dist * palm_width
        # 调整拇指指尖 z 坐标
        kp[4] = (kp[4][0], kp[4][1], kp[8][2] + target_dist * 0.7)
    
    # 处理其他手指
    for finger_idx, finger_name, state in [
        (5, 'index', hand_config.get('index', 'curl')),
        (9, 'middle', hand_config.get('middle', 'curl')),
        (13, 'ring', hand_config.get('ring', 'curl')),
        (17, 'pinky', hand_config.get('pinky', 'curl')),
    ]:
        tip_idx = finger_idx + 3
        dip_idx = finger_idx + 2
        pip_idx = finger_idx + 1
        
        if state == 'extended':
            # 完全伸直：指尖远离 MCP
            pass  # 使用默认坐标（已设置为伸直状态）
        elif state == 'half':
            # 半弯曲：指尖向下移动
            tip = kp[tip_idx]
            kp[tip_idx] = (tip[0], (tip[1] + kp[finger_idx][1]) / 2, tip[2])
            kp[dip_idx] = (kp[dip_idx][0], (kp[dip_idx][1] + kp[tip_idx][1]) / 2, kp[dip_idx][2])
        else:  # curl
            # 完全弯曲：指尖靠近手掌
            tip = kp[tip_idx]
            mcp = kp[finger_idx]
            kp[tip_idx] = (tip[0], (tip[1] + mcp[1]) / 2, tip[2])
            kp[dip_idx] = (kp[dip_idx][0], (kp[dip_idx][1] + kp[tip_idx][1]) / 2, kp[dip_idx][2])
    
    return kp

# ==========================================
# 测试执行
# ==========================================
def run_tests():
    test_cases = [
        # 测试 1: 单指伸出（食指）- 验证不触发捏合
        {
            'name': '单指伸出-食指 (不应触发捏合)',
            'config': {
                'thumb': 'curl', 'index': 'extended', 
                'middle': 'curl', 'ring': 'curl', 'pinky': 'curl',
                'thumb_to_index_dist': 0.20  # 拇指靠近食指根部（弯曲状态）
            },
            'expected': 'Index_Only',
            'should_not_contain': 'Pinch'
        },
        # 测试 2: 单指伸出（中指）
        {
            'name': '单指伸出-中指 (不应触发捏合)',
            'config': {
                'thumb': 'curl', 'index': 'curl', 
                'middle': 'extended', 'ring': 'curl', 'pinky': 'curl',
                'thumb_to_index_dist': 0.20
            },
            'expected': 'Middle_Only',
            'should_not_contain': 'Pinch'
        },
        # 测试 3: 拇指-食指捏合
        {
            'name': '拇指-食指捏合 (应识别为 Pinch_Thumb_Index)',
            'config': {
                'thumb': 'half', 'index': 'half',
                'middle': 'curl', 'ring': 'curl', 'pinky': 'curl',
                'thumb_to_index_dist': 0.22,  # 拇指未独立伸出
                'thumb_to_tip_dist': 0.05  # 拇指指尖靠近食指指尖
            },
            'expected': 'Pinch_Thumb_Index',
            'should_contain': 'Pinch'
        },
        # 测试 4: 拇指-中指捏合
        {
            'name': '拇指-中指捏合 (应识别为 Pinch_Thumb_Middle)',
            'config': {
                'thumb': 'half', 'index': 'curl',
                'middle': 'half', 'ring': 'curl', 'pinky': 'curl',
                'thumb_to_index_dist': 0.22,
                'thumb_to_tip_dist': 0.10  # 拇指靠近中指
            },
            'expected': 'Pinch_Thumb_Middle',
            'should_contain': 'Pinch'
        },
        # 测试 5: 食指-中指捏合（非拇指）
        {
            'name': '食指-中指捏合 (应识别为 Pinch_Index_Middle)',
            'config': {
                'thumb': 'curl', 'index': 'half',
                'middle': 'half', 'ring': 'curl', 'pinky': 'curl',
                'thumb_to_index_dist': 0.20
            },
            'expected': 'Pinch_Index_Middle',
            'should_contain': 'Pinch'
        },
        # 测试 6: 张开手掌
        {
            'name': '张开手掌',
            'config': {
                'thumb': 'extended', 'index': 'extended',
                'middle': 'extended', 'ring': 'extended', 'pinky': 'extended',
                'thumb_to_index_dist': 0.50
            },
            'expected': 'Open_Palm',
            'should_not_contain': 'Pinch'
        },
        # 测试 7: 握拳
        {
            'name': '握拳',
            'config': {
                'thumb': 'curl', 'index': 'curl',
                'middle': 'curl', 'ring': 'curl', 'pinky': 'curl',
                'thumb_to_index_dist': 0.20
            },
            'expected': 'Fist',
            'should_not_contain': 'Pinch'
        },
        # 测试 8: 拇指伸出（不触发捏合）
        {
            'name': '拇指独立伸出 (不应触发捏合)',
            'config': {
                'thumb': 'extended', 'index': 'curl',
                'middle': 'curl', 'ring': 'curl', 'pinky': 'curl',
                'thumb_to_index_dist': 0.55
            },
            'expected': 'Thumb_Only',
            'should_not_contain': 'Pinch'
        },
        # 测试 9: 食指+中指（V手势）
        {
            'name': 'V手势 (食指+中指)',
            'config': {
                'thumb': 'curl', 'index': 'extended',
                'middle': 'extended', 'ring': 'curl', 'pinky': 'curl',
                'thumb_to_index_dist': 0.20
            },
            'expected': 'Victory',
            'should_not_contain': 'Pinch'
        },
    ]
    
    print("=" * 70)
    print("手势分类器 v4 模拟测试")
    print("=" * 70)
    
    passed = 0
    failed = 0
    
    for i, test in enumerate(test_cases):
        config = test['config']
        keypoints = create_hand_keypoints(config)
        result = classify(keypoints)
        
        expected = test['expected']
        should_not = test.get('should_not_contain', '')
        should = test.get('should_contain', '')
        
        # 检查结果
        correct = True
        reasons = []
        
        if result != expected:
            correct = False
            reasons.append(f"期望 '{expected}', 实际 '{result}'")
        
        if should_not and should_not in result:
            correct = False
            reasons.append(f"不应包含 '{should_not}'")
        
        if should and should not in result:
            correct = False
            reasons.append(f"应包含 '{should}'")
        
        status = "✅ PASS" if correct else "❌ FAIL"
        if correct:
            passed += 1
        else:
            failed += 1
        
        print(f"\n测试 {i+1}: {test['name']}")
        print(f"  结果: {result}")
        print(f"  {status}")
        if reasons:
            for r in reasons:
                print(f"    - {r}")
    
    print("\n" + "=" * 70)
    print(f"测试结果: {passed}/{len(test_cases)} 通过, {failed} 失败")
    accuracy = passed / len(test_cases) * 100
    print(f"准确率: {accuracy:.1f}%")
    print("=" * 70)
    
    return accuracy >= 95.0

if __name__ == "__main__":
    success = run_tests()
    exit(0 if success else 1)
