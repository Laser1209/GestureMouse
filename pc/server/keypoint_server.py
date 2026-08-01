import json
import socket
import threading


class KeypointServer:
    def __init__(self, port=5100):
        self._port = port
        self._sock = None
        self._client = None
        self._lock = threading.Lock()
        self._running = False

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", self._port))
        self._sock.listen(1)
        self._sock.settimeout(0.5)
        self._running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def _accept_loop(self):
        while self._running:
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with self._lock:
                self._client = conn
            self._serve(conn)

    def _serve(self, conn):
        try:
            while self._running:
                data = conn.recv(1024)
                if not data:
                    break
        except OSError:
            pass
        finally:
            with self._lock:
                if self._client is conn:
                    self._client = None
            try:
                conn.close()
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
