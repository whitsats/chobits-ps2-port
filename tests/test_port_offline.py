"""Standalone offline unit tests for pure porting algorithms (no ISO/media required)."""

from __future__ import annotations

import json
import struct
from pathlib import Path

from tools.assets.formats import FormatError, LZ_ALIGNMENT, lz_blocks, lz_decompress
from tools.port import bgm_synth, compile as port_compile, flow, manga, scenario

ROOT = Path(__file__).resolve().parents[1]


def test_webgal_sentence_escaping_and_voice_formatting() -> None:
    assert port_compile.clean("东京啊;\r\n「喂」|测试") == "东京啊； 『喂』｜测试"

    spoken = scenario.Line(
        index=1,
        text_id="SLPM_652.55:00103353-00103380",
        ja="ちぃ？\n",
        zh="嗯……「好」;走吧|\n",
        character="Chii",
        speaker="唧",
        voice="local/assets/audio/voices/v_01_0001.ogg",
        offset=0x103353,
    )
    assert port_compile.sentence(spoken) == "唧「嗯……『好』；走吧｜」 -vocal=v_01_0001.ogg;"

    narration = scenario.Line(
        index=2,
        text_id="SLPM_652.55:00103390-001033b0",
        ja="独白\n",
        zh="  第一行\n第二行  ",
        character="Custom",
        speaker=None,
        voice=None,
        offset=0x103390,
    )
    assert port_compile.sentence(narration) == "第一行 第二行;"


def test_scenario_span_and_glossary_speaker_mapping() -> None:
    assert scenario._span("SLPM_652.55:00103353-001033ab") == (0x103353, 0x1033AB)
    assert scenario.SPEAKER_NAMES["Zima"] == "齐玛"
    assert scenario.SPEAKER_NAMES["Dita"] == "狄塔"
    assert "System" in scenario.NARRATION_LABELS


def test_flow_command_lengths_cover_fixed_variable_and_variants() -> None:
    assert flow.command_length(bytes([0x11, 0x1F, 0, 0]), 0) == 2
    assert flow.command_length(bytes([0x11, 0x14, 0, 0, 0]), 0) == 5
    assert flow.command_length(bytes([0x11, 0x31, 0, 1, 0, 0]), 0) == 6
    assert flow.command_length(bytes([0x11, 0x37, 0, 0, 0, 0, 0]), 0) == 7
    assert flow.command_length(bytes([0x11, 0x3A] + [0] * 16), 0) == 18
    # Variable-length 0x11 0x3E <u16 big-endian payload>
    assert flow.command_length(bytes([0x11, 0x3E, 0x00, 0x0A] + [0] * 10), 0) == 14
    # 0x2A variants
    assert flow.command_length(bytes([0x11, 0x2A, 4]), 0) == 11
    assert flow.command_length(bytes([0x11, 0x2A, 21]), 0) == 9
    assert flow.command_length(bytes([0x11, 0x2A, 24]), 0) == 5
    assert flow.command_length(bytes([0x11, 0x2A, 99]), 0) == 7
    # Default 0x11 0x2C / 0x00..0x0F family
    assert flow.command_length(bytes([0x11, 0x2C, 0x00, 0x05]), 0) == 4


def test_manga_injected_ad_filter() -> None:
    assert manga.is_injected_ad_page(4, 182, 183, 1358, 2035) is True
    assert manga.is_injected_ad_page(4, 181, 183, 1358, 2035) is False
    assert manga.is_injected_ad_page(1, 182, 183, 1358, 2035) is False
    assert manga.is_injected_ad_page(4, 182, 183, 1200, 1800) is False


def test_lz_decompress_and_aligned_blocks() -> None:
    # Literal "ABC" (len 3 -> byte 0x02), then backref len=3, dist=3 (0x8002) -> "ABCABC"
    stream = bytes([0x02, ord("A"), ord("B"), ord("C"), 0x80, 0x02])
    out, end = lz_decompress(stream, 0, 6)
    assert out == b"ABCABC"
    assert end == len(stream)

    block1 = len(out).to_bytes(3, "big") + stream
    padded = block1 + b"\x00" * (LZ_ALIGNMENT - len(block1))
    block2 = (4).to_bytes(3, "big") + bytes([0x03]) + b"TEST"
    blocks = lz_blocks(padded + block2)
    assert [b.data for b in blocks] == [b"ABCABC", b"TEST"]

    try:
        lz_decompress(bytes([0x80, 0x00]), 0, 3)
    except FormatError:
        pass
    else:
        raise AssertionError("Expected FormatError on out-of-bounds backreference")


def test_spu2_adpcm_silent_decode_and_loop_flags() -> None:
    blk_loop_start = struct.pack("BB", 0x00, 0x06) + b"\x00" * 14
    blk_loop_end = struct.pack("BB", 0x00, 0x03) + b"\x00" * 14
    pcm, loop_start, loop_end = bgm_synth.decode_spu2_adpcm(blk_loop_start + blk_loop_end)
    assert len(pcm) == 56
    assert loop_start == 0
    assert loop_end == 56
    assert float(abs(pcm).max()) == 0.0


def test_port_delta_and_shell_files_integrity() -> None:
    delta = json.loads((ROOT / "tools/port/engine-base-delta.json").read_text(encoding="utf-8"))
    assert len(delta["sha256"]) == 64
    assert len(delta["ported_sha256"]) == 64
    assert len(delta["edits"]) > 0

    for rel in (
        "port/webgal/index.html",
        "port/webgal/chobits-ui.js",
        "port/webgal/chobits-ui.css",
        "port/webgal/interaction-runtime.js",
        "port/webgal/map-screen.js",
        "port/webgal/slot-machine.js",
        "port/webgal/touch-screen.js",
        "port/webgal/save-migration.js",
        "port/webgal/webgal-serviceworker.js",
        "port/android/app/src/main/java/dev/chobits/webgal/MainActivity.kt",
    ):
        assert (ROOT / rel).is_file(), f"Missing port runtime source: {rel}"
