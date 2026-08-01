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
        self._ctx = ctx
        self._av = av
        self._t0 = time.monotonic()
        return self

    def read(self):
        f = self._file
        while True:
            try:
                head = f.read(8)
            except socket.timeout:
                return False, None, 0.0
            if not head or len(head) < 8:
                return False, None, 0.0
            pts_ms, n = struct.unpack(">II", head)
            data = f.read(n)
            if len(data) != n:
                return False, None, 0.0
            frames = self._ctx.decode(self._av.Packet(data))
            if not frames:
                continue
            frame = frames[0]
            img = frame.to_ndarray(format="bgr24")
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
