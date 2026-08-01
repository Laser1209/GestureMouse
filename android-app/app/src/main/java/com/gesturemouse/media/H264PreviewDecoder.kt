package com.gesturemouse.media

import android.media.MediaCodec
import android.media.MediaFormat
import android.util.Log
import android.view.Surface
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

class H264PreviewDecoder(
    private val outputSurface: Surface,
    private val width: Int,
    private val height: Int,
) {
    private val codec: MediaCodec = MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
    private val queue = LinkedBlockingQueue<Pair<ByteArray, Long>>(90)
    @Volatile
    private var running = false
    private var thread: Thread? = null

    fun start() {
        val format = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, width, height)
        codec.configure(format, outputSurface, null, 0)
        codec.start()
        running = true
        thread = Thread({ loop() }, "preview-decode").also { it.start() }
        Log.d("GestureMouse", "H264PreviewDecoder started")
    }

    fun feed(data: ByteArray, ptsUs: Long) {
        if (!running) return
        val copy = ByteArray(data.size)
        System.arraycopy(data, 0, copy, 0, data.size)
        // 队满时丢弃最旧帧、保留最新帧（滑动窗口），保证预览始终是最新画面而非堆积滞后。
        val item = Pair(copy, ptsUs)
        if (!queue.offer(item)) {
            queue.poll()
            queue.offer(item)
        }
    }

    private fun loop() {
        while (running) {
            val item = queue.poll(10, TimeUnit.MILLISECONDS)
            if (item != null) {
                val idx = codec.dequeueInputBuffer(10000)
                if (idx >= 0) {
                    val buf = codec.getInputBuffer(idx)
                    if (buf != null) {
                        buf.clear()
                        buf.put(item.first)
                        codec.queueInputBuffer(idx, 0, item.first.size, item.second, 0)
                    }
                }
            }
            // 尽量把当前所有可用的输出帧都渲染掉，避免输出堆积
            while (running) {
                val outInfo = MediaCodec.BufferInfo()
                val outIdx = codec.dequeueOutputBuffer(outInfo, 0)
                when {
                    outIdx >= 0 -> codec.releaseOutputBuffer(outIdx, true)
                    outIdx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                        Log.d("GestureMouse", "preview decoder format changed")
                    }
                    else -> break
                }
            }
        }
    }

    fun stop() {
        running = false
        try {
            thread?.join(1000)
        } catch (_: Exception) {
        }
        try {
            codec.stop()
        } catch (_: Exception) {
        }
        try {
            codec.release()
        } catch (_: Exception) {
        }
        thread = null
    }
}
