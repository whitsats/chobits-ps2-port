import numpy as np

with open("local/assets/video/A900_A900.mpg", "rb") as f:
    data = f.read()

out = bytearray()
p = 0
n = len(data)
pkt_idx = 0
pkt_info = []

while True:
    i = data.find(b"\x00\x00\x01\xbd", p)
    if i < 0 or i + 6 > n:
        break
    length = int.from_bytes(data[i + 4 : i + 6], "big")
    end = i + 6 + length
    body = data[i + 6 : end]
    if len(body) >= 16:
        payload = body[3 + body[2] :]
        tag = payload.find(b"\xa0\x00\x00", 0, 6)
        if tag >= 0:
            payload = payload[tag + 3 :]
        else:
            print(f"Packet {pkt_idx} has NO \\xa0\\x00\\x00 tag! First 10 bytes: {payload[:10].hex(' ')}")
        if payload[:4] == b"SShd":
            sbd = payload.find(b"SSbd")
            payload = payload[sbd + 8 :]
        out += payload
        pkt_info.append((pkt_idx, len(payload), len(out)))
        pkt_idx += 1
    p = end

print(f"Total packets extracted: {pkt_idx}, Total bytes: {len(out)}")

# Check audio samples
audio = bytes(out[: len(out) // 4 * 4])
s16 = np.frombuffer(audio, dtype=np.int16)
print(f"Total samples: {len(s16)}")
print(f"Max abs sample: {np.max(np.abs(s16))}")
print(f"Mean abs sample: {np.mean(np.abs(s16)):.2f}")

# Check diffs between adjacent samples to detect byte parity loss
diffs = np.abs(np.diff(s16[::2])) # Left channel diffs
big_jumps = np.where(diffs > 15000)[0]
print(f"Number of jumps > 15000: {len(big_jumps)}")
if len(big_jumps) > 0:
    for j in big_jumps[:10]:
        print(f"  Jump at sample {j} (time {j/48000:.3f}s): val={s16[j*2]}, next={s16[j*2+2]}, diff={diffs[j]}")
