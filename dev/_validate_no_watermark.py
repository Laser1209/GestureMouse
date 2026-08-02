# -*- coding: utf-8 -*-
"""Validate only: video_window.py compiles cleanly after logo-watermark removal."""
import ast, os
# dev/ subfolder: project root is parent of this file's directory
p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pc", "overlay", "video_window.py")
with open(p, "rb") as f:
    src = f.read()
tree = ast.parse(src, filename=p)
nodes = len(list(ast.walk(tree)))
# Ensure we still have set_logo method (window icon setter) but no watermark drawing.
names = {getattr(n, "name", None) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
has_set_logo = "set_logo" in names
has_watermark_drawer = "_draw_logo_watermark" in names
print(f"[AST] video_window.py ok  nodes={nodes}")
print(f"[API] set_logo preserved (window icon): {has_set_logo}")
print(f"[CLEAN] _draw_logo_watermark removed from paint path: {not has_watermark_drawer}")
if has_set_logo and not has_watermark_drawer:
    print("ALL CHECKS PASS")
    raise SystemExit(0)
else:
    print("CHECKS FAILED")
    raise SystemExit(1)
