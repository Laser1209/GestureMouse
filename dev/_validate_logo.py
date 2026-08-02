# -*- coding: utf-8 -*-
"""Validation: main.py + video_window.py compile + QPixmap loads GM_LOGO.png correctly."""
import ast
import os
import sys

# dev/ subfolder: project root is parent of this file's directory
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = ROOT
MAIN = os.path.join(PROJECT_ROOT, "pc", "server", "main.py")
VWIN = os.path.join(PROJECT_ROOT, "pc", "overlay", "video_window.py")
LOGO = os.path.join(PROJECT_ROOT, "GM_LOGO.png")


def check_ast(pth, name):
    print(f"[A] Compile AST: {name} -> {pth}")
    with open(pth, "rb") as f:
        src = f.read()
    tree = ast.parse(src, filename=pth)
    nodes = len([n for n in ast.walk(tree)])
    print(f"  AST ok, nodes: {nodes}")
    return True


ok1 = check_ast(MAIN, "main.py")
ok2 = check_ast(VWIN, "video_window.py")

print(f"[B] LOGO file existence: {LOGO}")
print(f"  exists = {os.path.exists(LOGO)}   size = {os.path.getsize(LOGO) if os.path.exists(LOGO) else -1} bytes")

# Try to load QPixmap via PyQt6 if installed
try:
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtWidgets import QApplication

    have_qt = True
except Exception as e:
    print(f"[C] PyQt6 import SKIP (not in this env: {e.__class__.__name__}: {e})")
    have_qt = False

if have_qt and os.path.exists(LOGO):
    # QApplication required to construct QPixmap from file
    app = QApplication.instance() or QApplication(sys.argv)
    pm = QPixmap(LOGO)
    print(f"[C] QPixmap(LOGO): isNull={pm.isNull()}  size={pm.width()}x{pm.height()}")
    if pm.isNull():
        print("  !! FAIL: GM_LOGO.png looks corrupted or is not a valid PNG.")
        sys.exit(1)
    else:
        print("  PASS.")

if ok1 and ok2 and os.path.exists(LOGO):
    print("\nALL CHECKS PASS")
    sys.exit(0)
else:
    print("\nSOME CHECKS FAILED")
    sys.exit(1)
