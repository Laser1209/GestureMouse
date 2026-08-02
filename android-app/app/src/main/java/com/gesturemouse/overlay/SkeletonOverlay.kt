package com.gesturemouse.overlay

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.util.AttributeSet
import android.view.View
import kotlin.math.min

class SkeletonOverlay(context: Context, attrs: AttributeSet?) : View(context, attrs) {

    // 支持最多 2 手
    private data class HandState(
        var lx: FloatArray? = null,
        var ly: FloatArray? = null,
        var gesture: String = "",
        var conf: Float = 0f,
        var present: Boolean = false
    )
    private val hands = arrayOf(HandState(), HandState())

    var rotationDeg: Int = 0 // 与 computeHeaderRotation 返回值对齐 (encoder buffer 已正立)
        set(value) {
            field = value
            invalidate()
        }

    private val imageWidth = 1280
    private val imageHeight = 720

    // 不同手的颜色
    private val handColors = arrayOf(
        Color.parseColor("#30FF30"), // 绿色：手 1
        Color.parseColor("#3090FF")  // 蓝色：手 2
    )

    private val linePaint = Paint()
    private val pointPaint = Paint()
    private val badgePaint = Paint()
    private val textPaint = Paint()
    private val dotPaint = Paint()

    init {
        linePaint.strokeWidth = 6f
        linePaint.style = Paint.Style.STROKE
        linePaint.strokeCap = Paint.Cap.ROUND
        linePaint.isAntiAlias = true

        pointPaint.strokeWidth = 12f
        pointPaint.style = Paint.Style.FILL
        pointPaint.isAntiAlias = true

        badgePaint.isAntiAlias = true

        textPaint.color = Color.WHITE
        textPaint.textSize = 28f
        textPaint.isAntiAlias = true

        dotPaint.isAntiAlias = true
    }

    fun setResult(lx: FloatArray?, ly: FloatArray?, gesture: String, conf: Float, present: Boolean, handIndex: Int = 0) {
        if (handIndex in hands.indices) {
            val hand = hands[handIndex]
            hand.lx = lx
            hand.ly = ly
            hand.gesture = gesture
            hand.conf = conf
            hand.present = present
        }
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        drawStatus(canvas)
        
        for ((idx, hand) in hands.withIndex()) {
            val xs = hand.lx ?: continue
            val ys = hand.ly ?: continue
            if (xs.size < 21 || ys.size < 21) continue

            // 设置当前手的颜色
            linePaint.color = handColors[idx]
            pointPaint.color = if (idx == 0) Color.YELLOW else Color.CYAN

            val r = rotationDeg % 360
            val outW = if (r == 90 || r == 270) imageHeight else imageWidth
            val outH = if (r == 90 || r == 270) imageWidth else imageHeight
            val scale = min(width * 1f / outW, height * 1f / outH)
            val contentW = outW * scale
            val contentH = outH * scale
            val ox = (width - contentW) / 2f
            val oy = (height - contentH) / 2f
            // 预览画面通过 buildTransform 做了水平镜像 (前置摄像头)
            // PC 端推送的是原始归一化坐标, 渲染时 x 需做 1-x 翻转以匹配镜像画面
            for ((a, b) in HAND_CONNECTIONS) {
                val x1 = ox + (1.0f - xs[a]) * contentW
                val y1 = oy + ys[a] * contentH
                val x2 = ox + (1.0f - xs[b]) * contentW
                val y2 = oy + ys[b] * contentH
                canvas.drawLine(x1, y1, x2, y2, linePaint)
            }
            for (i in xs.indices) {
                val x = ox + (1.0f - xs[i]) * contentW
                val y = oy + ys[i] * contentH
                canvas.drawCircle(x, y, 10f, pointPaint)
            }
        }
    }

    private fun drawStatus(canvas: Canvas) {
        val presentHands = hands.filter { it.present }
        val handCount = presentHands.size
        
        val label = if (handCount > 0) {
            val handLabels = presentHands.mapIndexed { idx, hand ->
                val displayName = hand.gesture.ifEmpty { "未知" }
                val (cn, emoji) = GESTURE_LABELS[displayName] ?: (displayName to "🫠")
                "$cn $emoji"
            }
            "${handCount}手: ${handLabels.joinToString(" | ")}"
        } else {
            "未识别"
        }
        val pad = 24f
        val textW = textPaint.measureText(label)
        val bg = RectF(pad - 12f, pad - 10f, pad + textW + 42f, pad + 40f)
        badgePaint.color = if (handCount > 0) Color.parseColor("#CC00AA00") else Color.parseColor("#CCAA0000")
        canvas.drawRoundRect(bg, 20f, 20f, badgePaint)
        dotPaint.color = if (handCount > 0) Color.GREEN else Color.RED
        canvas.drawCircle(pad + 10f, pad + 15f, 10f, dotPaint)
        canvas.drawText(label, pad + 28f, pad + 26f, textPaint)
    }

    companion object {
        val HAND_CONNECTIONS = listOf(
            0 to 1, 1 to 2, 2 to 3, 3 to 4,
            0 to 5, 5 to 6, 6 to 7, 7 to 8,
            5 to 9, 9 to 10, 10 to 11, 11 to 12,
            9 to 13, 13 to 14, 14 to 15, 15 to 16,
            13 to 17, 17 to 18, 18 to 19, 19 to 20,
            0 to 17,
        )

        val GESTURE_LABELS = mapOf(
            "Closed_Fist" to ("握拳" to "✊"),
            "Open_Palm" to ("手掌" to "🖐️"),
            "Pointing_Up" to ("食指上指" to "☝️"),
            "Thumb_Down" to ("拇指朝下" to "👎"),
            "Thumb_Up" to ("拇指朝上" to "👍"),
            "Victory" to ("胜利" to "✌️"),
            "ILoveYou" to ("爱你" to "🤟"),
        )
    }
}
