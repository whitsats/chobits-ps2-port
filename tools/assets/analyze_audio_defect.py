import numpy as np

with open("local/assets/video/A900_A900.mpg", "rb") as f:
    data = f.read(200000)

i = data.find(b"\x00\x00\x01\xbd")
length = int.from_bytes(data[i+4:i+6], "big")
p0 = data[i:i+6+length]
body = p0[6:]
payload = body[3 + body[2]:]
tag = payload.find(b"SSbd")
pcm = payload[tag+8:]
print("PCM length in P0:", len(pcm))

s16 = np.frombuffer(pcm[:len(pcm)//2*2], dtype=np.int16)
print("First 20 samples int16:", s16[:20].tolist())

jumps = np.where(np.abs(s16) > 2000)[0]
if len(jumps) > 0:
    j = jumps[0]
    print(f"First jump > 2000 at sample {j} (offset {j*2}):")
    print("  int16 values:", s16[max(0, j-4):j+8].tolist())
    print("  raw hex bytes:", pcm[max(0, j*2-8) : j*2+16].hex(" "))
# Analyze P1
i1 = data.find(b"\x00\x00\x01\xbd", i + 6 + length)
length1 = int.from_bytes(data[i1+4:i1+6], "big")
p1 = data[i1:i1+6+length1]
body1 = p1[6:]
payload1 = body1[3 + body1[2]:]
tag1 = payload1.find(b"\xa0\x00\x00", 0, 6)
pcm1 = payload1[tag1+3:] if tag1 >= 0 else payload1
print("\nPCM length in P1:", len(pcm1))

s16_1 = np.frombuffer(pcm1[:len(pcm1)//2*2], dtype=np.int16)
print("First 20 samples in P1 int16 (as Little-Endian):", s16_1[:20].tolist())

# What if pcm0 and pcm1 are concatenated directly?
concat = pcm + pcm1
s16_c = np.frombuffer(concat[:len(concat)//2*2], dtype=np.int16)
p0_sample_count = len(pcm) // 2
print(f"Across boundary (around sample {p0_sample_count}):")
print("  int16 values:", s16_c[p0_sample_count-5 : p0_sample_count+10].tolist())

