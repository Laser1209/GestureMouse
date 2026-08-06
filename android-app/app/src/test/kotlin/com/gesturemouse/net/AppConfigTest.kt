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
            cameraFacing = "front", focusMode = "continuous",
            exposureCompensation = 0, mirror = true, zoom = 1.0f,
        )
        assertEquals(cfg, AppConfig.parse(AppConfig.toLines(cfg), AppConfig.defaults()))
    }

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
}