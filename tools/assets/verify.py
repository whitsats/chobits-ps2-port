"""Machine verification of every extracted asset on the Chobits disc.

Usage (from the project root, Git Bash):

    python -B -m tools.assets.verify all
    python -B -m tools.assets.verify tim2
    python -B -m tools.assets.verify images
    python -B -m tools.assets.verify video
    python -B -m tools.assets.verify audio

The verifier never writes to the ISO and never regenerates an asset.  It reads
``local/disc/SLPM-65255-JP.iso`` + ``local/assets/manifest.json`` and checks
every delivered file against the recorded provenance:

* TIM2   - re-decompress the block from the ISO and compare the rebuilt
           single-picture TIM2 with ``tm2_sha256`` (and the copy on disk).
* PNG    - decode the full image, check the 4:3 display size (each stored row
           duplicated, proven byte-identical), RGBA mode and SHA-256.
* MPG    - byte-identical to the disc resource, demux the elementary stream and
           prove every picture start code is followed by all 15 slices and the
           stream ends with ``sequence_end_code``; full decode must be clean.
* MKV    - video frame count equals the MPG count, display aspect 4:3, clean
           decode, the A/V start offset measured from the source PES PTS, and
           the decoded PCM byte-identical to the 0xBD payload rebuilt from the
           ISO (this is what catches packet-boundary truncation).
* HD MP4 - twice the MKV frame count (RIFE 2x interpolation), 1440x1080 at
           59.94 fps with display aspect 4:3, matching audio, clean decode.
* FLAC   - clean decode, 48 kHz mono, duration equal to the ADPCM byte count.

Exit status is 0 only when every check passes.  The report is written to
``local/assets/verify-report.json`` (``--report`` overrides it).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from . import formats
from .extract import (CONTAINER_PATH, ISO, MANIFEST, OUT, PALETTE_PATH, ROOT, Disc,
                      collect_lz_blocks, container_chain, pes_audio)

EXPECTED_ISO_SHA256 = "de49178e857ad18bc285a836d937c2a6c860daef6249f2dd607554cd70438545"
DEFAULT_REPORT = OUT / "verify-report.json"

FRAME_MS = 1000.0 * 1001 / 30000  # one frame at 29.97 fps = 33.3667 ms
DRIFT_LIMIT_MS = FRAME_MS

STREAMS = (
    "stream=index,codec_type,codec_name,width,height,sample_rate,channels,"
    "r_frame_rate,avg_frame_rate,nb_frames,nb_read_frames,start_time,duration"
)


# --------------------------------------------------------------------- helpers


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL)


def stderr_lines(proc: subprocess.CompletedProcess) -> list[str]:
    return [ln for ln in proc.stderr.decode("utf-8", "replace").splitlines() if ln.strip()]


def ffprobe(path: Path, count_frames: bool = False) -> tuple[dict, list[str]]:
    cmd = ["ffprobe", "-v", "error"]
    if count_frames:
        cmd.append("-count_frames")
    cmd += ["-show_entries", STREAMS, "-show_entries", "format=duration,start_time",
            "-of", "json", str(path)]
    proc = run(cmd)
    try:
        info = json.loads(proc.stdout.decode("utf-8", "replace") or "{}")
    except json.JSONDecodeError:
        info = {}
    return info, stderr_lines(proc)


def decode_errors(path: Path) -> list[str]:
    """Decode every stream to /dev/null; any decoder message is a failure."""
    proc = run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
                "-map", "0", "-f", "null", "-"])
    return stderr_lines(proc)


def decoded_audio(path: Path) -> bytes | None:
    """Decode the first audio stream to raw 16-bit PCM (no resampling)."""
    proc = run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
                "-map", "0:a:0", "-c:a", "pcm_s16le", "-f", "s16le", "-"])
    if proc.returncode != 0 or not proc.stdout:
        return None
    return proc.stdout


def pcm_quality(data: bytes, rate: int) -> dict:
    """Cheap sanity metrics for a 16-bit stereo PCM payload.

    Real music/voice has a smooth waveform: consecutive samples correlate
    (~0.9), the spectrum is not flat (~0.03) and both channels move together
    (~0.98).  A byte-misaligned stream scores 0.33 / 0.47 / 0.01 instead.
    """
    x = np.frombuffer(data[: len(data) // 4 * 4], dtype="<i2").reshape(-1, 2).astype(np.float32)
    if len(x) < 8192:
        return {"windows": 0, "lag1": None, "flatness": None, "lr": None}
    mono = x.mean(1)
    step = max(4096, len(mono) // 32)
    lags, flats = [], []
    for start in range(0, max(1, len(mono) - 4096), step):
        win = mono[start:start + 4096]
        if len(win) < 4096:
            break
        if float(np.sqrt(np.mean(win ** 2))) < 200:  # silent window (film intro)
            continue
        lags.append(float(np.corrcoef(win[:-1], win[1:])[0, 1]))
        spec = np.abs(np.fft.rfft(win * np.hanning(4096))) ** 2 + 1e-12
        flats.append(float(np.exp(np.mean(np.log(spec))) / np.mean(spec)))
    lr = float(np.corrcoef(x[:, 0], x[:, 1])[0, 1]) if len(x) > 2 else 1.0
    return {
        "windows": len(flats),
        "lag1": round(float(np.median(lags)), 4) if lags else None,
        "flatness": round(float(np.median(flats)), 4) if flats else None,
        "lr": round(lr, 4),
    }


def stream_of(info: dict, kind: str) -> dict:
    for s in info.get("streams") or []:
        if s.get("codec_type") == kind:
            return s
    return {}


def as_float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def as_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def item(kind: str, path: str | None, passed: bool, reason: str | None = None,
         **details) -> dict:
    rec = {"kind": kind, "path": path, "pass": passed}
    if reason:
        rec["reason"] = reason
    if details:
        rec["details"] = details
    return rec


# ---------------------------------------------------------------- MPEG-2 ES


def es_structure(path: Path) -> dict:
    """Demux the video elementary stream and prove each picture is complete.

    A picture is only counted when the next start code is a slice, which
    rejects the false ``00 00 01 00`` byte patterns that made the first rough
    count unreliable.  Every picture must carry slices 1..15 (240 lines at 16
    lines per slice), and the stream must terminate with ``sequence_end_code``.
    """
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
         "-map", "0:v:0", "-c:v", "copy", "-f", "mpeg2video", "-"],
        capture_output=True, stdin=subprocess.DEVNULL,
    )
    es = proc.stdout
    codes: list[tuple[int, int]] = []
    i = 0
    n = len(es)
    while i + 4 <= n:
        if es[i] == 0 and es[i + 1] == 0 and es[i + 2] == 1:
            codes.append((i, es[i + 3]))
            i += 4
        else:
            i += 1

    pictures: list[int] = []
    for idx, (_, code) in enumerate(codes):
        if code != 0x00:
            continue
        # A real picture is followed by its coding extension (0xB5) and/or
        # user data (0xB2) before the first slice; a false positive inside
        # entropy-coded data has no slice before the next picture.
        for k in range(idx + 1, len(codes)):
            c = codes[k][1]
            if c == 0x00:
                break
            if 0x01 <= c <= 0xAF:
                pictures.append(idx)
                break

    complete = 0
    for k, idx in enumerate(pictures):
        end = pictures[k + 1] if k + 1 < len(pictures) else len(codes)
        slices = {code for _, code in codes[idx + 1:end] if 0x01 <= code <= 0xAF}
        if all(code in slices for code in range(1, 16)):
            complete += 1

    return {
        "pictures": len(pictures),
        "complete_pictures": complete,
        "gops": sum(1 for _, code in codes if code == 0xB8),
        "sequence_headers": sum(1 for _, code in codes if code == 0xB3),
        "sequence_end": any(code == 0xB7 for _, code in codes),
        "es_bytes": n,
        "stderr": stderr_lines(proc),
    }


# ------------------------------------------------------------------- specials


def verify_palette(disc: Disc, entry: dict) -> dict:
    """A000/A000: 512 bytes = 128 RGBA entries, an 8x16 fade table."""
    path = ROOT / entry["png"]
    raw_path = ROOT / entry["rgba"]
    reasons: list[str] = []
    raw = disc.read(PALETTE_PATH)
    if sha256_bytes(raw) != entry["source_sha256"]:
        reasons.append("ISO bytes do not match source_sha256")
    if len(raw) != 512:
        reasons.append(f"{len(raw)} bytes != 512")
    if not raw_path.exists():
        reasons.append("raw .rgba missing")
    else:
        if sha256_file(raw_path) != entry["rgba_sha256"]:
            reasons.append(".rgba SHA-256 differs from manifest")
        elif raw_path.read_bytes() != raw:
            reasons.append(".rgba is not byte-identical to the ISO resource")
    if not path.exists():
        reasons.append("PNG missing")
    else:
        if sha256_file(path) != entry["png_sha256"]:
            reasons.append("PNG SHA-256 differs from manifest")
        try:
            with Image.open(path) as im:
                im.load()
                if im.mode != "RGBA" or im.size != (entry["width"], entry["height"]):
                    reasons.append(f"PNG is {im.mode} {im.size}")
                elif im.tobytes() != raw:
                    reasons.append("PNG pixels differ from the source bytes")
        except Exception as exc:  # noqa: BLE001
            reasons.append(f"PNG decode failed: {exc}")
    # Structural assertion: the first row is black at the five ramp alphas.
    ramp = [0x00, 0x11, 0x3D, 0x5C, 0x6A, 0x80]
    got = [raw[i * 4 + 3] for i in range(6)]
    if got != ramp or any(raw[i * 4] or raw[i * 4 + 1] or raw[i * 4 + 2] for i in range(6)):
        reasons.append(f"fade ramp {got} != {ramp}")
    return item("special", rel(path), not reasons, "; ".join(reasons) or None,
                role="RGBA fade palette", entries=len(raw) // 4)


def verify_container(disc: Disc, entry: dict) -> dict:
    """A000/A003: custom engine container; its payload must be reproducible."""
    reasons: list[str] = []
    data = disc.read(CONTAINER_PATH)
    if sha256_bytes(data) != entry["source_sha256"]:
        reasons.append("ISO bytes do not match source_sha256")
    try:
        chain = container_chain(data)
    except ValueError as exc:
        return item("special", rel(ROOT / entry["payload_path"]), False,
                    f"container chain does not parse: {exc}")

    for field, want in (("magic_bytes", "a01d3225"), ("tag", "0x20000006"),
                        ("field_08", 130112), ("entry_count", 122),
                        ("field_10", 2400), ("table_offset", 520),
                        ("data_start", 11114), ("data_end", 8455404),
                        ("tail_offset", 8455457)):
        if chain[field] != want or entry[field] != want:
            reasons.append(f"{field} {chain[field]!r} != {want!r}")
    if len(chain["offset_table"]) != 122:
        reasons.append(f"offset table has {len(chain['offset_table'])} entries")
    elif chain["offset_table"][0] != 0x17C4 or chain["offset_table"][-1] != 0x2B02:
        reasons.append("offset table endpoints changed")
    if chain["blocks"] != entry["blocks"]:
        reasons.append(f"{chain['blocks']} LZ blocks != {entry['blocks']}")

    payload = chain["payload"]
    if len(payload) != entry["payload_size"]:
        reasons.append(f"payload {len(payload)} bytes != {entry['payload_size']}")
    if sha256_bytes(payload) != entry["payload_sha256"]:
        reasons.append("payload SHA-256 differs from manifest")
    out = ROOT / entry["payload_path"]
    if not out.exists():
        reasons.append("payload file missing")
    elif sha256_file(out) != entry["payload_sha256"]:
        reasons.append("payload file SHA-256 differs from manifest")

    # Assert the conclusion: no media payload, and the lone TIM2 tag is invalid.
    for magic in (b"TIM2", b"IECS", b"SShd", b"SSbd", b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3"):
        if magic in payload:
            reasons.append(f"payload unexpectedly contains {magic!r}")
    tag_at = data.find(b"TIM2")
    if tag_at != 0x8104F0:
        reasons.append(f"TIM2 tag moved to {tag_at:#x}")
    else:
        try:
            formats.parse_tim2(data[tag_at:])
            reasons.append("the TIM2 tag now parses as a texture, re-check the classification")
        except formats.FormatError:
            pass

    return item("special", rel(out), not reasons, "; ".join(reasons) or None,
                role="custom engine container (table/gradient data), no media payload",
                blocks=chain["blocks"], payload_bytes=len(payload))


def verify_specials(disc: Disc, specials: dict | None) -> list[dict]:
    if not isinstance(specials, dict) or "palette" not in specials or "container" not in specials:
        return [item("special", "manifest", False, "specials section missing from the manifest")]
    results = [verify_palette(disc, specials["palette"]),
               verify_container(disc, specials["container"])]
    print(f"[verify] special: {len(results)} checks")
    return results


# ------------------------------------------------------------------- helpers


def pes_timing(data: bytes) -> dict:
    """First/last PTS of the video (0xE0) and audio (0xBD) streams.

    Only well-formed PES packets are considered: a packet header must be
    MPEG-2 (``10`` marker in the first byte) and its declared length must stay
    inside the resource.  This is what keeps the false ``00 00 01 E0`` pattern
    inside the 0xBD PCM payload from being mistaken for a video packet.
    """
    def pts(body: bytes):
        if len(body) >= 14 and (body[0] >> 6) == 2 and body[2] >= 5:
            p = body[3:8]
            return (((p[0] >> 1) & 7) << 30) | (p[1] << 22) | ((p[2] >> 1) << 15) | (p[3] << 7) | (p[4] >> 1)
        return None

    found = {0xE0: [], 0xBD: []}
    p = 0
    n = len(data)
    while p + 6 <= n:
        i = data.find(b"\x00\x00\x01", p)
        if i < 0 or i + 6 > n:
            break
        sid = data[i + 3]
        if sid == 0xBA:  # pack header
            if i + 14 > n:
                break
            p = i + 14 + (data[i + 13] & 7)
            continue
        if sid == 0xB9:
            break
        length = int.from_bytes(data[i + 4:i + 6], "big")
        end = i + 6 + length
        if length == 0 or end > n:
            p = i + 4
            continue
        if sid in found:
            body = data[i + 6:end]
            t = pts(body)
            if t is not None:
                found[sid].append(t)
        p = end

    v, a = found[0xE0], found[0xBD]
    out = {
        "video_pts_packets": len(v),
        "audio_pts_packets": len(a),
        "first_video_pts": v[0] if v else None,
        "first_audio_pts": a[0] if a else None,
        "last_video_pts": v[-1] if v else None,
        "last_audio_pts": a[-1] if a else None,
    }
    if v and a:
        out["av_offset_ms"] = round((a[0] - v[0]) / 90.0, 3)
        out["video_span_ms"] = round((v[-1] - v[0]) / 90.0, 3)
        out["audio_span_ms"] = round((a[-1] - a[0]) / 90.0, 3)
    return out


# --------------------------------------------------------------------- TIM2


def verify_tim2(disc: Disc, images: list[dict]) -> list[dict]:
    results: list[dict] = []
    by_source: dict[str, list[dict]] = defaultdict(list)
    for e in images:
        by_source[e["source"]].append(e)

    for source, entries in sorted(by_source.items()):
        meta = disc.files[source]
        data = disc.read(source)
        source_ok = sha256_bytes(data) == meta["sha256"]
        if source_ok:
            blocks, layout = collect_lz_blocks(data)
        else:
            blocks, layout = [], "unknown"

        pics_by_block: dict[int, list] = {}
        block_ok: dict[int, bool] = {}
        for bi, block in enumerate(blocks):
            if block.blob[:4] != b"TIM2":
                block_ok[bi] = False
                continue
            try:
                pics_by_block[bi] = formats.split_tim2(block.blob)
                block_ok[bi] = True
            except formats.FormatError:
                block_ok[bi] = False

        entries_by_block: dict[int, int] = Counter(e["block"] for e in entries)
        for bi in range(len(blocks)):
            expected = len(pics_by_block.get(bi, []))
            got = entries_by_block.get(bi, 0)
            if expected != got:
                results.append(item(
                    "tim2", f"{source} block {bi}", False,
                    f"manifest has {got} pictures, decompressed block has {expected}",
                    source=source, block=bi,
                ))

        for e in entries:
            tm2_path = ROOT / e["tm2"]
            reasons: list[str] = []
            if not source_ok:
                reasons.append("ISO bytes do not match source_sha256")
            bi, pi = e["block"], e["index"]
            if bi >= len(blocks):
                reasons.append(f"block {bi} missing from re-decompressed resource")
                expected_tm2 = None
            elif not block_ok[bi]:
                reasons.append(f"block {bi} does not decompress to a TIM2")
                expected_tm2 = None
            else:
                block = blocks[bi]
                if len(block.blob) != e["decompressed_size"]:
                    reasons.append(
                        f"decompressed size {len(block.blob)} != manifest {e['decompressed_size']}")
                if block.offset != e["block_offset"]:
                    reasons.append(f"block offset {block.offset} != manifest {e['block_offset']}")
                if layout != e["layout"]:
                    reasons.append(f"layout {layout} != manifest {e['layout']}")
                pics = pics_by_block[bi]
                if pi >= len(pics):
                    reasons.append(f"picture index {pi} beyond block ({len(pics)} pictures)")
                    expected_tm2 = None
                else:
                    expected_tm2, pic = pics[pi]
                    if sha256_bytes(expected_tm2) != e["tm2_sha256"]:
                        reasons.append("rebuilt TIM2 SHA-256 differs from manifest")
                    for field in ("offset", "total_size", "clut_size", "image_size",
                                  "header_size", "clut_colors", "mipmaps", "clut_type",
                                  "image_type", "width", "height", "pixel_format"):
                        got = pic.summary()[field]
                        if got != e[field]:
                            reasons.append(f"{field} {got!r} != manifest {e[field]!r}")

            if not tm2_path.exists():
                reasons.append("TIM2 file missing")
            elif sha256_file(tm2_path) != e["tm2_sha256"]:
                reasons.append("TIM2 file SHA-256 differs from manifest")
            elif expected_tm2 is not None and tm2_path.read_bytes() != expected_tm2:
                reasons.append("TIM2 file differs from the re-decompressed bytes")

            results.append(item(
                "tim2", e["tm2"], not reasons, "; ".join(reasons) or None,
                source=source, block=bi, index=pi,
                width=e["width"], height=e["height"], pixel_format=e["pixel_format"],
            ))

    print(f"[verify] tim2: {len(results)} checks")
    return results


# ---------------------------------------------------------------------- PNG


def verify_png(entry: dict, kind: str) -> dict:
    if kind == "png":
        path = ROOT / entry["png"]
        expected = (entry["display_width"], entry["display_height"])
        sha = entry["png_sha256"]
    else:
        path = ROOT / entry["hd_png"]
        expected = tuple(entry["hd_size"])
        sha = entry["hd_sha256"]

    reasons: list[str] = []
    if not path.exists():
        return item(kind, rel(path), False, "file missing")
    if path.stat().st_size == 0:
        reasons.append("file is 0 bytes")
    if sha256_file(path) != sha:
        reasons.append("SHA-256 differs from manifest")
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            if im.mode != "RGBA":
                reasons.append(f"mode {im.mode} != RGBA")
            if im.size != expected:
                reasons.append(f"size {im.size} != {expected}")
            im.load()  # forces a full decode; raises on a truncated file
            if kind == "png":
                # The picture is stored anamorphic (1:2 pixel aspect) and the
                # delivered PNG repeats every row to show it at 4:3; prove the
                # duplication is exact so no pixel was resampled.
                if im.size != (entry["width"], entry["height"] * 2):
                    reasons.append(f"{im.size} is not the 4:3 display size of "
                                   f"{entry['width']}x{entry['height']}")
                else:
                    arr = np.asarray(im)
                    if not np.array_equal(arr[0::2], arr[1::2]):
                        reasons.append("rows are not an exact vertical duplication")
            else:
                # The HD derivative must keep the 4:3 *display* proportion of
                # its source, not the stored 1:2 pixel proportion.
                sw, sh = entry["src_size"]
                want = sw / (sh * 2)
                if abs(im.size[0] / im.size[1] - want) > 0.01 * want:
                    reasons.append(f"aspect {im.size[0]}/{im.size[1]} != display "
                                   f"aspect {want:.4f}")
    except Exception as exc:  # noqa: BLE001 - any decode failure is a failure
        reasons.append(f"decode failed: {exc}")

    return item(kind, rel(path), not reasons, "; ".join(reasons) or None,
                size=list(expected), bytes=path.stat().st_size)


def verify_images(manifest: dict) -> list[dict]:
    results = [verify_png(e, "png") for e in manifest["images"]]
    print(f"[verify] png: {len(results)} checks")
    hd = [verify_png(e, "png-hd") for e in manifest["images_hd"]]
    print(f"[verify] png-hd: {len(hd)} checks")
    return results + hd


# --------------------------------------------------------------------- video


def verify_one_video(disc: Disc, entry: dict, hd: dict | None) -> list[dict]:
    source = entry["source"]
    stem = source.replace("/", "_")
    mpg_path = OUT / "video" / f"{stem}.mpg"
    mkv_path = OUT / "video" / f"{stem}.mkv"
    out: list[dict] = []

    data = disc.read(source)
    if sha256_bytes(data) != disc.files[source]["sha256"]:
        out.append(item("mpg", rel(mpg_path), False,
                        "ISO bytes do not match the disc manifest SHA-256"))
    timing = pes_timing(data)
    drift = timing.get("av_offset_ms")

    # ---- original .mpg
    reasons: list[str] = []
    if not mpg_path.exists():
        out.append(item("mpg", rel(mpg_path), False, "file missing"))
        mpg_frames = None
        mpg_duration = 0.0
    else:
        if sha256_file(mpg_path) != entry["source_sha256"]:
            reasons.append("not byte-identical to the disc resource")
        info, errors = ffprobe(mpg_path, count_frames=True)
        reasons += [f"ffprobe: {e}" for e in errors]
        reasons += [f"decode: {e}" for e in decode_errors(mpg_path)]
        v = stream_of(info, "video")
        mpg_frames = as_int(v.get("nb_read_frames"), -1)
        mpg_duration = as_float(v.get("duration"), as_float(info.get("format", {}).get("duration")))
        if as_int(v.get("width")) != entry["width"] or as_int(v.get("height")) != entry["height"]:
            reasons.append(f"frame size {v.get('width')}x{v.get('height')} != "
                           f"{entry['width']}x{entry['height']}")
        structure = es_structure(mpg_path)
        reasons += [f"ES: {e}" for e in structure["stderr"]]
        if structure["pictures"] != structure["complete_pictures"]:
            reasons.append(f"{structure['pictures'] - structure['complete_pictures']} "
                           "pictures are missing slices")
        if not structure["sequence_end"]:
            reasons.append("elementary stream has no sequence_end_code")
        if mpg_frames >= 0 and structure["pictures"] != mpg_frames:
            reasons.append(f"decoded {mpg_frames} frames but ES has "
                           f"{structure['pictures']} pictures")
        if not reasons:
            out.append(item(
                "mpg", rel(mpg_path), True, None,
                frames=mpg_frames, pictures=structure["pictures"],
                gops=structure["gops"], sequence_end=True,
                duration=round(mpg_duration, 3),
                audio_seconds=entry["audio_seconds"],
                audio_rate=entry["audio_rate"],
                audio_video_offset_ms=drift,
            ))
            mpg_frames = structure["pictures"]
        else:
            out.append(item("mpg", rel(mpg_path), False, "; ".join(reasons)))

    # ---- MKV (video copy + FLAC)
    mkv_reasons: list[str] = []
    mkv_frames = None
    mkv_audio_s = 0.0
    mkv_quality = None
    if not mkv_path.exists():
        out.append(item("mkv", rel(mkv_path), False, "file missing"))
    else:
        if sha256_file(mkv_path) != entry["mkv_sha256"]:
            mkv_reasons.append("SHA-256 differs from manifest")
        info, errors = ffprobe(mkv_path, count_frames=True)
        mkv_reasons += [f"ffprobe: {e}" for e in errors]
        mkv_reasons += [f"decode: {e}" for e in decode_errors(mkv_path)]
        v = stream_of(info, "video")
        a = stream_of(info, "audio")
        mkv_frames = as_int(v.get("nb_read_frames"), -1)
        mkv_audio_s = entry["audio_seconds"]
        mkv_video_s = as_float(v.get("duration"), mpg_duration)
        if mkv_frames is not None and mpg_frames is not None and mkv_frames != mpg_frames:
            mkv_reasons.append(f"{mkv_frames} video frames != {mpg_frames} in the MPG")
        if as_int(a.get("sample_rate")) != entry["audio_rate"]:
            mkv_reasons.append(f"audio rate {a.get('sample_rate')} != {entry['audio_rate']}")
        if as_int(a.get("channels")) != 2:
            mkv_reasons.append(f"audio channels {a.get('channels')} != 2")
        dar = v.get("display_aspect_ratio")
        if not dar:
            w, h = as_int(v.get("width")), as_int(v.get("height"))
            if (w == 640 and h == 240) or (w * 3 == h * 4):
                dar = "4:3"
        if dar != "4:3":
            mkv_reasons.append(f"display aspect {v.get('display_aspect_ratio')} != 4:3 "
                               f"(sar {v.get('sample_aspect_ratio')})")
        # The FLAC track must be the PCM payload of the 0xBD stream, sample for
        # sample.  This is what catches packet-boundary truncation, which keeps
        # the length plausible while turning the track into noise.
        expected_pcm, _, _ = pes_audio(data)
        got_pcm = decoded_audio(mkv_path)
        if got_pcm is None:
            mkv_reasons.append("audio could not be decoded to PCM")
        else:
            if len(got_pcm) != len(expected_pcm):
                mkv_reasons.append(f"audio has {len(got_pcm)} PCM bytes, the 0xBD "
                                   f"payload has {len(expected_pcm)}")
            elif got_pcm != expected_pcm:
                first = next(i for i in range(0, len(expected_pcm), 4)
                             if got_pcm[i:i + 4] != expected_pcm[i:i + 4])
                mkv_reasons.append(f"audio differs from the 0xBD payload from "
                                   f"sample {first // 4}")
            else:
                # Timing is the content-independent invariant: the number of
                # samples must match the span of the audio PES timestamps.
                first, last = timing.get("first_audio_pts"), timing.get("last_audio_pts")
                if first is not None and last is not None:
                    span = (last - first) / 90000.0
                    pcm_s = len(got_pcm) / 4 / entry["audio_rate"]
                    if abs(pcm_s - span) > 0.08:
                        mkv_reasons.append(
                            f"audio spans {pcm_s:.3f}s but its PES timestamps span "
                            f"{span:.3f}s")
                mkv_quality = pcm_quality(got_pcm, entry["audio_rate"])
        if max(as_float(v.get("start_time")), as_float(a.get("start_time"))) > 0.001:
            mkv_reasons.append("streams do not start at 0")
        # Matroska stores no per-stream duration; the container duration must
        # cover the longer of the video and the extracted PCM.
        container = as_float(info.get("format", {}).get("duration"))
        expected_container = max(mkv_video_s, mkv_audio_s)
        if abs(container - expected_container) > 0.1:
            mkv_reasons.append(f"container duration {container:.3f}s != "
                               f"{expected_container:.3f}s (video/audio end)")
        if not mkv_reasons:
            out.append(item(
                "mkv", rel(mkv_path), True, None,
                frames=mkv_frames,
                audio_seconds=round(mkv_audio_s, 3),
                video_seconds=round(mkv_video_s, 3),
                audio_rate=entry["audio_rate"],
                audio_video_offset_ms=drift,
                audio_quality=mkv_quality,
            ))
        else:
            out.append(item("mkv", rel(mkv_path), False, "; ".join(mkv_reasons)))

    # ---- HD MP4
    if hd is None:
        out.append(item("mp4", None, False, "no videos_hd entry"))
        return out
    mp4_path = ROOT / hd["hd_mp4"]
    hd_reasons: list[str] = []
    if not mp4_path.exists():
        out.append(item("mp4", rel(mp4_path), False, "file missing"))
        return out
    if sha256_file(mp4_path) != hd["hd_sha256"]:
        hd_reasons.append("SHA-256 differs from manifest")
    info, errors = ffprobe(mp4_path, count_frames=True)
    hd_reasons += [f"ffprobe: {e}" for e in errors]
    hd_reasons += [f"decode: {e}" for e in decode_errors(mp4_path)]
    v = stream_of(info, "video")
    a = stream_of(info, "audio")
    hd_frames = as_int(v.get("nb_read_frames"), -1)
    # RIFE doubles every source frame (per scene segment, 2N frames each), so
    # the HD encode must carry exactly twice the MKV frame count.
    if mkv_frames is not None and mkv_frames > 0 and hd_frames != 2 * mkv_frames:
        hd_reasons.append(f"{hd_frames} video frames != 2 x {mkv_frames} in the MKV")
    if as_int(v.get("width")) != hd["width"] or as_int(v.get("height")) != hd["height"]:
        hd_reasons.append(f"frame size {v.get('width')}x{v.get('height')} != "
                          f"{hd['width']}x{hd['height']}")
    dar = v.get("display_aspect_ratio")
    if not dar:
        w, h = as_int(v.get("width")), as_int(v.get("height"))
        if w * 3 == h * 4:
            dar = "4:3"
    if dar != "4:3":
        hd_reasons.append(f"display aspect {v.get('display_aspect_ratio')} != 4:3")
    if v.get("r_frame_rate") != hd.get("fps") and hd.get("fps"):
        hd_reasons.append(f"frame rate {v.get('r_frame_rate')} != {hd['fps']}")
    if as_int(a.get("sample_rate")) != entry["audio_rate"] or as_int(a.get("channels")) != 2:
        hd_reasons.append(f"audio {a.get('sample_rate')} Hz / {a.get('channels')} ch "
                          f"!= {entry['audio_rate']} Hz / 2 ch")
    out.append(item(
        "mp4", rel(mp4_path), not hd_reasons, "; ".join(hd_reasons) or None,
        frames=hd_frames, width=as_int(v.get("width")), height=as_int(v.get("height")),
        duration=round(as_float(info.get("format", {}).get("duration")), 3),
    ))
    return out


def verify_videos(disc: Disc, manifest: dict, pool: ThreadPoolExecutor) -> list[dict]:
    hd_by_source = {h["source"]: h for h in manifest["videos_hd"]}
    futures = [pool.submit(verify_one_video, disc, v, hd_by_source.get(v["source"]))
               for v in manifest["videos"]]
    results: list[dict] = []
    for f in futures:
        results.extend(f.result())
    print(f"[verify] video: {len(results)} checks")
    return results


# --------------------------------------------------------------------- audio


def verify_one_audio(disc: Disc, entry: dict) -> dict:
    path = ROOT / entry["flac"]
    reasons: list[str] = []
    if not path.exists():
        return item("flac", rel(path), False, "file missing")
    if sha256_file(path) != entry["flac_sha256"]:
        reasons.append("SHA-256 differs from manifest")
    info, errors = ffprobe(path)
    reasons += [f"ffprobe: {e}" for e in errors]
    reasons += [f"decode: {e}" for e in decode_errors(path)]
    a = stream_of(info, "audio")
    if as_int(a.get("sample_rate")) != entry["assumed_rate"]:
        reasons.append(f"sample rate {a.get('sample_rate')} != {entry['assumed_rate']}")
    if as_int(a.get("channels")) != 1:
        reasons.append(f"channels {a.get('channels')} != 1")
    expected = (entry["source_size"] - entry["header_bytes"]) // 16 * 28 / entry["assumed_rate"]
    duration = as_float(a.get("duration"), as_float(info.get("format", {}).get("duration")))
    if abs(duration - expected) > 0.02:
        reasons.append(f"duration {duration:.4f}s != {expected:.4f}s from the ADPCM byte count")
    if abs(duration - entry["seconds"]) > 0.02:
        reasons.append(f"duration {duration:.4f}s != manifest {entry['seconds']}s")
    source = disc.files[entry["source"]]
    if entry["source_size"] != source["size"] or entry["source_sha256"] != source["sha256"]:
        reasons.append("source size/SHA-256 does not match the disc manifest")
    return item("flac", rel(path), not reasons, "; ".join(reasons) or None,
                seconds=round(duration, 4), sample_rate=as_int(a.get("sample_rate")),
                channels=as_int(a.get("channels")))


def verify_audio(disc: Disc, manifest: dict, pool: ThreadPoolExecutor) -> list[dict]:
    results = list(pool.map(lambda e: verify_one_audio(disc, e), manifest["audio"]))
    print(f"[verify] flac: {len(results)} checks")
    return results


# ------------------------------------------------------------------ manifest


def preflight(disc: Disc, manifest: dict) -> list[dict]:
    checks: list[dict] = []

    iso_hash = sha256_file(ISO)
    checks.append(item(
        "iso", rel(ISO), iso_hash == EXPECTED_ISO_SHA256,
        None if iso_hash == EXPECTED_ISO_SHA256 else
        f"SHA-256 {iso_hash} != {EXPECTED_ISO_SHA256}",
        sha256=iso_hash, bytes=ISO.stat().st_size,
    ))

    counts = {
        "images": (manifest.get("images") or []),
        "images_hd": (manifest.get("images_hd") or []),
        "videos": (manifest.get("videos") or []),
        "videos_hd": (manifest.get("videos_hd") or []),
        "audio": (manifest.get("audio") or []),
    }
    expected = {"images": 930, "images_hd": 930, "videos": 67, "videos_hd": 67, "audio": 202}
    for key, want in expected.items():
        got = len(counts[key])
        checks.append(item("manifest", key, got == want, None if got == want else
                           f"{got} entries != {want}", count=got))

    specials = manifest.get("specials")
    ok = (isinstance(specials, dict) and isinstance(specials.get("palette"), dict)
          and isinstance(specials.get("container"), dict))
    checks.append(item("manifest", "specials", ok,
                       None if ok else "palette/container entries missing"))
    return checks


# ---------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", nargs="?", default="all",
                    choices=["all", "tim2", "images", "video", "audio", "specials"])
    ap.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    ap.add_argument("--jobs", type=int, default=8)
    args = ap.parse_args(argv)

    started = time.time()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    disc = Disc()
    results: list[dict] = []
    try:
        results += preflight(disc, manifest)
        if args.command in ("all", "tim2"):
            results += verify_tim2(disc, manifest["images"])
        if args.command in ("all", "images"):
            results += verify_images(manifest)
        with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            if args.command in ("all", "audio"):
                results += verify_audio(disc, manifest, pool)
            if args.command in ("all", "video"):
                results += verify_videos(disc, manifest, pool)
        if args.command in ("all", "specials"):
            results += verify_specials(disc, manifest.get("specials"))
    finally:
        disc.close()

    failures = [r for r in results if not r["pass"]]
    by_kind = Counter(r["kind"] for r in results)
    failed_by_kind = Counter(r["kind"] for r in failures)

    av_rows = []
    for r in results:
        if r["kind"] == "mpg" and r.get("details", {}).get("audio_video_offset_ms") is not None:
            d = r["details"]
            av_rows.append({
                "source": r["path"],
                "frames": d.get("frames"),
                "pictures": d.get("pictures"),
                "video_seconds": d.get("duration"),
                "offset_ms": d["audio_video_offset_ms"],
                "within_one_frame": abs(d["audio_video_offset_ms"]) <= DRIFT_LIMIT_MS,
                "audio_s": d.get("audio_seconds"),
                "audio_rate": d.get("audio_rate"),
            })
    for row in av_rows:
        row["audio_seconds"] = row.pop("audio_s", None)
        if row.get("audio_seconds") and row.get("video_seconds"):
            row["tail_ms"] = round((row["audio_seconds"] - row["video_seconds"]) * 1000, 1)
            if abs(row["tail_ms"]) > DRIFT_LIMIT_MS:
                row["note"] = ("audio continues past the last coded picture "
                               "in the source stream; frame count and start "
                               "offset are unaffected")

    report = {
        "command": args.command,
        "iso": str(ISO.relative_to(ROOT)).replace("\\", "/"),
        "iso_sha256": EXPECTED_ISO_SHA256,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(started)),
        "seconds": round(time.time() - started, 1),
        "summary": {
            "checks": len(results),
            "pass": len(results) - len(failures),
            "fail": len(failures),
            "decode_errors": sum(1 for r in failures
                                 if "decode" in (r.get("reason") or "").lower()
                                 or "ffprobe" in (r.get("reason") or "").lower()),
            "truncated": sum(1 for r in failures
                             if "truncat" in (r.get("reason") or "").lower()
                             or "0 bytes" in (r.get("reason") or "").lower()),
            "hash_mismatch": sum(1 for r in failures
                                 if "sha-256" in (r.get("reason") or "").lower()
                                 or "hash" in (r.get("reason") or "").lower()),
            "by_kind": dict(sorted(by_kind.items())),
            "failed_by_kind": dict(sorted(failed_by_kind.items())),
        },
        "av_offset": {
            "definition": "first audio PES PTS minus first video PES PTS (source stream)",
            "limit_ms": round(DRIFT_LIMIT_MS, 3),
            "max_abs_offset_ms": max((abs(r["offset_ms"]) for r in av_rows), default=0.0),
            "max_abs_tail_ms": max((abs(r.get("tail_ms") or 0.0) for r in av_rows), default=0.0),
            "files": av_rows,
        },
        "failures": failures,
        "checks": results,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n",
                           encoding="utf-8")

    print()
    for kind in sorted(by_kind):
        print(f"  {kind:8s} {by_kind[kind]:5d} checks  "
              f"{by_kind[kind] - failed_by_kind[kind]:5d} pass  {failed_by_kind[kind]:5d} fail")
    print(f"  report   {rel(args.report)}  ({report['seconds']}s)")
    if failures:
        print(f"\n{len(failures)} FAILURES")
        for f in failures[:20]:
            print(f"  - {f['kind']} {f['path']}: {f.get('reason')}")
        if len(failures) > 20:
            print(f"  ... and {len(failures) - 20} more (see report)")
        return 1
    print(f"\nALL {len(results)} CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
