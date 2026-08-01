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

    private var lx: FloatArray? = null
    private var ly: FloatArray? = null
    private var gesture: String = ""
    private var conf: Float = 0f
    private var present: Boolean = false

    var rotationDeg: Int = 270
        set(value) {
            field = value
            invalidate()
        }

    private val imageWidth = 1280
    private val imageHeight = 720

    private val linePaint = Paint()
    private val pointPaint = Paint()
    private val badgePaint = Paint()
    private val textPaint = Paint()
    private val dotPaint = Paint()

    init {
        linePaint.color = Color.parseColor("#30FF30")
        linePaint.strokeWidth = 6f
        linePaint.style = Paint.Style.STROKE
        linePaint.strokeCap = Paint.Cap.ROUND
        linePaint.isAntiAlias = true

        pointPaint.color = Color.YELLOW
        pointPaint.strokeWidth = 12f
        pointPaint.style = Paint.Style.FILL
        pointPaint.isAntiAlias = true

        badgePaint.isAntiAlias = true

        textPaint.color = Color.WHITE
        textPaint.textSize = 28f
        textPaint.isAntiAlias = true

        dotPaint.isAntiAlias = true
    }

    fun setResult(lx: FloatArray?, ly: FloatArray?, gesture: String, conf: Float, present: Boolean) {
        this.lx = lx
        this.ly = ly
        this.gesture = gesture
        this.conf = conf
        this.present = present
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        drawStatus(canvas)
        val xs = lx ?: return
        val ys = ly ?: return
        if (xs.size < 21 || ys.size < 21) return

        val r = rotationDeg % 360
        val outW = if (r == 90 || r == 270) imageHeight else imageWidth
        val outH = if (r == 90 || r == 270) imageWidth else imageHeight
        val scale = min(width * 1f / outW, height * 1f / outH)
        val contentW = outW * scale
        val contentH = outH * scale
        val ox = (width - contentW) / 2f
        val oy = (height - contentH) / 2f
        // 预览画面做了水平镜像，这里同步镜像关键点（x -> 1-x），网格才能与画面重叠
        val mx = { x: Float -> 1f - x }

        for ((a, b) in HAND_CONNECTIONS) {
            val x1 = ox + mx(xs[a]) * contentW
            val y1 = oy + ys[a] * contentH
            val x2 = ox + mx(xs[b]) * contentW
            val y2 = oy + ys[b] * contentH
            canvas.drawLine(x1, y1, x2, y2, linePaint)
        }
        for (i in xs.indices) {
            val x = ox + mx(xs[i]) * contentW
            val y = oy + ys[i] * contentH
            canvas.drawCircle(x, y, 10f, pointPaint)
        }
    }

    private fun drawStatus(canvas: Canvas) {
        val label = if (present) {
            if (gesture.isNotEmpty()) {
                val (cn, emoji) = GESTURE_LABELS[gesture] ?: (gesture to "🫠")
                "识别正常 · $cn $emoji · ${"%.0f".format(conf * 100)}%"
            } else {
                "已追踪 · 未知手势"
            }
        } else {
            "未识别"
        }
        val pad = 24f
        val textW = textPaint.measureText(label)
        val bg = RectF(pad - 12f, pad - 10f, pad + textW + 42f, pad + 40f)
        badgePaint.color = if (present) Color.parseColor("#CC00AA00") else Color.parseColor("#CCAA0000")
        canvas.drawRoundRect(bg, 20f, 20f, badgePaint)
        dotPaint.color = if (present) Color.GREEN else Color.RED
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
