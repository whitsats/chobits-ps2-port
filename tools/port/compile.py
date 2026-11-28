"""Compile the decoded scenario into a runnable WebGAL game.

    python -B -m tools.port.compile            # all 13k lines
    python -B -m tools.port.compile --scripts-output .tmp/compiled-game

Outputs:
    port/webgal/game/scene/*.txt     one file per scene, plus start.txt
    port/webgal/game/vocal/*.flac    voices referenced by the script
    port/webgal/game/background/title.png
    port/webgal/game/config.txt
    local/port/scenes.json           the decoded scene list (for inspection)
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from tools.port import audio, ending, flowchart, flow, portrait, scenario, se_synth, simflow, ui_assets, upchr, visual, voice
from tools.port.elf import disc_image, load_elf

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "port/webgal/game"
TITLE_LINE = "人形电脑天使心"
TITLE_SUB = "～只属于唧的人～"
TITLE_HERO = ROOT / "local/assets/png-hd/A000_A011.b07p00@2048x1536.png"
TITLE_WATERMARK = ROOT / "local/assets/png-hd/A000_A009.b00p00@2048x1536.png"
TITLE_LOGO = ROOT / "tools/port/assets/chobits_logo_oval.png"

VIDEO_HD_DIR = ROOT / "local/assets/video-hd"
OPENING_SOURCE = "local/assets/video-hd/A900_A900@1440x1080_60fps.mp4"
OPENING_NAME = "opening.mp4"

BG_SOURCE_DIR = ROOT / "local/assets/png-hd"
BG_STAGE = visual.STAGE_BG_SIZE
BG_ART = visual.STAGE_ART_SIZE

CONFIG = f"""Game_name:人形电脑天使心 ～只属于唧的人～;
Game_key:CHOBITS-WEBGAL-0001;
Title_img:title.png;
Title_bgm:bgm41.ogg;
Opening_video:{OPENING_NAME};
Opening_hold_time:12000;
Enable_Continue:true;
Enable_flowchart:true;
Flowchart_Locked_Node_Visibility:none;
Enable_Appreciation:true;
Enable_Manga:true;
Default_Language:zh_CN;
"""


def clean(text: str) -> str:
    """Make text safe for the WebGAL sentence grammar."""
    text = text.replace("\r", "").replace("\n", " ")
    text = text.replace(";", "；").replace("|", "｜")
    text = text.replace("「", "『").replace("」", "』")
    text = " ".join(text.split())
    return text


def sentence(line: scenario.Line) -> str:
    body = clean(line.zh)
    if not body:
        return ""
    if line.speaker:
        text = f"{line.speaker}「{body}」"
        if line.voice:
            text += f" -vocal={Path(line.voice).name}"
        return text + ";"
    return body + ";"


def bg_command(index: int | None, clear_figures: bool = False) -> str | None:
    if index is None:
        return None
    suffix = " -clearFigureIds=fig-center,fig-left,fig-right" if clear_figures else ""
    return f"changeBg:bg{index:03d}.jpg -enterDuration=650 -exitDuration=320{suffix};"


# The original has a single character object (``scenario_chara``, written by
# ``11 2d``), so the port uses WebGAL's default centre figure slot: every
# change replaces the previous sprite and ``11 2d ffff`` takes it off stage.
# Figures are 1440x1080 frames that already carry the original screen
# position (see tools/port/upchr.py), so no position or scale arguments are
# needed.  ``11 2b`` (face_ef_no) selects overlay effects, not faces, and is
# not drawn yet.
FIGURE_FRAMES: dict[str, dict[str, str]] = {}
_UNSET = object()


def figure_command(index: int | None, counters: dict[str, int] | None = None) -> str:
    if index is None:
        return visual.FIGURE_CLEAR
    files = FIGURE_FRAMES.get(str(index))
    if not files:
        if counters is not None:
            counters["figure_unresolved"] = counters.get("figure_unresolved", 0) + 1
        return visual.FIGURE_CLEAR
    base = files["base"]
    args = [f"changeFigure:{base}"]
    if "blink" in files:
        args += [f"-eyesOpen={base}", f"-eyesClose={files['blink']}"]
    if "mouth_open" in files:
        args += [f"-mouthClose={base}", f"-mouthHalfOpen={files['mouth_half']}",
                 f"-mouthOpen={files['mouth_open']}"]
    if len(args) > 1:
        args.append("-animationFlag=on")
    args.append("-next")
    return " ".join(args) + ";"


def caption_figure(text: str, line: scenario.Line, previous: object, emitted: bool) -> str:
    """Attach figure updates without adding a sentence that shifts old saves."""
    sprite = line.stage_sprite
    if sprite is None and line.sprite is not None:
        return text[:-1] + " -stageFigure=none;"
    if sprite is not None and not emitted and previous != sprite:
        frames = FIGURE_FRAMES.get(str(sprite))
        if frames:
            names = (frames.get(key, "") for key in ("base", "blink", "mouth_half", "mouth_open"))
            return text[:-1] + " -stageFigure=" + ",".join(names) + ";"
    return text


def bgm_command(track: int | None) -> str | None:
    if track is None:
        return None
    if track < 0:
        return "bgm:none;"
    return f"bgm:{audio.track_name(track)} -volume=35 -unlockname={audio.track_title(track)} -series=原声音乐;"


def write_scene(scene: flow.Range, program: flow.Program, next_name: str | None,
                counters: dict[str, int], scene_dir: Path) -> int:
    """Emit one scene from its decoded events.

    Events are already ordered by byte offset.  A ``00`` only ends the scene
    when it is the last control event: the stream pads blocks with runs of
    zeroes, and a gosub/goto after that padding belongs to the block, not to
    the padding.  Zeros *between* dialogue lines are block ends of alternate
    branches; the old linear build played through them and so do we, keeping
    every translated line reachable.
    """
    rows = [f";; scene {scene.name} — {len(scene.lines)} lines, "
            f"0x{scene.start:06x}..0x{scene.end:06x}"]
    written = 0
    current = None
    bgm = None
    if scene.lines:
        opening = bg_command(scene.lines[0].bg, clear_figures=True)
        if opening:
            rows.append(opening)
        current = scene.lines[0].bg
        bgm = scene.lines[0].bgm
        opening_bgm = bgm_command(bgm)
        if opening_bgm:
            rows.append(opening_bgm)
    # Every scene states its own figure on its first line, so it shows the
    # right sprite however it is entered (jump, choice, return, load).
    shown: object = _UNSET
    stage_sprite: object = _UNSET
    avatar: object = _UNSET  # dialogue-window portrait, restated the same way
    last_line = scene.lines[-1].offset if scene.lines else -1
    terminated = False
    dead_noted = False
    for position, event in enumerate(scene.events):
        if event.kind == "line":
            line = event.line
            if terminated and not dead_noted:
                rows.append(";; unreachable tail of this block (kept for line coverage)")
                dead_noted = True
            if line.bg != current:
                command = bg_command(line.bg, clear_figures=True)
                if command:
                    rows.append(command)
                current = line.bg
                shown = _UNSET
                stage_sprite = _UNSET
            if line.bgm is not None and line.bgm != bgm:
                command = bgm_command(line.bgm)
                if command:
                    rows.append(command)
                bgm = line.bgm
            sprite = line.sprite
            emitted = sprite != shown
            if emitted:
                rows.append(figure_command(line.stage_sprite, counters))
                shown = sprite
            face = line.portrait
            if face != avatar:
                rows.append("miniAvatar:none;" if face is None
                            else f"miniAvatar:{portrait.file_name(face)};")
                avatar = face
            text = sentence(line)
            if text:
                rows.append(caption_figure(text, line, stage_sprite, emitted))
                written += 1
                stage_sprite = line.stage_sprite
            continue
        if terminated:
            continue
        if event.kind == "zero":
            if event.offset < last_line:
                continue
            later = any(other.kind in ("gosub", "goto", "choice")
                        for other in scene.events[position + 1:])
            if later:
                continue
            if scene.is_sub:
                rows.append("return;")
                counters["returns"] += 1
            elif next_name:
                rows.append(f"changeScene:{next_name}.txt;")
                counters["block_ends"] += 1
            else:
                rows.append("end;")
                counters["block_ends"] += 1
            terminated = True
            continue
        if event.kind == "gosub":
            target = program.scene_at(event.jump.target)
            if (event.jump.target is None or event.jump.target >= flow.CODE_END
                    or target is None):
                rows.append(f";; gosub 0x{event.offset:06x} id {event.jump.change_id} unresolved")
                counters["gosub_degraded"] += 1
                continue
            rows.append(f"callScene:{target.name}.txt;")
            counters["gosub_calls"] += 1
            # the subroutine may have changed the figure: restate it next line
            shown = _UNSET
            avatar = _UNSET
            continue
        if event.kind == "goto":
            if (event.jump is not None and event.jump.target is not None
                    and event.jump.target <= scene.start):
                # Linear play never goes backwards: a jump to the current or an
                # earlier block is the original's wait/answer loop (e.g. the
                # s0006..s0008 hint loop, s2117..s2118) and would spin forever
                # in WebGAL.  Falling through plays the remaining text instead.
                counters["backward_gotos_skipped"] += 1
                continue
            if event.jump is not None and event.jump.guarded:
                # The original only takes this jump when its ``16 00`` guard
                # holds; otherwise it falls through into the block's text.
                # The linear build plays every block in file order, so it must
                # fall through here too -- emitting the jump unconditionally
                # turned S_02_U05/S_02_U06 into the s1479..s1482 loop.
                counters["guarded_gotos_skipped"] += 1
                continue
            target = program.scene_at(event.jump.target)
            if (event.jump.target is None or event.jump.target >= flow.CODE_END
                    or target is None):
                rows.append("end;")
                counters["goto_degraded"] += 1
                terminated = True
                continue
            if target is scene:
                counters["self_loops"] += 1
                rows.append(f"changeScene:{next_name}.txt;" if next_name else "end;")
                terminated = True
                continue
            rows.append(f"changeScene:{target.name}.txt;")
            counters["gotos"] += 1
            terminated = True
            continue
        if event.kind == "choice":
            pair: list[str] = []
            for target_offset in event.choice.target_offsets:
                target = program.scene_at(target_offset)
                if (target_offset is None or target_offset >= flow.CODE_END
                        or target is None):
                    pair = []
                    break
                pair.append(target.name)
            if len(pair) == 2:
                rows.append("choose:" + " | ".join(
                    f"{label}:{name}.txt" for label, name in
                    zip(("同意（ＯＫ）", "否定（ＮＧ）"), pair)) + ";")
                counters["choices"] += 1
            else:
                rows.append(f";; choice 0x{event.offset:06x} unresolved")
                counters["choice_degraded"] += 1
            terminated = True
            continue
    if not terminated:
        if scene.three_way:
            first = scene.three_way[0].target_offsets[0]
            target = program.scene_at(first)
            if first is not None and first < flow.CODE_END and target is not None:
                rows.append(f"changeScene:{target.name}.txt;")
                counters["three_way"] += 1
            else:
                rows.append("end;")
                counters["three_way_degraded"] += 1
        elif next_name:
            rows.append(f"changeScene:{next_name}.txt;")
        else:
            rows.append("end;")
    path = scene_dir / f"{scene.name}.txt"
    visual.group_figure_clears(rows)
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return written


def copy_voices(lines: list[scenario.Line]) -> int:
    target = GAME / "vocal"
    target.mkdir(parents=True, exist_ok=True)
    copied = 0
    for line in lines:
        if not line.voice:
            continue
        source = ROOT / line.voice
        if not source.exists():
            continue
        destination = target / source.name
        if destination.exists() and destination.stat().st_size == source.stat().st_size:
            continue
        shutil.copy2(source, destination)
        copied += 1
    return copied


ROOM_AREA_BGS = {
    "room_area1.jpg": "A000_A005.b01p00@2048x1536.png",
    "room_area2.jpg": "A000_A005.b00p00@2048x1536.png",
    "room_area3.jpg": "A000_A005.b02p00@2048x1536.png",
    "room_area1_eve.jpg": "A000_A005.b07p00@2048x1536.png",
    "room_area2_eve.jpg": "A000_A005.b06p00@2048x1536.png",
    "room_area3_eve.jpg": "A000_A005.b08p00@2048x1536.png",
    "room_area1_night.jpg": "A000_A005.b13p00@2048x1536.png",
    "room_area2_night.jpg": "A000_A005.b12p00@2048x1536.png",
    "room_area3_night.jpg": "A000_A005.b14p00@2048x1536.png",
}


def _write_pillarboxed_bg(source: Path, destination: Path) -> None:
    """Write a 16:9 edge-filled background preserving the exact 4:3 center stage."""
    visual.write_edgefilled_bg(source, destination)


def prepare_backgrounds(entries: list[visual.BgEntry], used: set[int]) -> int:
    """Resize the used backgrounds into the WebGAL background folder."""
    target = GAME / "background"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir(exist_ok=True)
    by_index = {entry.index: entry for entry in entries}
    mapping = {str(i): by_index[i].png for i in sorted(used) if i in by_index}
    manifest = target / "bg-map.json"
    previous = {}
    if manifest.exists():
        try:
            previous = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}
    stale = previous != mapping or visual.stage_style_stale(target)
    written = 0
    for index in sorted(used):
        entry = by_index.get(index)
        if entry is None:
            continue
        source = BG_SOURCE_DIR / entry.png
        if not source.exists():
            continue
        destination = target / f"bg{index:03d}.jpg"
        if not stale and destination.exists() and destination.stat().st_mtime >= source.stat().st_mtime:
            continue
        _write_pillarboxed_bg(source, destination)
        written += 1
    for name, src_name in ROOM_AREA_BGS.items():
        source = BG_SOURCE_DIR / src_name
        destination = target / name
        if not source.exists():
            continue
        if not stale and destination.exists() and destination.stat().st_mtime >= source.stat().st_mtime:
            continue
        _write_pillarboxed_bg(source, destination)
        written += 1
    manifest.write_text(json.dumps(mapping, indent=1), encoding="utf-8")
    visual.write_stage_style_marker(target)
    return written


def prepare_videos() -> dict[str, int]:
    """Copy all remastered 60fps PS2 videos into game/video (2400x1080 wide for OP/ED if present)."""
    target_dir = GAME / "video"
    target_dir.mkdir(parents=True, exist_ok=True)
    videos = 0
    written = 0
    for movie_id in range(0x0900, 0x0943):
        group = movie_id & 0xFFE0
        stem = f"A{group:03X}_A{movie_id:03X}"
        wide = VIDEO_HD_DIR / f"{stem}@2400x1080_60fps.mp4"
        source = wide if (movie_id in (0x0900, 0x0935) and wide.is_file()) else VIDEO_HD_DIR / f"{stem}@1440x1080_60fps.mp4"
        if not source.is_file():
            continue
        name = OPENING_NAME if movie_id == 0x0900 else f"movie_{movie_id:04x}.mp4"
        target = target_dir / name
        videos += 1
        if not target.exists() or target.stat().st_size != source.stat().st_size:
            shutil.copy2(source, target)
            written += 1
    return {"videos": videos, "written": written}


def copy_opening() -> None:
    prepare_videos()


def write_title() -> Path:
    """Compose the 16:9 Title artwork from authentic PS2 Chobits disc visuals."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

    width, height = BG_STAGE
    if TITLE_HERO.is_file():
        with Image.open(TITLE_HERO) as raw_hero:
            # Trim painterly white edge teeth cleanly from all four sides.
            inner = raw_hero.crop((165, 145, 1885, 1388)).convert("RGB")
        hero_w = round(inner.width * (height / inner.height))
        hero = inner.resize((hero_w, height), Image.Resampling.LANCZOS)
        paste_x = width - hero_w
        mirror_left = ImageOps.mirror(hero.crop((0, 0, max(1, paste_x + 32), height)))
        backdrop = Image.new("RGB", (width, height))
        backdrop.paste(mirror_left.resize((paste_x + 32, height), Image.Resampling.BILINEAR), (0, 0))
        backdrop.paste(hero, (paste_x, 0))
        blurred = backdrop.filter(ImageFilter.GaussianBlur(radius=42))
        c_arr = (
            np.asarray(blurred, dtype=np.float32) * 0.55
            + np.array([255.0, 245.0, 249.0], dtype=np.float32) * 0.45
        )

        if TITLE_WATERMARK.is_file():
            with Image.open(TITLE_WATERMARK) as raw_wm:
                wm = raw_wm.convert("RGB").resize((1440, height), Image.Resampling.LANCZOS)
            wm_arr = np.asarray(wm, dtype=np.float32)
            c_arr[:, :960, :] = c_arr[:, :960, :] * 0.85 + wm_arr[:, :960, :] * 0.15

        hero_arr = np.asarray(hero, dtype=np.float32)
        feather_w = min(360, hero_w // 3)
        alpha = np.ones((height, hero_w, 1), dtype=np.float32)
        ramp = np.linspace(0.0, 1.0, feather_w, dtype=np.float32)
        ramp = ramp * ramp * (3.0 - 2.0 * ramp)
        alpha[:, :feather_w, 0] = ramp[None, :]
        c_arr[:, paste_x:width, :] = c_arr[:, paste_x:width, :] * (1.0 - alpha) + hero_arr * alpha

        scrim_w = 700
        s_ramp = np.linspace(1.0, 0.0, scrim_w, dtype=np.float32) ** 1.5
        s_alpha = (s_ramp * 0.52)[None, :, None]
        c_arr[:, :scrim_w, :] = c_arr[:, :scrim_w, :] * (1.0 - s_alpha) + 255.0 * s_alpha
        stage = Image.fromarray(np.clip(c_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    else:
        stage = Image.new("RGBA", (width, height), (250, 242, 246, 255))

    draw = ImageDraw.Draw(stage)
    logo_bottom = 180
    logo_x, logo_y, logo_w = width - 510, 44, 446
    if TITLE_LOGO.is_file():
        with Image.open(TITLE_LOGO) as raw_logo:
            logo_h = round(raw_logo.height * (logo_w / raw_logo.width))
            logo_img = raw_logo.convert("RGBA").resize((logo_w, logo_h), Image.Resampling.LANCZOS)
        shadow = Image.new("RGBA", (logo_w + 24, logo_h + 24), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).ellipse((12, 12, logo_w + 12, logo_h + 12), fill=(42, 62, 110, 68))
        shadow = shadow.filter(ImageFilter.GaussianBlur(10))
        stage.alpha_composite(shadow, (logo_x - 12, logo_y - 8))
        stage.alpha_composite(logo_img, (logo_x, logo_y))
        logo_bottom = logo_y + logo_h + 12

    font_path = Path("C:/Windows/Fonts/msyhbd.ttc")
    if not font_path.exists():
        font_path = Path("C:/Windows/Fonts/NotoSansSC-VF.ttf")
    if not font_path.exists():
        font_path = Path("C:/Windows/Fonts/msyh.ttc")
    f_title = ImageFont.truetype(str(font_path), 36)
    f_sub = ImageFont.truetype(str(font_path), 22)
    b1 = draw.textbbox((0, 0), TITLE_LINE, font=f_title)
    b2 = draw.textbbox((0, 0), TITLE_SUB, font=f_sub)
    tx1 = logo_x + (logo_w - (b1[2] - b1[0])) // 2
    tx2 = logo_x + (logo_w - (b2[2] - b2[0])) // 2
    ty2 = logo_bottom + 44
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (0, 2)):
        draw.text((tx1 + dx, logo_bottom + dy), TITLE_LINE, font=f_title, fill=(255, 255, 255, 224))
        draw.text((tx2 + dx, ty2 + dy), TITLE_SUB, font=f_sub, fill=(255, 255, 255, 224))
    draw.text((tx1, logo_bottom), TITLE_LINE, font=f_title, fill=(46, 60, 96, 255))
    draw.text((tx2, ty2), TITLE_SUB, font=f_sub, fill=(186, 76, 122, 255))

    target = GAME / "background" / "title.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    stage.convert("RGB").save(target, "PNG")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=0, help="only emit the first N lines")
    parser.add_argument("--keep", action="store_true", help="keep previously generated scenes")
    parser.add_argument("--scripts-output", type=Path,
                        help="write scripts and gameplay tables here without rebuilding media")
    parser.add_argument(
        "--no-flow",
        action="store_true",
        help="ignore the decoded 11 3b jumps (77 flat scenes instead of the branch build)",
    )
    parser.add_argument(
        "--legacy-linear",
        action="store_true",
        help="also emit legacy linear s*.txt scenes alongside the main simflow build",
    )
    args = parser.parse_args()
    args.flow = not args.no_flow

    iso, manifest = disc_image(ROOT)
    elf = load_elf(iso, manifest)
    lines, stats = scenario.load_lines(ROOT)
    fmt_stats = scenario.restore_format_placeholders(elf, lines)
    bg_stats = visual.attach_backgrounds(elf, lines)
    face_stats = visual.attach_faces(elf, lines)
    bgm_stats = visual.attach_bgm(elf, lines)
    voice_table = voice.load_voice_table(elf)
    voice_attach = voice.attach_voices(elf, lines, voice_table)
    stats["voice"] = voice_attach["voice_lines"]
    bg_table = visual.load_bg_table(elf)
    if args.limit:
        lines = lines[: args.limit]
    program = flow.build_program(elf, lines)
    char_stats = visual.attach_characters(elf, lines, program.decoded.figure_retirements)
    face_table = portrait.load_table(elf.read)
    portrait_stats = portrait.attach(lines, program.decoded.faces, face_table)
    if args.no_flow:
        merged = flow.Range(start=flow.CODE_START, end=flow.STREAM_END, lines=list(lines))
        merged.name = "s0001"
        program = flow.Program(
            ranges=[merged], jumps=[], choices=[], decoded=program.decoded,
            weekly=[], gosub_targets=set(), emitted_choices=[], skipped_choices=[],
            line_to_range={line.index: 0 for line in lines},
            name_of_offset={flow.CODE_START: "s0001"}, errors=program.errors,
        )
    ranges = program.ranges
    counters = {
        "gotos": 0, "gosub_calls": 0, "gosub_degraded": 0, "returns": 0,
        "block_ends": 0, "choices": 0, "choice_degraded": 0,
        "self_loops": 0, "goto_degraded": 0, "three_way": 0,
        "three_way_degraded": 0, "figure_unresolved": 0,
        "guarded_gotos_skipped": 0, "backward_gotos_skipped": 0,
    }
    output = args.scripts_output or GAME
    scene_dir = output / "scene"
    scene_dir.mkdir(parents=True, exist_ok=True)
    # Figures first: scene rows name the blink / lip-sync frames that exist.
    sprites = {line.sprite for line in lines if line.sprite is not None}
    FIGURE_FRAMES.clear()
    if args.scripts_output:
        frames = GAME / "figure/chr-map.json"
        FIGURE_FRAMES.update(json.loads(frames.read_text(encoding="utf-8")))
    else:
        sym_sizes: dict[int, int] = {}
        for _name, vaddr, size in simflow.read_symbols(elf):
            if size > 0:
                sym_sizes[vaddr] = max(sym_sizes.get(vaddr, 0), size)
        figures = upchr.build(sprites, GAME / "figure", ROOT, elf.read, symbol_sizes=sym_sizes)
        FIGURE_FRAMES.update(figures["manifest"])
        portraits = portrait.build(
            {line.portrait for line in lines if line.portrait is not None}, GAME / "figure", ROOT
        )
    if not args.keep:
        for old in scene_dir.glob("s*.txt"):
            if old.name != "start.txt" and len(old.stem) > 1 and all(
                c in "0123456789abcdefABCDEF" for c in old.stem[1:]
            ):
                old.unlink()
    total = 0
    if args.legacy_linear:
        for position, rng in enumerate(ranges):
            following = None
            if position + 1 < len(ranges) and ranges[position + 1].start < flow.CODE_END:
                following = ranges[position + 1].name
            total += write_scene(rng, program, following, counters, scene_dir)

    sim = simflow.build(elf, lines, output, {
        "sentence": sentence, "caption_figure": caption_figure,
        "bg_command": bg_command, "bgm_command": bgm_command,
        "figure_command": figure_command, "counters": counters,
    })
    (scene_dir / "start.txt").write_text(
        ";; entry\nchangeScene:D_new.txt;\n", encoding="utf-8"
    )
    if args.scripts_output:
        flowchart.write_flowchart(output)
        print(json.dumps({"scenes": len(ranges), "dialogue_lines": total,
                          "simflow": {k: v for k, v in sim.items() if k != "special_days"}},
                         ensure_ascii=False))
        return
    (GAME / "config.txt").write_text(CONFIG, encoding="utf-8")
    used_voice_pairs: set[tuple[int, int]] = set(tuple(p) for p in sim.get("extra_voices", []))
    # Native UI Bank 17 voice clips: title screen call (0,1) + weekly slot bonuses (10..13, 16..23)
    if 17 in voice_table:
        for ui_clip in (0, 1, 10, 11, 12, 13, 16, 17, 18, 19, 20, 21, 22, 23):
            if 0 <= ui_clip < len(voice_table[17]):
                used_voice_pairs.add((17, ui_clip))
    for line in lines:
        if line.voice and line.voice.startswith("v_") and line.voice.endswith(".ogg"):
            parts = line.voice[2:-4].split("_")
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                used_voice_pairs.add((int(parts[0]), int(parts[1])))
    voice_media = voice.prepare_voices(iso, manifest, voice_table, used_voice_pairs, GAME / "vocal")
    se_codes: set[tuple[int, bool]] = {
        (int(c), bool(lp)) for c, lp in sim.get("se_codes", [])
    } | {(0x80000000 | (i << 8), False) for i in range(16)}
    se_media = se_synth.prepare(se_codes, elf, GAME / "vocal", ROOT)
    write_title()
    video_stats = prepare_videos()
    used_tracks = {line.bgm for line in lines if line.bgm is not None and line.bgm >= 0} | {0, 3, 14, 15, 41, 44, 48} | set(sim.get("bgm_tracks", set()))
    music = audio.prepare(used_tracks, GAME / "bgm")
    ending.prepare_media(elf, GAME, ROOT)
    flowchart.write_flowchart(GAME)
    used = {line.bg for line in lines if line.bg is not None}
    backgrounds = prepare_backgrounds(bg_table, used)
    ui_stats = ui_assets.prepare_ui(iso, manifest, GAME, ROOT, elf=elf)

    dump = ROOT / "local/port/scenes.json"
    dump.parent.mkdir(parents=True, exist_ok=True)
    dump.write_text(
        json.dumps(
            {
                "stats": stats,
                "scenes": [
                    {
                        "name": rng.name,
                        "start": f"0x{rng.start:06x}",
                        "end": f"0x{rng.end:06x}",
                        "lines": len(rng.lines),
                        "is_sub": rng.is_sub,
                        "first": rng.lines[0].as_dict() if rng.lines else None,
                    }
                    for rng in ranges
                ],
                "counters": counters,
                "errors": program.errors,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    assigned = sum(len(rng.lines) for rng in ranges)
    print(json.dumps({
        "scenes": len(ranges),
        "dialogue_lines": total,
        "decoded_lines": len(lines),
        "assigned_lines": assigned,
        "missing_lines": len(lines) - assigned,
        "decode_errors": len(program.decoded.errors),
        "decode_end": f"0x{program.decoded.end:06x}",
        "jumps": len(program.jumps),
        "gotos": sum(1 for jump in program.jumps if jump.kind == "goto"),
        "gosubs": sum(1 for jump in program.jumps if jump.kind == "gosub"),
        "gosub_scenes": sum(1 for rng in ranges if rng.is_sub),
        "gosub_calls_emitted": counters["gosub_calls"],
        "gosub_degraded": counters["gosub_degraded"],
        "gosub_returns": counters["returns"],
        "choices_detected": len(program.choices),
        "choices_emitted": counters["choices"],
        "choices_skipped": len(program.skipped_choices),
        "three_way_jump": counters["three_way"],
        "self_loops": counters["self_loops"],
        "goto_degraded": counters["goto_degraded"],
        "choice_degraded": counters["choice_degraded"],
        "block_ends": counters["block_ends"],
        "choice_scenes": [
            {
                "offset": f"0x{choice.offset:06x}",
                "scene": ranges[program.line_to_range[lines[choice.source].index]].name,
                "targets": [
                    (program.scene_at(target).name if program.scene_at(target) else None)
                    for target in choice.target_offsets
                ],
            }
            for choice in program.emitted_choices
        ],
        "gosub_sites": [
            {
                "call": f"0x{jump.offset:06x}",
                "scene": (program.scene_at(jump.offset).name
                          if program.scene_at(jump.offset) else None),
                "target_scene": (program.scene_at(jump.target).name
                                 if program.scene_at(jump.target) else None),
                "target_lines": (len(program.scene_at(jump.target).lines)
                                 if program.scene_at(jump.target) else 0),
            }
            for jump in program.jumps if jump.kind == "gosub"
        ],
        "voice_lines": stats["voice"],
        "voice_unique": voice_attach["voice_unique"],
        "voice_chi": voice_attach["chi_voiced"],
        "voice_files": voice_media["voice_files"],
        "voice_written": voice_media["voice_written"],
        "voice_missing": voice_media["voice_missing"],
        "voice_errors": voice_media["voice_errors"],
        "speaker_lines": stats["named"],
        "blank_rows_skipped": stats["blank"],
        "bg_changes": bg_stats["changes"],
        "bg_story_changes": bg_stats["story"],
        "bg_room_composites": bg_stats["room"],
        "bg_lines": bg_stats["located"],
        "bg_images": len(used),
        "bg_files_written": backgrounds,
        "scenes_with_bg": sum(1 for rng in ranges if rng.lines and rng.lines[0].bg is not None),
        "bg_table_entries": len(bg_table),
        "char_changes": char_stats["changes"],
        "char_lines": char_stats["lines"],
        "char_distinct": char_stats["distinct"],
        "char_hides": char_stats.get("hides", 0),
        "figure_sprites": figures["sprites"],
        "figure_frames_written": figures["frames"],
        "figure_frames_cached": figures["cached"],
        "figure_blink": figures["blink"],
        "figure_lipsync": figures["lipsync"],
        "figure_missing": figures["missing"],
        "figure_stale_removed": figures["stale_removed"],
        "figure_unresolved": counters["figure_unresolved"],
        "portrait_commands": portrait_stats["commands"],
        "portrait_hides": portrait_stats["hides"],
        "portrait_unresolved": portrait_stats["unresolved"],
        "portrait_lines": portrait_stats["lines"],
        "portrait_distinct": portrait_stats["distinct"],
        "portrait_files": portraits["portraits"],
        "portrait_missing": portraits["missing"],
        "face_changes": face_stats["changes"],
        "face_lines": face_stats["lines"],
        "face_distinct": face_stats["distinct"],
        "bgm_changes": bgm_stats["changes"],
        "bgm_plays": bgm_stats["plays"],
        "bgm_stops": bgm_stats["stops"],
        "bgm_tracks": bgm_stats["tracks"],
        "bgm_files": music["tracks"],
        "bgm_placeholder": music["placeholder"],
        "video_files": video_stats["videos"],
        "video_files_written": video_stats["written"],
        "se": se_media,
        "placeholders_restored": fmt_stats,
        "scenes_with_char": sum(1 for rng in ranges if any(line.sprite is not None for line in rng.lines)),
        "scenes_with_bgm": sum(1 for rng in ranges if any(line.bgm not in (None, -1) for line in rng.lines)),
        "flow_enabled": not args.no_flow,
        "simflow": {k: v for k, v in sim.items() if k != "special_days"},
        "errors": program.errors[:20],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
