# Configurable Stream Quality (Android) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the Android stream/encoder quality parameters (bitrate, fps, resolution, iframe interval, camera fps range) configurable via a config file on the phone, without recompiling/re-deploying the APK.

**Architecture:** Add an `AppConfig` loader that reads a `key=value` config file from the app's external files dir (`getExternalFilesDir`), auto-generating a default file on first run. `MainActivity` loads it at startup and feeds the values into `queryBest16to9Size`, `H264Encoder`, and `Camera2Streamer`'s AE target fps range. The config file format is deliberately simple (no Android `org.json`) so the parse/merge logic is pure JVM and unit-testable.

**Tech Stack:** Kotlin, Android Camera2, MediaCodec H.264, JUnit 4 (added for local unit tests).

---

### Task 1: Add JUnit test dependency

**Files:**
- Modify: `android-app/app/build.gradle:34-38`

- [ ] **Step 1: Edit build.gradle dependencies**

Add the JUnit test dependency block:

```gradle
dependencies {
    implementation 'androidx.core:core-ktx:1.12.0'
    implementation 'androidx.appcompat:appcompat:1.6.1'
    implementation 'com.google.mediapipe:tasks-vision:0.10.21'
    testImplementation 'junit:junit:4.13.2'
}
```

- [ ] **Step 2: Verify gradle resolves**

Run: `cd android-app && .\gradlew.bat dependencies --configuration testDebugUnitTestClasspath`
Expected: JUnit 4.13.2 appears in the resolved classpath (may take a while on first run).

- [ ] **Step 3: Commit**

```bash
git add android-app/app/build.gradle
git commit -m "chore(android): add junit for local unit tests"
```

---

### Task 2: Create the AppConfig loader with pure-JVM parse logic

**Files:**
- Create: `android-app/app/src/main/java/com/gesturemouse/net/AppConfig.kt`
- Test: `android-app/app/src/test/java/com/gesturemouse/net/AppConfigTest.kt` (create dirs)

- [ ] **Step 1: Write the failing test**

Create `android-app/app/src/test/java/com/gesturemouse/net/AppConfigTest.kt`:

```kotlin
package com.gesturemouse.net

import org.junit.Assert.assertEquals
import org.junit.Test

class AppConfigTest {
    @Test
    fun parse_UsesDefaultsWhenNoLines() {
        assertEquals(AppConfig.defaults(), AppConfig.parse(emptyList(), AppConfig.defaults()))
    }

    @Test
    fun parse_OverridesProvidedKeysAndKeepsDefaults() {
        val cfg = AppConfig.parse(
            listOf("bitrate=8000000", "fps=30", "camera_fps_min=30", "camera_fps_max=60"),
            AppConfig.defaults(),
        )
        assertEquals(8_000_000, cfg.bitrate)
        assertEquals(30, cfg.fps)
        assertEquals(30, cfg.cameraFpsMin)
        assertEquals(60, cfg.cameraFpsMax)
        assertEquals(AppConfig.defaults().width, cfg.width)
    }

    @Test
    fun parse_IgnoresCommentsBlankLinesAndBadValues() {
        val cfg = AppConfig.parse(
            listOf("# comment", "", " width = 640 ", "bitrate=abc"),
            AppConfig.defaults(),
        )
        assertEquals(640, cfg.width)
        assertEquals(AppConfig.defaults().bitrate, cfg.bitrate)
    }

    @Test
    fun toLines_RoundTrips() {
        val cfg = AppConfig(
            width = 960, height = 540, fps = 30, bitrate = 4_000_000,
            iFrameInterval = 1, cameraFpsMin = 24, cameraFpsMax = 30,
        )
        assertEquals(cfg, AppConfig.parse(AppConfig.toLines(cfg), AppConfig.defaults()))
    }
}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd android-app && .\gradlew.bat testDebugUnitTest --tests "com.gesturemouse.net.AppConfigTest"`
Expected: FAIL — `AppConfig` unresolved (class not defined).

- [ ] **Step 3: Write minimal implementation**

Create `android-app/app/src/main/java/com/gesturemouse/net/AppConfig.kt`:

```kotlin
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
            return AppConfig(
                width = kv("width", def.width),
                height = kv("height", def.height),
                fps = kv("fps", def.fps),
                bitrate = kv("bitrate", def.bitrate),
                iFrameInterval = kv("iframe_interval", def.iFrameInterval),
                cameraFpsMin = kv("camera_fps_min", def.cameraFpsMin),
                cameraFpsMax = kv("camera_fps_max", def.cameraFpsMax),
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
        )

        fun load(context: Context): AppConfig {
            val def = defaults()
            val file = File(context.getExternalFilesDir(null), FILE_NAME)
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
    }
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd android-app && .\gradlew.bat testDebugUnitTest --tests "com.gesturemouse.net.AppConfigTest"`
Expected: PASS — all 4 tests green.

- [ ] **Step 5: Commit**

```bash
git add android-app/app/src/main/java/com/gesturemouse/net/AppConfig.kt android-app/app/src/test/java/com/gesturemouse/net/AppConfigTest.kt
git commit -m "feat(android): add AppConfig loader with pure-JVM parse"
```

---

### Task 3: Make camera AE target fps range configurable

**Files:**
- Modify: `android-app/app/src/main/java/com/gesturemouse/cam/Camera2Streamer.kt:22-30` (constructor) and `:201-203` (Range usage)

- [ ] **Step 1: Add constructor params**

Edit the constructor to accept the fps range:

```kotlin
class Camera2Streamer(
    private val context: Context,
    private val encoderSurface: Surface,
    private val previewTexture: SurfaceTexture?,
    private val previewWidth: Int = 1280,
    private val previewHeight: Int = 720,
    private val fpsMin: Int = 24,
    private val fpsMax: Int = 30,
    private val onStatus: (String) -> Unit,
    private val onOpened: (sensorOrientation: Int, isFront: Boolean) -> Unit,
    imageReader: ImageReader? = null,
) {
```

- [ ] **Step 2: Use the params in the AE request**

Replace the hardcoded range:

```kotlin
set(
    CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE,
    Range(fpsMin, fpsMax),
)
```

- [ ] **Step 3: Build to verify compilation**

Run: `cd android-app && .\gradlew.bat compileDebugKotlin`
Expected: BUILD SUCCESSFUL.

- [ ] **Step 4: Commit**

```bash
git add android-app/app/src/main/java/com/gesturemouse/cam/Camera2Streamer.kt
git commit -m "feat(android): configurable camera AE target fps range"
```

---

### Task 4: Wire AppConfig into MainActivity

**Files:**
- Modify: `android-app/app/src/main/java/com/gesturemouse/MainActivity.kt:43-55` (fields), `:70-83` (onCreate), `:222-223` (actual size defaults), `:237` (queryBest16to9Size), `:250` (H264Encoder), `:266-270` (Camera2Streamer)

- [ ] **Step 1: Add config field and load it in onCreate**

Add a field near the other private fields:

```kotlin
private var appConfig: AppConfig = AppConfig.defaults()
```

In `onCreate`, load config before `requestCamera()` (after `requestCamera` is only called at line 115; insert before it):

```kotlin
appConfig = AppConfig.load(this)
requestCamera()
```

- [ ] **Step 2: Update actual-size defaults (optional, keep in sync)**

Change lines 222-223 to derive from config:

```kotlin
private var actualWidth: Int = Config.WIDTH
private var actualHeight: Int = Config.HEIGHT
```

(Leave as-is; `start()` overwrites them from `queryBest16to9Size`. No change needed.)

- [ ] **Step 3: Use config width in queryBest16to9Size**

Change line 237:

```kotlin
val (camW, camH) = Camera2Streamer.queryBest16to9Size(this, appConfig.width)
```

- [ ] **Step 4: Use config params in H264Encoder**

Change line 250:

```kotlin
val enc = H264Encoder(
    actualWidth, actualHeight, appConfig.bitrate, appConfig.fps, appConfig.iFrameInterval,
) { packet ->
    streamServer?.enqueue(packet)
    previewDecoder.feed(packet.data, packet.ptsMs.toLong() * 1000)
}
```

- [ ] **Step 5: Pass camera fps range to Camera2Streamer**

Change the `Camera2Streamer(...)` construction (lines 266-270) to pass the range:

```kotlin
camera = Camera2Streamer(
    this, enc.inputSurface ?: Surface(surfaceTexture), null,
    previewWidth = actualWidth,
    previewHeight = actualHeight,
    fpsMin = appConfig.cameraFpsMin,
    fpsMax = appConfig.cameraFpsMax,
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
```

- [ ] **Step 6: Build to verify compilation**

Run: `cd android-app && .\gradlew.bat assembleDebug`
Expected: BUILD SUCCESSFUL.

- [ ] **Step 7: Commit**

```bash
git add android-app/app/src/main/java/com/gesturemouse/MainActivity.kt
git commit -m "feat(android): load AppConfig and apply to encoder/camera"
```

---

### Task 5: On-device verification of the config file

**Files:**
- None (runtime verification)

- [ ] **Step 1: Deploy and confirm default config file is generated**

Deploy the debug APK to the device, open the app once (camera permission granted), then check the external files dir:

Run: `adb shell run-as com.gesturemouse ls files/`
Expected: `gesturemouse_config.conf` exists.

- [ ] **Step 2: Print the generated defaults**

Run: `adb shell run-as com.gesturemouse cat files/gesturemouse_config.conf`
Expected: lines like `width=1280`, `height=720`, `fps=30`, `bitrate=6000000`, `iframe_interval=1`, `camera_fps_min=24`, `camera_fps_max=30`.

- [ ] **Step 3: Change bitrate and confirm it takes effect**

Write a new bitrate:

Run: `adb shell run-as com.gesturemouse sh -c 'echo "bitrate=3000000" >> files/gesturemouse_config.conf'`
(Ignore the existing `bitrate=6000000` line order — the last provided key wins because `parse` reads sequentially into a map, later lines overwrite earlier ones.)

Then restart the app and confirm streaming. Expected: encoder bitrate becomes 3 Mbps (observable via lower per-frame packet sizes in `[LAT]`/decoder logs or adb logcat `GestureMouse` 「编码输出 size=...」 being smaller vs. 6 Mbps).

---

## Self-Review

**Spec coverage:**
- "做一个可配置项" → AppConfig + config file (Tasks 2-4). ✓
- "手机端同步一下" → config applied on the phone app (MainActivity/camera/encoder). ✓
- "还能塞什么进去" → exposed full stream param set: width, height, fps, bitrate, iframe_interval, camera_fps_min/max (Task 2). Future extensions (keypoint port, control point, mirror) are trivial `kv()` additions documented in AppConfig. ✓
- Recompile-free → file-based config, auto-generated defaults. ✓

**Placeholder scan:** All steps contain concrete code and exact paths/commands. No TBD/TODO. ✓

**Type consistency:** `AppConfig` fields (`width/height/fps/bitrate/iFrameInterval/cameraFpsMin/cameraFpsMax`) are used consistently across `parse`, `toLines`, `defaults`, and MainActivity. `Camera2Streamer` new params named `fpsMin`/`fpsMax` match MainActivity usage. ✓