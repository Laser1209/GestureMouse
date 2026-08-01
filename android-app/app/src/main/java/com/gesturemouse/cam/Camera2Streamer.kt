package com.gesturemouse.cam

import android.content.Context
import android.graphics.SurfaceTexture
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CameraMetadata
import android.hardware.camera2.CaptureRequest
import android.os.Handler
import android.os.HandlerThread
import android.util.Log
import android.util.Range
import android.view.Surface

class Camera2Streamer(
    private val context: Context,
    private val encoderSurface: Surface,
    private val previewTexture: SurfaceTexture?,
    private val previewWidth: Int = 1280,
    private val previewHeight: Int = 720,
    private val onStatus: (String) -> Unit,
    private val onOpened: (sensorOrientation: Int, isFront: Boolean) -> Unit,
) {
    private var cameraDevice: CameraDevice? = null
    private var session: CameraCaptureSession? = null
    private val handlerThread = HandlerThread("camera").apply { start() }
    private val handler = Handler(handlerThread.looper)

    companion object {
        private const val TAG = "GestureMouse"
    }

    private var isFront = true

    fun start() {
        val manager = context.getSystemService(Context.CAMERA_SERVICE) as CameraManager
        val id = manager.cameraIdList.firstOrNull {
            manager.getCameraCharacteristics(it)
                .get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_FRONT
        } ?: manager.cameraIdList.firstOrNull()
        if (id == null) {
            onStatus("未找到摄像头")
            return
        }
        val characteristics = manager.getCameraCharacteristics(id)
        isFront = characteristics.get(CameraCharacteristics.LENS_FACING) ==
            CameraCharacteristics.LENS_FACING_FRONT
        val sensorOrientation =
            characteristics.get(CameraCharacteristics.SENSOR_ORIENTATION) ?: 90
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

    private fun createSession(camera: CameraDevice, sensorOrientation: Int) {
        val targets = ArrayList<Surface>()
        previewTexture?.let { tex ->
            tex.setDefaultBufferSize(previewWidth, previewHeight)
            targets += Surface(tex)
        }
        targets += encoderSurface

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
                            set(
                                CaptureRequest.CONTROL_MODE,
                                CameraMetadata.CONTROL_MODE_AUTO,
                            )
                            set(
                                CaptureRequest.CONTROL_AF_MODE,
                                CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO,
                            )
                            set(
                                CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE,
                                Range(24, 30),
                            )
                        }
                    captureSession.setRepeatingRequest(request.build(), null, handler)
                    onOpened(sensorOrientation, isFront)
                    onStatus("摄像头已开启 (sensor=${sensorOrientation}°)")
                    Log.d(TAG, "摄像头会话已配置并开始重复请求")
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
