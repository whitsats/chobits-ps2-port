"""Background music: script triggers, PS2 IECS synthesis, and ``bgm/`` assets.

Recovered from ``SLPM_652.55`` (see docs/webgal-port.md §"11 35"):

* ``title_init`` (``0x0015dc10``) -> ``SetFadeBGM(0x00010000)``: plays Bank 1 ``Song 0``
  (Title screen BGM, ``bgm00.ogg``) alongside alternating title call ``front_xa_req``
  (``0x00110000`` / ``0x00110001``, ``A980_A991_line0000`` / ``line0001``).
* ``11 35 <u16 ch> <u16 track>`` -> ``SetFadeBGM`` (``0x00147d60``) with
  ``a0 = track``.  It compares ``a0`` with ``now_bgm`` (``0x002e9800``); when the
  track differs it fades the current one out with ``SetFadeBGMscenario(32)``
  (``0x00147d00``) and starts the new one through ``0x001303f0``, then stores the
  id in ``now_bgm``.
* ``11 36 <u16 fade>`` -> ``SetFadeBGMscenario`` (``0x00147d00``) directly, which
  stops the channel and writes ``now_bgm = -1``.

All 49 sequences (`Song 0`–`Song 48`) and their 54 PS2 SPU2 ADPCM instrument
waveforms live in ``A000/A015`` (IECS Hd), ``A000/A016`` (IECS Midi/Song), and
``A000/A017`` (BD waveform data). ``prepare()`` unpacks Standard MIDI + VAG WAVs
under ``local/assets/audio/bgm/`` and renders the requested OGG loops to ``bgm/``.
"""

from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path

from tools.port.bgm_synth import (
    OUT_SR,
    BgmBank,
    load_bgm_bank_from_disc,
    song_to_midi_bytes,
    synthesize_song,
)

ROOT = Path(__file__).resolve().parents[2]
UNPACK_DIR = ROOT / "local/assets/audio/bgm"

BANK_VERSION = 2
SAMPLE_RATE = OUT_SR


BGM_TITLES: dict[int, str] = {
    0: "00. 序曲 · 原盘标题旋律",
    1: "01. 甜蜜终点 · 告白时刻",
    2: "02. 温柔早晨 · 相伴日常",
    3: "03. 事件回想 · 记忆微光",
    4: "04. 轻松街巷 · 小段插曲",
    5: "05. 日常街景 · 东京清晨",
    7: "07. 静默奇迹 · 终章回响",
    8: "08. 阳光起床 · 活力满满",
    9: "09. 初学语言 · 叽的小课堂",
    10: "10. 悠闲午后 · 欢快步调",
    11: "11. 小小忐忑 · 心跳节拍",
    12: "12. 忙忙碌碌 · 手忙脚乱",
    13: "13. 月下微风 · 静谧夜话",
    14: "14. 城镇漫步 · 外出地图",
    15: "15. 轻松小憩 · 午间旋律",
    16: "16. 疑云暗涌 · 紧张氛围",
    17: "17. 意外插曲 · 慌张时刻",
    18: "18. 午后漫步 · 街角见闻",
    19: "19. 每周排期 · 转轮时间",
    20: "20. 淡淡思念 · 心事涟漪",
    21: "21. 圣夜铃声 · 圣诞礼物",
    22: "22. 初诣新岁 · 祈愿之时",
    23: "23. 星空余韵 · 告别与重启",
    24: "24. 打工时间 · 笑颜迎客",
    25: "25. 橱窗漫游 · 购物时光",
    26: "26. 真相迫近 · 命运回响",
    27: "27. 校园打工 · 充实奔波",
    28: "28. 温馨寓所 · 房间小调",
    29: "29. 东京风情 · 城市散步",
    30: "30. 友邻拜访 · 欢声笑语",
    31: "31. 咖啡飘香 · 店内点滴",
    32: "32. 初次苏醒 · 奇迹瞬间",
    33: "33. 记忆碎片 · 无言守望",
    34: "34. 沉思深处 · 抉择前夜",
    35: "35. 只属于你 · 深情告白",
    36: "36. 暗夜搜寻 · 焦急脚步",
    37: "37. 初夏骄阳 · 明快旋律",
    38: "38. 海滨夏日 · 清凉海风",
    39: "39. 深夜灯光 · 静思独白",
    40: "40. 欢乐聚会 · 热闹时光",
    41: "41. 标题旋律 · 温柔微风",
    42: "42. 雨夜独处 · 轻声叹息",
    43: "43. 活力节拍 · 奔跑向前",
    44: "44. 静夜微澜 · 隐藏小曲",
    45: "45. 夕阳余晖 · 归途漫步",
    46: "46. 宿命之响 · 往事重现",
    47: "47. 惊奇发现 · 心动一刻",
    48: "48. 制作人员名单 · 尾声旋律",
}


def track_name(track: int) -> str:
    return f"bgm{track:02d}.ogg"


def track_title(track: int) -> str:
    return BGM_TITLES.get(track, f"{track:02d}. 原声曲目 {track:02d}")


def write_wav(path: Path, pcm: bytes) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(pcm)


def _export_unpacked_sources(bank: BgmBank) -> None:
    """Export unpacked Standard MIDI (.mid) & raw VAG waveforms (.wav) + catalog."""
    midi_dir = UNPACK_DIR / "midi"
    smp_dir = UNPACK_DIR / "samples"
    midi_dir.mkdir(parents=True, exist_ok=True)
    smp_dir.mkdir(parents=True, exist_ok=True)

    for vg in bank.vagi:
        wav_path = smp_dir / f"vagi{vg.idx:02d}_sr{vg.rate}.wav"
        pcm16 = (vg.samples * 32767.0).clip(-32768, 32767).astype("<i2")
        with wave.open(str(wav_path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(vg.rate)
            handle.writeframes(pcm16.tobytes())

    catalog: dict[str, dict] = {}
    for tid, song in sorted(bank.songs.items()):
        (midi_dir / f"bgm{tid:02d}.mid").write_bytes(song_to_midi_bytes(song, stop_at_loop=False))
        progs = sorted({ev.b for ev in song.events if ev.kind == "PC"})
        tempos = [round(60_000_000 / int.from_bytes(ev.raw, "big"), 2)
                  for ev in song.events if ev.kind == "META" and ev.a == 0x51 and len(ev.raw) == 3]
        notes = sum(1 for ev in song.events if ev.kind == "ON")
        catalog[str(tid)] = {
            "midi": f"midi/bgm{tid:02d}.mid",
            "bpm": tempos[0] if tempos else 120.0,
            "raw_duration_sec": round(song.duration, 2),
            "loop_start_tick": song.loop_start_tick,
            "loop_end_tick": song.loop_end_tick,
            "notes": notes,
            "programs": progs,
            "reverb_depth": song.reverb_depth,
        }
    (UNPACK_DIR / "catalog.json").write_text(
        json.dumps({"version": BANK_VERSION, "source": "A000/A015+A016+A017", "songs": catalog},
                   indent=1, ensure_ascii=False),
        encoding="utf-8",
    )


def prepare(tracks: set[int], target: Path) -> dict:
    """Unpack & synthesize PS2 BGM tracks (`0`..`48`) into ``target/*.ogg``."""
    target.mkdir(parents=True, exist_ok=True)
    all_tracks = set(tracks) | {0}
    manifest_path = target / "bgm-map.json"
    previous: dict = {}
    if manifest_path.exists():
        try:
            previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}

    need_catalog = not (UNPACK_DIR / "catalog.json").exists()
    pending = [
        track for track in sorted(all_tracks)
        if not (
            (target / track_name(track)).exists()
            and previous.get(str(track)) == track_name(track)
            and previous.get("version") == BANK_VERSION
        )
    ]

    bank: BgmBank | None = None
    if pending or need_catalog:
        bank = load_bgm_bank_from_disc(ROOT)
        if need_catalog:
            _export_unpacked_sources(bank)

    mapping: dict[str, object] = {}
    for track in sorted(all_tracks):
        mapping[str(track)] = track_name(track)

    written = 0
    for track in pending:
        assert bank is not None
        pcm = synthesize_song(bank, track, sr=SAMPLE_RATE)
        pcm16 = (pcm * 32767.0).clip(-32768, 32767).astype("<i2")
        wav = target / f".{track:02d}.wav"
        destination = target / track_name(track)
        write_wav(wav, pcm16.tobytes())
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav),
             "-c:a", "libvorbis", "-q:a", "5", str(destination)],
            check=True,
        )
        wav.unlink(missing_ok=True)
        written += 1

    mapping["version"] = BANK_VERSION
    mapping["source"] = "A000/A015+A016+A017"
    manifest_path.write_text(json.dumps(mapping, indent=1, ensure_ascii=False), encoding="utf-8")
    (target / "PLACEHOLDER.md").unlink(missing_ok=True)
    (target / "s_Title.mp3").unlink(missing_ok=True)
    return {"tracks": len(all_tracks), "written": written, "placeholder": False}


def report_pcm(path: Path) -> dict:
    """Small helper used by the verification step: length + peak of a track."""
    import numpy as np

    with wave.open(str(path), "rb") as handle:
        frames = handle.readframes(handle.getnframes())
        rate = handle.getframerate()
        channels = handle.getnchannels()
    samples = np.frombuffer(frames, dtype="<i2")
    return {
        "seconds": round(len(samples) / channels / rate, 2),
        "peak": int(np.abs(samples).max()) if len(samples) else 0,
    }
