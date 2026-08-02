package com.gesturemouse

import android.Manifest
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Matrix
import android.graphics.SurfaceTexture
import android.os.Bundle
import android.util.Log
import android.view.Surface
import android.view.TextureView
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.view.View
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.gesturemouse.cam.Camera2Streamer
import com.gesturemouse.media.H264Encoder
import com.gesturemouse.media.H264PreviewDecoder
import com.gesturemouse.media.HandTracker
import com.gesturemouse.net.Config
import com.gesturemouse.net.KeypointClient
import com.gesturemouse.overlay.SkeletonOverlay
import com.gesturemouse.tunnel.StreamServer

class MainActivity : AppCompatActivity() {

    private val tag = "GestureMouse"
    private lateinit var textureView: TextureView
    private lateinit var statusView: TextView
    private lateinit var skeletonOverlay: SkeletonOverlay
    private lateinit var startButton: Button
    private lateinit var sidePanel: LinearLayout
    private lateinit var titleView: TextView
    private lateinit var legendGroup: View
    private var encoder: H264Encoder? = null
    private var previewDecoder: H264PreviewDecoder? = null
    private var streamServer: StreamServer? = null
    private var camera: Camera2Streamer? = null
    private var imageReader: android.media.ImageReader? = null
    private var handTracker: HandTracker? = null
    private var trackerThread: android.os.HandlerThread? = null
    private var trackerHandler: android.os.Handler? = null
    private var trackerLogWriter: java.io.BufferedWriter? = null
    private var frameIndex: Int = 0
    private var keypointClient: KeypointClient? = null
    private var startPending = false
    @Volatile
    private var rotationDeg = 90
    private var updateCount = 0

    private fun dumpDebug(msg: String) {
        try {
            val dir = getExternalFilesDir(null)
            java.io.File(dir, "gesturemouse_debug.txt").appendText(msg + "\n")
        } catch (_: Exception) {
        }
    }

    private val permissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) start() else statusView.text = "需要摄像头权限"
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContentView(R.layout.activity_main)
        Log.d(tag, "onCreate")
        textureView = findViewById(R.id.preview)
        statusView = findViewById(R.id.status)
        skeletonOverlay = findViewById(R.id.skeleton_overlay)
        startButton = findViewById(R.id.btn_start)
        sidePanel = findViewById(R.id.side_panel)
        titleView = findViewById(R.id.title)
        legendGroup = findViewById(R.id.legend_group)
        startButton.setOnClickListener { toggle() }
        textureView.surfaceTextureListener = object : TextureView.SurfaceTextureListener {
            override fun onSurfaceTextureAvailable(surface: SurfaceTexture, w: Int, h: Int) {
                Log.d(tag, "surface available $w x $h startPending=$startPending")
                textureView.setTransform(buildTransform())
                dumpDebug("surfaceAvailable w=$w h=$h rot=$rotationDeg")
                if (startPending) {
                    startPending = false
                    start()
                }
            }

            override fun onSurfaceTextureSizeChanged(surface: SurfaceTexture, w: Int, h: Int) {
                Log.d(tag, "surface size changed $w x $h")
                textureView.setTransform(buildTransform())
            }

            override fun onSurfaceTextureDestroyed(surface: SurfaceTexture): Boolean = true

            override fun onSurfaceTextureUpdated(surface: SurfaceTexture) {
                if (updateCount++ % 15 == 0) {
                    // 相机 buffer 就绪后 TextureView 需要重新应用 transform，
                    // 否则停留在初始(竖屏)矩阵导致画面方向错误、拉伸。
                    textureView.setTransform(buildTransform())
                }
            }
        }
        requestCamera()
    }

    override fun onResume() {
        super.onResume()
        Log.d(tag, "onResume streamServer=${streamServer != null}")
        if (streamServer == null) requestCamera()
    }

    private fun toggle() {
        if (streamServer == null) requestCamera() else stop()
    }

    private fun requestCamera() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
            == PackageManager.PERMISSION_GRANTED
        ) {
            start()
        } else {
            permissionLauncher.launch(Manifest.permission.CAMERA)
        }
    }

    // 设备实际使用的 16:9 尺寸 (由摄像头能力决定)
    private var actualWidth: Int = Config.WIDTH
    private var actualHeight: Int = Config.HEIGHT

    private fun start() {
        if (streamServer != null) return
        if (textureView.surfaceTexture == null) {
            Log.d(tag, "start 延迟，等待 surface")
            startPending = true
            return
        }
        Log.d(tag, "start() 执行")
        statusView.text = "启动中..."
        updateRunningUi(true)

        // 以设备摄像头实际支持的 16:9 尺寸为基准
        val (camW, camH) = Camera2Streamer.queryBest16to9Size(this, Config.WIDTH)
        actualWidth = camW
        actualHeight = camH
        Log.i(tag, "设备 16:9 尺寸: ${camW}x${camH}")
        dumpDebug("设备16:9尺寸: ${camW}x${camH}")

        val surfaceTexture = textureView.surfaceTexture
        val previewDecoder = H264PreviewDecoder(
            Surface(surfaceTexture), actualWidth, actualHeight,
        ).also { it.start() }
        this.previewDecoder = previewDecoder

        val enc = H264Encoder(
            actualWidth, actualHeight, Config.BITRATE, Config.FPS, Config.I_FRAME_INTERVAL,
        ) { packet ->
            streamServer?.enqueue(packet)
            previewDecoder.feed(packet.data, packet.ptsMs.toLong() * 1000)
        }
        enc.start()
        encoder = enc

        val server = StreamServer(
            Config.STREAM_SERVER_NAME, actualWidth, actualHeight,
            rotationProvider = { rotationDeg },
            configProvider = { encoder?.lastConfig },
        ) { msg -> runOnUiThread { statusView.text = msg } }
        server.start()
        streamServer = server

        // ImageReader 按设备 16:9 尺寸等比缩小 (保持宽高比一致)
        try {
            val irW = actualWidth / 2
            val irH = actualHeight / 2
            val ir = android.media.ImageReader.newInstance(irW, irH, android.graphics.ImageFormat.YUV_420_888, 2)
            val ht = HandTracker(this)
            val htThread = android.os.HandlerThread("hand-tracker").also { it.start() }
            val htHandler = android.os.Handler(htThread.looper)
            val tsFormat = java.text.SimpleDateFormat("yyyyMMdd_HHmmss", java.util.Locale.US)
            val logFile = java.io.File(cacheDir, "hand_tracker_${tsFormat.format(java.util.Date())}.log")
            val logWriter = java.io.BufferedWriter(java.io.FileWriter(logFile))

            ir.setOnImageAvailableListener({ reader ->
                val img = reader.acquireLatestImage() ?: return@setOnImageAvailableListener
                try {
                    val ts = System.currentTimeMillis()
                    val handResults = ht.recognizeMulti(img, ts)
                    val idx = frameIndex++
                    
                    // 处理多手结果
                    val handCount = handResults.size
                    val primaryResult = handResults.firstOrNull()
                    
                    // 日志记录 (简化版：只记录第一只手)
                    val json = buildString {
                        append("{")
                        append("\"ts\":").append(ts).append(",")
                        append("\"frame_index\":").append(idx).append(",")
                        append("\"hand_count\":").append(handCount).append(",")
                        if (primaryResult != null) {
                            append("\"present\":").append(primaryResult.present).append(",")
                            append("\"gesture\":").append(if (primaryResult.gesture != null) "\"${primaryResult.gesture}\"" else "null").append(",")
                            append("\"custom_gesture\":").append(if (primaryResult.customGesture != null) "\"${primaryResult.customGesture}\"" else "null").append(",")
                            append("\"custom_gesture_label\":").append(if (primaryResult.customGestureLabel != null) "\"${primaryResult.customGestureLabel}\"" else "null")
                        } else {
                            append("\"present\":false,\"gesture\":null,\"custom_gesture\":null,\"custom_gesture_label\":null")
                        }
                        append("}")
                    }
                    synchronized(logWriter) {
                        logWriter.write(json)
                        logWriter.newLine()
                        logWriter.flush()
                    }
                    if (idx % 30 == 0) {
                        Log.d("HandTracker", "frame=$idx hands=$handCount custom=${primaryResult?.customGesture}(${primaryResult?.customGestureLabel})")
                    }
                    
                    // 驱动 SkeletonOverlay (支持多手绘制)
                    runOnUiThread {
                        // 先清空所有骨架
                        skeletonOverlay.setResult(null, null, "", 0f, false, handIndex = 0)
                        skeletonOverlay.setResult(null, null, "", 0f, false, handIndex = 1)
                        
                        for ((i, result) in handResults.withIndex()) {
                            if (result.present && result.keypoints != null) {
                                val kx = FloatArray(21)
                                val ky = FloatArray(21)
                                result.keypoints.forEachIndexed { ki, t -> kx[ki] = t.first; ky[ki] = t.second }
                                val displayLabel = result.customGestureLabel ?: result.gesture ?: ""
                                skeletonOverlay.setResult(kx, ky, displayLabel, result.conf, true, handIndex = i)
                            }
                        }
                    }
                } catch (e: Exception) {
                    Log.e("HandTracker", "process 异常", e)
                } finally {
                    img.close()
                }
            }, htHandler)

            imageReader = ir
            handTracker = ht
            trackerThread = htThread
            trackerHandler = htHandler
            trackerLogWriter = logWriter
            Log.i("HandTracker", "日志路径: ${logFile.absolutePath}")
        } catch (e: Exception) {
            Log.e("HandTracker", "初始化失败", e)
        }

        camera = Camera2Streamer(
            this, enc.inputSurface ?: Surface(surfaceTexture), null,
            previewWidth = actualWidth,
            previewHeight = actualHeight,
            onStatus = { msg -> runOnUiThread { statusView.text = msg } },
            onOpened = { sensorOrientation, isFront ->
                rotationDeg = computeHeaderRotation(sensorOrientation, isFront)
                dumpDebug("onOpened rotationDeg=$rotationDeg sensor=$sensorOrientation front=$isFront")
                runOnUiThread {
                    textureView.setTransform(buildTransform())
                    skeletonOverlay.rotationDeg = rotationDeg
                    statusView.text = "摄像头已开启 (sensor=${sensorOrientation}°)"
                    dumpDebug("setTransform called w=${textureView.width} h=${textureView.height} rot=$rotationDeg")
                }
            },
            imageReader = imageReader,
        ).also { it.start() }

        val kp = KeypointClient { result ->
            runOnUiThread {
                skeletonOverlay.setResult(
                    result?.lx, result?.ly,
                    result?.gesture ?: "", result?.conf ?: 0f, result?.present ?: false,
                )
            }
        }
        kp.start()
        keypointClient = kp
    }

    private fun stop() {
        camera?.stop()
        camera = null
        streamServer?.stop()
        streamServer = null
        encoder?.stop()
        encoder = null
        previewDecoder?.stop()
        previewDecoder = null
        keypointClient?.stop()
        keypointClient = null
        imageReader?.close()
        imageReader = null
        handTracker?.close()
        handTracker = null
        trackerThread?.quitSafely()
        trackerThread = null
        trackerHandler = null
        try { trackerLogWriter?.close() } catch (_: Exception) {}
        trackerLogWriter = null
        frameIndex = 0
        runOnUiThread { skeletonOverlay.setResult(null, null, "", 0f, false) }
        statusView.text = "已停止"
        updateRunningUi(false)
    }

    private fun computeHeaderRotation(sensorOrientation: Int, isFront: Boolean): Int {
        // 实测（vivo V2516A 前摄）：encoder 输出的 buffer 本来就是正立方向
        // （PC 端 rot_0 检出正立人脸），无需旋转，故 header rotation 恒为 0。
        val displayRotation = windowManager.defaultDisplay.rotation
        val deviceDegrees = when (displayRotation) {
            Surface.ROTATION_90 -> 90
            Surface.ROTATION_180 -> 180
            Surface.ROTATION_270 -> 270
            else -> 0
        }
        Log.d(
            tag,
            "computeHeaderRotation sensor=$sensorOrientation front=$isFront " +
                "displayRot=$displayRotation devDeg=$deviceDegrees -> 0 (encoder buffer 已正立)",
        )
        return 0
    }

    private fun updateRunningUi(running: Boolean) {
        runOnUiThread {
            startButton.text = if (running) "停止推流" else getString(R.string.btn_start)
            titleView.visibility = if (running) View.GONE else View.VISIBLE
            legendGroup.visibility = if (running) View.GONE else View.VISIBLE
            val widthDp = if (running) 118 else 200
            sidePanel.layoutParams = sidePanel.layoutParams.apply {
                width = (widthDp * resources.displayMetrics.density).toInt()
            }
        }
    }

    private fun buildTransform(): Matrix {
        // TextureView 默认将纹理 (actualWidth x actualHeight) 拉伸填满整个 view。
        // setTransform 的 Matrix 在像素坐标系中工作，作用于已拉伸的画面。
        // 因此需要用 "缩放后尺寸 / view 尺寸" 作为 Matrix 缩放比例。
        val matrix = Matrix()
        val viewWidth = textureView.width.toFloat()
        val viewHeight = textureView.height.toFloat()
        val bw = actualWidth.toFloat()
        val bh = actualHeight.toFloat()

        if (viewWidth < 1f || viewHeight < 1f) return matrix

        // 等比缩放：取较小比例确保完整显示
        val scale = minOf(viewWidth / bw, viewHeight / bh)
        val scaledW = bw * scale
        val scaledH = bh * scale

        // Matrix 缩放比例 = 目标尺寸 / view 尺寸 (不是 scale 本身!)
        val texScaleX = scaledW / viewWidth
        val texScaleY = scaledH / viewHeight
        val dx = (viewWidth - scaledW) / 2f
        val dy = (viewHeight - scaledH) / 2f

        matrix.postScale(texScaleX, texScaleY)
        matrix.postTranslate(dx, dy)
        // 前置摄像头水平镜像 (绕 view 中心)
        matrix.postScale(-1f, 1f, viewWidth / 2f, viewHeight / 2f)

        if (updateCount % 3 == 0) {
            dumpDebug("buildTransform view=${viewWidth.toInt()}x${viewHeight.toInt()} " +
                "img=${actualWidth}x${actualHeight} scale=$scale " +
                "texScale=${"%.3f".format(texScaleX)}x${"%.3f".format(texScaleY)} " +
                "scaled=${scaledW.toInt()}x${scaledH.toInt()} dx=${dx.toInt()} dy=${dy.toInt()}")
        }
        updateCount++
        return matrix
    }

    override fun onDestroy() {
        stop()
        super.onDestroy()
    }
}
