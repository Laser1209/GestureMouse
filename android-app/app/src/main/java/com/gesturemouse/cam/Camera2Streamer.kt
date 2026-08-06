package com.gesturemouse.cam

import android.content.Context
import android.graphics.Rect
import android.graphics.SurfaceTexture
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CameraMetadata
import android.hardware.camera2.CaptureRequest
import android.hardware.camera2.params.StreamConfigurationMap
import android.media.ImageReader
import android.media.MediaCodec
import android.os.Handler
import android.os.HandlerThread
import android.util.Log
import android.util.Range
import android.util.Size
import android.view.Surface

class Camera2Streamer(
    private val context: Context,
    private val encoderSurface: Surface,
    private val previewTexture: SurfaceTexture?,
    private val previewWidth: Int = 1280,
    private val previewHeight: Int = 720,
    private val fpsMin: Int = 24,
    private val fpsMax: Int = 30,
    private val useFrontCamera: Boolean = true,
    private val focusMode: String = "continuous",
    private val exposureCompensation: Int = 0,
    private val zoom: Float = 1.0f,
    private val onStatus: (String) -> Unit,
    private val onOpened: (sensorOrientation: Int, isFront: Boolean) -> Unit,
    imageReader: ImageReader? = null,
) {
    private val _imageReader: ImageReader? = imageReader
    private var cameraDevice: CameraDevice? = null
    private var session: CameraCaptureSession? = null
    private var characteristics: CameraCharacteristics? = null
    private val handlerThread = HandlerThread("camera").apply { start() }
    private val handler = Handler(handlerThread.looper)

    companion object {
        private const val TAG = "GestureMouse"
        private const val TARGET_RATIO = 16f / 9f

        /**
         * 查询前置摄像头支持的 16:9 输出尺寸，返回最接近 targetMax 的尺寸。
         * 在创建编码器之前调用，以设备实际能力为基准。
         */
        fun queryBest16to9Size(
            context: Context,
            targetMax: Int = 1280,
            useFrontCamera: Boolean = true,
        ): Pair<Int, Int> {
            val manager = context.getSystemService(Context.CAMERA_SERVICE) as CameraManager
            val facing = if (useFrontCamera) CameraCharacteristics.LENS_FACING_FRONT
            else CameraCharacteristics.LENS_FACING_BACK
            val id = manager.cameraIdList.firstOrNull {
                manager.getCameraCharacteristics(it)
                    .get(CameraCharacteristics.LENS_FACING) == facing
            } ?: manager.cameraIdList.firstOrNull() ?: return 1280 to 720

            val characteristics = manager.getCameraCharacteristics(id)
            val map = characteristics.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP)
                ?: return 1280 to 720

            // MediaCodec/encoder 支持的输出尺寸
            val sizes = map.getOutputSizes(MediaCodec::class.java)
                ?: map.getOutputSizes(SurfaceTexture::class.java)
                ?: return 1280 to 720

            Log.d(TAG, "摄像头支持的输出尺寸: ${sizes.map { "${it.width}x${it.height}" }.joinToString(", ")}")

            // 筛选 16:9 尺寸 (容差 2%)
            val size16to9 = sizes.filter {
                val ratio = it.width.toFloat() / it.height.toFloat()
                kotlin.math.abs(ratio - TARGET_RATIO) < 0.02f
            }.sortedByDescending { it.width }

            if (size16to9.isEmpty()) {
                Log.w(TAG, "摄像头不支持原生 16:9，使用默认 1280x720")
                return 1280 to 720
            }

            Log.d(TAG, "16:9 尺寸: ${size16to9.map { "${it.width}x${it.height}" }.joinToString(", ")}")

            // 选最接近 targetMax 且不超过太多的
            val best = size16to9.minByOrNull {
                kotlin.math.abs(it.width - targetMax)
            } ?: size16to9.first()

            Log.d(TAG, "选择 16:9 尺寸: ${best.width}x${best.height}")
            return best.width to best.height
        }
    }

    private var isFront = true
    private var cropRegion: Rect? = null

    fun start() {
        val manager = context.getSystemService(Context.CAMERA_SERVICE) as CameraManager
        val facing = if (useFrontCamera) CameraCharacteristics.LENS_FACING_FRONT
        else CameraCharacteristics.LENS_FACING_BACK
        val id = manager.cameraIdList.firstOrNull {
            manager.getCameraCharacteristics(it)
                .get(CameraCharacteristics.LENS_FACING) == facing
        } ?: manager.cameraIdList.firstOrNull()
        if (id == null) {
            onStatus("未找到摄像头")
            return
        }
        val characteristics = manager.getCameraCharacteristics(id)
        this.characteristics = characteristics
        isFront = characteristics.get(CameraCharacteristics.LENS_FACING) ==
            CameraCharacteristics.LENS_FACING_FRONT
        val sensorOrientation =
            characteristics.get(CameraCharacteristics.SENSOR_ORIENTATION) ?: 90

        // 计算 16:9 居中裁切区域 (传感器坐标系)
        val activeArray = characteristics.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE)
        if (activeArray != null) {
            cropRegion = computeCenterCrop16to9(activeArray)
            Log.d(TAG, "传感器 ${activeArray.width()}x${activeArray.height()} " +
                "ratio=${"%.3f".format(activeArray.width().toFloat()/activeArray.height())} → " +
                "裁切 ${cropRegion!!.width()}x${cropRegion!!.height()} " +
                "ratio=${"%.3f".format(cropRegion!!.width().toFloat()/cropRegion!!.height())} " +
                "offset=(${cropRegion!!.left},${cropRegion!!.top})")
        }

        manager.openCamera(id, object : CameraDevice.StateCallback() {
            override fun onOpened(camera: CameraDevice) {
                cameraDevice = camera
                createSession(camera, sensorOrientation)
            }

            override fun onDisconnected(camera: CameraDevice) {
                camera.close()
                onStatus("摄像头已断开")
            }

            override fun onError(camera: CameraDevice, error: Int) {
                Log.e(TAG, "摄像头错误: $error")
                camera.close()
                onStatus("摄像头错误: $error")
            }
        }, handler)
    }

    /**
     * 计算 16:9 居中裁切区域
     * 以传感器实际尺寸为基准，仅上下方向裁切，居中取中间区域
     */
    private fun computeCenterCrop16to9(activeArray: Rect): Rect {
        val sensorW = activeArray.width()
        val sensorH = activeArray.height()
        val sensorRatio = sensorW.toFloat() / sensorH.toFloat()

        val cropW: Int
        val cropH: Int

        if (sensorRatio < TARGET_RATIO) {
            // 传感器比 16:9 "更高" (如 4:3)：保持宽度，上下裁切
            cropW = sensorW
            cropH = (sensorW / TARGET_RATIO).toInt()
        } else {
            // 传感器已经是 16:9 或更宽：不需要裁切
            cropW = sensorW
            cropH = sensorH
        }

        val offsetX = (sensorW - cropW) / 2
        val offsetY = (sensorH - cropH) / 2

        return Rect(
            activeArray.left + offsetX,
            activeArray.top + offsetY,
            activeArray.left + offsetX + cropW,
            activeArray.top + offsetY + cropH
        )
    }

    private fun createSession(camera: CameraDevice, sensorOrientation: Int) {
        val targets = ArrayList<Surface>()
        previewTexture?.let { tex ->
            tex.setDefaultBufferSize(previewWidth, previewHeight)
            targets += Surface(tex)
        }
        targets += encoderSurface
        _imageReader?.surface?.let { targets += it }

        camera.createCaptureSession(
            targets,
            object : CameraCaptureSession.StateCallback() {
                override fun onConfigured(captureSession: CameraCaptureSession) {
                    session = captureSession
                    val request = captureSession.device
                        .createCaptureRequest(CameraDevice.TEMPLATE_RECORD)
                        .apply {
                            addTarget(encoderSurface)
                            previewTexture?.let { addTarget(Surface(it)) }
                            if (_imageReader != null) {
                                addTarget(_imageReader!!.surface)
                            }
                            set(
                                CaptureRequest.CONTROL_MODE,
                                CameraMetadata.CONTROL_MODE_AUTO,
                            )
                            val af = when (focusMode) {
                                "fixed" -> CaptureRequest.CONTROL_AF_MODE_OFF
                                else -> CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO
                            }
                            set(CaptureRequest.CONTROL_AF_MODE, af)
                            set(
                                CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE,
                                Range(fpsMin, fpsMax),
                            )
                            if (exposureCompensation != 0) {
                                val range = characteristics
                                    ?.get(CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE)
                                if (range != null) {
                                    val clamped =
                                        exposureCompensation.coerceIn(range.lower, range.upper)
                                    set(
                                        CaptureRequest.CONTROL_AE_EXPOSURE_COMPENSATION,
                                        clamped,
                                    )
                                }
                            }
                            // 数字变焦: zoom>1 时把裁切区域按中心缩小
                            val activeArray = characteristics
                                ?.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE)
                            if (zoom > 1.0f && activeArray != null) {
                                val w = (activeArray.width() / zoom).toInt()
                                val h = (activeArray.height() / zoom).toInt()
                                val left = activeArray.left + (activeArray.width() - w) / 2
                                val top = activeArray.top + (activeArray.height() - h) / 2
                                set(
                                    CaptureRequest.SCALER_CROP_REGION,
                                    Rect(left, top, left + w, top + h),
                                )
                            } else {
                                cropRegion?.let { region ->
                                    set(CaptureRequest.SCALER_CROP_REGION, region)
                                    Log.d(TAG, "SCALER_CROP_REGION: " +
                                        "${region.width()}x${region.height()}")
                                }
                            }
                        }
                    captureSession.setRepeatingRequest(request.build(), null, handler)
                    onOpened(sensorOrientation, isFront)
                    onStatus("摄像头已开启 (sensor=${sensorOrientation}°)")
                    Log.d(TAG, "摄像头会话已配置 (encoder=${previewWidth}x${previewHeight})")
                }

                override fun onConfigureFailed(captureSession: CameraCaptureSession) {
                    Log.e(TAG, "摄像头会话配置失败")
                    onStatus("摄像头会话配置失败")
                }
            },
            handler,
        )
    }

    fun stop() {
        try {
            session?.stopRepeating()
            session?.close()
        } catch (_: Exception) {
        }
        session = null
        try {
            cameraDevice?.close()
        } catch (_: Exception) {
        }
        cameraDevice = null
    }
}
