package com.gesturemouse.net

import android.content.Context
import java.io.File

data class AppConfig(
    val width: Int,
    val height: Int,
    val fps: Int,
    val bitrate: Int,
    val iFrameInterval: Int,
    val cameraFpsMin: Int,
    val cameraFpsMax: Int,
    val cameraFacing: String,   // front / back
    val focusMode: String,      // continuous / fixed
    val exposureCompensation: Int,
    val mirror: Boolean,
    val zoom: Float,
) {
    companion object {
        const val FILE_NAME = "gesturemouse_config.conf"

        fun defaults(): AppConfig = AppConfig(
            width = Config.WIDTH,
            height = Config.HEIGHT,
            fps = Config.FPS,
            bitrate = Config.BITRATE,
            iFrameInterval = Config.I_FRAME_INTERVAL,
            cameraFpsMin = 24,
            cameraFpsMax = 30,
            cameraFacing = "front",
            focusMode = "continuous",
            exposureCompensation = 0,
            mirror = true,
            zoom = 1.0f,
        )

        /** Pure JVM: merge key=value lines over defaults. Unknown/bad keys fall back to default. */
        fun parse(lines: Iterable<String>, def: AppConfig): AppConfig {
            val map = LinkedHashMap<String, String>()
            for (line in lines) {
                val t = line.trim()
                if (t.isEmpty() || t.startsWith("#")) continue
                val idx = t.indexOf('=')
                if (idx <= 0) continue
                map[t.substring(0, idx).trim()] = t.substring(idx + 1).trim()
            }
            fun kv(key: String, d: Int): Int = map[key]?.toIntOrNull() ?: d
            fun sv(key: String, d: String): String = map[key]?.takeIf { it.isNotEmpty() } ?: d
            fun bv(key: String, d: Boolean): Boolean = when (map[key]?.lowercase()) {
                "true", "1" -> true
                "false", "0" -> false
                else -> d
            }
            fun fv(key: String, d: Float): Float = map[key]?.toFloatOrNull() ?: d
            return AppConfig(
                width = kv("width", def.width),
                height = kv("height", def.height),
                fps = kv("fps", def.fps),
                bitrate = kv("bitrate", def.bitrate),
                iFrameInterval = kv("iframe_interval", def.iFrameInterval),
                cameraFpsMin = kv("camera_fps_min", def.cameraFpsMin),
                cameraFpsMax = kv("camera_fps_max", def.cameraFpsMax),
                cameraFacing = sv("camera_facing", def.cameraFacing),
                focusMode = sv("focus_mode", def.focusMode),
                exposureCompensation = kv("exposure_compensation", def.exposureCompensation),
                mirror = bv("mirror", def.mirror),
                zoom = fv("zoom", def.zoom),
            )
        }

        fun toLines(cfg: AppConfig): List<String> = listOf(
            "# gesturemouse stream config (edit & restart to apply)",
            "width=${cfg.width}",
            "height=${cfg.height}",
            "fps=${cfg.fps}",
            "bitrate=${cfg.bitrate}",
            "iframe_interval=${cfg.iFrameInterval}",
            "camera_fps_min=${cfg.cameraFpsMin}",
            "camera_fps_max=${cfg.cameraFpsMax}",
            "camera_facing=${cfg.cameraFacing}",
            "focus_mode=${cfg.focusMode}",
            "exposure_compensation=${cfg.exposureCompensation}",
            "mirror=${cfg.mirror}",
            "zoom=${cfg.zoom}",
        )

        fun load(context: Context): AppConfig {
            val def = defaults()
            val file = File(context.filesDir, FILE_NAME)
            if (!file.exists()) {
                try {
                    file.parentFile?.mkdirs()
                    file.writeText(toLines(def).joinToString("\n"))
                } catch (_: Exception) {
                }
                return def
            }
            return try {
                parse(file.readLines(), def)
            } catch (_: Exception) {
                def
            }
        }

        /** Write a config map (from the PC push) to the config file. Pure-JVM except file IO. */
        fun saveFromMap(context: Context, cfg: AppConfig): Boolean {
            return try {
                val file = File(context.filesDir, FILE_NAME)
                file.parentFile?.mkdirs()
                file.writeText(toLines(cfg).joinToString("\n"))
                true
            } catch (_: Exception) {
                false
            }
        }
    }
}