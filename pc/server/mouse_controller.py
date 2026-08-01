import ctypes
from ctypes import wintypes

try:
    from pynput.mouse import Controller as _PynputController
    from pynput.mouse import Button as _Button

    _HAS_PYNPUT = True
except ImportError:
    _HAS_PYNPUT = False


class MouseController:
    def __init__(self):
        self._mode = "pynput" if _HAS_PYNPUT else "ctypes"
        if _HAS_PYNPUT:
            self._c = _PynputController()

    def position(self):
        if self._mode == "pynput":
            return self._c.position
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return (int(pt.x), int(pt.y))

    def move(self, x, y):
        x, y = int(x), int(y)
        if self._mode == "pynput":
            self._c.position = (x, y)
        else:
            ctypes.windll.user32.SetCursorPos(x, y)

    def click(self, button="left"):
        b = _Button.left if button == "left" else _Button.right
        if self._mode == "pynput":
            self._c.click(b)
        else:
            self._send_button(button, down=True)
            self._send_button(button, down=False)

    def right_click(self):
        self.click("right")

    def double_click(self):
        if self._mode == "pynput":
            self._c.click(_Button.left, 2)
        else:
            self.click("left")
            self.click("left")

    def drag_start(self):
        if self._mode == "pynput":
            self._c.press(_Button.left)
        else:
            self._send_button("left", down=True)

    def drag_move(self, x, y):
        self.move(x, y)

    def drag_end(self):
        if self._mode == "pynput":
            self._c.release(_Button.left)
        else:
            self._send_button("left", down=False)

    def press(self, button="left"):
        b = _Button.left if button == "left" else _Button.right
        if self._mode == "pynput":
            self._c.press(b)
        else:
            self._send_button(button, down=True)

    def release(self, button="left"):
        b = _Button.left if button == "left" else _Button.right
        if self._mode == "pynput":
            self._c.release(b)
        else:
            self._send_button(button, down=False)

    def scroll(self, dx, dy):
        if self._mode == "pynput":
            self._c.scroll(int(dx), int(dy))
        else:
            self._send_wheel(int(dy))

    def _send_button(self, button, down):
        flag = 0x0002 if button == "left" else 0x0008
        if not down:
            flag += 1
        ctypes.windll.user32.mouse_event(flag, 0, 0, 0, 0)

    def _send_wheel(self, delta):
        ctypes.windll.user32.mouse_event(0x0800, 0, 0, delta * 120, 0)
