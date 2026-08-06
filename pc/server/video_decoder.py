import socket
import struct
import time

import numpy as np


class VideoSource:
    def start(self):
        raise NotImplementedError

    def read(self):
        raise NotImplementedError

    def stop(self):
        pass


class OpenCVSource(VideoSource):
    def __init__(self, source=0):
        self._cap = None
        self._source = source
        self._t0 = 0.0

    def start(self):
        import cv2

        self._cap = cv2.VideoCapture(self._source)
        if not self._cap.isOpened():
            raise RuntimeError(f"无法打开视频源: {self._source}")
        # 低延迟 1: 摄像头缓冲只保留 1 帧, 避免默认 3-5 帧的 ~150ms 累积
        try:
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
        # 低延迟 2: 后端首选 DSHOW (Windows 下比默认 MSMF 延迟小)
        try:
            if not self._cap.isOpened():
                self._cap = cv2.VideoCapture(self._source, cv2.CAP_DSHOW)
                self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
        self._t0 = time.monotonic()
        return self

    def read(self):
        ok, frame = self._cap.read()
        if not ok:
            return False, None, 0.0
        ts = (time.monotonic() - self._t0) * 1000.0
        return True, frame, ts

    def stop(self):
        if self._cap is not None:
            self._cap.release()
            self._cap = None


class H264SocketSource(VideoSource):
    HEADER = struct.Struct(">BI")

    def __init__(self, host="127.0.0.1", port=27183, adb=None, server_name="gesturemouse_stream"):
        self._host = host
        self._port = port
        self._adb = adb
        self._server_name = server_name
        self._sock = None
        self._file = None
        self._container = None
        self._stream = None
        self._t0 = 0.0
        self.info = {}

    def start(self):
        import av

        if self._adb is not None:
            self._adb.forward_localabstract(self._port, self._server_name)
        self._sock = socket.create_connection((self._host, self._port), timeout=10)
        self._sock.settimeout(15)
        # 低延迟 1: TCP_NODELAY 关 Nagle, 小包不攒
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        # 低延迟 2: SO_RCVBUF 收小到 64KB, 避免 socket 层囤积多帧
        try:
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
        except OSError:
            pass
        self._file = self._sock.makefile("rb")

        version, width = self.HEADER.unpack(self._file.read(self.HEADER.size))
        height, = struct.unpack(">I", self._file.read(4))
        rotation_byte, = struct.unpack(">B", self._file.read(1))
        rotation = rotation_byte * 90 if version >= 2 else rotation_byte
        name_len, = struct.unpack(">I", self._file.read(4))
        name = self._file.read(name_len).decode()
        config_len, = struct.unpack(">I", self._file.read(4))
        config = self._file.read(config_len)
        self.info = {
            "version": version,
            "width": width,
            "height": height,
            "rotation": rotation,
            "codec": name,
            "config_len": config_len,
        }

        ctx = av.CodecContext.create("h264", "r")
        ctx.extradata = config
        # 低延迟 3: 切片级并行解码 (比 FRAME 并行少一帧等待) + 线程数 2 刚好
        try:
            ctx.thread_type = "SLICE"
            ctx.thread_count = 2
        except Exception:
            pass
        # 低延迟 4: 不缓存多帧, 每次 flush 仅保留最新可输出的那帧
        try:
            ctx.flags = ctx.flags | av.codec.context.Flag.LOW_DELAY if hasattr(av.codec.context, "Flag") else ctx.flags
        except Exception:
            pass
        self._ctx = ctx
        self._av = av
        self._t0 = time.monotonic()
        return self

    def _more_pending(self):
        """sock 是否还有立刻可读的字节 (非阻塞). 用于主动丢帧判定."""
        try:
            import select
            r, _, _ = select.select([self._sock], [], [], 0)
            return bool(r)
        except Exception:
            return False

    def read(self):
        f = self._file
        last_frame = None
        while True:
            try:
                head = f.read(8)
            except socket.timeout:
                break
            if not head or len(head) < 8:
                break
            pts_ms, n = struct.unpack(">II", head)
            data = f.read(n)
            if len(data) != n:
                break
            frames = self._ctx.decode(self._av.Packet(data))
            if frames:
                # 每解析出一帧就覆盖, 循环结束后 last_frame 即最新画面
                last_frame = frames[-1]
            # 主动丢帧: 只要 socket 还有立刻可读的数据(积压/发帧快于处理),
            # 就继续读更新的包, 丢弃旧帧, 只保留返回最新一帧.
            # 否则 socket 缓冲会一直堆旧帧, read() 永远返回 N 秒前的画面 → 端到端延迟递增到 4s+
            if not self._more_pending():
                break
        if last_frame is None:
            return False, None, 0.0
        img = last_frame.to_ndarray(format="bgr24")
        ts = (time.monotonic() - self._t0) * 1000.0
        return True, img, ts

    def stop(self):
        if getattr(self, "_ctx", None) is not None:
            try:
                self._ctx.close()
            except Exception:
                pass
            self._ctx = None
        if self._file is not None:
            try:
                self._file.close()
            except Exception:
                pass
            self._file = None
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None


def create_source(source_type, adb=None, video_path=None, camera_index=0):
    if source_type == "adb":
        return H264SocketSource(adb=adb)
    if source_type == "video":
        if video_path is None:
            raise ValueError("使用 video 源时需指定 --video 路径")
        return OpenCVSource(video_path)
    return OpenCVSource(camera_index)
