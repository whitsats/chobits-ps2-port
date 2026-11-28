"""Ending stills, all 60 PS2 album CGs, thumbnails, and staff graphics."""

from __future__ import annotations

import json
import shutil
import struct
from pathlib import Path

from tools.port import audio
from tools.port.elf import ElfImage
from tools.port.visual import stage_style_stale, write_edgefilled_bg

ALBUM_TABLE = 0x2D01F0
ALBUM_LOCATIONS = 0x2D0010
STAFF_TABLE = 0x2E3400
STAFF_COUNT = 105
STORY_ENDING = "S_01_1114B_00BB"
EXAM_ENDINGS = {f"S_08_{i:03d}": i for i in range(15)}
END_MOVIE = "movie_0935.mp4"
THUMB_SIZE = (576, 324)
TITLE_THUMB_NAME = "ending/thumb/title.webp"

ALBUM_ZH_TITLES: dict[int, str] = {
    0: "他的白衬衫",
    1: "夏日装扮",
    2: "温暖的心情",
    3: "黑与白",
    4: "清新之风",
    5: "可爱又…",
    6: "这可真厉害！",
    7: "？hobit",
    8: "日比谷小姐！？",
    9: "有两个小唧！？",
    10: "需要加热吗？",
    11: "请确认点单",
    12: "守护世界和平",
    13: "中华旗袍娘",
    14: "盛夏芬芳",
    15: "民族风情",
    16: "既漂亮又可爱",
    17: "前辈～！",
    18: "海水是咸的吗？",
    19: "今年好热闹呢",
    20: "贝壳？还是寄居蟹？",
    21: "本须和君！",
    22: "本须和先生…",
    23: "是不可以做的事吗？",
    24: "这个好吃吗？",
    25: "愿心愿成真…",
    26: "不会痛吗？",
    27: "黄金之道",
    28: "这件多少钱？",
    29: "大危机啦！",
    30: "圣诞礼物",
    31: "夏日祭",
    32: "倾注爱意",
    33: "哥哥！",
    34: "小唧就拜托你了",
    35: "稔少爷就拜托你了",
    36: "新保就拜托你了",
    37: "特别收录插画1",
    38: "特别收录插画2",
    39: "特别收录插画3",
    40: "特别收录插画4",
    41: "特别收录插画5",
    42: "特别收录插画6",
    43: "特别收录插画7",
    44: "最后的书页",
    45: "结局·招牌娘",
    46: "结局·一起做早操",
    47: "结局·二人时光",
    48: "结局·小唧也来帮忙",
    49: "结局·遥远的街道",
    50: "结局·乡下生活",
    51: "结局·啊～张嘴",
    52: "结局·歌姬",
    53: "结局·料理电脑人",
    54: "结局·诺贝尔物理学奖",
    55: "结局·明镜止水",
    56: "结局·肌肉No.1！",
    57: "结局·表演时间！",
    58: "结局·幸福婚礼",
    59: "结局·我的老师",
}


def read_all_albums(elf: ElfImage) -> dict[int, tuple[int, str]]:
    """Read all 60 PS2 album entries (`0..59`) mapped to `(flag, zh_title)`."""
    albums: dict[int, tuple[int, str]] = {}
    for index in range(60):
        flag, image, _, _, title = struct.unpack(
            "<HBBII", elf.read(ALBUM_TABLE + index * 12, 12),
        )
        if image != index:
            raise ValueError(f"Unexpected album index mismatch at {index}: {image}")
        raw = elf.read(title, 64).split(b"\0", 1)[0]
        ja_title = raw.decode("cp932", errors="replace")
        albums[index] = (flag, ALBUM_ZH_TITLES.get(index, ja_title))
    if set(albums) != set(range(60)):
        raise ValueError("Unexpected album gallery table")
    return albums


def read_albums(elf: ElfImage) -> dict[int, tuple[int, str]]:
    """Read ending gallery entries (`45..59`) for backward compatibility."""
    return {index: entry for index, entry in read_all_albums(elf).items() if index >= 45}


def album_name(index: int) -> str:
    return f"ending/al{index:02}.jpg"


def album_thumb_name(index: int) -> str:
    return f"ending/thumb/al{index:02}.webp"


def read_staff_cards(elf: ElfImage) -> list[dict[str, int]]:
    # staff_disp advances at +0. name_obj_set selects the texture at +8.
    return [
        {"frames": frames, "image": image}
        for frames, _, _, _, image in (
            struct.unpack("<5h", elf.read(STAFF_TABLE + index * 10, 10))
            for index in range(STAFF_COUNT)
        )
    ]


def write_staff_data(elf: ElfImage, game: Path) -> None:
    (game / "ending-staff.json").write_text(
        json.dumps(read_staff_cards(elf), ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
    )


def _write_thumb(src: Path, dst: Path) -> None:
    from PIL import Image

    if dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime:
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        resized = img.convert("RGB").resize(THUMB_SIZE, Image.Resampling.LANCZOS)
        resized.save(dst, "WEBP", quality=82)


def prepare_media(elf: ElfImage, game: Path, root: Path) -> None:
    png = root / "local/assets/png"
    hd_dir = root / "local/assets/png-hd"
    media = game / "background/ending"
    media.mkdir(parents=True, exist_ok=True)
    force_edgefill = stage_style_stale(game / "background")

    # A000/A00B records are sector aligned; prefer upscaled HD PNGs when available.
    manifest = json.loads((root / "local/assets/manifest.json").read_text(encoding="utf-8"))
    images = {entry["block_offset"]: root / entry["png"]
              for entry in manifest["images"] if entry["source"] == "A000/A00B"}

    all_albums = read_all_albums(elf)
    for index in all_albums:
        hd_src = hd_dir / f"A000_A00B.b{index:02}p00@2048x1536.png"
        source = hd_src if hd_src.is_file() else images[elf.u32(ALBUM_LOCATIONS + index * 8)]
        target = game / "background" / album_name(index)
        if force_edgefill or not target.is_file() or target.stat().st_mtime < source.stat().st_mtime:
            write_edgefilled_bg(source, target)
        _write_thumb(target, game / "background" / album_thumb_name(index))

    title_bg = game / "background/title.png"
    if title_bg.is_file():
        _write_thumb(title_bg, game / "background" / TITLE_THUMB_NAME)

    for index in sorted({card["image"] for card in read_staff_cards(elf)}):
        source = png / f"A000_A010.b{index:02}p00.png"
        target = media / f"staff{index:02}.png"
        if not target.is_file() or target.stat().st_mtime < source.stat().st_mtime:
            shutil.copy2(source, target)

    wide = root / "local/assets/video-hd/A920_A935@2400x1080_60fps.mp4"
    movie = wide if wide.is_file() else root / "local/assets/video-hd/A920_A935@1440x1080_60fps.mp4"
    target = game / "video" / END_MOVIE
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or target.stat().st_size != movie.stat().st_size:
        shutil.copy2(movie, target)

    # Write reference appreciation catalog covering title hero + 60 PS2 album CGs + active BGMs.
    cg_catalog = [
        {
            "file": "title.png",
            "name": "人形电脑天使心 · 主题视觉",
            "series": "default",
            "order": 0,
            "thumb": TITLE_THUMB_NAME,
        },
        *[
            {
                "file": album_name(index),
                "name": title,
                "series": "default",
                "order": index + 1,
                "thumb": album_thumb_name(index),
            }
            for index, (_flag, title) in sorted(all_albums.items())
        ],
    ]
    bgm_dir = game / "bgm"
    bgm_tracks = sorted(
        int(p.stem[3:])
        for p in bgm_dir.glob("bgm*.ogg")
        if p.stem[3:].isdigit()
    ) if bgm_dir.is_dir() else []
    bgm_catalog = [
        {
            "file": audio.track_name(track),
            "name": audio.track_title(track),
            "series": "原声音乐",
            "order": track,
        }
        for track in bgm_tracks
    ]
    (game / "appreciation.json").write_text(
        json.dumps({"cg": cg_catalog, "bgm": bgm_catalog}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
