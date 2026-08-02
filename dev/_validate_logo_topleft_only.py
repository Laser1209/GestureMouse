# -*- coding: utf-8 -*-
"""Validate: paint path keeps only TOP-LEFT watermark; CENTER welcome logo removed."""
import ast, os
# dev/ subfolder: project root is parent of this file's directory
p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pc", "overlay", "video_window.py")
with open(p, "rb") as f:
    src = f.read().decode("utf-8")
tree = ast.parse(src, filename=p)
nodes = len(list(ast.walk(tree)))
funcs = {getattr(n, "name", None) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}

# Rule 1: _draw_logo_watermark must exist
has_drawer = "_draw_logo_watermark" in funcs

# Rule 2: paintEvent body of "if frame is None" branch must NOT call drawPixmap with logo
# We do this via source inspection on the paintEvent source range (more accurate than AST traversal).
# Find paintEvent via line numbers.
paint_func = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "paintEvent"), None)
none_branch_has_big_logo = False
if paint_func is not None:
    lines = src.splitlines()
    # Slice from paint_func first line to last line
    block = "\n".join(lines[paint_func.lineno - 1 : getattr(paint_func, "end_lineno", len(lines))])
    # The center big logo used:
    #   - if self._logo_pixmap is not None and not self._logo_pixmap.isNull():
    #   - cx = ... ; cy = max(20, (self.height()//3) - disp_h//2)
    #   - setOpacity(0.92) ; drawPixmap(cx, cy, ...)
    sig1 = "(self.height() // 3)" in block or "(self.height()//3)" in block
    sig2 = "setOpacity(0.92)" in block
    sig3 = "p.drawPixmap(cx, cy" in block or "p.drawPixmap(cx,cy" in block
    none_branch_has_big_logo = sig1 or sig2 or sig3

# Rule 3: paintEvent must call _draw_logo_watermark (top-left) somewhere after status panel.
calls_drawer = "_draw_logo_watermark" in src and "_draw_logo_watermark(p, win_w, win_h)" in src

print(f"[AST] video_window.py ok  nodes={nodes}")
print(f"[1] _draw_logo_watermark exists: {has_drawer}")
print(f"[2] CENTER big logo (welcome page) removed: {not none_branch_has_big_logo}")
print(f"[3] paintEvent calls _draw_logo_watermark (top-left): {calls_drawer}")

if has_drawer and (not none_branch_has_big_logo) and calls_drawer:
    print("ALL CHECKS PASS")
    raise SystemExit(0)
print("CHECKS FAILED")
raise SystemExit(1)
