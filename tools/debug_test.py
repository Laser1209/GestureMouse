"""
调试测试 - 检查关键点生成和角度计算
"""
import math

def dist2d(a, b):
    dx, dy = a[0]-b[0], a[1]-b[1]
    return math.sqrt(dx*dx + dy*dy)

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

# 基础手掌坐标
base = [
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

print("=== 测试 1: 基础数据（全部伸直状态）===")
palm_width = dist2d(base[5], base[17])
print(f"手掌宽度: {palm_width:.4f}")

index_angle = angle_deg(base[5], base[6], base[7])
middle_angle = angle_deg(base[9], base[10], base[11])
ring_angle = angle_deg(base[13], base[14], base[15])
pinky_angle = angle_deg(base[17], base[18], base[19])
thumb_angle = angle_deg(base[1], base[2], base[3])

print(f"食指角度 (MCP-PIP-DIP): {index_angle:.1f}°")
print(f"中指角度 (MCP-PIP-DIP): {middle_angle:.1f}°")
print(f"无名指角度 (MCP-PIP-DIP): {ring_angle:.1f}°")
print(f"小指角度 (MCP-PIP-DIP): {pinky_angle:.1f}°")
print(f"拇指角度 (CMC-MCP-IP): {thumb_angle:.1f}°")

print("\n=== 测试 2: 模拟弯曲食指 ===")
# 弯曲食指：将 PIP 和 TIP 向下移动
curl = list(base)
curl[6] = (0.45, 0.42, 0.00)  # PIP 向下
curl[7] = (0.45, 0.38, 0.00)  # DIP 向下
curl[8] = (0.45, 0.35, 0.00)  # TIP 向下

index_angle_curl = angle_deg(curl[5], curl[6], curl[7])
print(f"食指弯曲角度: {index_angle_curl:.1f}°")

print("\n=== 测试 3: 完全弯曲食指 ===")
curl2 = list(base)
curl2[6] = (0.45, 0.48, 0.00)  # PIP 靠近 MCP
curl2[7] = (0.46, 0.46, 0.00)  # DIP 靠近 MCP
curl2[8] = (0.47, 0.45, 0.00)  # TIP 靠近 MCP

index_angle_curl2 = angle_deg(curl2[5], curl2[6], curl2[7])
print(f"食指完全弯曲角度: {index_angle_curl2:.1f}°")

print("\n=== 测试 4: 拇指捏合状态 ===")
# 拇指弯曲靠近食指
pinch = list(base)
pinch[4] = (0.20, 0.35, 0.00)  # 拇指指尖靠近食指
thumb_angle_pinch = angle_deg(pinch[1], pinch[2], pinch[3])
thumb_to_index = dist2d(pinch[4], pinch[5]) / palm_width
print(f"拇指角度: {thumb_angle_pinch:.1f}°")
print(f"拇指到食指根部归一化距离: {thumb_to_index:.3f}")
print(f"拇指指尖坐标: {pinch[4]}")
print(f"食指指尖坐标: {pinch[8]}")
thumb_to_index_tip = dist2d(pinch[4], pinch[8]) / palm_width
print(f"拇指到食指指尖归一化距离: {thumb_to_index_tip:.3f}")
