package com.gesturemouse.media

import android.util.Log
import kotlin.math.sqrt

/**
 * 基于 3D 关节角度与空间距离的细粒度手势分类器 (v4)
 *
 * 核心改进：
 * 1. 捏合检测添加角度范围守卫：只有半弯曲手指(100°-145°)才视为捏合候选
 * 2. 拇指未独立伸出时才检测捏合，防止单指伸出被误判
 * 3. 支持非拇指指尖成对捏合检测
 */
object GestureClassifier {

    private const val TAG = "GestureClassifier"

    // 手指伸出角度阈值 (度) - v5 优化: 降低四指阈值/提高拇指阈值
    private const val FINGER_EXTENDED_ANGLE = 125.0 // 大于此角度视为伸直 (原135°)
    private const val THUMB_EXTENDED_ANGLE = 155.0 // 拇指伸直阈值 (原130°, 提高以减少假阳性)

    // 拇指指尖到食指根部的归一化距离阈值
    private const val THUMB_EXTENDED_DIST = 0.35

    // 捏合检测阈值 (v5 优化)
    private const val PINCH_DIST_THRESHOLD = 0.40  // 拇指捏合距离阈值
    private const val FINGER_PINCH_DIST_THRESHOLD = 0.15  // 非拇指捏合距离阈值(更严格)
    private const val PINCH_MIN_ANGLE = 70.0    // 捏合候选最小角度
    private const val PINCH_MAX_ANGLE = 150.0   // 捏合候选最大角度

    // 手指枚举
    enum class FingerType { THUMB, INDEX, MIDDLE, RING, PINKY }

    // 捏合数据类
    data class PinchInfo(
        val finger1: FingerType,
        val finger2: FingerType,
        val normDist: Float
    )

    data class FingerState(
        val thumb: Boolean,
        val index: Boolean,
        val middle: Boolean,
        val ring: Boolean,
        val pinky: Boolean,
        val pinch: PinchInfo? = null
    ) {
        val extendedCount: Int
            get() = listOf(thumb, index, middle, ring, pinky).count { it }
    }

    data class CustomGesture(
        val name: String,
        val label: String,
        val fingers: FingerState,
    )

    /**
     * 计算 3D 距离
     */
    private fun dist3D(a: Triple<Float, Float, Float>, b: Triple<Float, Float, Float>): Float {
        val dx = a.first - b.first
        val dy = a.second - b.second
        val dz = a.third - b.third
        return sqrt((dx * dx + dy * dy + dz * dz).toDouble()).toFloat()
    }

    /**
     * 计算 2D 距离
     */
    private fun dist2D(a: Triple<Float, Float, Float>, b: Triple<Float, Float, Float>): Float {
        val dx = a.first - b.first
        val dy = a.second - b.second
        return sqrt((dx * dx + dy * dy).toDouble()).toFloat()
    }

    /**
     * 计算三点夹角 (度)
     */
    private fun angleDeg(a: Triple<Float, Float, Float>, b: Triple<Float, Float, Float>, c: Triple<Float, Float, Float>): Float {
        val v1x = a.first - b.first
        val v1y = a.second - b.second
        val v2x = c.first - b.first
        val v2y = c.second - b.second
        val dot = v1x * v2x + v1y * v2y
        val mag1 = sqrt((v1x * v1x + v1y * v1y).toDouble()).toFloat()
        val mag2 = sqrt((v2x * v2x + v2y * v2y).toDouble()).toFloat()
        if (mag1 < 1e-6f || mag2 < 1e-6f) return 0f
        val cosVal = (dot / (mag1 * mag2)).coerceIn(-1f, 1f)
        return (kotlin.math.acos(cosVal.toDouble()) * 180.0 / kotlin.math.PI).toFloat()
    }

    /**
     * 判断手指是否处于"捏合候选"姿态 (半弯曲)
     * 只有 MCP-PIP-DIP 角度在 [PINCH_MIN_ANGLE, PINCH_MAX_ANGLE] 范围内
     */
    private fun isPinchCandidate(fingerAngle: Float): Boolean {
        return fingerAngle in PINCH_MIN_ANGLE..PINCH_MAX_ANGLE
    }

    /**
     * 检测拇指与其他手指的捏合 (v5: 不再要求拇指未伸出)
     * 始终基于距离判定, 拇指"伸出"不代表未捏合
     */
    private fun detectThumbPinch(
        keypoints: List<Triple<Float, Float, Float>>,
        palmWidth: Float,
        isThumbExtended: Boolean,
        fingerAngles: Map<FingerType, Float>
    ): PinchInfo? {
        if (palmWidth < 1e-6f) return null

        // v5: 移除 isThumbExtended 守卫 — 捏合时拇指可能仍被识别为"伸出"
        val thumbTip = keypoints[4]
        val pinchTargets = listOf(
            Triple(8, FingerType.INDEX, fingerAngles[FingerType.INDEX] ?: 0f),
            Triple(12, FingerType.MIDDLE, fingerAngles[FingerType.MIDDLE] ?: 0f),
            Triple(16, FingerType.RING, fingerAngles[FingerType.RING] ?: 0f),
            Triple(20, FingerType.PINKY, fingerAngles[FingerType.PINKY] ?: 0f)
        )

        var bestPinch: PinchInfo? = null
        var minDist = Float.MAX_VALUE

        for ((tipIdx, fingerType, angle) in pinchTargets) {
            val tip = keypoints[tipIdx]
            val d3D = dist3D(thumbTip, tip)
            val normDist = d3D / palmWidth

            // 调试：打印每个手指的 3D 距离
            Log.i(TAG, "拇指-$fingerType: 3D距离=${"%.4f".format(d3D)}, 归一化=${"%.4f".format(normDist)}, 角度=${"%.1f".format(angle)}°, 候选=${isPinchCandidate(angle)}")

            // 关键改进：只有半弯曲的手指才是捏合候选
            if (!isPinchCandidate(angle)) continue

            if (normDist < PINCH_DIST_THRESHOLD && normDist < minDist) {
                minDist = normDist
                bestPinch = PinchInfo(FingerType.THUMB, fingerType, normDist)
                Log.w(TAG, "✅ 检测到捏合: THUMB-$fingerType, 距离=${"%.4f".format(normDist)}")
            }
        }

        return bestPinch
    }

    /**
     * 检测非拇指指尖之间的成对捏合 (v5: 新增角度守卫 + 使用更严格阈值)
     * 要求至少一根手指不是完全卷曲 (角度 > 80°) 以防止握拳假阳性
     */
    private fun detectFingerPairPinch(
        keypoints: List<Triple<Float, Float, Float>>,
        palmWidth: Float,
        fingerAngles: Map<FingerType, Float>
    ): PinchInfo? {
        if (palmWidth < 1e-6f) return null

        val fingertips = mapOf(
            FingerType.INDEX to Pair(8, fingerAngles[FingerType.INDEX] ?: 0f),
            FingerType.MIDDLE to Pair(12, fingerAngles[FingerType.MIDDLE] ?: 0f),
            FingerType.RING to Pair(16, fingerAngles[FingerType.RING] ?: 0f),
            FingerType.PINKY to Pair(20, fingerAngles[FingerType.PINKY] ?: 0f)
        )

        val fingerPairs: List<Pair<FingerType, FingerType>> = listOf(
            Pair(FingerType.INDEX, FingerType.MIDDLE),
            Pair(FingerType.INDEX, FingerType.RING),
            Pair(FingerType.INDEX, FingerType.PINKY),
            Pair(FingerType.MIDDLE, FingerType.RING),
            Pair(FingerType.MIDDLE, FingerType.PINKY),
            Pair(FingerType.RING, FingerType.PINKY)
        )

        var bestPinch: PinchInfo? = null
        var minDist = Float.MAX_VALUE

        fingerPairs.forEach { pair ->
            val f1 = pair.first
            val f2 = pair.second
            val (idx1, ang1) = fingertips[f1]!!
            val (idx2, ang2) = fingertips[f2]!!

            // v5: 至少一根手指角度 > 80° (不是完全卷曲在拳中)
            if (ang1 < 80f && ang2 < 80f) return@forEach

            val tip1 = keypoints[idx1]
            val tip2 = keypoints[idx2]
            val d3D = dist3D(tip1, tip2)
            val normDist = d3D / palmWidth

            // v5: 使用更严格的 FINGER_PINCH_DIST_THRESHOLD
            if (normDist < FINGER_PINCH_DIST_THRESHOLD && normDist < minDist) {
                minDist = normDist
                bestPinch = PinchInfo(f1, f2, normDist)
            }
        }

        return bestPinch
    }

    /**
     * 基于关节角度的手指伸出判定 + 3D 捏合检测
     */
    fun classifyFingers(keypoints: List<Triple<Float, Float, Float>>): FingerState {
        require(keypoints.size == 21) { "需要 21 个关键点" }

        val palmWidth = dist2D(keypoints[5], keypoints[17])
        if (palmWidth < 1e-6f) {
            return FingerState(false, false, false, false, false)
        }

        // 计算所有手指的关节角度
        val fingerAngles = mapOf(
            FingerType.INDEX to angleDeg(keypoints[5], keypoints[6], keypoints[7]),
            FingerType.MIDDLE to angleDeg(keypoints[9], keypoints[10], keypoints[11]),
            FingerType.RING to angleDeg(keypoints[13], keypoints[14], keypoints[15]),
            FingerType.PINKY to angleDeg(keypoints[17], keypoints[18], keypoints[19])
        )

        val indexAngle = fingerAngles[FingerType.INDEX]!!
        val middleAngle = fingerAngles[FingerType.MIDDLE]!!
        val ringAngle = fingerAngles[FingerType.RING]!!
        val pinkyAngle = fingerAngles[FingerType.PINKY]!!

        // 手指伸出判定
        val isIndex = indexAngle > FINGER_EXTENDED_ANGLE
        val isMiddle = middleAngle > FINGER_EXTENDED_ANGLE
        val isRing = ringAngle > FINGER_EXTENDED_ANGLE
        val isPinky = pinkyAngle > FINGER_EXTENDED_ANGLE

        // 拇指判定
        val thumbAngle = angleDeg(keypoints[1], keypoints[2], keypoints[3])
        val thumbTipToIndexRoot = dist2D(keypoints[4], keypoints[5])
        val normDist = thumbTipToIndexRoot / palmWidth
        val isThumb = (thumbAngle > THUMB_EXTENDED_ANGLE) && (normDist > THUMB_EXTENDED_DIST)

        // 调试日志：打印所有角度
        if (Math.random() < 0.5) { // 提高到 50% 采样
            android.util.Log.d("PinchDebug", "角度: 食=${"%.1f".format(indexAngle)}° 中=${"%.1f".format(middleAngle)}° 无=${"%.1f".format(ringAngle)}° 小=${"%.1f".format(pinkyAngle)}° 拇=${"%.1f".format(thumbAngle)}° | 拇-食根=${"%.3f".format(normDist)} | 伸出: 食=$isIndex 中=$isMiddle 无=$isRing 小=$isPinky 拇=$isThumb")
        }

        // 捏合检测：先检测拇指捏合，再检测指尖成对捏合
        var pinch = detectThumbPinch(keypoints, palmWidth, isThumb, fingerAngles)
        
        // 如果没有拇指捏合，检测指尖成对捏合
        if (pinch == null) {
            pinch = detectFingerPairPinch(keypoints, palmWidth, fingerAngles)
        }

        if (pinch != null && Math.random() < 0.3) {
            android.util.Log.d("PinchDebug", "🎯 检测到捏合: ${pinch.finger1}-${pinch.finger2}, 距离=${"%.4f".format(pinch.normDist)}")
        }

        return FingerState(isThumb, isIndex, isMiddle, isRing, isPinky, pinch)
    }

    /**
     * 分类手势
     */
    fun classify(keypoints: List<Triple<Float, Float, Float>>): CustomGesture? {
        if (keypoints.size != 21) return null
        val fingers = classifyFingers(keypoints)
        val name = classifyBySignature(fingers)
        val label = GESTURE_LABELS[name] ?: name
        return CustomGesture(name, label, fingers)
    }

    private fun classifyBySignature(f: FingerState): String {
        // 优先检测捏合手势
        if (f.pinch != null) {
            return classifyPinch(f.pinch)
        }

        // 全无伸出
        if (f.extendedCount == 0) return "Fist"
        // 全部伸出
        if (f.thumb && f.index && f.middle && f.ring && f.pinky) return "Open_Palm"

        // 单指伸出
        if (f.extendedCount == 1) {
            return when {
                f.index -> "Index_Only"
                f.middle -> "Middle_Only"
                f.ring -> "Ring_Only"
                f.pinky -> "Pinky_Only"
                f.thumb -> "Thumb_Only"
                else -> "Unknown_Single"
            }
        }

        // 双指组合
        if (f.extendedCount == 2) {
            return when {
                f.index && f.middle -> "Victory"
                f.thumb && f.index -> "Pinch_Open"
                f.thumb && f.middle -> "Thumb_Middle"
                f.thumb && f.ring -> "Thumb_Ring"
                f.thumb && f.pinky -> "Call_Me"
                f.index && f.ring -> "Index_Ring"
                f.index && f.pinky -> "Rock"
                f.middle && f.ring -> "Middle_Ring"
                f.middle && f.pinky -> "Middle_Pinky"
                f.ring && f.pinky -> "Ring_Pinky"
                else -> "Unknown_Double"
            }
        }

        // 三指组合
        if (f.extendedCount == 3) {
            return when {
                f.index && f.middle && f.ring -> "Three_Fingers"
                f.thumb && f.index && f.middle -> "Thumb_Index_Middle"
                f.index && f.middle && f.pinky -> "Index_Middle_Pinky"
                f.thumb && f.index && f.pinky -> "Thumb_Index_Pinky"
                else -> "Unknown_Triple"
            }
        }

        // 四指组合
        if (f.extendedCount == 4) {
            return when {
                !f.thumb -> "Four_Fingers"
                !f.index -> "No_Index"
                !f.middle -> "No_Middle"
                !f.ring -> "No_Ring"
                !f.pinky -> "No_Pinky"
                else -> "Unknown_Quad"
            }
        }

        return "Unknown"
    }

    /**
     * 根据捏合信息分类
     */
    private fun classifyPinch(pinch: PinchInfo): String {
        val f1 = pinch.finger1
        val f2 = pinch.finger2
        val sorted = listOf(f1, f2).sortedBy { it.name }

        return when {
            sorted == listOf(FingerType.INDEX, FingerType.MIDDLE) -> "Pinch_Index_Middle"
            sorted == listOf(FingerType.INDEX, FingerType.RING) -> "Pinch_Index_Ring"
            sorted == listOf(FingerType.INDEX, FingerType.PINKY) -> "Pinch_Index_Pinky"
            sorted == listOf(FingerType.MIDDLE, FingerType.RING) -> "Pinch_Middle_Ring"
            sorted == listOf(FingerType.MIDDLE, FingerType.PINKY) -> "Pinch_Middle_Pinky"
            sorted == listOf(FingerType.RING, FingerType.PINKY) -> "Pinch_Ring_Pinky"
            // 拇指相关的捏合
            f1 == FingerType.THUMB || f2 == FingerType.THUMB -> {
                val other = if (f1 == FingerType.THUMB) f2 else f1
                when (other) {
                    FingerType.INDEX -> "Pinch_Thumb_Index"
                    FingerType.MIDDLE -> "Pinch_Thumb_Middle"
                    FingerType.RING -> "Pinch_Thumb_Ring"
                    FingerType.PINKY -> "Pinch_Thumb_Pinky"
                    else -> "Unknown_Pinch"
                }
            }
            else -> "Unknown_Pinch"
        }
    }

    /** 手势中文标签映射 */
    val GESTURE_LABELS = mapOf(
        "Fist" to "握拳",
        "Open_Palm" to "手掌",
        "Index_Only" to "食指",
        "Middle_Only" to "中指",
        "Ring_Only" to "无名指",
        "Pinky_Only" to "小指",
        "Thumb_Only" to "拇指",
        "Victory" to "V手势",
        "Pinch_Open" to "拇食指",
        "Thumb_Middle" to "拇中指",
        "Thumb_Ring" to "拇无名指",
        "Call_Me" to "打电话",
        "Index_Ring" to "食无名指",
        "Rock" to "摇滚",
        "Middle_Ring" to "中无名指",
        "Middle_Pinky" to "中小指",
        "Ring_Pinky" to "无名小指",
        "Three_Fingers" to "三指",
        "Thumb_Index_Middle" to "拇食中",
        "Index_Middle_Pinky" to "食中小",
        "Thumb_Index_Pinky" to "拇食小",
        "Four_Fingers" to "四指",
        "No_Index" to "无食指",
        "No_Middle" to "无中指",
        "No_Ring" to "无名指",
        "No_Pinky" to "小指",
        "Pinch_Thumb_Index" to "捏合(拇-食)",
        "Pinch_Thumb_Middle" to "捏合(拇-中)",
        "Pinch_Thumb_Ring" to "捏合(拇-无名)",
        "Pinch_Thumb_Pinky" to "捏合(拇-小)",
        "Pinch_Index_Middle" to "捏合(食-中)",
        "Pinch_Index_Ring" to "捏合(食-无名)",
        "Pinch_Index_Pinky" to "捏合(食-小)",
        "Pinch_Middle_Ring" to "捏合(中-无名)",
        "Pinch_Middle_Pinky" to "捏合(中-小)",
        "Pinch_Ring_Pinky" to "捏合(无名-小)",
        "Unknown_Pinch" to "未知捏合",
        "Unknown_Single" to "未知单指",
        "Unknown_Double" to "未知双指",
        "Unknown_Triple" to "未知三指",
        "Unknown_Quad" to "未知四指",
        "Unknown" to "未知",
    )
}
