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

        val surfaceTexture = textureView.surfaceTexture
        val previewDecoder = H264PreviewDecoder(
            Surface(surfaceTexture), Config.WIDTH, Config.HEIGHT,
        ).also { it.start() }
        this.previewDecoder = previewDecoder

        val enc = H264Encoder(
            Config.WIDTH, Config.HEIGHT, Config.BITRATE, Config.FPS, Config.I_FRAME_INTERVAL,
        ) { packet ->
            streamServer?.enqueue(packet)
            previewDecoder.feed(packet.data, packet.ptsMs.toLong() * 1000)
        }
        enc.start()
        encoder = enc

        val server = StreamServer(
            Config.STREAM_SERVER_NAME, Config.WIDTH, Config.HEIGHT,
            rotationProvider = { rotationDeg },
            configProvider = { encoder?.lastConfig },
        ) { msg -> runOnUiThread { statusView.text = msg } }
        server.start()
        streamServer = server

        // 相机只喂 encoder；预览画面由本地解码器渲染（与 PC 看到的完全一致）
        camera = Camera2Streamer(
            this, enc.inputSurface ?: Surface(surfaceTexture), null,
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
        // 预览现在显示的是本地解码的 H264 流（与 PC 看到的一致：1280x720 横屏正立），
        // 按 16:9 等比放大填满整个预览区（宽=区域宽、高=区域高，上下略有裁切）。
        // 前置摄像头预览按自拍习惯做水平镜像（仅影响手机预览，不影响推流画面）。
        val matrix = Matrix()
        val viewWidth = textureView.width.toFloat()
        val viewHeight = textureView.height.toFloat()
        val bw = Config.WIDTH.toFloat()   // 1280
        val bh = Config.HEIGHT.toFloat()  // 720
        val r = 0f
        val rad = Math.toRadians(r.toDouble())
        val outW = kotlin.math.abs(bw * kotlin.math.cos(rad)) + kotlin.math.abs(bh * kotlin.math.sin(rad))
        val outH = kotlin.math.abs(bw * kotlin.math.sin(rad)) + kotlin.math.abs(bh * kotlin.math.cos(rad))
        // 完整显示(不裁切)的缩放 = min；放大填满 = max。
        // PREVIEW_ZOOM=1.0 即完整显示整个 16:9 画面；>1 放大(裁切)，<1 更小。
        val fitScale = minOf(viewWidth / outW.toFloat(), viewHeight / outH.toFloat())
        val zoom = 1.0f
        val scale = fitScale * zoom
        matrix.postTranslate(-bw / 2f, -bh / 2f)
        matrix.postRotate(r)
        matrix.postScale(scale, scale)
        matrix.postTranslate(viewWidth / 2f, viewHeight / 2f)
        matrix.postScale(-1f, 1f, viewWidth / 2f, viewHeight / 2f)
        if (updateCount % 3 == 0) {
            val v = FloatArray(9)
            matrix.getValues(v)
            val st = FloatArray(16)
            runCatching { textureView.surfaceTexture?.getTransformMatrix(st) }
            dumpDebug("buildTransform view=${viewWidth.toInt()}x${viewHeight.toInt()} " +
                "rot=$r scale=$scale mirror=true matrix=[${v.joinToString(",") { "%.2f".format(it) }}] " +
                "surfTransform=[${st.joinToString(",") { "%.2f".format(it) }}]")
        }
        updateCount++
        return matrix
    }

    override fun onDestroy() {
        stop()
        super.onDestroy()
    }
}
