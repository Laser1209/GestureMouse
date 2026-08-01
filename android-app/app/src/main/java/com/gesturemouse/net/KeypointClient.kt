package com.gesturemouse.net

import android.util.Log
import com.gesturemouse.net.Config.KEYPOINT_HOST
import com.gesturemouse.net.Config.KEYPOINT_PORT
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.Socket
import java.util.concurrent.atomic.AtomicBoolean

class KeypointResult(
    val lx: FloatArray,
    val ly: FloatArray,
    val gesture: String,
    val conf: Float,
    val state: String,
    val present: Boolean,
)

class KeypointClient(
    private val onResult: (KeypointResult?) -> Unit,
) {
    private val running = AtomicBoolean(false)
    private var thread: Thread? = null

    companion object {
        private const val TAG = "GestureMouse"
    }

    fun start() {
        if (running.getAndSet(true)) return
        thread = Thread({ loop() }, "keypoint-client").also { it.start() }
    }

    fun stop() {
        running.set(false)
    }

    private fun loop() {
        while (running.get()) {
            try {
                Socket(KEYPOINT_HOST, KEYPOINT_PORT).use { socket ->
                    socket.soTimeout = 8000
                    val reader = BufferedReader(InputStreamReader(socket.getInputStream()))
                    Log.d(TAG, "关键点通道已连接")
                    onResult(null)
                    while (running.get()) {
                        val line = reader.readLine() ?: break
                        onResult(parse(line))
                    }
                }
            } catch (_: Exception) {
            }
            Log.d(TAG, "关键点通道断开，1s 后重连")
            Thread.sleep(1000)
        }
        onResult(null)
    }

    private fun parse(line: String): KeypointResult {
        return try {
            val o = JSONObject(line)
            if (o.optString("type") != "track") {
                return KeypointResult(FloatArray(0), FloatArray(0), "", 0f, "", false)
            }
            val a = o.optJSONArray("lx")
            val b = o.optJSONArray("ly")
            if (a == null || b == null || a.length() < 21) {
                return KeypointResult(FloatArray(0), FloatArray(0), "", 0f, "", false)
            }
            KeypointResult(
                toFloatArray(a),
                toFloatArray(b),
                o.optString("gesture"),
                o.optDouble("conf").toFloat(),
                o.optString("state"),
                present = true,
            )
        } catch (_: Exception) {
            KeypointResult(FloatArray(0), FloatArray(0), "", 0f, "", false)
        }
    }

    private fun toFloatArray(arr: JSONArray): FloatArray {
        val out = FloatArray(arr.length())
        for (i in 0 until arr.length()) out[i] = arr.getDouble(i).toFloat()
        return out
    }
}
