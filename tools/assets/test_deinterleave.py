import numpy as np
from faster_whisper import WhisperModel
import wave

# Read raw PCM from our previously extracted A900
with open("local/assets/video/A900_A900.mpg", "rb") as f:
    data = f.read()

out = bytearray()
p = 0
n = len(data)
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
        if payload[:4] == b"SShd":
            sbd = payload.find(b"SSbd")
            payload = payload[sbd + 8 :]
        out += payload
    p = end

raw_bytes = bytes(out[: 17297408])
print(f"Extracted raw bytes: {len(raw_bytes)}")

# Test 1: De-interleave with block size 512
block_size = 512
frame_size = block_size * 2 # 1024 bytes (512 L + 512 R)
num_blocks = len(raw_bytes) // frame_size
deint = bytearray(num_blocks * frame_size)

raw_arr = np.frombuffer(raw_bytes[: num_blocks * frame_size], dtype=np.uint8)
raw_blocks = raw_arr.reshape(-1, 2, block_size) # (num_blocks, 2, 512)

# Left samples: raw_blocks[:, 0, :] -> view as int16
# Right samples: raw_blocks[:, 1, :] -> view as int16
left_samples = raw_blocks[:, 0, :].view(np.int16).reshape(-1)
right_samples = raw_blocks[:, 1, :].view(np.int16).reshape(-1)

stereo = np.empty((len(left_samples), 2), dtype=np.int16)
stereo[:, 0] = left_samples
stereo[:, 1] = right_samples

# Save 15s to 30s as WAV
out_wav = "local/assets/test_deinterleaved.wav"
sr = 48000
start_sample = 12 * sr
end_sample = 28 * sr

with wave.open(out_wav, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(sr)
    w.writeframes(stereo[start_sample:end_sample].tobytes())

print(f"Saved {out_wav}, transcribing with Whisper...")
model = WhisperModel(r"D:\MyModels\faster-whisper-medium", device="cpu", compute_type="int8", cpu_threads=4)
segments, info = model.transcribe(out_wav, language="ja")
print(f"Language: {info.language}")
for s in segments:
    print(f"  {s.start:.2f}-{s.end:.2f}: {s.text}")
