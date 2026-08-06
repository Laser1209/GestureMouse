package com.gesturemouse.net

import android.util.Log
import com.gesturemouse.net.Config.KEYPOINT_HOST
import com.gesturemouse.net.Config.KEYPOINT_PORT
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.Socket
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

/**
 * 关键点 + 控制指令通道 (USB 通过 adb reverse 转发到 127.0.0.1)
 *
 * - 手机端每 1s 发送心跳 type=heartbeat
 * - 控制指令 (type=command, id=N, action=*) 发送后等待对应 ack, 超时重试
 * - PC 端 push 过来的骨架 (type=track) 回调 onResult
 */
class KeypointResult(
    val lx: FloatArray,
    val ly: FloatArray,
    val gesture: String,
    val conf: Float,
    val present: Boolean,
)

/** 命令执行结果 (ACK) */
class CommandResult(
    val ok: Boolean,
    val payload: Map<String, Any?>,
    val error: String?,
) {
    fun getString(key: String, def: String = ""): String =
        (payload[key] as? String) ?: def
    fun getInt(key: String, def: Int = 0): Int =
        (payload[key] as? Int ?: payload[key] as? Long)?.toInt() ?: def
    fun getBoolean(key: String, def: Boolean = false): Boolean =
        payload[key] as? Boolean ?: def
}

class KeypointClient(
    private val onResult: (List<KeypointResult>) -> Unit,
    private val onStatusChanged: ((String, Boolean) -> Unit)? = null,
) {
    /**
     * PC 端下发手机侧配置 (gesture_map.json 的 mobile 段)。
     * 结构: {"type":"config","config":{ key:value, ... }}
     */
    var onConfigReceived: ((Map<String, Any?>) -> Unit)? = null

    private val running = AtomicBoolean(false)
    private var thread: Thread? = null
    private var socket: Socket? = null
    private val pendingCommands = ConcurrentLinkedQueue<String>()
    private val ackWaiters = ConcurrentHashMap<Int, ((CommandResult) -> Unit)>()
    private val nextId = AtomicInteger(1)
    private val _phoneStatus = ConcurrentHashMap<String, Any>()

    companion object {
        private const val TAG = "GestureMouse"
        private const val HEARTBEAT_INTERVAL_MS = 1000L
        private const val COMMAND_ACK_TIMEOUT_MS = 1500L
    }

    /** 连接状态: 对外只读 */
    @Volatile var connected = false
        private set

    fun start() {
        if (running.getAndSet(true)) return
        thread = Thread({ loop() }, "keypoint-client").also { it.start() }
    }

    fun stop() {
        running.set(false)
        try { socket?.close() } catch (_: Exception) {}
    }

    /** 发送控制指令并阻塞等待 ACK 返回; 失败时最多重试 2 次 */
    fun sendCommandSync(
        action: String,
        params: Map<String, Any?> = emptyMap(),
        retries: Int = 2,
    ): CommandResult {
        var lastErr: String? = null
        repeat(retries + 1) { attempt ->
            val id = nextId.incrementAndGet()
            val msg = buildJSONObject {
                put("type", "command")
                put("id", id)
                put("action", action)
                for ((k, v) in params) putOrAdd(k, v)
            }
            try {
                val result = java.util.concurrent.CompletableFuture<CommandResult>()
                ackWaiters[id] = { cr -> result.complete(cr) }
                pendingCommands.add(msg.toString())
                val ack = result.get(COMMAND_ACK_TIMEOUT_MS, TimeUnit.MILLISECONDS)
                ackWaiters.remove(id)
                if (ack.ok) return ack
                lastErr = ack.error ?: "not ok"
            } catch (e: java.util.concurrent.TimeoutException) {
                ackWaiters.remove(id)
                lastErr = "ack timeout (attempt ${attempt + 1})"
                Thread.sleep(200L)
            } catch (e: Exception) {
                ackWaiters.remove(id)
                lastErr = e.message ?: "exception"
            }
        }
        return CommandResult(false, emptyMap(), lastErr)
    }

    /** 异步发送指令, 完成后回调 */
    fun sendCommand(
        action: String,
        params: Map<String, Any?> = emptyMap(),
        callback: ((CommandResult) -> Unit)? = null,
    ) {
        Thread({
            val r = sendCommandSync(action, params)
            callback?.invoke(r)
        }, "cmd-$action").start()
    }

    /** 上报手机侧状态 (推流中 / 摄像头已开 等), 包含在心跳里 */
    fun setPhoneStatus(key: String, value: Any) {
        _phoneStatus[key] = value
    }

    private fun loop() {
        var lastHeartbeatAt = 0L
        while (running.get()) {
            try {
                Socket(KEYPOINT_HOST, KEYPOINT_PORT).use { s ->
                    s.soTimeout = 4000
                    socket = s
                    val reader = BufferedReader(InputStreamReader(s.getInputStream()))
                    val writer = java.io.OutputStreamWriter(s.getOutputStream())
                    connected = true
                    onStatusChanged?.invoke("connected", true)
                    Log.d(TAG, "关键点通道已连接")
                    onResult(emptyList())
                    while (running.get()) {
                        // 发送心跳 (含手机端状态快照)
                        val now = System.currentTimeMillis()
                        if (now - lastHeartbeatAt >= HEARTBEAT_INTERVAL_MS) {
                            lastHeartbeatAt = now
                            val hb = buildJSONObject {
                                put("type", "heartbeat")
                                put("id", nextId.incrementAndGet())
                                put("ts", now)
                                for ((k, v) in _phoneStatus) putOrAdd(k, v)
                            }
                            try {
                                writer.write(hb.toString() + "\n")
                                writer.flush()
                            } catch (_: Exception) {}
                        }
                        // 发送待发指令
                        while (pendingCommands.isNotEmpty()) {
                            val cmd = pendingCommands.poll() ?: break
                            try {
                                writer.write("$cmd\n")
                                writer.flush()
                            } catch (_: Exception) {
                                pendingCommands.add(cmd)
                                break
                            }
                        }
                        val line = reader.readLine() ?: break
                        handleLine(line)
                    }
                }
            } catch (_: Exception) {
            }
            socket = null
            connected = false
            onStatusChanged?.invoke("disconnected", false)
            Log.d(TAG, "关键点通道断开，1s 后重连")
            // 重连期间也通知上层断开状态
            onResult(emptyList())
            Thread.sleep(1000)
        }
        onResult(emptyList())
        connected = false
    }

    private fun handleLine(line: String?) {
        line ?: return
        val o = try { JSONObject(line) } catch (_: Exception) { return }
        val type = o.optString("type", "")
        // ACK
        if (type == "ack") {
            val id = o.optInt("id", -1)
            val waiter = ackWaiters.remove(id) ?: return
            val ok = o.optBoolean("ok", false)
            val error = if (o.has("error")) o.optString("error") else null
            val map = HashMap<String, Any?>()
            val it = o.keys()
            while (it.hasNext()) {
                val k = it.next()
                if (k in setOf("type", "id", "ok", "error")) continue
                map[k] = o.get(k)
            }
            waiter.invoke(CommandResult(ok, map, error))
            return
        }
        // Track 关键点
        if (type == "track") {
            val results = mutableListOf<KeypointResult>()
            val handsArr = o.optJSONArray("hands")
            if (handsArr != null) {
                for (i in 0 until handsArr.length()) {
                    parseHand(handsArr.getJSONObject(i))?.let { results.add(it) }
                }
            } else {
                parseHand(o)?.let { results.add(it) }
            }
            onResult(results)
            return
        }
        // PC 下发的手机侧配置
        if (type == "config") {
            val cfg = o.optJSONObject("config")
            if (cfg != null) {
                val map = HashMap<String, Any?>()
                val it = cfg.keys()
                while (it.hasNext()) {
                    val k = it.next()
                    map[k] = cfg.get(k)
                }
                onConfigReceived?.invoke(map)
            }
        }
    }

    private fun parseHand(o: JSONObject): KeypointResult? {
        val a = o.optJSONArray("lx") ?: return null
        val b = o.optJSONArray("ly") ?: return null
        if (a.length() < 21 || b.length() < 21) return null
        return KeypointResult(
            toFloatArray(a),
            toFloatArray(b),
            o.optString("gesture"),
            o.optDouble("conf").toFloat(),
            present = true,
        )
    }

    private fun toFloatArray(arr: JSONArray): FloatArray {
        val out = FloatArray(arr.length())
        for (i in 0 until arr.length()) out[i] = arr.getDouble(i).toFloat()
        return out
    }
}

/** 小工具: 更干净地构建 JSONObject */
private inline fun buildJSONObject(block: JSONBuilder.() -> Unit): JSONObject {
    val b = JSONBuilder(JSONObject())
    block(b)
    return b.o
}

private class JSONBuilder(val o: JSONObject) {
    fun put(key: String, value: Any?) {
        when (value) {
            null -> o.put(key, JSONObject.NULL)
            is Int -> o.put(key, value)
            is Long -> o.put(key, value)
            is Double -> o.put(key, value)
            is Float -> o.put(key, value.toDouble())
            is Boolean -> o.put(key, value)
            is String -> o.put(key, value)
            else -> o.put(key, value.toString())
        }
    }
    fun putOrAdd(key: String, value: Any?) = put(key, value)
}
