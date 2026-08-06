import json
import socket
import threading
import time


class KeypointServer:
    def __init__(self, port=5100):
        self._port = port
        self._sock = None
        self._client = None
        self._lock = threading.Lock()
        self._running = False
        self._on_command = None  # handler(dict) -> dict|None, 返回 ACK payload
        self._on_client_connected = None  # () -> None, 手机刚连上时触发
        self._last_heartbeat_ts = 0.0
        self._client_connected = False

    @property
    def client_connected(self):
        with self._lock:
            return self._client is not None

    @property
    def last_heartbeat_age_sec(self):
        return time.monotonic() - self._last_heartbeat_ts

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", self._port))
        self._sock.listen(1)
        self._sock.settimeout(0.5)
        self._running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def set_command_handler(self, handler):
        """注册命令回调: handler(dict) -> dict|None
        handler 返回值 (dict) 会被作为 ack payload 回传手机。
        若返回 None, 不回 ack (使用默认 ack)。"""
        self._on_command = handler

    def set_on_client_connected(self, handler):
        """注册“手机刚连上”回调 (无参)。用于在连上时下发配置等。"""
        self._on_client_connected = handler

    def _accept_loop(self):
        while self._running:
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            # 低延迟: 控制链路关 Nagle, 心跳/命令小包立刻到立刻回
            try:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            try:
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 16384)
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 16384)
            except OSError:
                pass
            with self._lock:
                self._client = conn
                self._client_connected = True
                self._last_heartbeat_ts = time.monotonic()
            cb = self._on_client_connected
            if cb is not None:
                try:
                    cb()
                except Exception:  # noqa: BLE001
                    pass
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        buf = b""
        try:
            while self._running:
                data = conn.recv(4096)
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        msg = json.loads(line.decode("utf-8"))
                        self._handle_msg(conn, msg)
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        pass
        except OSError:
            pass
        finally:
            with self._lock:
                if self._client is conn:
                    self._client = None
                    self._client_connected = False
            try:
                conn.close()
            except OSError:
                pass

    def _handle_msg(self, conn, msg):
        mtype = msg.get("type")
        req_id = msg.get("id")
        if mtype == "heartbeat":
            self._last_heartbeat_ts = time.monotonic()
            # 回一个轻量 ack
            self._send_to(conn, {"type": "ack", "id": req_id, "ok": True})
            return
        if mtype == "command":
            action = msg.get("action")
            ack_payload = {"ok": True, "action": action}
            if self._on_command:
                try:
                    extra = self._on_command(msg) or {}
                    ack_payload.update(extra)
                except Exception as e:  # noqa: BLE001
                    ack_payload = {"ok": False, "action": action, "error": str(e)}
            self._send_to(conn, {"type": "ack", "id": req_id, **ack_payload})

    def _send_to(self, conn, payload):
        try:
            conn.sendall((json.dumps(payload) + "\n").encode())
        except OSError:
            pass

    def push(self, payload):
        with self._lock:
            client = self._client
        if client is None:
            return
        try:
            client.sendall((json.dumps(payload) + "\n").encode())
        except OSError:
            pass

    def stop(self):
        self._running = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
