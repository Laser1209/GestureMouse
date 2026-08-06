# -*- coding: utf-8 -*-
"""quad_map 单元测试. 用法: python pc/server/test_quad_map.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from quad_map import (bilinear_point, solve_uv, map_to_screen, inside_quad, area)

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def rect_corners():
    return [(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)]


def test_roundtrip_corners():
    corners = rect_corners()
    for uv, expect in [((0.0, 0.0), (0.1, 0.1)), ((1.0, 0.0), (0.9, 0.1)),
                       ((1.0, 1.0), (0.9, 0.9)), ((0.0, 1.0), (0.1, 0.9)),
                       ((0.5, 0.5), (0.5, 0.5))]:
        p = bilinear_point(uv, corners)
        ok = abs(p[0] - expect[0]) < 1e-9 and abs(p[1] - expect[1]) < 1e-9
        check(f"正解 uv={uv} -> {expect}", ok, f"got={p}")


def test_inverse_roundtrip():
    corners = rect_corners()
    for uv in [(0.1, 0.2), (0.8, 0.7), (0.5, 0.5), (0.0, 1.0)]:
        p = bilinear_point(uv, corners)
        u, v = solve_uv(p, corners)
        ok = abs(u - uv[0]) < 1e-6 and abs(v - uv[1]) < 1e-6
        check(f"反解 uv={uv} 还原", ok, f"got=({u:.6f},{v:.6f})")


def test_map_to_screen():
    corners = rect_corners()
    x, y = map_to_screen((0.5, 0.5), corners, 1920, 1080)
    check("四边形中心 -> 屏幕中心", abs(x - 960) < 1 and abs(y - 540) < 1,
          f"got=({x:.1f},{y:.1f})")
    x, y = map_to_screen((0.1, 0.1), corners, 1920, 1080)
    check("四边形左上角 -> 屏幕左上", abs(x - 0) < 5 and abs(y - 0) < 5,
          f"got=({x:.1f},{y:.1f})")


def test_inside_quad():
    corners = rect_corners()
    check("内部点判定 true", inside_quad((0.5, 0.5), corners))
    check("外部点判定 false", not inside_quad((0.0, 0.0), corners))


def test_degenerate_area():
    deg = [(0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)]
    check("退化四边形面积为 0", area(deg) == 0.0)
    check("正常四边形面积>0", area(rect_corners()) > 0.0)


def main():
    print("quad_map tests\n")
    test_roundtrip_corners()
    test_inverse_roundtrip()
    test_map_to_screen()
    test_inside_quad()
    test_degenerate_area()
    print(f"\n结果: PASS={PASS} FAIL={FAIL}")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()