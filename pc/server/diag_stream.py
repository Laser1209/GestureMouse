import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "server"))

from adb_tunnel import AdbTunnel
from video_decoder import H264SocketSource
import cv2


def rotate_cw(frame, deg):
    import numpy as np

    deg = deg % 360
    if deg == 90:
        return np.rot90(frame, k=-1)
    if deg == 180:
        return np.rot90(frame, k=2)
    if deg == 270:
        return np.rot90(frame, k=1)
    return frame


def main():
    adb = AdbTunnel()
    devs = adb.devices()
    print(f"设备: {devs}")
    src = H264SocketSource(adb=adb)
    src.start()
    print(f"流信息: {src.info}")
    rotation = src.info.get("rotation", 0)

    frames = []
    t0 = time.monotonic()
    count = 0
    while count < 60:
        ok, frame, ts = src.read()
        if not ok:
            print("流结束")
            break
        if rotation:
            frame = rotate_cw(frame, rotation)
        frames.append((count, frame.copy()))
        count += 1
    elapsed = time.monotonic() - t0
    print(f"接收 {count} 帧, 耗时 {elapsed:.2f}s, 到达帧率 ~{count / elapsed:.1f} fps")

    import numpy as np

    for idx, frame in frames:
        if frame is None:
            print(f"帧 {idx}: 空")
            continue
        h, w = frame.shape[:2]
        std = float(np.std(frame))
        print(
            f"帧 {idx}: {w}x{h} BGR, std={std:.1f}, "
            f"非黑={np.mean(frame) > 5}"
        )

    out_dir = os.path.join(os.environ.get("TEMP", "."), "gesturemouse_frames")
    os.makedirs(out_dir, exist_ok=True)
    for idx, frame in frames:
        p = os.path.join(out_dir, f"frame_{idx:03d}.jpg")
        cv2.imwrite(p, frame)
        print(f"已保存: {p}")

    src.stop()
    adb.cleanup()


if __name__ == "__main__":
    main()
