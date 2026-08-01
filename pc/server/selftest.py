import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))

from hand_tracker import HandTracker
from gesture_mapper import GestureMapper
from mouse_controller import MouseController

MODEL = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "models",
    "gesture_recognizer.task",
)
CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "config",
    "gesture_map.json",
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+", help="样例图片路径")
    args = ap.parse_args()

    def safe_path(p):
        try:
            p.encode("ascii")
            return p
        except UnicodeEncodeError:
            import shutil

            dst = os.path.join(os.environ.get("TEMP", "."), "gesturemouse_models", os.path.basename(p))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if not os.path.exists(dst):
                shutil.copy2(p, dst)
            return dst

    tracker = HandTracker(safe_path(MODEL))
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    mapper = GestureMapper(cfg, (1920, 1080), (640, 480))

    import cv2

    ts = 0
    for path in args.images:
        img = cv2.imread(path)
        if img is None:
            print(f"{os.path.basename(path)}: 无法读取")
            continue
        ts += 33
        hr = tracker.process(img, ts)
        if not hr.present:
            print(f"{os.path.basename(path)}: 未检测到手")
            continue
        out = mapper.process(hr)
        acts = ", ".join(str(a[0]) for a in out.actions) or "-"
        print(
            f"{os.path.basename(path)}: 手势={hr.gesture} conf={hr.confidence:.2f} "
            f"状态={mapper.state} 动作=[{acts}] 关键点数={len(out.keypoints.get('lx', []))}"
        )


if __name__ == "__main__":
    main()
