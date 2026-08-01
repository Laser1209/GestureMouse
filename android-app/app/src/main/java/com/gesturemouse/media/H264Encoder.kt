package com.gesturemouse.media

import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.os.Build
import android.util.Log
import android.view.Surface

data class StreamPacket(
    val ptsMs: Int,
    val data: ByteArray,
    val isConfigOnly: Boolean,
    val isKeyframe: Boolean,
)

class H264Encoder(
    private val width: Int,
    private val height: Int,
    private val bitrate: Int,
    private val fps: Int,
    private val iFrameInterval: Int,
    private val onPacket: (StreamPacket) -> Unit,
) {
    private var codec: MediaCodec? = null
    var inputSurface: Surface? = null
        private set

    @Volatile
    var lastConfig: ByteArray? = null
        private set

    companion object {
        private const val TAG = "GestureMouse"
    }

    private fun hasSpsPps(data: ByteArray): Boolean {
        var i = 0
        while (i + 3 < data.size) {
            if (data[i] == 0.toByte() && data[i + 1] == 0.toByte() && data[i + 2] == 1.toByte()) {
                val start = i + 3
                if (start < data.size) {
                    val nalType = (data[start].toInt() ushr 1) and 0x1F
                    if (nalType == 7 || nalType == 8) return true
                }
                i = start
            } else {
                i++
            }
        }
        return false
    }

    fun start() {
        val format = MediaFormat.createVideoFormat(
            MediaFormat.MIMETYPE_VIDEO_AVC, width, height
        ).apply {
            setInteger(
                MediaFormat.KEY_COLOR_FORMAT,
                MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface,
            )
            setInteger(MediaFormat.KEY_BIT_RATE, bitrate)
            setInteger(MediaFormat.KEY_FRAME_RATE, fps)
            setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, iFrameInterval)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                setInteger(MediaFormat.KEY_LOW_LATENCY, 1)
            }
        }
        val c = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
        c.setCallback(object : MediaCodec.Callback() {
            override fun onInputBufferAvailable(codec: MediaCodec, index: Int) {}

            override fun onOutputBufferAvailable(
                codec: MediaCodec,
                index: Int,
                info: MediaCodec.BufferInfo,
            ) {
                val buf = codec.getOutputBuffer(index)
                if (buf == null) {
                    codec.releaseOutputBuffer(index, false)
                    return
                }
                val data = ByteArray(info.size)
                buf.get(data)
                val isConfig = info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG != 0
                val isKey = info.flags and MediaCodec.BUFFER_FLAG_KEY_FRAME != 0
                if (isConfig || (isKey && hasSpsPps(data))) lastConfig = data
                Log.d(TAG, "编码输出 size=${info.size} config=$isConfig key=$isKey pts=${info.presentationTimeUs}")
                onPacket(StreamPacket((info.presentationTimeUs / 1000).toInt(), data, isConfig, isKey))
                codec.releaseOutputBuffer(index, false)
            }

            override fun onError(codec: MediaCodec, e: MediaCodec.CodecException) {}

            override fun onOutputFormatChanged(codec: MediaCodec, format: MediaFormat) {}
        })
        c.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
        inputSurface = c.createInputSurface()
        codec = c
        c.start()
    }

    fun stop() {
        try {
            codec?.stop()
            codec?.release()
        } catch (_: Exception) {
        }
        codec = null
        inputSurface = null
    }
}
