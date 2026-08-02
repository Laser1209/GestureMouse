# -*- coding: utf-8 -*-
"""Build GM_LOGO.ico from GM_LOGO.png (project root).
Two backends, zero required new deps:
  1) Pillow (PIL)  - if pip install pillow was done (preferred, smallest output)
  2) PyQt6 QIcon   - project already uses PyQt6 (perfect fallback)

Produces GM_LOGO.ico next to GM_LOGO.png with standard sizes:
  16, 32, 48, 64, 128, 256 (RGB + alpha preserved)

Stdout is ASCII-only (safe for CMD/GBK): [LOGO_ICO] ok|skip|...
"""
import os
import sys

# dev/ subfolder: resolve project root as parent of this file's directory
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "GM_LOGO.png")
DST = os.path.join(ROOT, "GM_LOGO.ico")

SIZES = [16, 32, 48, 64, 128, 256]


def build_with_pillow(src: str, dst: str) -> str:
    try:
        from PIL import Image  # type: ignore
    except Exception as e:  # noqa: BLE001
        return f"skip: Pillow not available ({e.__class__.__name__})"

    im = Image.open(src).convert("RGBA")
    images = []
    for s in SIZES:
        if im.size[0] == s and im.size[1] == s:
            images.append(im.copy())
        else:
            # LANCZOS = highest quality downscale (keeps edges sharp)
            images.append(im.resize((s, s), Image.LANCZOS))
    # Save as multi-resolution ICO. first (largest) = 256 so Explorer previews work best.
    images[-1].save(dst, format="ICO", sizes=[(s, s) for s in SIZES])
    return f"ok: Pillow -> {os.path.getsize(dst)} bytes, sizes={SIZES}"


def build_with_pyqt(src: str, dst: str) -> str:
    # PyQt6 is already a hard dep for VideoWindow/GazeOverlay, so always available.
    try:
        from PyQt6.QtGui import QIcon, QPixmap, QImage, QPainter
        from PyQt6.QtCore import Qt, QSize
        from PyQt6.QtGui import QGuiApplication
    except Exception as e:  # noqa: BLE001
        return f"skip: PyQt6 not available ({e.__class__.__name__})"

    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    icon = QIcon(src)
    if icon.isNull():
        return f"skip: QIcon null for {src}"

    # QIcon.save(..., "ICO") only writes one size, so we need to build the ICO file
    # manually by writing each size's PNG bytes into a valid multi-size ICO container.
    import struct

    def pixmap_to_png_bytes(size: int) -> bytes:
        pm = icon.pixmap(QSize(size, size))
        if pm.isNull():
            # fallback: render manually with smooth transformation
            src_pm = QPixmap(src)
            pm = src_pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        # save PNG to buffer
        from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pm.save(buf, "PNG")
        buf.close()
        return bytes(buf.data())

    png_entries = [(s, pixmap_to_png_bytes(s)) for s in SIZES]

    # Build ICO file in-memory.
    # ICONDIR (6 bytes) + ICONDIRENTRY * n (16 bytes each) + raw PNG bytes concatenated.
    n = len(png_entries)
    header = struct.pack("<HHH", 0, 1, n)
    dirs = bytearray()
    data = bytearray()
    offset = 6 + 16 * n  # end of directory = start of first image bytes
    for s, png in png_entries:
        w = 0 if s >= 256 else s
        h = 0 if s >= 256 else s
        entry = struct.pack(
            "<BBBBHHII",
            w, h, 0, 0, 1, 32, len(png), offset,
        )
        dirs += entry
        data += png
        offset += len(png)
    with open(dst, "wb") as f:
        f.write(header)
        f.write(bytes(dirs))
        f.write(bytes(data))
    return f"ok: PyQt6  -> {os.path.getsize(dst)} bytes, sizes={SIZES}"


def main() -> int:
    if not os.path.exists(SRC):
        print(f"[LOGO_ICO] skip: source PNG missing ({SRC})")
        return 0
    # If DST exists and is newer than SRC, skip rebuild (fast).
    if os.path.exists(DST) and os.path.getmtime(DST) >= os.path.getmtime(SRC):
        print(f"[LOGO_ICO] ok (cached) size={os.path.getsize(DST)} bytes")
        return 0
    # Backend preference: Pillow -> PyQt6
    for fn in (build_with_pillow, build_with_pyqt):
        msg = fn(SRC, DST)
        if msg.startswith("ok"):
            print(f"[LOGO_ICO] {msg}")
            return 0
        # not-ok from a backend: try the next one silently (print non-ok from final backend only if both fail)
    # Both backends failed: print both reasons as last-resort.
    msg1 = build_with_pillow(SRC, DST)
    msg2 = build_with_pyqt(SRC, DST)
    print(f"[LOGO_ICO] FAIL: Pillow={msg1} ; PyQt6={msg2}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
