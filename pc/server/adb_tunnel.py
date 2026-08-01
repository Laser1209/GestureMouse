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

    def _run(self, *args):
        cmd = [self.adb]
        if self.serial:
            cmd += ["-s", self.serial]
        cmd += list(args)
        return subprocess.run(cmd, capture_output=True, text=True)

    def forward(self, local, remote):
        return self._run("forward", f"tcp:{local}", f"tcp:{remote}")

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

    def cleanup(self):
        self._run("forward", "--remove-all")
        self._run("reverse", "--remove-all")
