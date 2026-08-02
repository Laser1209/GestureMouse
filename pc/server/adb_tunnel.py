import subprocess
import shutil
import os


def find_adb():
    candidates = [
        os.path.join(
            os.environ.get("LOCALAPPDATA", ""),
            "Android",
            "Sdk",
            "platform-tools",
            "adb.exe",
        ),
        os.path.join(
            os.environ.get("ANDROID_HOME", ""), "platform-tools", "adb.exe"
        ),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return shutil.which("adb")


class AdbTunnel:
    def __init__(self, serial=None):
        self.adb = find_adb()
        self.serial = serial
        if self.adb is None:
            raise RuntimeError("未找到 adb，请安装 Android SDK Platform-Tools")

    def _run(self, *args, timeout=10):
        cmd = [self.adb]
        if self.serial:
            cmd += ["-s", self.serial]
        cmd += list(args)
        try:
            return subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            return type("_R", (), {"stdout": "", "returncode": 124})()

    def forward(self, local, remote):
        return self._run("forward", f"tcp:{local}", f"tcp:{remote}")

    def forward_localabstract(self, local, name):
        return self._run("forward", f"tcp:{local}", f"localabstract:{name}")

    def reverse(self, remote, local):
        return self._run("reverse", f"tcp:{remote}", f"tcp:{local}")

    def devices(self):
        out = self._run("devices")
        lines = out.stdout.splitlines()
        return [
            line.split("\t")[0]
            for line in lines[1:]
            if line.strip() and "device" in line.split("\t")[-1]
        ]

    def wait_for_device(self, timeout_sec=None, interval_sec=2):
        """阻塞等待 USB 设备出现; 找到后返回 serial。

        timeout_sec=None => 无限等待。每 interval_sec 检查一次。
        """
        import time
        t0 = time.monotonic()
        last_count = None
        while True:
            try:
                devs = self.devices()
            except Exception:
                devs = []
            if devs:
                return devs[0]
            if timeout_sec is not None and time.monotonic() - t0 > timeout_sec:
                return None
            if last_count != len(devs):
                last_count = len(devs)
            time.sleep(interval_sec)

    def ensure_reverse(self, port_map):
        """执行一组 adb reverse 命令并检查成功, 返回成功数。
        port_map: list of (remote_port, local_port)
        """
        ok = 0
        for r, l in port_map:
            result = self._run("reverse", f"tcp:{r}", f"tcp:{l}")
            if result.returncode == 0:
                ok += 1
        return ok

    def cleanup(self):
        self._run("forward", "--remove-all")
        self._run("reverse", "--remove-all")
