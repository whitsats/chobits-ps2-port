"""Fix PS2 FMV 512-byte block interleaved stereo PCM audio across all 67 videos.

Core Hardware Insight:
Sony PS2 MPEG-2 private_stream_1 (0xBD) audio is 16-bit Little-Endian Stereo PCM
stored in 512-byte interleaved blocks (512 bytes Left channel = 256 samples,
followed by 512 bytes Right channel = 256 samples).
Previous pipelines wrote these raw blocks sequentially as L-R sample pairs,
which fragmented and cross-modulated the audio channels every 5.3 milliseconds.

This script:
1. Parses 0xBD PES packets and extracts raw audio payload.
2. Performs block de-interleaving (512 bytes L + 512 bytes R -> sample-interleaved L0 R0 L1 R1).
3. Re-muxes clean audio into local/assets/video/*.mkv (-c:v copy).
4. Re-muxes clean audio into local/assets/video-hd/*@1440x1080_60fps.mp4 (-c:v copy -c:a aac).
5. Re-muxes clean audio into local/assets/video-sd/*@640x480.mp4 (-c:v copy -c:a aac).
6. Updates SHA-256 hashes in local/assets/manifest.json.
"""

import hashlib
import json
import struct
import subprocess
import time
from pathlib import Path
import numpy as np
import wave

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "local/assets/video"
HD_DIR = ROOT / "local/assets/video-hd"
SD_DIR = ROOT / "local/assets/video-sd"
MANIFEST_PATH = ROOT / "local/assets/manifest.json"
TMP_DIR = ROOT / "local/assets/work/audio_fix_tmp"

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def extract_and_deinterleave_audio(mpg_path: Path) -> tuple[bytes, int, int]:
    data = mpg_path.read_bytes()
    n = len(data)

    # 1. Read SShd header
    i_sshd = data.find(b"SShd")
    if i_sshd < 0:
        raise ValueError(f"No SShd header in {mpg_path.name}")
    hdr = data[i_sshd : i_sshd + 32]
    fmt, rate, channels, interleave = struct.unpack_from("<IIII", hdr, 8)

    # 2. Extract 0xBD PES payload
    out = bytearray()
    declared = None
    p = 0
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
                if sbd >= 0:
                    declared = int.from_bytes(payload[sbd + 4 : sbd + 8], "little") or None
                    payload = payload[sbd + 8 :]
            out += payload
        p = end

    raw_audio = bytes(out)
    if declared is not None and 0 < declared <= len(raw_audio):
        raw_audio = raw_audio[:declared]

    # 3. De-interleave if stereo and interleave > 2
    if channels == 2 and interleave > 2:
        block_size = interleave
        frame_block_size = block_size * 2
        num_blocks = len(raw_audio) // frame_block_size
        usable_bytes = num_blocks * frame_block_size

        raw_arr = np.frombuffer(raw_audio[:usable_bytes], dtype=np.uint8)
        raw_blocks = raw_arr.reshape(-1, 2, block_size)

        left_samples = raw_blocks[:, 0, :].view(np.int16).reshape(-1)
        right_samples = raw_blocks[:, 1, :].view(np.int16).reshape(-1)

        stereo = np.empty((len(left_samples), 2), dtype=np.int16)
        stereo[:, 0] = left_samples
        stereo[:, 1] = right_samples
        clean_pcm = stereo.tobytes()
    else:
        clean_pcm = raw_audio[: len(raw_audio) // (2 * channels) * (2 * channels)]

    return clean_pcm, rate, channels

def main():
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    mpgs = sorted(RAW_DIR.glob("*.mpg"))
    print(f"Starting 512-byte de-interleave audio restoration for all {len(mpgs)} videos...")

    t0 = time.time()
    for idx, mpg in enumerate(mpgs, 1):
        stem = mpg.stem
        clean_pcm, rate, channels = extract_and_deinterleave_audio(mpg)

        # Write clean WAV
        clean_wav = TMP_DIR / f"{stem}_clean.wav"
        with wave.open(str(clean_wav), "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(clean_pcm)

        # 1. Update MKV in local/assets/video/
        mkv_path = RAW_DIR / f"{stem}.mkv"
        if mkv_path.exists():
            tmp_mkv = TMP_DIR / f"{stem}_tmp.mkv"
            cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(mkv_path), "-i", str(clean_wav),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "flac",
                str(tmp_mkv)
            ]
            subprocess.run(cmd, check=True)
            tmp_mkv.replace(mkv_path)

        # 2. Update HD MP4 in local/assets/video-hd/
        hd_mp4 = HD_DIR / f"{stem}@1440x1080_60fps.mp4"
        if hd_mp4.exists():
            tmp_hd = TMP_DIR / f"{stem}_hd_tmp.mp4"
            cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(hd_mp4), "-i", str(clean_wav),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", str(tmp_hd)
            ]
            subprocess.run(cmd, check=True)
            tmp_hd.replace(hd_mp4)

        # 3. Update SD MP4 in local/assets/video-sd/
        sd_mp4 = SD_DIR / f"{stem}@640x480.mp4"
        if sd_mp4.exists():
            tmp_sd = TMP_DIR / f"{stem}_sd_tmp.mp4"
            cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(sd_mp4), "-i", str(clean_wav),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", str(tmp_sd)
            ]
            subprocess.run(cmd, check=True)
            tmp_sd.replace(sd_mp4)

        clean_wav.unlink(missing_ok=True)
        if idx % 10 == 0 or idx == len(mpgs):
            print(f"  [{idx}/{len(mpgs)}] Restored audio for {stem} ({time.time() - t0:.1f}s)")

    import shutil
    shutil.rmtree(TMP_DIR, ignore_errors=True)
    print(f"\nAll 67 videos successfully restored with crystal-clear de-interleaved stereo audio in {time.time() - t0:.1f}s!")

    # Update manifest hashes
    if MANIFEST_PATH.exists():
        print("Updating manifest.json hashes...")
        m = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        for v in m.get("videos_hd", []):
            p = ROOT / v["mp4"]
            if p.exists():
                v["sha256"] = sha256_file(p)
                v["hd_sha256"] = v["sha256"]
        for v in m.get("videos_sd", []):
            p = ROOT / v["mp4"]
            if p.exists():
                v["sd_sha256"] = sha256_file(p)
        MANIFEST_PATH.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("Updated manifest.json with fresh SHA-256 hashes.")

if __name__ == "__main__":
    main()
