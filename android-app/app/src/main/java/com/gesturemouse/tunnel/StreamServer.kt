package com.gesturemouse.tunnel

import android.net.LocalServerSocket
import android.net.LocalSocket
import android.util.Log
import com.gesturemouse.media.StreamPacket
import java.io.ByteArrayOutputStream
import java.io.DataOutputStream
import java.util.concurrent.BlockingQueue
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

class StreamServer(
    private val serverName: String,
    private val width: Int,
    private val height: Int,
    private val rotationProvider: () -> Int,
    private val configProvider: () -> ByteArray?,
    private val onStatus: (String) -> Unit,
) {
    private val running = AtomicBoolean(false)
    private val queue: BlockingQueue<StreamPacket> = LinkedBlockingQueue(64)
    private var server: LocalServerSocket? = null

    @Volatile
    var isClientConnected: Boolean = false
        private set

    companion object {
        private const val TAG = "GestureMouse"
    }

    fun start() {
        running.set(true)
        Thread({ acceptLoop() }, "stream-server").start()
    }

    fun enqueue(packet: StreamPacket) {
        if (!queue.offer(packet)) {
            queue.poll()
            queue.offer(packet)
        }
    }

    private fun acceptLoop() {
        try {
            val s = LocalServerSocket(serverName)
            server = s
            onStatus("已就绪，等待 PC 连接（adb forward tcp:27183 localabstract:$serverName）...")
            while (running.get()) {
                val client = s.accept()
                isClientConnected = true
                onStatus("PC 已连接，开始推流")
                serve(client)
                isClientConnected = false
                try {
                    client.close()
                } catch (_: Exception) {
                }
                onStatus("连接断开，等待重连...")
            }
        } catch (e: Exception) {
            onStatus("推流服务异常: ${e.message}")
        }
    }

    private fun serve(client: LocalSocket) {
        queue.clear()
        var config = configProvider()
        val deadline = System.currentTimeMillis() + 5000
        while (config == null && System.currentTimeMillis() < deadline) {
            Thread.sleep(100)
            config = configProvider()
        }
        if (config == null) {
            Log.e(TAG, "5s 内未获得编码器 SPS/PPS config")
            return
        }
        Log.d(TAG, "config size=${config.size}")
        val out = DataOutputStream(client.outputStream)
        out.write(buildHeader(config))
        out.flush()
        var keySeen = false
        while (running.get()) {
            val p = queue.poll(1, TimeUnit.SECONDS) ?: continue
            if (p.isConfigOnly) continue
            if (!keySeen) {
                if (!p.isKeyframe) continue
                keySeen = true
            }
            if (!writePacket(out, p)) {
                Log.d(TAG, "PC 连接断开，结束本次 serve")
                return
            }
        }
    }

    private fun buildHeader(config: ByteArray): ByteArray {
        val codecName = "avc".toByteArray(Charsets.UTF_8)
        val bos = ByteArrayOutputStream()
        val out = DataOutputStream(bos)
        out.writeByte(2)
        out.writeInt(width)
        out.writeInt(height)
        out.writeByte(((rotationProvider() % 360) / 90) % 4)
        out.writeInt(codecName.size)
        out.write(codecName)
        out.writeInt(config.size)
        out.write(config)
        out.flush()
        return bos.toByteArray()
    }

    private fun writePacket(out: DataOutputStream, p: StreamPacket): Boolean {
        return try {
            out.writeInt(p.ptsMs)
            out.writeInt(p.data.size)
            out.write(p.data)
            out.flush()
            true
        } catch (_: Exception) {
            false
        }
    }

    fun stop() {
        running.set(false)
        try {
            server?.close()
        } catch (_: Exception) {
        }
        server = null
    }
}
