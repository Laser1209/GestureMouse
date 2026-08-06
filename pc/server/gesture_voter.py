#!/usr/bin/env python3
"""
滑动窗口投票分类器 (Step 3)

在原始分类器外面包一层，用最近 N 帧的结果投票决定最终手势。
帧级别的偶发误判会被多数票覆盖。

用法:
    voter = GestureVoter(window_size=5)
    raw_gesture = "Index_Only"
    stable_gesture = voter.vote(raw_gesture)  # "Index_Only" (需连续确认)
"""

from collections import Counter, deque


class GestureVoter:
    """滑动窗口投票器
    
    window_size: 窗口大小（帧数），默认 5
    confirm_frames: 首次出现的手势需要连续 N 帧才输出（避免瞬间误判），默认 3
    """

    def __init__(self, window_size=5, confirm_frames=3):
        self._window = deque(maxlen=window_size)
        self._confirm_frames = confirm_frames
        self._current = None           # 当前确认的手势
        self._current_count = 0        # 当前手势已连续出现的帧数
        self._last_output = None       # 上一次输出的手势

    def _majority(self):
        """返回窗口中出现最多的手势"""
        if len(self._window) == 0:
            return None
        counter = Counter(self._window)
        gesture, count = counter.most_common(1)[0]
        return gesture

    def vote(self, raw_gesture):
        """
        输入: 当前帧的原始分类结果
        输出: 投票后的稳定结果（可能为 None，表示还未确认）
        
        如果某手势连续出现 confirm_frames 帧且是窗口内的多数，
        则确认为当前手势并输出。
        """
        # 没有手 → 重置
        if raw_gesture is None or raw_gesture == "no_hand":
            self._window.clear()
            self._current = None
            self._current_count = 0
            self._last_output = None
            return None

        self._window.append(raw_gesture)

        majority = self._majority()
        if majority is None:
            return None

        # 新手势出现 → 开始计数
        if majority != self._current:
            self._current = majority
            self._current_count = 1
        else:
            self._current_count += 1

        # 需要连续确认帧数 + 窗口多数
        if self._current_count >= self._confirm_frames and len(self._window) >= self._confirm_frames:
            if self._current != self._last_output:
                self._last_output = self._current
            return self._current

        # 还处于前一手势 → 输出上一个
        return self._last_output

    def reset(self):
        """清空状态（例如手从画面中消失后重新出现）"""
        self._window.clear()
        self._current = None
        self._current_count = 0
        self._last_output = None


# ── 测试 ────────────────────────────────────────────────────────────────────

def test():
    """模拟真实场景测试"""
    print("滑动窗口投票器测试 (窗口=5, 确认帧=3)")
    print("-" * 60)

    voter = GestureVoter(window_size=5, confirm_frames=3)

    # 模拟帧序列: 3 帧 Index_Only, 1 帧误判为 Thumb_Up, 再 2 帧 Index_Only
    test_sequence = [
        # (帧号, 原始分类)
        (1, "Index_Only"),
        (2, "Index_Only"),
        (3, "Index_Only"),   # 第 3 帧 → 3 帧确认 → 应输出 Index_Only
        (4, "Thumb_Up"),     # 偶发误判 → 窗口: Index_x3 + Thumb_x1 → 多数仍是 Index
        (5, "Index_Only"),
        (6, "Index_Only"),
        (7, "no_hand"),      # 手消失 → 输出 None
        (8, "Fist"),
        (9, "Fist"),
        (10, "Fist"),        # 第 3 帧 → 输出 Fist
    ]

    for frame, raw in test_sequence:
        stable = voter.vote(raw)
        print(f"  帧{frame:2d}: raw={raw:15s} → stable={str(stable):15s}")

    print("\n另一种情况: 窗口不足 3 帧时不输出")
    voter2 = GestureVoter(window_size=5, confirm_frames=3)
    for raw in ["Victory", "Victory"]:
        stable = voter2.vote(raw)
        print(f"        raw={raw:15s} → stable={str(stable):15s}")
    print("  (前 2 帧不会输出，直到第 3 帧确认)")


if __name__ == "__main__":
    test()
