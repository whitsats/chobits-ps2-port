"""Turn the PS2 scenario stream into ordered dialogues for the WebGAL port.

Layout facts recovered from the disc (see docs/webgal-port.md):

* Every dialogue line is stored *inline* in one program region
  (file offsets ``0x103353``-``0x1e987e``), terminated by ``0x0a 0x00``.
* The line is announced by ``11 31 00 01 <u16 id>`` immediately before its
  layout parameters (``11 29 ...``); ``id`` equals the upstream script index,
  which is what ``data/translation_pc.jsonl`` is keyed by.
* ``11 3b <u16>`` is a story-change jump through ``story_change_table``
  (``0x002caba0``); a gap that contains one is treated as a scene boundary.
* ``0x15 02`` is the "wait for button" opcode; it ends a line in the original.

The compiler keeps the original order and only cuts scenes, because the
original control flow (story-change / conditional jumps) is not fully decoded
yet.  That is enough for a linear play-through of the port; branches and
minigames are separate milestones.
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

from tools.port.elf import ElfImage

# Speaker labels that still come from the upstream English script.
# Chinese names follow data/glossary.tsv (东立爱藏版).
SPEAKER_NAMES = {
    "Ms. Shimizu": "清水老师",
    "Ms. Hibiya": "日比谷千岁",
    "Ueda": "植田",
    "Kojima": "小岛",
    "Store Clerk": "店员",
    "Mr. Omura": "大村",
    "Peep Show Guy": "偷窥男",
    "Speaker 1010": "？？？",
    "Zima": "齐玛",
    "Dita": "狄塔",
    "系统提示": "系统",
}

# Labels that are UI text rather than spoken dialogue: printed as narration.
NARRATION_LABELS = {"Custom", "Hidden/Unknown", "System"}

SCENE_MIN_LINES = 120
SCENE_MAX_LINES = 220


@dataclass
class Line:
    index: int
    text_id: str
    ja: str
    zh: str
    character: str | None
    speaker: str | None
    voice: str | None
    offset: int
    bg: int | None = None
    sprite: int | None = None
    face: int | None = None
    bgm: int | None = None
    portrait: int | None = None  # dialogue-window face (tools/port/portrait.py)
    stage_sprite: int | None = None  # sprite after explicit clears and scene fades

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "text_id": self.text_id,
            "character": self.character,
            "speaker": self.speaker,
            "zh": self.zh,
            "ja": self.ja,
            "voice": self.voice,
            "offset": self.offset,
            "bg": self.bg,
            "sprite": self.sprite,
            "face": self.face,
            "bgm": self.bgm,
        }


@dataclass
class Scene:
    number: int
    lines: list[Line] = field(default_factory=list)
    story_changes: int = 0
    start_index: int = 0

    @property
    def name(self) -> str:
        return f"s{self.number:04d}"

    @property
    def background(self) -> int | None:
        """Background index in effect at the first line of the scene."""
        return self.lines[0].bg if self.lines else None


def _span(text_id: str) -> tuple[int, int]:
    _, rng = text_id.split(":")
    start, end = rng.split("-")
    return int(start, 16), int(end, 16)


def load_lines(root: Path) -> tuple[list[Line], dict]:
    """Join the port text with the PS2 inventory and the voice map."""
    pc_rows = [
        json.loads(line)
        for line in (root / "data/translation_pc.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    voices = {
        row["id"]: row.get("voice")
        for row in (
            json.loads(line)
            for line in (root / "data/translation.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    lines: list[Line] = []
    stats = {"rows": len(pc_rows), "blank": 0, "voice": 0, "named": 0}
    for row in pc_rows:
        zh = (row.get("pc_zh") or "").strip("\n")
        if not zh.strip():
            stats["blank"] += 1
            continue
        character = row.get("character")
        speaker = None
        if character and character not in NARRATION_LABELS:
            speaker = SPEAKER_NAMES.get(character, character)
            stats["named"] += 1
        voice = voices.get(row["id"])
        if voice:
            stats["voice"] += 1
        start, _ = _span(row["id"])
        lines.append(Line(
            index=row["upstream_id"],
            text_id=row["id"],
            ja=row.get("ja") or "",
            zh=zh,
            character=character,
            speaker=speaker,
            voice=voice,
            offset=start,
        ))
    return lines, stats


def build_scenes(elf: ElfImage, lines: list[Line], cut_lines: set[int] | None = None) -> list[Scene]:
    """Cut the linear line list into scenes at story-change gaps.

    ``cut_lines`` forces a scene boundary *before* those line indexes; the
    compiler uses it so every control-flow target starts a scene (see
    ``tools/port/flow.py``).
    """
    cut_lines = cut_lines or set()
    scenes: list[Scene] = []
    start = 0
    scene = Scene(number=1)
    for position, line in enumerate(lines):
        if position and position in cut_lines:
            scenes.append(scene)
            start = position
            scene = Scene(number=len(scenes) + 1, start_index=start)
        scene.lines.append(line)
        last = position == len(lines) - 1
        boundary = last
        if not last:
            next_line = lines[position + 1]
            gap = elf.data[_span_end(line.text_id):next_line.offset]
            if b"\x11\x3b" in gap:
                scene.story_changes += 1
                boundary = len(scene.lines) >= SCENE_MIN_LINES
        if len(scene.lines) >= SCENE_MAX_LINES:
            boundary = True
        if boundary:
            scenes.append(scene)
            start = position + 1
            scene = Scene(number=len(scenes) + 1, start_index=start)
    if scene.lines:
        scenes.append(scene)
        scene.number = len(scenes)
    return scenes


def _span_end(text_id: str) -> int:
    return _span(text_id)[1]


SCRIPT_FORMAT_END = 0x1DF000


def restore_format_placeholders(elf: ElfImage, lines: list[Line]) -> dict[str, int]:
    """Restore ELF ``%s`` (Hideki name call) and ``%d`` (money / item count) placeholders."""
    pct_s = 0
    pct_d = 0
    data = elf.data
    for line in lines:
        off = line.offset
        if off < 2 or off >= SCRIPT_FORMAT_END:
            continue
        prefix = data[off - 2 : off]
        if prefix == b"%d":
            end = _span_end(line.text_id)
            if end + 6 <= len(data) and data[end + 2 : end + 4] in (b"\x11\x10", b"\x11\x11") and "日元收入" in line.zh:
                amount = struct.unpack_from(">i", data, end + 4)[0]
                if str(amount) not in line.zh:
                    line.zh = line.zh.replace("日元收入", f"获得 {amount} 日元收入", 1)
                pct_d += 1
            elif end + 6 <= len(data) and data[end + 2 : end + 4] == b"\x11\x16" and line.ja == "円です。" and line.zh.strip() == "日元。":
                price = struct.unpack_from(">H", data, end + 4)[0]
                if str(price) not in line.zh:
                    line.zh = f"{price} {line.zh}"
                pct_d += 1
            elif end + 6 <= len(data) and data[end + 2 : end + 4] == b"\x11\x13":
                item_id = data[end + 4]
                if "{" not in line.zh:
                    if line.zh == "用几次》":
                        line.zh = f"能用 {{it{item_id}}} 次》"
                    elif line.zh == "还剩几次》":
                        line.zh = f"还剩 {{it{item_id}}} 次》"
                    else:
                        line.zh = f"{{it{item_id}}} {line.zh}"
                pct_d += 1
        elif prefix == b"%s":
            stripped = line.zh.strip()
            if stripped in ("。", "！", "？", "……", "…", "、"):
                line.zh = f"秀树{stripped}"
            elif line.zh and line.zh[0] in ("！", "？", "。", "，", "、", "…"):
                line.zh = f"秀树{line.zh}"
            elif not line.zh.startswith(("秀树", "本须和")):
                punct = data[off : off + 2]
                if punct == b"\x81\x42":
                    line.zh = f"秀树。{line.zh}"
                elif punct == b"\x81\x49":
                    line.zh = f"秀树！{line.zh}"
                elif punct == b"\x81\x48":
                    line.zh = f"秀树？{line.zh}"
                elif line.zh.startswith(("是", "教", "这样说", "说", "帮", "给")):
                    line.zh = f"秀树{line.zh}"
                else:
                    line.zh = f"秀树，{line.zh}"
            pct_s += 1
    return {"pct_s": pct_s, "pct_d": pct_d}


def scene_report(scenes: list[Scene]) -> dict:
    return {
        "scenes": len(scenes),
        "lines": sum(len(scene.lines) for scene in scenes),
        "story_changes": sum(scene.story_changes for scene in scenes),
        "largest_scene": max((len(scene.lines) for scene in scenes), default=0),
        "first_scene_lines": len(scenes[0].lines) if scenes else 0,
    }
