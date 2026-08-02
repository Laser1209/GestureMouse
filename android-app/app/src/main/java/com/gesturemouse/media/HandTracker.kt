package com.gesturemouse.media

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageFormat
import android.graphics.Rect
import android.graphics.YuvImage
import android.media.Image
import android.util.Log
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.framework.image.MPImage
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizer
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizerResult
import java.io.ByteArrayOutputStream

data class HandResult(
    val present: Boolean,
    val keypoints: List<Triple<Float, Float, Float>>?,
    val gesture: String?,
    val conf: Float,
    val latencyMs: Long,
    val customGesture: String? = null,
    val customGestureLabel: String? = null,
)

class HandTracker(private val context: Context) {

    private var recognizer: GestureRecognizer? = null

    init {
        try {
            val baseOptions = BaseOptions.builder()
                .setModelAssetPath("gesture_recognizer.task")
                .build()
            val options = GestureRecognizer.GestureRecognizerOptions.builder()
                .setBaseOptions(baseOptions)
                .setNumHands(2) // 支持双手
                .setRunningMode(RunningMode.VIDEO)
                .build()
            recognizer = GestureRecognizer.createFromOptions(context, options)
            Log.i(TAG, "HandTracker 初始化成功 (NumHands=2)")
        } catch (e: Exception) {
            Log.e(TAG, "HandTracker 初始化失败", e)
            recognizer = null
        }
    }

    /**
     * 识别多手，返回手部结果列表
     */
    fun recognizeMulti(yuvImage: Image, timestampMs: Long): List<HandResult> {
        val startMs = System.currentTimeMillis()
        val rec = recognizer ?: return emptyList()
        return try {
            val bitmap = yuvToBitmap(yuvImage) ?: return emptyList()
            val mpImage: MPImage = BitmapImageBuilder(bitmap).build()
            val result: GestureRecognizerResult = rec.recognizeForVideo(mpImage, timestampMs)
            bitmap.recycle()
            parseMultiResult(result, System.currentTimeMillis() - startMs)
        } catch (e: Exception) {
            Log.e(TAG, "recognizeMulti 异常", e)
            emptyList()
        }
    }

    private fun parseMultiResult(result: GestureRecognizerResult, latencyMs: Long): List<HandResult> {
        val landmarksList = result.landmarks()
        val gesturesList = result.gestures()
        val results = mutableListOf<HandResult>()

        for (i in landmarksList.indices) {
            val handLandmarks = landmarksList[i]
            if (handLandmarks.isEmpty()) continue

            val keypoints = handLandmarks.map { Triple(it.x(), it.y(), it.z()) }
            var gesture: String? = null
            var conf = 0f
            if (i < gesturesList.size && gesturesList[i].isNotEmpty()) {
                val top = gesturesList[i][0]
                gesture = top.categoryName()
                conf = top.score()
            }
            val present = keypoints.size == 21
            var customGesture: String? = null
            var customGestureLabel: String? = null
            if (present) {
                val custom = GestureClassifier.classify(keypoints)
                if (custom != null) {
                    customGesture = custom.name
                    customGestureLabel = custom.label
                }
            }
            results.add(HandResult(present, if (present) keypoints else null, gesture, conf, latencyMs, customGesture, customGestureLabel))
        }
        return results
    }

    private fun yuvToBitmap(image: Image): Bitmap? {
        return try {
            val width = image.width
            val height = image.height
            val nv21 = yuv420ToNv21(image, width, height)
            val yuvImage = YuvImage(nv21, ImageFormat.NV21, width, height, null)
            val out = ByteArrayOutputStream()
            yuvImage.compressToJpeg(Rect(0, 0, width, height), 100, out)
            val jpegBytes = out.toByteArray()
            BitmapFactory.decodeByteArray(jpegBytes, 0, jpegBytes.size)
        } catch (e: Exception) {
            Log.e(TAG, "YUV 转 Bitmap 失败", e)
            null
        }
    }

    private fun yuv420ToNv21(image: Image, width: Int, height: Int): ByteArray {
        val ySize = width * height
        val uvSize = ySize / 2
        val nv21 = ByteArray(ySize + uvSize)
        val planes = image.planes

        // Y plane
        val yBuffer = planes[0].buffer
        val yRowStride = planes[0].rowStride
        if (yRowStride == width) {
            yBuffer.get(nv21, 0, ySize)
        } else {
            var pos = 0
            for (row in 0 until height) {
                yBuffer.position(row * yRowStride)
                yBuffer.get(nv21, pos, width)
                pos += width
            }
        }

        // U/V planes: NV21 = VU interleaved
        val uBuffer = planes[1].buffer
        val vBuffer = planes[2].buffer
        val uPixelStride = planes[1].pixelStride
        val uRowStride = planes[1].rowStride
        val uvHeight = height / 2
        val uvWidth = width / 2
        var uvPos = ySize
        for (row in 0 until uvHeight) {
            for (col in 0 until uvWidth) {
                val idx = row * uRowStride + col * uPixelStride
                nv21[uvPos++] = vBuffer.get(idx)
                nv21[uvPos++] = uBuffer.get(idx)
            }
        }
        return nv21
    }

    fun close() {
        try {
            recognizer?.close()
        } catch (e: Exception) {
            Log.e(TAG, "close 异常", e)
        }
        recognizer = null
    }

    companion object {
        private const val TAG = "HandTracker"
    }
}
