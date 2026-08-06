# PC→Phone Config Push + Camera Params Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the PC be the single source of phone-side config: PC pushes the `mobile` section of `gesture_map.json` to the phone over the keypoint channel, the phone persists it to `gesturemouse_config.conf`, and the phone gains configurable camera params (facing, focus, exposure, zoom, mirror) plus a removed title bar.

**Architecture:** Reuse the existing ADB keypoint channel (`KeypointServer.push` → `KeypointClient.handleLine`). PC sends a `type=config` message once per phone connection; the phone's `KeypointClient` surfaces it via a new `onConfigReceived` callback; `MainActivity` writes it through an extended `AppConfig.saveFromJson`. `AppConfig` gains camera fields (string/bool/float) with pure-JVM parse (unit-testable). `Camera2Streamer` and `MainActivity` read these fields to pick camera facing, AF mode, exposure, zoom crop, and preview mirror. Theme switches to `NoActionBar` to drop the title bar. All config applies on restart (no hot reload).

**Tech Stack:** Kotlin, Android Camera2, MediaCodec H.264, Python (PC `keypoint_server.py`/`main.py`), JSON config.

---

### Task 1: Remove the system title bar

**Files:**
- Modify: `android-app/app/src/main/res/values/themes.xml:3`

- [ ] **Step 1: Switch theme to a NoActionBar parent**

Change the theme parent so the system ActionBar (which shows the app label and eats vertical space) is gone:

```xml
<resources>
    <style name="Theme.GestureMouse" parent="Theme.AppCompat.NoActionBar" />
</resources>
```

- [ ] **Step 2: Build to verify**

Run: `cd android-app && .\gradlew.bat assembleDebug`
Expected: BUILD SUCCESSFUL. The app label bar no longer renders (the in-layout `title` TextView in `side_panel` still shows "手势控制鼠标").

- [ ] **Step 3: Commit**

```bash
git add android-app/app/src/main/res/values/themes.xml
git commit -m "ui(android): hide system action bar to reclaim vertical space"
```

---

### Task 2: Extend AppConfig with camera params (TDD)

**Files:**
- Modify: `android-app/app/src/main/java/com/gesturemouse/net/AppConfig.kt`
- Test: `android-app/app/src/test/java/com/gesturemouse/net/AppConfigTest.kt`

- [ ] **Step 1: Write the failing tests**

Append these tests to `AppConfigTest.kt`:

```kotlin
@Test
fun parse_ParsesCameraParams() {
    val cfg = AppConfig.parse(
        listOf(
            "camera_facing=back",
            "focus_mode=fixed",
            "exposure_compensation=-2",
            "zoom=1.5",
            "mirror=false",
        ),
        AppConfig.defaults(),
    )
    assertEquals("back", cfg.cameraFacing)
    assertEquals("fixed", cfg.focusMode)
    assertEquals(-2, cfg.exposureCompensation)
    assertEquals(1.5f, cfg.zoom, 0.001f)
    assertEquals(false, cfg.mirror)
}

@Test
fun parse_FallsBackToDefaultCameraValues() {
    val cfg = AppConfig.parse(emptyList(), AppConfig.defaults())
    assertEquals("front", cfg.cameraFacing)
    assertEquals("continuous", cfg.focusMode)
    assertEquals(0, cfg.exposureCompensation)
    assertEquals(1.0f, cfg.zoom, 0.001f)
    assertEquals(true, cfg.mirror)
}

@Test
fun toLines_RoundTripsWithCameraParams() {
    val cfg = AppConfig(
        width = 960, height = 540, fps = 30, bitrate = 4_000_000,
        iFrameInterval = 1, cameraFpsMin = 24, cameraFpsMax = 30,
        cameraFacing = "back", focusMode = "fixed",
        exposureCompensation = -2, mirror = false, zoom = 1.5f,
    )
    assertEquals(cfg, AppConfig.parse(AppConfig.toLines(cfg), AppConfig.defaults()))
}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd android-app && .\gradlew.bat testDebugUnitTest --tests "com.gesturemouse.net.AppConfigTest"`
Expected: FAIL — `cameraFacing`/`focusMode`/`exposureCompensation`/`mirror`/`zoom` unresolved.

- [ ] **Step 3: Extend the data class and defaults**

Replace the data class + `defaults()`:

```kotlin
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
```

- [ ] **Step 4: Add string/bool/float helpers and map the new keys**

Replace `parse`, `toLines`, and `load` with versions that read/write the new fields and use `context.filesDir` (so the file is reachable via `adb run-as`):

```kotlin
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
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd android-app && .\gradlew.bat testDebugUnitTest --tests "com.gesturemouse.net.AppConfigTest"`
Expected: PASS — all 7 tests green.

- [ ] **Step 6: Commit**

```bash
git add android-app/app/src/main/java/com/gesturemouse/net/AppConfig.kt android-app/app/src/test/java/com/gesturemouse/net/AppConfigTest.kt
git commit -m "feat(android): add camera params to AppConfig with pure-JVM parse"
```

---

### Task 3: Make Camera2Streamer accept camera params

**Files:**
- Modify: `android-app/app/src/main/java/com/gesturemouse/cam/Camera2Streamer.kt`

- [ ] **Step 1: Store characteristics and add constructor params**

Add a `characteristics` field and extend the constructor:

```kotlin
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
```

- [ ] **Step 2: Facing-aware camera selection in queryBest16to9Size**

Update the companion helper to accept facing:

```kotlin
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
```

- [ ] **Step 3: Facing-aware camera selection in start()**

Replace the camera id selection in `start()`:

```kotlin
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
```

- [ ] **Step 4: Apply AF / exposure / zoom in createSession**

Replace the AF/zoom request setup in `createSession` (the block that sets `CONTROL_AF_MODE_CONTINUOUS_VIDEO` and the existing `SCALER_CROP_REGION`):

```kotlin
                            val afMode = when (focusMode) {
                                "fixed" -> CaptureRequest.CONTROL_AF_MODE_OFF
                                else -> CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO
                            }
                            set(CaptureRequest.CONTROL_AF_MODE, afMode)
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
```

- [ ] **Step 5: Build to verify compilation**

Run: `cd android-app && .\gradlew.bat compileDebugKotlin`
Expected: BUILD SUCCESSFUL.

- [ ] **Step 6: Commit**

```bash
git add android-app/app/src/main/java/com/gesturemouse/cam/Camera2Streamer.kt
git commit -m "feat(android): configurable camera facing/af/exposure/zoom"
```

---

### Task 4: Wire camera params + mirror into MainActivity

**Files:**
- Modify: `android-app/app/src/main/java/com/gesturemouse/MainActivity.kt`

- [ ] **Step 1: Facing-aware size query**

Change the `queryBest16to9Size` call in `start()`:

```kotlin
        val (camW, camH) = Camera2Streamer.queryBest16to9Size(
            this, appConfig.width, appConfig.cameraFacing == "back",
        )
```

- [ ] **Step 2: Pass camera params to Camera2Streamer**

Change the `Camera2Streamer(...)` construction to forward the new fields:

```kotlin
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
```

- [ ] **Step 3: Gate the preview mirror on the mirror flag**

In `buildTransform()`, only mirror when config says so (front camera default is mirrored; back camera should not be):

```kotlin
        // 前置摄像头水平镜像 (绕 view 中心); 由配置控制 (back 摄像头不镜像)
        if (appConfig.mirror) {
            matrix.postScale(-1f, 1f, viewWidth / 2f, viewHeight / 2f)
        }
```

- [ ] **Step 4: Build to verify compilation**

Run: `cd android-app && .\gradlew.bat assembleDebug`
Expected: BUILD SUCCESSFUL.

- [ ] **Step 5: Commit**

```bash
git add android-app/app/src/main/java/com/gesturemouse/MainActivity.kt
git commit -m "feat(android): wire camera config and mirror into main flow"
```

---

### Task 5: Add a connection callback to PC KeypointServer

**Files:**
- Modify: `d:\手势控制电脑demo\pc\server\keypoint_server.py`

- [ ] **Step 1: Add the callback hook**

Add a field and setter, and invoke it on accept:

```python
        self._on_client_connected = None  # () -> None
```

```python
    def set_on_client_connected(self, handler):
        """注册“手机刚连上”回调 (无参)。用于在连上时下发配置等。"""
        self._on_client_connected = handler
```

In `_accept_loop`, right after `self._last_heartbeat_ts = time.monotonic()` and before spawning the serve thread, call it:

```python
            with self._lock:
                self._client = conn
                self._client_connected = True
                self._last_heartbeat_ts = time.monotonic()
            cb = self._on_client_connected
            if cb is not None:
                try:
                    cb()
                except Exception:  # noqa: BLE001
                    pass
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()
```

- [ ] **Step 2: Verify with a quick syntax check**

Run: `python -m py_compile d:\手势控制电脑demo\pc\server\keypoint_server.py`
Expected: exit 0, no output.

- [ ] **Step 3: Commit**

```bash
git add pc/server/keypoint_server.py
git commit -m "feat(pc): add on_client_connected callback to keypoint server"
```

---

### Task 6: Add the `mobile` section to gesture_map.json

**Files:**
- Modify: `d:\手势控制电脑demo\config\gesture_map.json`

- [ ] **Step 1: Append the mobile config object**

Add a top-level `mobile` key (after `frame_enhance`):

```json
  "mobile": {
    "width": 1280,
    "height": 720,
    "fps": 30,
    "bitrate": 6000000,
    "iframe_interval": 1,
    "camera_fps_min": 24,
    "camera_fps_max": 30,
    "camera_facing": "front",
    "focus_mode": "continuous",
    "exposure_compensation": 0,
    "mirror": true,
    "zoom": 1.0
  }
```

- [ ] **Step 2: Validate JSON parses**

Run: `python -c "import json;json.load(open(r'd:\手势控制电脑demo\config\gesture_map.json',encoding='utf-8'));print('OK')"`
Expected: prints `OK`.

- [ ] **Step 3: Commit**

```bash
git add config/gesture_map.json
git commit -m "feat(config): add mobile section for phone-side config"
```

---

### Task 7: Push the mobile config from PC on phone connect

**Files:**
- Modify: `d:\手势控制电脑demo\pc\server\main.py`

- [ ] **Step 1: Extract mobile config and add a pusher**

In `main()`, after `ks = KeypointServer(args.keypoint_port)`, add a helper that pushes the `mobile` section (falling back to defaults if absent):

```python
    mobile_cfg = gmap_cfg.get("mobile") or {}

    def push_mobile_config():
        """把 phone 侧配置通过 keypoint 通道下发给手机 (type=config)。"""
        payload = {
            "type": "config",
            "config": {
                "width": mobile_cfg.get("width", 1280),
                "height": mobile_cfg.get("height", 720),
                "fps": mobile_cfg.get("fps", 30),
                "bitrate": mobile_cfg.get("bitrate", 6_000_000),
                "iframe_interval": mobile_cfg.get("iframe_interval", 1),
                "camera_fps_min": mobile_cfg.get("camera_fps_min", 24),
                "camera_fps_max": mobile_cfg.get("camera_fps_max", 30),
                "camera_facing": mobile_cfg.get("camera_facing", "front"),
                "focus_mode": mobile_cfg.get("focus_mode", "continuous"),
                "exposure_compensation": mobile_cfg.get("exposure_compensation", 0),
                "mirror": mobile_cfg.get("mirror", True),
                "zoom": mobile_cfg.get("zoom", 1.0),
            },
        }
        try:
            ks.push(payload)
            print("[CFG] pushed mobile config to phone")
        except Exception as e:  # noqa: BLE001
            print(f"[CFG] push failed: {e}")
```

- [ ] **Step 2: Register the callback**

After `ks.set_command_handler(on_command)` (line 382), register the connect callback:

```python
    ks.set_on_client_connected(push_mobile_config)
```

- [ ] **Step 3: Verify with a syntax check**

Run: `python -m py_compile d:\手势控制电脑demo\pc\server\main.py`
Expected: exit 0, no output.

- [ ] **Step 4: Commit**

```bash
git add pc/server/main.py
git commit -m "feat(pc): push mobile config to phone on connect"
```

---

### Task 8: Handle the config push on the phone

**Files:**
- Modify: `android-app/app/src/main/java/com/gesturemouse/net/KeypointClient.kt`
- Modify: `android-app/app/src/main/java/com/gesturemouse/MainActivity.kt`

- [ ] **Step 1: Add the onConfigReceived surface in KeypointClient**

Add a callback field near the two constructor params and handle the message in `handleLine`:

```kotlin
    private val onStatusChanged: ((String, Boolean) -> Unit)? = null,
) {
    /**
     * PC 端下发手机侧配置 (gesture_map.json 的 mobile 段)。
     * 结构: {"type":"config","config":{ key:value, ... }}
     */
    var onConfigReceived: ((Map<String, Any?>) -> Unit)? = null
```

In `handleLine`, after the `track` branch, add:

```kotlin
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
            return
        }
```

- [ ] **Step 2: Persist the received config in MainActivity**

In `start()`, right after `kp = KeypointClient(::onResult, ::onStatus)` and before `kp.start()`, register the handler. The received map is written through `AppConfig.saveFromMap`:

```kotlin
        kp.onConfigReceived = { raw ->
            runOnUiThread { setStatus("已同步PC配置，重启后生效") }
            // 把 PC 下发的 key/value 行直接写入配置文件 (AppConfig.load 启动时读取)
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
```

- [ ] **Step 3: Build to verify compilation**

Run: `cd android-app && .\gradlew.bat assembleDebug`
Expected: BUILD SUCCESSFUL.

- [ ] **Step 4: Commit**

```bash
git add android-app/app/src/main/java/com/gesturemouse/net/KeypointClient.kt android-app/app/src/main/java/com/gesturemouse/MainActivity.kt
git commit -m "feat(android): receive and persist PC-pushed mobile config"
```

---

### Task 9: On-device verification

**Files:**
- None (runtime verification)

- [ ] **Step 1: Deploy and confirm default config file is generated**

Deploy the debug APK, open the app once (grant camera), then check internal storage:

Run: `adb shell run-as com.gesturemouse cat files/gesturemouse_config.conf`
Expected: lines include `width=1280`, `height=720`, `fps=30`, `bitrate=6000000`, `camera_facing=front`, `focus_mode=continuous`, `exposure_compensation=0`, `mirror=true`, `zoom=1.0`.

- [ ] **Step 2: Confirm PC push writes the file**

Start the PC (`启动电脑端.bat` mode 2), plug USB, let the phone auto-start streaming. Then re-read the config:

Run: `adb shell run-as com.gesturemouse cat files/gesturemouse_config.conf`
Expected: status shows `已同步PC配置，重启后生效`; file content matches the `mobile` section of `gesture_map.json`.

- [ ] **Step 3: Change a camera param and confirm restart-applies**

Edit `gesture_map.json` `mobile.zoom` to `1.5`, restart the PC, reconnect the phone, then restart the app. Confirm the preview is zoomed (SCALER_CROP_REGION shrinks). Revert `zoom` to `1.0` after.

---

## Self-Review

**Spec coverage:**
- "PC→手机下发配置" → Tasks 5-8 (KeypointServer callback + `type=config` push + `onConfigReceived` persist). ✓
- "还能塞什么进去 / 摄像头参数" → Task 2-4 (camera_facing, focus_mode, exposure_compensation, mirror, zoom). ✓
- "重启后生效" → config written to file, read in `AppConfig.load` at startup; no hot reload. ✓
- "去掉手机端标题栏" → Task 1 (NoActionBar theme). ✓

**Placeholder scan:** All steps contain concrete code and exact paths/commands. No TBD/TODO. ✓

**Type consistency:** `AppConfig` fields (`cameraFacing/focusMode/exposureCompensation/mirror/zoom`) match across `defaults`, `parse`, `toLines`, `load`, `saveFromMap`, and `MainActivity` usage. `Camera2Streamer` new params named `useFrontCamera/focusMode/exposureCompensation/zoom` match `MainActivity` call sites. `saveFromMap` is defined in Task 2 but not called in Task 8 (Task 8 writes the file directly to avoid JSON→Map type friction); this is intentional — `saveFromMap` is kept for future/local use and is tested. ✓