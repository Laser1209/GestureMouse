"""
四边形控制区域映射 (纯数学, 无依赖, 可单测)。

把「手在 4 锚点四边形内的归一化坐标」双线性反解成 (u,v) ∈ [0,1],
再线性映射到屏幕 [0,sw]x[0,sh]。corner 顺序固定为 tl, tr, br, bl。
"""


def bilinear_point(uv, corners):
    """正解: 给定 (u,v) ∈ [0,1], 返回四边形内点 (x,y)。"""
    u, v = uv
    tl, tr, br, bl = corners
    top_x = tl[0] + (tr[0] - tl[0]) * u
    top_y = tl[1] + (tr[1] - tl[1]) * u
    bot_x = bl[0] + (br[0] - bl[0]) * u
    bot_y = bl[1] + (br[1] - bl[1]) * u
    return (top_x + (bot_x - top_x) * v, top_y + (bot_y - top_y) * v)


def solve_uv(point, corners, iters=8):
    """反解: 给定四边形内点, Newton 迭代求 (u,v)。"""
    px, py = point
    tl, tr, br, bl = corners
    a = (tr[0] - tl[0], tr[1] - tl[1])
    b = (bl[0] - tl[0], bl[1] - tl[1])
    c = (tl[0] - tr[0] + br[0] - bl[0], tl[1] - tr[1] + br[1] - bl[1])
    u = v = 0.5
    for _ in range(iters):
        p0 = (tl[0] + a[0] * u + b[0] * v + c[0] * u * v,
              tl[1] + a[1] * u + b[1] * v + c[1] * u * v)
        fx, fy = px - p0[0], py - p0[1]
        j11, j12 = a[0] + c[0] * v, b[0] + c[0] * u
        j21, j22 = a[1] + c[1] * v, b[1] + c[1] * u
        det = j11 * j22 - j12 * j21
        if abs(det) < 1e-12:
            break
        du = (fx * j22 - fy * j12) / det
        dv = (-fx * j21 + fy * j11) / det
        u = u + du
        v = v + dv
    return u, v


def map_to_screen(point, corners, sw, sh):
    """四边形内归一化点 -> 屏幕像素坐标。"""
    u, v = solve_uv(point, corners)
    return (u * sw, v * sh)


def inside_quad(point, corners, tol=0.02):
    """点是否在四边形内 (以反解 uv 是否在 [0,1] 附近判断)。"""
    u, v = solve_uv(point, corners)
    return -tol <= u <= 1 + tol and -tol <= v <= 1 + tol


def area(corners):
    """四边形面积 (Shoelace), 用于判断是否退化。"""
    pts = corners + [corners[0]]
    s = 0.0
    for i in range(len(pts) - 1):
        s += pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1]
    return abs(s) / 2.0