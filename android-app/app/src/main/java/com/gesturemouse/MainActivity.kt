package com.gesturemouse

import android.Manifest
import android.content.Intent
import android.content.IntentFilter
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
import com.gesturemouse.net.AppConfig
import com.gesturemouse.net.CommandResult
import com.gesturemouse.net.Config
import com.gesturemouse.net.KeypointClient
import com.gesturemouse.net.KeypointResult
import com.gesturemouse.overlay.SkeletonOverlay
import com.gesturemouse.tunnel.StreamServer
import com.gesturemouse.usb.UsbConnectionReceiver

class MainActivity : AppCompatActivity() {

    private val tag = "GestureMouse"
    private lateinit var textureView: TextureView
    private lateinit var statusView: TextView
    private lateinit var skeletonOverlay: SkeletonOverlay
    private lateinit var startButton: Button
    private lateinit var flipButton: Button
    private lateinit var sidePanel: LinearLayout
    private lateinit var titleView: TextView
    private lateinit var legendGroup: View
    private var encoder: H264Encoder? = null
    private var previewDecoder: H264PreviewDecoder? = null
    private var streamServer: StreamServer? = null
    private var camera: Camera2Streamer? = null
    private var keypointClient: KeypointClient? = null
    private var usbReceiver: UsbConnectionReceiver? = null
    private var startPending = false
    @Volatile
    private var rotationDeg = 90
    private var updateCount = 0
    @Volatile
    private var cursorDirectionFlipped = false  // false=正向, true=反向
    private var syncState: String = "IDLE" // IDLE / SYNCING / STREAMING / ERROR
    private var appConfig: AppConfig = AppConfig.defaults()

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
        flipButton = findViewById(R.id.btn_flip_direction)
        sidePanel = findViewById(R.id.side_panel)
        titleView = findViewById(R.id.title)
        legendGroup = findViewById(R.id.legend_group)
        startButton.setOnClickListener { toggle() }
        flipButton.setOnClickListener { toggleCursorDirection() }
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

        // 注册 USB 广播接收器: 插上 USB 后探测 PC 端, 若已启动则自动唤醒推流界面
        registerUsbReceiver()

        appConfig = AppConfig.load(this)

        requestCamera()
    }

    override fun onResume() {
        super.onResume()
        Log.d(tag, "onResume streamServer=${streamServer != null}")
        if (streamServer == null) requestCamera()
    }

    // ==================== USB 连接自动唤醒 ====================
    private fun registerUsbReceiver() {
        val r = UsbConnectionReceiver()
        usbReceiver = r
        UsbConnectionReceiver.listener = object : UsbConnectionReceiver.OnUsbConnectionListener {
            override fun onUsbConnected() {
                runOnUiThread { setStatus("USB 已连接, 探测 PC 端...") }
                // 开异步: 探测 KeypointServer 状态 -> PC 端已在运行就自动开推流
                Thread({ probeAndAutoStart() }, "usb-autostart").start()
            }
            override fun onUsbDisconnected() {
                runOnUiThread { setStatus("USB 已断开") }
            }
        }
        val f = IntentFilter().apply {
            addAction("android.hardware.usb.action.USB_STATE")
            addAction("android.hardware.usb.action.USB_DEVICE_ATTACHED")
            addAction("android.hardware.usb.action.USB_DEVICE_DETACHED")
        }
        try { registerReceiver(r, f) } catch (_: Exception) {}
    }

    private fun unregisterUsbReceiver() {
        usbReceiver?.also { try { unregisterReceiver(it) } catch (_: Exception) {} }
        usbReceiver = null
        UsbConnectionReceiver.listener = null
    }

    /** 探活: Keypoint 通道连上后查询 PC 端状态, 已就绪则自动启推流 */
    private fun probeAndAutoStart() {
        // 若已经在推流, 不重复启
        if (streamServer != null) return
        val probeKp = KeypointClient({})
        try {
            probeKp.start()
            val deadline = System.currentTimeMillis() + 2500
            while (System.currentTimeMillis() < deadline && !probeKp.connected) {
                Thread.sleep(80)
            }
            if (!probeKp.connected) {
                runOnUiThread { setStatus("USB 已连接, 等待 PC 端启动...") }
                return
            }
            val status: CommandResult = probeKp.sendCommandSync("pc_status_query", retries = 1)
            if (status.ok) {
                val pcState = status.getString("pc_state", "")
                val dev = status.getString("device", "")
                runOnUiThread { setStatus("USB 已连接 (PC=$pcState dev=$dev)") }
                // PC 已就绪: 自动打开推流界面 (需要摄像头权限已授予)
                if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
                    == PackageManager.PERMISSION_GRANTED) {
                    runOnUiThread { start() }
                }
            }
        } catch (_: Exception) {
        } finally {
            try { probeKp.stop() } catch (_: Exception) {}
        }
    }

    private fun setStatus(text: String) {
        statusView.text = text
        dumpDebug("STATUS: $text")
    }

    private fun toggle() {
        if (streamServer == null) requestCamera() else stop()
    }

    private fun toggleCursorDirection() {
        cursorDirectionFlipped = !cursorDirectionFlipped
        val directionText = if (cursorDirectionFlipped) "反向 ←" else "正向 →"
        flipButton.text = "方向: $directionText"
        val kp = keypointClient
        if (kp != null) {
            kp.sendCommand("flip_direction",
                params = mapOf("flipped" to cursorDirectionFlipped)) { res ->
                if (res.ok) {
                    runOnUiThread { setStatus("光标方向已${if (cursorDirectionFlipped) "反向" else "正向"}") }
                } else {
                    runOnUiThread { setStatus("光标切换失败: ${res.error}") }
                }
            }
        }
        dumpDebug("cursorDirection flipped to ${if (cursorDirectionFlipped) "reversed" else "normal"}")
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
        val (camW, camH) = Camera2Streamer.queryBest16to9Size(
            this, appConfig.width, appConfig.cameraFacing == "back",
        )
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
            actualWidth, actualHeight, appConfig.bitrate, appConfig.fps, appConfig.iFrameInterval,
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

        camera = Camera2Streamer(
            this, enc.inputSurface ?: Surface(surfaceTexture), null,
            previewWidth = actualWidth,
            previewHeight = actualHeight,
            fpsMin = appConfig.cameraFpsMin,
            fpsMax = appConfig.cameraFpsMax,
            useFrontCamera = appConfig.cameraFacing != "back",
            focusMode = appConfig.focusMode,
            exposureCompensation = appConfig.exposureCompensation,
            zoom = appConfig.zoom,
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

        // 骨架渲染由 PC 端推送的关键点驱动 (Android 端不再做本地解析)
        syncState = "SYNCING"
        lateinit var kp: KeypointClient
        fun onResult(results: List<KeypointResult>) {
            runOnUiThread {
                skeletonOverlay.setResult(null, null, "", 0f, false, handIndex = 0)
                skeletonOverlay.setResult(null, null, "", 0f, false, handIndex = 1)
                for ((i, r: KeypointResult) in results.withIndex()) {
                    if (i > 1) break
                    skeletonOverlay.setResult(r.lx, r.ly, r.gesture, r.conf, r.present, handIndex = i)
                }
            }
        }
        fun onStatus(name: String, con: Boolean) {
            when {
                con && name == "connected" -> {
                    kp.setPhoneStatus("streaming", true)
                    kp.setPhoneStatus("stream_width", actualWidth)
                    kp.setPhoneStatus("stream_height", actualHeight)
                    runOnUiThread { setStatus("与PC已连接, 同步启动中...") }
                    val emptyParams = emptyMap<String, Any?>()
                    kp.sendCommand("pc_start_stream", params = emptyParams) lambda@{ res: CommandResult ->
                        runOnUiThread {
                            if (res.ok) {
                                val w = res.getInt("width")
                                val h = res.getInt("height")
                                val rot = res.getInt("rotation")
                                syncState = "STREAMING"
                                setStatus("✅ PC 已同步 $w×$h rot=$rot")
                            } else {
                                syncState = "ERROR"
                                setStatus("❌ PC 同步失败: ${res.error ?: "未知"}")
                            }
                        }
                    }
                }
                else -> {
                    runOnUiThread { setStatus("PC 通道断开") }
                    syncState = "IDLE"
                }
            }
        }
        kp = KeypointClient(::onResult, ::onStatus)
        kp.onConfigReceived = { raw ->
            runOnUiThread { setStatus("已同步PC配置，重启后生效") }
            // 把 PC 下发的 key/value 直接写入配置文件 (AppConfig.load 启动时读取)
            try {
                val lines = raw.map { (k, v) -> "$k=$v" }
                val file = java.io.File(filesDir, AppConfig.FILE_NAME)
                file.parentFile?.mkdirs()
                file.writeText(lines.joinToString("\n"))
            } catch (_: Exception) {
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
        // 水平镜像 (绕 view 中心); 由配置控制 (back 摄像头可关闭镜像)
        if (appConfig.mirror) {
            matrix.postScale(-1f, 1f, viewWidth / 2f, viewHeight / 2f)
        }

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
