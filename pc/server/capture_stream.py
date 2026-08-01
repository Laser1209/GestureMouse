import struct
import socket
import sys

sys.path.insert(0, "pc/server")
from adb_tunnel import AdbTunnel
from video_decoder import H264SocketSource

src = H264SocketSource(adb=AdbTunnel())
src.start()
info = src.info
print("info:", info, flush=True)

f = src._file
config = None
n_packets = 0
sizes = []
first_frames = []
for i in range(12):
    pts = struct.unpack(">I", f.read(4))[0]
    n = struct.unpack(">I", f.read(4))[0]
    data = f.read(n)
    n_packets += 1
    sizes.append(n)
    if i < 3:
        first_frames.append(data)

print("packets read:", n_packets, "sizes:", sizes)

def analyze(tag, data):
    print(f"--- {tag} len={len(data)}")
    print("head32:", data[:32].hex(" "))
    start = 0
    nal_types = []
    i = 0
    while i < len(data):
        if data[i:i+4] == b"\x00\x00\x00\x01":
            i += 4
            nt = (data[i] >> 1) & 0x1F if i < len(data) else -1
            nal_types.append(nt)
        elif data[i:i+3] == b"\x00\x00\x01":
            i += 3
            nt = (data[i] >> 1) & 0x1F if i < len(data) else -1
            nal_types.append(nt)
        else:
            i += 1
    print("NAL types:", nal_types)

src.stop()
