"""Original game flow ("日程养成" build): one WebGAL scene per scenario label.

The linear build (``compile.write_scene``) plays every block in file order.
The PS2 game instead runs a C state machine (``mainroom_main`` /
``weekly_setting``) that calls ``scenario_set(<label>)`` for the day's events,
the week's activities and so on.  This module rebuilds that layer:

* every ``S_xx_yyy`` symbol (2,614 in ``.symtab``) becomes ``L_<label>.txt``;
  its bytecode is translated instruction by instruction, so ``16 00`` tests
  become ``jumpLabel ... -when=`` and ``11 3b`` / ``11 3c`` become
  ``changeScene`` / ``callScene`` (WebGAL's scene stack returns to the caller
  when a called scene runs off its end, which is exactly ``00`` in the VM);
* the engine state the tests read is kept in WebGAL variables
  (see :data:`VAR_DOC`);
* ``D_*.txt`` is the day loop and ``W_*.txt`` the weekly planner, written
  after ``mainroom_main`` (0x135580) and ``weekly_date_set`` (0x140c70).

Reverse-engineering notes are in ``docs/weekly-system.md``.
"""

from __future__ import annotations

import bisect
import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

from tools.port import audio, ending, flow, portrait, se_synth, ui_assets, visual, voice
from tools.port.elf import ElfImage

DELTA = flow.STREAM_DELTA
CODE_START = flow.CODE_START
STREAM_END = flow.STREAM_END

# ``scenario_wait_button`` (0x14a370): imm -> pad mask.
BUTTON_MASK = {0: 0x9FF, 1: 0x9FF, 2: 0x20, 3: 0x40, 4: 0x80, 5: 0x10,
               6: 0x08, 7: 0x02, 8: 0x04, 9: 0x01}
BUTTON_NAME = {0x20: "同意（ＯＫ）", 0x40: "否定（ＮＧ）", 0x80: "确认", 0x10: "菜单",
               0x08: "走近查看", 0x02: "向右转", 0x04: "切换视角", 0x01: "向左转",
               0x9FF: "继续"}
# What the game's own hint says (S_01_0405_00, 系统提示): 同意表示ＯＫ、
# 否定表示ＮＧ、保持沉默.  The scripts poll imm 4 / imm 3 for those.
BUTTON_LABEL = {4: "同意（ＯＫ）", 3: "否定（ＮＧ）"}
SILENCE_LABEL = "保持沉默"

# ``fctrl_init`` presets (``init_set_data`` until the 803 terminator).
INIT_FLAGS = (42, 220, 250, 252, 253, 254, 256)

# Activity codes in ``bcha_work+0x2c[weekday]`` (= sel style id - 173).
ACT_JOB, ACT_SCHOOL, ACT_BOTH, ACT_OUT, ACT_OUT_CHII, ACT_ROOM, ACT_EXAM = 1, 2, 3, 4, 5, 6, 7
ACT_NAME = {ACT_JOB: "打工", ACT_SCHOOL: "补习班", ACT_BOTH: "补习班＋打工",
            ACT_OUT: "外出溜达", ACT_OUT_CHII: "和小唧外出", ACT_ROOM: "在房间度过",
            ACT_EXAM: "模拟考试"}
SCHEDULE_LABEL = {ACT_JOB: "S_00_100", ACT_SCHOOL: "S_00_200",
                  ACT_BOTH: "S_00_500", ACT_EXAM: "S_00_600"}
# ``sel_style_data`` lists (index = flag 402 + special-day style, max 4).
STYLE_LISTS = (
    (ACT_SCHOOL, ACT_OUT, ACT_ROOM),
    (ACT_JOB, ACT_SCHOOL, ACT_BOTH, ACT_OUT, ACT_ROOM),
    (ACT_EXAM, ACT_OUT, ACT_ROOM),
    (ACT_EXAM, ACT_JOB, ACT_OUT, ACT_ROOM),
    (ACT_EXAM,),
)
CHI_STYLE_LISTS = (
    (ACT_SCHOOL, ACT_OUT, ACT_ROOM),
    (ACT_JOB, ACT_SCHOOL, ACT_BOTH, ACT_OUT, ACT_OUT_CHII, ACT_ROOM),
    (ACT_EXAM, ACT_OUT, ACT_ROOM),
    (ACT_EXAM, ACT_JOB, ACT_OUT, ACT_OUT_CHII, ACT_ROOM),
    (ACT_EXAM,),
)
# Keep the four ordinary reel cards and honour the weekly calendar's
# unlock and exam restrictions.
SLOT_CARDS = (ACT_SCHOOL, ACT_ROOM, ACT_JOB, ACT_OUT, ACT_EXAM)
FLAG2COUNT = 0x2CAB30  # ``flag2count_data``: 51 x u16, the flag each item count drives
POINT_DATA = 0x299540  # 26 x 12B: name offset, icon size, flag id, x, y, group
MAP_NAME_BASE = 0x2E0000  # 16-byte SJIS name records addressed by the offset
MAP_POINT_PTR = 0x299390  # 26 pointers to the per-location (date-key, scene) tables
MAP_SCENARIO_PTR = 0x296E80  # 222 scenario pointers indexed by the table value
# Person events. ``person_point_ptr`` (0x2979A0) points at six schedules
# (map_name0..5_data).  ``person_mp_set`` (0x136fd0) calls ``person_mp_search``
# (0x136e90) for each slot and stores the point index in ``person_map_point``
# (0x2e9c28, 6 B); ``get_map_scenario`` (0x137090) then prefers that point's
# person scenario over the regular location table.
PERSON_POINT_PTR = 0x2979A0
PERSON_SLOTS = 6
ROOM_HIT_DATA = 0x26D7A0  # ``mainroom_hit_data``: 3 x {rects, count, scenarios}
# Object names are the ones the original reaction scenes teach: S_05_007 ->
# L_S_05_225「这里是厨房」, 008 -> L_S_05_254「这里是壁橱」, 009 -> 214「这个叫做
# 电视机」, 010 -> 280「放电视机的电视柜」, 011 -> 243「夹克口袋里」, 012 ->
# 260「小人书秘密基地」/261「５００元硬币」, 013 -> 232「这里是窗户」, 006 -> 294
# 「这里是卫生间」. S_05_005 has
# no naming scene (203/204/201X are generic「你能认得吗」).
ROOM_HIT_NAMES = {
    "S_05_005": "其他物件",
    "S_05_006": "卫生间",
    "S_05_007": "厨房",
    "S_05_008": "壁橱",
    "S_05_009": "电视机",
    "S_05_010": "电视柜",
    "S_05_011": "夹克口袋",
    "S_05_012": "小人书秘密基地",
    "S_05_013": "窗户",
}
MAP_POINT_ZH = {
    "ガブ城ヶ崎前": "卡布城崎前",
    "新保の部屋": "新保的房间",
    "千歳の部屋": "千岁的房间",
    "北板橋２丁目": "北板桥2丁目",
    "服部公園": "服部公园",
    "美坂神社": "美坂神社",
    "田中屋": "田中屋",
    "美坂４丁目": "美坂4丁目",
    "南板橋５丁目": "南板桥5丁目",
    "西板橋５丁目": "西板桥5丁目",
    "山谷書店": "山谷书店",
    "チロル": "喜乐乐",
    "国分寺邸": "国分寺宅",
    "エースビデオ": "王牌影音店",
    "ゆ～ゆ～ランド": "悠游浴场",
    "ブルーローズ": "蓝玫瑰酒吧",
    "東板橋駅": "东板桥站",
    "駅前広場": "站前广场",
    "デゥカリオン": "丢卡利翁",
    "ゴールドアップ": "黄金加成",
    "フードセンター": "美食中心",
    "中板橋１丁目": "中板桥1丁目",
    "中板橋３丁目": "中板桥3丁目",
    "南板橋３丁目": "南板桥3丁目",
    "洋羅屋": "洋罗屋",
    "ららら": "啦啦啦",
}
SHOP_LABEL_ZH = {
    "ＤＱ－ＰＯＰ": "DQ流行",
    "ＤＱ－ＰＯＰ・増刊号": "DQ-POP·增刊号",
}
SD_TABLE = 0x29EE40  # ``sd_date_scenario_data``: 18 x {u16 key, u8 style, u8, ptr}
# Shops. ``str_shop_menu`` (0x2E08E0) is 26 records of 20 bytes:
#   +0 s16 shop id (sfunc_shop 0x161380 compares it with the argument that
#        scenario_function passes as (high << 8) | low, 0x15d25c)
#   +2 u8  item count, +3 pad
#   +4 ptr array of item label scripts (each starts with ``11 3b`` and jumps
#        through story_change_table 0x2CABA0 to a script whose 0x12 string is
#        the row text, 0x14 the description and 11 15/16/17/18 set c1..c4)
#   +8 buy prompt script, +0xC after-purchase script, +0x10 farewell script
STR_SHOP_MENU = 0x2E08E0
STR_SHOP_ENTRIES = 26
STR_SHOP_STRIDE = 20
STORY_CHANGE_TABLE = 0x2CABA0
SHOP_FUNC_ID = 6  # scenario_function jump table 0x2e7f10 entry 6 -> sfunc_shop
SD_COUNT = 18
WEEKDAY = "一二三四五六日"  # 4/1 is day 0 of ``what_day_of_the_week``; 4/3 is 水

VAR_DOC = """\
;; Variables (all GameVar):
;;   mo dy dn wd date hour tc mi1 pmo  date: month 4..15 (13=Jan), day,
;;        day number from 4/1, weekday 0..6, BCD MMDD as the VM sees it,
;;        hour, time category hour/8, max(mo-4,1), display month
;;   p0..p15  bcha_work+0x3c params (0..1024)   m0 m1  money
;;   c0..c7   scenario_count   s5c s5e  bcha_work+0x5c/0x5e
;;   fN  flags   itN  item counts   a0..a6  week schedule   act  today's activity
;;   rnd g    scratch: random / get_hideki_abcde"""


@dataclass
class Ins:
    pos: int
    size: int
    kind: str  # text cmd if jmp face wait str end op
    sub: int = 0
    data: bytes = b""
    target: int | None = None


@dataclass
class Label:
    name: str
    start: int
    end: int
    ins: list[Ins] = field(default_factory=list)


def read_symbols(elf: ElfImage) -> list[tuple[str, int, int]]:
    symtab = next(s for s in elf.sections if s.etype == 2)
    strtab = elf.sections[[s.name for s in elf.sections].index(".strtab")]
    out = []
    for pos in range(symtab.offset, symtab.offset + symtab.size, 16):
        name_off, value, size, _info, _other, _shndx = struct.unpack_from("<IIIBBH", elf.data, pos)
        end = elf.data.index(b"\0", strtab.offset + name_off)
        name = elf.data[strtab.offset + name_off:end].decode("latin-1")
        out.append((name, value, size))
    return out


def scenario_labels(elf: ElfImage) -> list[Label]:
    labels = []
    seen = set()
    for name, value, size in read_symbols(elf):
        if not name.startswith("S_") or name in seen:
            continue
        start = value - DELTA
        if not CODE_START - 0x1000 <= start < STREAM_END or size <= 0:
            continue
        seen.add(name)
        labels.append(Label(name=name, start=start, end=start + size))
    labels.sort(key=lambda label: label.start)
    # ``.symtab`` sizes stop short of code that is only reached by falling
    # through or jumping past the first block (342 lines, e.g. after
    # S_06_030), so each label runs to the next distinct label address.
    starts = sorted({label.start for label in labels})
    for label in labels:
        index = bisect.bisect_right(starts, label.start)
        if index < len(starts) and starts[index] > label.end:
            label.end = starts[index]
    return labels


def decode_range(data: bytes, start: int, end: int) -> list[Ins]:
    out: list[Ins] = []
    pos = start
    while pos < end:
        op = data[pos]
        if op == 0x11:
            sub = data[pos + 1]
            size = flow.command_length(data, pos)
            out.append(Ins(pos, size, "cmd", sub, data[pos + 2:pos + size]))
            pos += size
        elif op == 0x16:
            kind = data[pos + 1]
            if kind == 0:
                skip = int.from_bytes(data[pos + 8:pos + 10], "big")
                out.append(Ins(pos, 10, "if", 0, data[pos + 2:pos + 8], pos + 10 + skip))
                pos += 10
            elif kind == 3:
                skip = int.from_bytes(data[pos + 2:pos + 4], "big", signed=True)
                out.append(Ins(pos, 4, "jmp", 0, b"", pos + 4 + skip))
                pos += 4
            else:
                out.append(Ins(pos, 1, "op"))
                pos += 1
        elif op == 0x10:
            out.append(Ins(pos, 4, "face", 0, data[pos + 1:pos + 4]))
            pos += 4
        elif op == 0x15:
            out.append(Ins(pos, 2, "wait"))
            pos += 2
        elif op == 0x12:
            stop = data.find(b"\0", pos + 1)
            out.append(Ins(pos, stop + 1 - pos, "str"))
            pos = stop + 1
        elif op in (0x13, 0x14):
            out.append(Ins(pos, 1, "op"))
            pos += 1
        elif op == 0x00:
            out.append(Ins(pos, 1, "end"))
            pos += 1
        else:
            stop = data.find(b"\x0a\x00", pos)
            if stop < 0 or stop >= end + 0x400:
                stop = end
            out.append(Ins(pos, stop + 2 - pos, "text"))
            pos = stop + 2
    return out


# ---------------------------------------------------------------------------
# expressions


def _s32(raw: bytes) -> int:
    return int.from_bytes(raw, "big", signed=True)


class Ctx:
    def __init__(self, labels_by_offset: dict[int, str], change_names: dict[int, str]):
        self.labels_by_offset = labels_by_offset
        self.change_names = change_names
        self.flags: set[int] = set(INIT_FLAGS)
        self.items: set[int] = set()
        self.stats: dict[str, int] = {}
        self.buttons: dict[str, int] = {}
        self.functions: dict[str, int] = {}
        self.item_flags: dict[int, int] = {}
        self.flag_to_item: dict[int, int] = {}
        self.extra_voices: set[tuple[int, int]] = set()
        self.bgm_tracks: set[int] = set()
        self.se_codes: set[tuple[int, bool]] = set()
        self.se_valid = None
        # ``mainroom_hit_data`` areas: each entry is the ordered list of
        # original scenario labels behind the room's background hit boxes.
        self.room_hits: list[list[str]] = []
        # Outing map points: [[(threshold, scene label), ...], ...] x 26.
        self.map_points: list[list[tuple[int, str]]] = []
        # Shops from str_shop_menu (0x2e08e0), each bound to the S_02_* scene
        # whose scenario_function 6 call carries its id.
        self.shops: list[dict] = []
        # ja -> zh rows of data/translation_pc.jsonl, for the shop dialogues.
        self.translations: dict[str, str] = {}
        # Item ids listed in flag2count_data (they own a count variable).
        self.count_ids: set[int] = set()
        # Drawn map points: id/name/x/y/group from point_data.
        self.map_ui: list[dict] = []
        # Person schedules: six lists of (key, point, scenario, flags).
        self.person_tables: list[list[dict]] = []
        self.albums: dict[int, tuple[int, str]] = {}
        self.ending_albums: dict[int, tuple[int, str]] = {}
        # Pull-down menu categories and items from str_pull_down_menu (0x2ca1c0).
        self.icon_menus: list[dict] = []

    def count(self, key: str, n: int = 1) -> None:
        self.stats[key] = self.stats.get(key, 0) + n


def source_var(ctx: Ctx, src: int, imm: int) -> tuple[list[str], str | None]:
    """Value expression for a ``16 00`` source (None for the button source)."""
    if src < 16:
        return [], f"p{src}"
    if src == 16:
        return [], "m0"
    if src == 17:
        return [], "m1"
    if src == 18:
        return [], "(m0+m1)"
    if src == 19:
        item = (imm >> 16) & 0xFFFF
        ctx.items.add(item)
        return [], f"it{item}"
    if 20 <= src <= 27:
        return [], f"c{src - 20}"
    if src == 31:
        return [], "date"
    if src == 32:
        return [], "tc"
    if src == 33:
        return ["setVar:rnd=random(0,32767);"], "rnd"
    if src == 35:
        return grade_lines(), "g"
    if src == 37:
        return [], "s5c"
    if src == 38:
        return [], "s5e"
    return [], None


def grade_lines() -> list[str]:
    # get_hideki_abcde: 4 - (p0 / max(months since April, 1)) / 5, floored, >= 0
    return [
        "setVar:g=(p0)/(mi1)/5;",
        "setVar:g=4-((g)-(g)%1);",
        "setVar:g=0 -when=g<0;",
    ]


def condition(ctx: Ctx, args: bytes) -> tuple[list[str], str | None]:
    src, cmp = args[0], args[1]
    imm = _s32(args[2:6])
    if src in (28, 29, 30, 36):
        ctx.flags.add(imm)
        return [], (f"f{imm}==0" if cmp == 2 else f"f{imm}==1")
    pre, value = source_var(ctx, src, imm)
    if value is None:
        return pre, None
    if src == 19:
        imm &= 0xFFFF
    ops = {1: "==", 2: "!=", 3: ">=", 4: "<=", 5: ">", 6: "<"}
    if cmp == 0:
        return pre, f"(({value})&{imm})!=0"
    if cmp in ops:
        return pre, f"{value}{ops[cmp]}{imm}"
    return pre, "true"


def clamp(var: str, low: int, high: int) -> list[str]:
    return [f"setVar:{var}={low} -when={var}<{low};", f"setVar:{var}={high} -when={var}>{high};"]


def command_lines(ctx: Ctx, ins: Ins) -> list[str]:
    sub, data = ins.sub, ins.data
    if sub < 0x10:
        value = int.from_bytes(data[:2], "big", signed=True)
        return [f"setVar:p{sub}=p{sub}+({value});"] + clamp(f"p{sub}", 0, 1024)
    if sub in (0x10, 0x11, 0x12):
        value = _s32(data[:4])
        var = "m1" if sub == 0x11 else "m0"
        return [f"setVar:{var}={var}+({value});"]
    if sub == 0x13:
        item, count = data[0], int.from_bytes(data[1:2], "big", signed=True)
        ctx.items.add(item)
        rows = [f"setVar:it{item}=it{item}+({count});"] + clamp(f"it{item}", 0, 100)
        flag = ctx.item_flags.get(item)
        if flag is not None:  # item_count_add keeps the item's flag in step
            ctx.flags.add(flag)
            rows += [f"setVar:f{flag}=0 -when=it{item}<=0;", f"setVar:f{flag}=1 -when=it{item}>0;"]
        return rows
    if 0x14 <= sub <= 0x1B:
        var = f"c{sub - 0x14}"
        value = int.from_bytes(data[:2], "big", signed=True)
        mode = data[2]
        pre: list[str] = []
        operand = f"({value})"
        if mode & 0x40:
            index = value
            if 0 <= index < 16:
                operand = f"p{index}"
            elif 20 <= index < 28:
                operand = f"c{index - 20}"
            elif index == 33:
                pre, operand = ["setVar:rnd=random(0,32767);"], "rnd"
            elif index == 37:
                operand = "s5c"
            elif index == 38:
                operand = "s5e"
            elif index == 35:
                pre, operand = grade_lines(), "g"
        op = mode & ~0x40 & 0xFF
        guard = ""
        if mode & 0x40:
            # WebGAL's setVar only substitutes identifiers between + - * / ( );
            # after & | % a bare name would stay literal, so parenthesise it.
            operand = f"({operand})"
            if op in (4, 5):  # the VM skips x/0 and x%0
                guard = f" -when={operand.strip('()')}!=0"
        if op == 0:
            expr = f"{var}+{operand}"
        elif op == 1:
            expr = operand
        elif op == 2:
            expr = f"{var}-{operand}"
        elif op == 3:
            expr = f"({var})*{operand}"
        elif op == 4:
            expr = f"(({var})-({var})%{operand})/{operand}"
        elif op == 5:
            expr = f"({var})%{operand}"
        elif op == 6:
            expr = f"({var})&{operand}"
        elif op == 7:
            expr = f"({var})|{operand}"
        else:
            return [f";; count op {mode:#x} ignored"]
        if op in (4, 5) and operand == "(0)":
            return [";; division by zero ignored"]
        return pre + [f"setVar:{var}={expr}{guard};"]
    if sub in (0x1C, 0x1E, 0x24, 0x1D):
        number = int.from_bytes(data[:2], "big")
        ctx.flags.add(number)
        rows = [f"setVar:f{number}={0 if sub == 0x1D else 1};"]
        if sub != 0x1D and number in (334, 335):
            album_idx = number - 326
            if album_idx in ctx.albums:
                _flag, title = ctx.albums[album_idx]
                rows.append(
                    f"unlockCg:{ending.album_name(album_idx)} -name={title} "
                    f"-series=default -order={album_idx + 1} -thumb={ending.album_thumb_name(album_idx)};"
                )
        return rows
    if sub == 0x20:
        value = int.from_bytes(data[:2], "big")
        hour = {0: 23, 1: 8, 2: 16, 3: 1, 4: 22}.get(value)
        if hour is None:
            return []
        return [f"setVar:hour={hour};", f"setVar:tc={hour // 8};"]
    if sub in (0x25, 0x26):
        var = "s5c" if sub == 0x25 else "s5e"
        value = int.from_bytes(data[:2], "big", signed=True)
        return [f"setVar:{var}={var}+({value});"] + clamp(var, 0, 1024)
    if sub == 0x3A:
        key = data[:2].hex()
        ctx.functions[key] = ctx.functions.get(key, 0) + 1
        return [f";; scenario_function {data.hex()} (not ported)"]
    return []


# ---------------------------------------------------------------------------
# label translation


def _unconditional(row: str) -> bool:
    return (row.startswith(("jumpLabel:", "changeScene:", "choose:"))
            and " -when=" not in row)


def wake_exploration_rows() -> list[str]:
    # 0x15cddc tests bit 2 (occupied pixel), not the part ID in the high byte.
    rows = ["setVar:c0=0;", "label:explore_start;",
            "changeBg:bg009.jpg -next;", "changeFigure:chr068.png -next;",
            "miniAvatar:none -next;",
            "choose:观察脸庞:click_face | 查看绷带:click_chest | 检查电源开关:click_switch | "
            "检查其他部位:click_other;"]
    for name, part in (("face", 1), ("chest", 2), ("switch", 3), ("other", 0)):
        rows += [f"label:click_{name};", f"setVar:c1={part};", "jumpLabel:explore_hit;"]
    return rows + ["label:explore_hit;", "setVar:c0=c0+1;",
                   "jumpLabel:wake_now -when=c0>=6;",
                   "callScene:L_S_01_0401_16A.txt;", "jumpLabel:explore_start;",
                   "label:wake_now;", "setVar:hour=22;", "setVar:tc=2;",
                   "changeScene:L_S_01_0401_24.txt;"]


class LabelWriter:
    def __init__(self, ctx: Ctx, helpers: dict, label: Label, rows: list, row_offsets: list[int],
                 data: bytes, next_label: str | None):
        self.ctx = ctx
        self.h = helpers
        self.label = label
        self.rows = rows
        self.row_offsets = row_offsets
        self.data = data
        self.next_label = next_label
        self.out: list[str] = []
        self.state: dict[str, object] = {}
        self.lines_written = 0
        self.active_album: int | None = None

    def local(self, offset: int) -> str:
        return f"a{offset:06x}"

    def scene_of(self, offset: int) -> str | None:
        return self.ctx.labels_by_offset.get(offset)

    def jump_to(self, target: int, when: str | None = None) -> str:
        suffix = f" -when={when}" if when else ""
        if self.label.start <= target < self.label.end and target in self.boundaries:
            self.targets.add(target)
            return f"jumpLabel:{self.local(target)}{suffix};"
        if target >= self.label.end or target < self.label.start:
            other = self.scene_of(target)
            if other:
                return f"changeScene:L_{other}.txt{suffix};"
            if target >= self.label.end:
                return f"jumpLabel:_E{suffix};"
        # inside but not on an instruction boundary: next instruction
        following = [b for b in self.sorted_bounds if b >= target]
        self.ctx.count("misaligned_jumps")
        if following:
            self.targets.add(following[0])
            return f"jumpLabel:{self.local(following[0])}{suffix};"
        return f"jumpLabel:_E{suffix};"

    def emit_text(self, start: int, stop: int) -> None:
        # start - 1: the inventory starts some records on the last byte of the
        # preceding ``11 31`` (voice ids ending in 0x0a)
        lo = bisect.bisect_left(self.row_offsets, start - 1)
        hi = bisect.bisect_left(self.row_offsets, stop)
        for line in self.rows[lo:hi]:
            emitted = self.emit_visuals(line)
            text = self.h["sentence"](line)
            if text:
                previous = self.state.get("stage_sprite")
                row = text if self.active_album is not None else self.h["caption_figure"](text, line, previous, emitted)
                self.out.append(row)
                if self.active_album is None:
                    self.state["stage_sprite"] = line.stage_sprite
                if self.dirty_fx:
                    for fx_var, fx_reset in (
                        ("fxFace", -1), ("fxFaceAnm", -1), ("fxFade", 0), ("fxCam", 0), ("fxRumble", 0)
                    ):
                        if fx_var in self.dirty_fx:
                            self.out.append(f"setVar:{fx_var}={fx_reset};")
                    self.dirty_fx.clear()
                self.lines_written += 1
                self.ctx.covered.add(line.index)
        self.pending_env = None
        self.pending_cam_or_bgfx = False

    def emit_visuals(self, line) -> bool:
        unset = object()
        if self.active_album is None and line.bg is not None and self.state.get("bg", unset) != line.bg:
            command = self.h["bg_command"](line.bg, clear_figures=True)
            if command:
                self.out.append(command)
            if getattr(self, "pending_env", None) is None:
                self.out.append("setVar:fxEnv=-1;")
            if not getattr(self, "pending_cam_or_bgfx", False):
                self.out.extend([
                    "setVar:fxBgZoom=100;",
                    "setVar:fxTint=8421504;",
                    "setVar:fxCam=0;",
                ])
            self.state["bg"] = line.bg
            self.state.pop("sprite", None)
            self.state.pop("stage_sprite", None)
        if line.bgm is not None and self.state.get("bgm", unset) != line.bgm:
            command = self.h["bgm_command"](line.bgm)
            if command:
                self.out.append(command)
            self.state["bgm"] = line.bgm
        if self.active_album is None:
            emitted = self.state.get("sprite", unset) != line.sprite
            if emitted:
                self.out.append(self.h["figure_command"](line.stage_sprite, self.h["counters"]))
                self.state["sprite"] = line.sprite
        else:
            emitted = False
        if self.state.get("portrait", unset) != line.portrait:
            self.out.append("miniAvatar:none;" if line.portrait is None
                            else f"miniAvatar:{portrait.file_name(line.portrait)};")
            self.state["portrait"] = line.portrait
        return emitted

    def button_groups(self) -> dict[int, dict]:
        """Map loop head offset -> {'buttons': [Ins], 'jmp': Ins} for polling loops."""
        groups: dict[int, dict] = {}
        ins = self.label.ins
        for index, item in enumerate(ins):
            if item.kind != "if" or item.data[0] != 34:
                continue
            back = None
            for later in ins[index + 1:]:
                if later.kind == "jmp" and later.target is not None and later.target <= item.pos:
                    back = later
                    break
            if back is None:
                continue
            group = groups.setdefault(back.target, {"buttons": [], "jmp": back})
            group["buttons"].append(item)
        return groups

    def write(self) -> list[str]:
        self.active_se_ch: set[int] = set()
        self.pending_env: int | None = None
        self.pending_cam_or_bgfx: bool = False
        self.dirty_fx: set[str] = set()
        ins = self.label.ins
        ending_number = ending.EXAM_ENDINGS.get(self.label.name)
        story_ending = self.label.name == ending.STORY_ENDING
        self.boundaries = {item.pos for item in ins}
        self.sorted_bounds = sorted(self.boundaries)
        self.targets: set[int] = set()
        groups = self.button_groups()
        suppressed: set[int] = set()
        head_choose: dict[int, str] = {}
        for head, group in groups.items():
            options = []
            for button in group["buttons"]:
                imm = _s32(button.data[2:6])
                mask = BUTTON_MASK.get(imm, 0x9FF)
                name = BUTTON_LABEL.get(imm) or BUTTON_NAME.get(mask, "按键")
                self.ctx.buttons[name] = self.ctx.buttons.get(name, 0) + 1
                self.targets.add(button.pos + 10)
                options.append(f"{name}:{self.local(button.pos + 10)}")
                suppressed.add(button.pos)
            head_ins = next((item for item in ins if item.pos == head), None)
            if head_ins is not None and head_ins.kind == "if" and head_ins.data[0] != 34:
                exit_target = head_ins.target
                if exit_target is not None and exit_target in self.boundaries:
                    self.targets.add(exit_target)
                    options.append(f"{SILENCE_LABEL}:{self.local(exit_target)}")
                suppressed.add(head)
            suppressed.add(group["jmp"].pos)
            head_choose[head] = "choose:" + " | ".join(options) + ";"
            self.ctx.count("button_chooses")

        # a jump can arrive with another picture on screen: restate the
        # background / figure / portrait on the first line after any target
        arrivals = {item.target for item in ins if item.kind in ("if", "jmp")}
        arrivals |= {button.pos + 10 for group in groups.values() for button in group["buttons"]}
        body: list[tuple[int, list[str]]] = []
        prev_beat = False
        for idx, item in enumerate(ins):
            if item.pos in arrivals:
                self.state.clear()
            saved = len(self.out)
            if item.pos in head_choose:
                self.out.append(head_choose[item.pos])
            if item.pos in suppressed:
                pass
            elif item.kind == "text":
                self.emit_text(item.pos, item.pos + item.size)
                prev_beat = False
            elif item.kind == "str":
                self.emit_text(item.pos + 1, item.pos + item.size)
                prev_beat = False
            elif item.kind == "if":
                pre, expr = condition(self.ctx, item.data)
                if expr is None:  # single button poll: never pressed in one frame
                    self.out.append(self.jump_to(item.target))
                    self.ctx.count("button_polls")
                else:
                    self.out.extend(pre)
                    self.out.append(self.jump_to(item.target, f"!({expr})"))
                    self.ctx.count("conditions")
            elif item.kind == "jmp":
                self.out.append(self.jump_to(item.target))
            elif item.kind == "end":
                self.out.append("jumpLabel:_E;")
            elif item.kind == "cmd":
                if item.sub in (0x3B, 0x3C):
                    change_id = int.from_bytes(item.data[:2], "big")
                    target = self.ctx.change_names.get(change_id)
                    if target is None:
                        self.out.append(f";; change {change_id} unresolved")
                        self.ctx.count("unresolved_changes")
                    elif item.sub == 0x3B:
                        if target == self.label.name:
                            # In-place self goto (the original's wait loop): WebGAL would
                            # loop forever on changeScene back to the same scene, so jump
                            # to the first instruction of this scene instead.
                            self.out.append(self.jump_to(self.label.start))
                            self.ctx.count("self_gotos")
                        else:
                            self.out.append(f"changeScene:L_{target}.txt;")
                        self.ctx.count("gotos")
                    else:
                        self.out.append(f"callScene:L_{target}.txt;")
                        self.active_album = None
                        self.state.clear()
                        self.ctx.count("gosubs")
                elif item.sub == 0x2C:
                    self.active_album = None
                    self.out.extend(command_lines(self.ctx, item))
                elif item.sub == 0x2E and len(item.data) >= 2:
                    image = int.from_bytes(item.data[:2], "big")
                    if image in self.ctx.albums:
                        flag, title = self.ctx.albums[image]
                        self.ctx.flags.add(flag)
                        thumb = ending.album_thumb_name(image)
                        order = image + 1
                        if ending_number is not None:
                            # Staff credits clear the old textbox and character. The
                            # still comes from the album archive, not the story BG table.
                            self.out.extend([
                                "bgm:none -next;", "changeFigure:none -next;", "miniAvatar:none -next;",
                                f"changeBg:{ending.album_name(image)} -unlockname={title} -series=default -order={order} -next;",
                                f"unlockCg:{ending.album_name(image)} -name={title} -series=default -order={order} -thumb={thumb};",
                                f"setVar:f{flag}=1;",
                            ])
                        else:
                            self.out.extend([
                                f"changeBg:{ending.album_name(image)} -enterDuration=500 -exitDuration=250 -clearFigureIds=fig-center,fig-left,fig-right -unlockname={title} -series=default -order={order} -next;",
                                f"unlockCg:{ending.album_name(image)} -name={title} -series=default -order={order} -thumb={thumb};",
                                f"setVar:f{flag}=1;",
                            ])
                            self.active_album = image
                            self.state["bg"] = ("album", image)
                            self.state["sprite"] = None
                            self.state["stage_sprite"] = None
                    else:
                        self.out.extend(command_lines(self.ctx, item))
                elif ending_number is not None and item.sub == 0x27:
                    frames = int.from_bytes(item.data, "big")
                    self.out.append(f"wait:{round(frames * 1000 / 60)};")
                    prev_beat = False
                elif item.sub == 0x27:
                    frames = int.from_bytes(item.data[:2], "big") if len(item.data) >= 2 else int.from_bytes(item.data, "big")
                    if prev_beat and frames >= 15:
                        self.out.append(f"wait:{min(500, max(160, round(frames * 1000 / 60)))};")
                    prev_beat = False
                elif item.sub == 0x34 and len(item.data) >= 4:
                    code = int.from_bytes(item.data[:4], "big")
                    if self.ctx.se_valid and self.ctx.se_valid(code):
                        self.ctx.se_codes.add((code, False))
                        self.out.append(f"playEffect:{se_synth.se_filename(code)};")
                        prev_beat = True
                elif item.sub == 0x37 and len(item.data) >= 4:
                    code = int.from_bytes(item.data[:4], "big")
                    ch = item.data[4] if len(item.data) >= 5 else 2
                    if self.ctx.se_valid and self.ctx.se_valid(code):
                        self.ctx.se_codes.add((code, True))
                        self.active_se_ch.add(ch)
                        self.out.append(f"playEffect:{se_synth.se_filename(code)} -id=se_{ch};")
                elif item.sub == 0x38:
                    ch = item.data[2] if len(item.data) >= 3 else 2
                    self.active_se_ch.discard(ch)
                    self.out.append(f"playEffect:none -id=se_{ch};")
                elif item.sub == 0x2B and len(item.data) >= 2:
                    val = int.from_bytes(item.data[:2], "big")
                    if 0 <= val < 19:
                        self.out.extend([f"setVar:fxFace={val};", "setVar:fxSeq=fxSeq+1;"])
                        self.dirty_fx.add("fxFace")
                    else:
                        self.out.extend([f"setVar:fxFaceAnm={val - 19};", "setVar:fxSeq=fxSeq+1;"])
                        self.dirty_fx.add("fxFaceAnm")
                elif item.sub == 0x30 and len(item.data) >= 2:
                    env_id = int.from_bytes(item.data[:2], "big")
                    if 0 <= env_id <= 11:
                        self.pending_env = env_id
                        self.out.append(f"setVar:fxEnv={env_id};")
                elif item.sub == 0x29 and len(item.data) >= 4:
                    b0, b1 = item.data[0], item.data[1]
                    if b1 & 0x80:
                        self.out.extend(["setVar:fxFade=2;", "setVar:fxSeq=fxSeq+1;"])
                        self.dirty_fx.add("fxFade")
                        prev_beat = True
                    elif (b0 & 0x40) and b1 == 0:
                        self.out.extend(["setVar:fxFade=1;", "setVar:fxSeq=fxSeq+1;"])
                        self.dirty_fx.add("fxFade")
                        prev_beat = True
                elif item.sub == 0x2A and len(item.data) >= 5:
                    variant = item.data[0]
                    if variant in (4, 6) and len(item.data) >= 9:
                        sx = int.from_bytes(item.data[5:7], "big")
                        pct = max(100, min(160, round(sx * 100 / 0x1000)))
                        self.out.append(f"setVar:fxBgZoom={pct};")
                        self.pending_cam_or_bgfx = True
                    elif variant == 9:
                        ramp_next = False
                        for nxt in ins[idx + 1 : idx + 3]:
                            if nxt.kind == "cmd" and nxt.sub == 0x2A and len(nxt.data) >= 1 and nxt.data[0] == 9:
                                ramp_next = True
                                break
                            if not (nxt.kind == "cmd" and nxt.sub == 0x27 and int.from_bytes(nxt.data[:2], "big") <= 4):
                                break
                        if not ramp_next:
                            rgb = (item.data[2] << 16) | (item.data[3] << 8) | item.data[4]
                            self.out.append(f"setVar:fxTint={rgb};")
                            self.pending_cam_or_bgfx = True
                elif ending_number is not None and item.sub == 0x31 and len(item.data) >= 4:
                    bank, clip_idx = struct.unpack(">HH", item.data[:4])
                    bank &= 0x0FFF
                    self.ctx.extra_voices.add((bank, clip_idx))
                    self.out.extend([
                        "setTextbox:hide -next;",
                        f"　 -vocal={voice.voice_filename(bank, clip_idx)} -next;",
                    ])
                elif item.sub == 0x35 and len(item.data) >= 4:
                    track = int.from_bytes(item.data[2:4], "big")
                    if track in (7, 23):
                        cmd = self.h["bgm_command"](track)
                        if cmd:
                            self.out.append(cmd)
                        self.state["bgm"] = track
                        self.ctx.bgm_tracks.add(track)
                    else:
                        self.out.extend(command_lines(self.ctx, item))
                elif item.sub == 0x2F and len(item.data) >= 2:
                    self.active_album = None
                    movie_id = int.from_bytes(item.data[:2], "big") & 0x7FFF
                    filename = f"movie_{movie_id:04x}.mp4"
                    clear_fx = [f"playEffect:none -id=se_{ch};" for ch in sorted(self.active_se_ch | {2})]
                    clear_fx += ["setVar:fxEnv=-1;", "setVar:fxFade=0;", "setVar:fxCam=0;", "setVar:fxBgZoom=100;", "setVar:fxTint=8421504;", "setVar:fxRumble=0;"]
                    self.active_se_ch.clear()
                    if story_ending and movie_id == 0x0935:
                        self.out.extend(clear_fx + [f"playVideo:{filename} -skipOff;"])
                        self.state.clear()
                    elif 0x0900 < movie_id <= 0x0942:
                        self.out.extend(clear_fx + [f"playVideo:{filename};"])
                        self.state.clear()
                elif (item.sub == 0x3A and item.data[:8] == bytes.fromhex("0000000cffffffff")
                      and self.label.name in ("S_08_997", "S_08_998")):
                    # -1 takes the short pre-ending date fade (0x15d2b0);
                    # it returns to the selector instead of opening staff.
                    self.out.append("wait:517;")
                elif (item.sub == 0x3A
                      and int.from_bytes(item.data[:4], "big") == 12
                      and (ending_number is not None or story_ending)):
                    route = 15 if story_ending else ending_number
                    if story_ending:
                        self.ctx.flags.add(370)
                        self.out.extend([
                            f"unlockCg:{ending.album_name(44)} -name={ending.ALBUM_ZH_TITLES[44]} -series=default -order=45 -thumb={ending.album_thumb_name(44)};",
                            "setVar:f370=1;",
                        ])
                    clear_fx = [f"playEffect:none -id=se_{ch};" for ch in sorted(self.active_se_ch | {2})]
                    clear_fx += ["setVar:fxEnv=-1;", "setVar:fxFade=0;", "setVar:fxCam=0;", "setVar:fxBgZoom=100;", "setVar:fxTint=8421504;", "setVar:fxRumble=0;"]
                    self.active_se_ch.clear()
                    self.out.extend([
                        *clear_fx,
                        *(["setTextbox:on -next;"] if ending_number is not None else []),
                        f"setVar:endingRoute={route};",
                        f"setVar:endingSeen{route}=1 -global;",
                        "changeScene:D_credits.txt;",
                    ])
                elif (item.sub == 0x3A and self.label.name == "S_01_0401_00"
                      and int.from_bytes(item.data[:4], "big") == 5):
                    self.out.extend(wake_exploration_rows())
                elif item.sub == 0x3A and len(item.data) >= 16:
                    fn = int.from_bytes(item.data[:4], "big")
                    p1 = int.from_bytes(item.data[4:8], "big")
                    p2 = int.from_bytes(item.data[8:12], "big")
                    if fn == 0:
                        self.out.extend(["setVar:fxCam=0;", "setVar:fxBgZoom=100;"])
                    elif fn == 1:
                        scale_hi = (p2 >> 16) & 0xFFFF
                        pct = min(145, round(scale_hi * 100 / 0x1000)) if scale_hi >= 0x1000 else 100
                        self.out.extend(["setVar:fxCam=1;", f"setVar:fxBgZoom={pct};", "setVar:fxSeq=fxSeq+1;"])
                        self.dirty_fx.add("fxCam")
                        self.pending_cam_or_bgfx = True
                        prev_beat = True
                    elif fn == 3:
                        self.out.extend(["setVar:fxCam=3;", "setVar:fxSeq=fxSeq+1;"])
                        self.dirty_fx.add("fxCam")
                        self.pending_cam_or_bgfx = True
                        prev_beat = True
                    elif fn == 4:
                        amp = min(99, max(4, p1))
                        self.out.extend([f"setVar:fxCam={400 + amp};", "setVar:fxSeq=fxSeq+1;"])
                        self.dirty_fx.add("fxCam")
                        self.pending_cam_or_bgfx = True
                        prev_beat = True
                    elif fn in (7, 8, 9, 10):
                        self.out.extend([f"setVar:fxCam={fn};", "setVar:fxSeq=fxSeq+1;"])
                        self.dirty_fx.add("fxCam")
                        self.pending_cam_or_bgfx = True
                        prev_beat = True
                    elif fn == 11:
                        self.out.extend([f"setVar:fxCam={110 + (p2 & 7)};", "setVar:fxSeq=fxSeq+1;"])
                        self.dirty_fx.add("fxCam")
                        self.pending_cam_or_bgfx = True
                    elif fn in (2, 13):
                        key = item.data[:2].hex()
                        self.ctx.functions[key] = self.ctx.functions.get(key, 0) + 1
                    else:
                        self.out.extend(command_lines(self.ctx, item))
                elif item.sub == 0x3E:
                    self.out.extend(["setVar:fxRumble=1;", "setVar:fxSeq=fxSeq+1;"])
                    self.dirty_fx.add("fxRumble")
                else:
                    self.out.extend(command_lines(self.ctx, item))
            body.append((item.pos, self.out[saved:]))
            del self.out[saved:]

        rows = [f";; {self.label.name} 0x{self.label.start:06x}..0x{self.label.end:06x}"]
        for pos, emitted in body:
            if pos in self.targets:
                rows.append(f"label:{self.local(pos)};")
                # a jump may arrive with a different picture; restate on next line
            rows.extend(emitted)
        # drop jumps that can never run (straight after another unconditional
        # exit, e.g. the 00 padding at the end of a block)
        trimmed = []
        for row in rows:
            if (trimmed and _unconditional(trimmed[-1]) and _unconditional(row)):
                continue
            trimmed.append(row)
        rows = trimmed
        last = ins[-1] if ins else None
        falls_through = last is None or last.kind not in ("end", "jmp") and not (
            last.kind == "cmd" and last.sub == 0x3B)
        if falls_through and self.next_label:
            rows.append(f"changeScene:L_{self.next_label}.txt;")
        rows.append("label:_E;")
        return rows


# ---------------------------------------------------------------------------
# driver scenes


def date_advance(mo: str, dy: str, flag: str) -> list[str]:
    lengths = {4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31,
               13: 31, 14: 28, 15: 31}
    rows = [f"setVar:{dy}={dy}+1;", f"setVar:{flag}=0;"]
    for month, days in lengths.items():
        rows.append(f"setVar:{flag}=1 -when={mo}=={month}&&{dy}>{days};")
    rows += [f"setVar:{dy}=1 -when={flag}==1;", f"setVar:{mo}={mo}+1 -when={flag}==1;"]
    return rows


def bcd_date(mo: str, dy: str) -> str:
    return (f"({mo}-({mo})%10)/10*4096+({mo})%10*256+"
            f"({dy}-({dy})%10)/10*16+({dy})%10")


def special_days(elf: ElfImage, names_by_vaddr: dict[int, str]) -> list[dict]:
    out = []
    for index in range(SD_COUNT):
        raw = elf.read(SD_TABLE + index * 8, 8)
        key, style, _pad, pointer = struct.unpack("<HBBI", raw)
        month_index, day_index = key >> 8, key & 0xFF
        month = month_index + 1 if month_index >= 3 else month_index + 13
        out.append({"mo": month, "dy": day_index + 1, "style": style,
                    "label": names_by_vaddr.get(pointer)})
    return out


def reused_activity_rows(slot: int) -> list[str]:
    activity = f"a{slot}"

    def disallowed(styles: range) -> str:
        tests = []
        for style in styles:
            invalid = "&&".join(f"{activity}!={act}" for act in CHI_STYLE_LISTS[style])
            tests.append(f"(sty=={style}&&{invalid})")
        return "||".join(tests)

    return [
        f"setVar:{activity}={ACT_EXAM} -when=sty==4;",
        f"setVar:{activity}={ACT_OUT} -when={activity}=={ACT_OUT_CHII}&&(sty==0||sty==2);",
        f"setVar:{activity}={ACT_ROOM} -when={activity}==0;",
        f"setVar:{activity}={ACT_ROOM} -when={disallowed(range(0, 2))};",
        f"setVar:{activity}={ACT_ROOM} -when={disallowed(range(2, 4))};",
    ]


def weekly_review_rows() -> list[str]:
    reset_choices = ("applyStyle:Choose_Main->Choose_Main,Choose_item_outer->Choose_item_outer,"
                     "Choose_item->Choose_item,Choose_item_disabled->Choose_item_disabled;")
    # Keep the old resume point after the summary. Existing saves from the
    # old review sentence still proceed at the original commit position.
    rows = ["label:done;", "jumpLabel:review_week;", "label:commit_week;",
            reset_choices, "setVar:weekRedo=0;", "setVar:wk=wk+1;", "changeScene:D_next.txt;",
            "label:review_week;"]
    for slot in range(7):
        name = f"weekTitle{slot}"
        rows.append(f"setVar:{name}={ACT_NAME[ACT_ROOM]};")
        for act, label in ACT_NAME.items():
            if act != ACT_ROOM:
                rows.append(f"setVar:{name}={label} -when=a{slot}=={act};")
    rows.append("applyStyle:Choose_Main->Activity_Panel,Choose_item_outer->Activity_Outer,"
                "Choose_item->Activity_Item,Choose_item_disabled->Activity_Disabled;")
    groups = (range(0, 3), range(3, 6), range(6, 7))
    summaries = ["　".join(f"周{WEEKDAY[slot]}：{{weekTitle{slot}}}" for slot in group)
                 for group in groups]
    options = [f"[false]->{summary}:review_week" for summary in summaries]
    options += ["确认日程:commit_week", "重新逐日安排:revise_week"]
    rows += ["choose:" + " | ".join(options) + ";", "label:revise_week;",
             reset_choices, "setVar:weekRedo=1;", "jumpLabel:manual;"]
    return rows


def write_driver(game: Path, specials: list[dict], ctx: Ctx, labels: set[str]) -> list[str]:
    scene = game / "scene"
    written = []

    def put(name: str, rows: list[str]) -> None:
        visual.group_figure_clears(rows)
        (scene / name).write_text("\n".join(rows) + "\n", encoding="utf-8")
        written.append(name)

    # -- new game: initialise every variable the scripts read -----------------
    init = ["setVar:mo=4;", "setVar:dy=1;", "setVar:dn=0;", "setVar:wd=0;",
            "setVar:date=1025;", "setVar:hour=0;", "setVar:tc=0;", "setVar:mi1=1;",
            "setVar:pmo=4;", "setVar:m0=0;", "setVar:m1=0;", "setVar:s5c=0;", "setVar:s5e=0;",
            "setVar:act=0;", "setVar:chiAct=0;", "setVar:rnd=0;", "setVar:g=0;", "setVar:nx=0;",
            "setVar:tmo=4;", "setVar:tdy=1;", "setVar:tdate=0;", "setVar:wk=0;", "setVar:wdn=一;",
            "setVar:sty=0;", "setVar:weekRedo=0;"]
    init += ["setVar:lastIcon=0;", "setVar:openIcon=0;", "setVar:inRoomTouch=0;", "setVar:lastRoomHit=-1;", "setVar:roomHotspotArea=-1;",
             "setVar:lastMap=0;", "setVar:mapKey=0;", "setVar:mapPage=-1;", "setVar:mapPageCount=0;",
             "setVar:shopId=0;", "setVar:shopOpen=0;", "setVar:shopPoint=0;", "setVar:shopSel=-1;",
             "setVar:shopPrice=0;", "setVar:shopCount=0;", "setVar:shopMoney=0;", "setVar:shopSpend=0;", "setVar:shopRest=0;",
             "setVar:slotDay=0;", "setVar:slotAct=0;", "setVar:slotCnt=0;", "setVar:slotBest=0;", "setVar:slotPrev=-1;",
             "setVar:slotJobs=0;", "setVar:slotStreak=0;", "setVar:slotChi=0;", "setVar:slotChis=0;",
             "setVar:slotBonus=0;", "setVar:slotResumeOffset=0;",
             "setVar:fxFace=-1;", "setVar:fxFaceAnm=-1;", "setVar:fxSeq=0;", "setVar:fxEnv=-1;",
             "setVar:fxFade=0;", "setVar:fxCam=0;", "setVar:fxBgZoom=100;", "setVar:fxTint=8421504;",
             "setVar:fxRumble=0;"]
    init += [f"setVar:pr{i}=-1;" for i in range(6)]
    init += [f"setVar:p{i}=0;" for i in range(16)]
    init += [f"setVar:c{i}=0;" for i in range(8)]
    init += [f"setVar:a{i}=0;" for i in range(7)]
    init += [f"setVar:cb{i}=0;" for i in range(7)]
    init += [f"setVar:it{i}=0;" for i in sorted(ctx.items)]
    init += [f"setVar:f{i}={1 if i in INIT_FLAGS else 0};" for i in sorted(ctx.flags)]
    chunk = 540
    parts = [init[i:i + chunk] for i in range(0, len(init), chunk)]
    for number, part in enumerate(parts):
        name = "D_new.txt" if number == 0 else f"D_new{number + 1}.txt"
        following = f"D_new{number + 2}.txt" if number + 1 < len(parts) else "D_day.txt"
        rows = [";; original flow: new game (variable initialisation)"]
        if number == 0:
            rows += VAR_DOC.splitlines()
        put(name, rows + part + [f"changeScene:{following};"])

    # -- day start (mainroom states 64/65) -------------------------------------
    rows = [";; day start: S_DAY_START, then the scheduled activity or the room",
            "playEffect:none -id=se_2;", "playEffect:none -id=se_1;",
            "setVar:fxFace=-1;", "setVar:fxFaceAnm=-1;", "setVar:fxEnv=-1;",
            "setVar:fxFade=0;", "setVar:fxCam=0;", "setVar:fxBgZoom=100;", "setVar:fxTint=8421504;",
            "setVar:fxRumble=0;",
            "setVar:hour=0;", "setVar:tc=0;",
            "callScene:L_S_DAY_START.txt;",
            "changeScene:D_end.txt -when=hour>=22;",
            "setVar:hour=1 -when=hour==0;"]
    rows += [f"setVar:act=a{i} -when=wd=={i};" for i in range(7)]
    rows += [f"setVar:chiAct=cb{i} -when=wd=={i};" for i in range(7)]
    rows += ["changeScene:D_act.txt -when=act!=0;", "changeScene:D_room.txt;"]
    put("D_day.txt", rows)

    # -- activity (state 96..100) ------------------------------------------------
    rows = [";; scheduled activity (schedule_scenario)"]
    for act, label in SCHEDULE_LABEL.items():
        rows.append(f"callScene:L_{label}.txt -when=act=={act};")
    rows += [f"changeScene:D_out.txt -when=act=={ACT_OUT};",
             f"changeScene:D_out.txt -when=act=={ACT_OUT_CHII};",
             f"changeScene:D_room.txt -when=act=={ACT_ROOM};"]
    if "S_00_300" in labels:
        rows.append("callScene:L_S_00_300.txt -when=chiAct==1;")
    rows += ["setVar:hour=22;", "setVar:tc=2;", "changeScene:D_end.txt;"]
    put("D_act.txt", rows)

    # Outing: the original 26-point map drawn from point_data (0x299540). Each
    # point carries (name offset, icon size, flag id, x, y, display group); the
    # group field only decides which on-screen page the port puts a point on
    # (the original lists one area at a time from area_data, 0x299500). The map
    # screen itself is drawn by map-screen.js from game/map.json; the hidden
    # choose below stays as the state machine (and as the keyboard/reader
    # fallback).
    pages = sorted({point["page"] for point in ctx.map_ui})
    page_count = len(pages)
    persons = ctx.person_tables
    shops_by_scene = {shop["scene"]: shop for shop in ctx.shops}
    rows = [";; outing: original 26-point map (point_data / map_point_ptr / person_mp_search)",
            "playEffect:none -id=se_2;", "playEffect:none -id=se_1;",
            "setVar:fxFace=-1;", "setVar:fxFaceAnm=-1;", "setVar:fxEnv=-1;",
            "setVar:fxFade=0;", "setVar:fxCam=0;", "setVar:fxBgZoom=100;", "setVar:fxTint=8421504;",
            "setVar:fxRumble=0;",
            "changeFigure:none -next;", "miniAvatar:none;",
            "label:mapstart;",
            f"bgm:bgm14.ogg -volume=35 -unlockname={audio.track_title(14)} -series=原声音乐 -next;",
            f"setVar:mapPageCount={page_count};",
            f"setVar:mapPage={pages[0]};",
            "jumpLabel:map_persons;"]
    for page in pages:
        points = [point for point in ctx.map_ui if point["page"] == page]
        previous = pages[(pages.index(page) - 1) % page_count]
        following = pages[(pages.index(page) + 1) % page_count]
        options = ["回家:home",
                   f"上一页:map_p{previous}",
                   f"下一页:map_p{following}"]
        options += [f"区域 {other + 1}:map_p{other}" for other in pages if other != page]
        for point in points:
            if point["flag"] is not None and point["flag"] >= 0:
                options.append(f"(f{point['flag']}==1)->地点 {point['id']}:mp{point['id'] - 1}")
            else:
                options.append(f"地点 {point['id']}:mp{point['id'] - 1}")
        rows += [f"label:map_p{page};",
                 f"setVar:mapPage={page};",
                 f"jumpLabel:map_show{page};",
                 f"label:map_show{page};",
                 "choose:" + " | ".join(options) + ";"]
    # get_map_scenario: key = (year << 9) | (month << 5) | slot, with a 0-based
    # month starting at 3 (April) and the year incrementing when the month
    # wraps past December (0x13da50..0x13da64). The port keeps the same month
    # index and uses tc (hour // 8) as the slot; the original slot counter
    # bcha_work+0xa5 is not tracked 1:1 yet.  Like map_disp_init (0x1371f0),
    # the key and the person placements are computed once when the outing
    # opens; scenes that move the clock (e.g. S_02_H96 sets hour=22/tc=2) must
    # not re-pick a different location scenario inside the same visit.
    rows += ["label:map_persons;",
             "setVar:mapKey=(mo-1)*(32)+(dy-1) -when=mo<=12;",
             "setVar:mapKey=512+(mo-13)*(32)+(dy-1) -when=mo>12;",
             "setVar:mapKey=608 -when=mapKey>608;"]
    # person_mp_set: for each of the six slots take the last record of the
    # schedule whose key <= mapKey, then reject it exactly like
    # person_mp_search (played flag already set / required flag missing / the
    # point's own flag id not set).  pr<slot> is then the record index, or -1.
    for slot, records in enumerate(persons):
        following_slot = f"mp_pr{slot + 1}" if slot + 1 < len(persons) else "mp_pr_done"
        rows += [f"label:mp_pr{slot};", f"setVar:pr{slot}=-1;"]
        for index in reversed(range(len(records))):
            rows.append(f"jumpLabel:mp_pr{slot}_{index} -when=mapKey>={records[index]['key']};")
        rows.append(f"jumpLabel:{following_slot};")
        for index, record in enumerate(records):
            rows.append(f"label:mp_pr{slot}_{index};")
            if record["point"] is None:
                rows.append(f"setVar:pr{slot}=-1;")
            else:
                rows.append(f"setVar:pr{slot}={index};")
                if record["setf"] is not None:
                    rows.append(f"setVar:pr{slot}=-1 -when=f{record['setf']}==1;")
                if record["testf"] is not None:
                    rows.append(f"setVar:pr{slot}=-1 -when=f{record['testf']}==0;")
                point_flag = ctx.map_ui[record["point"]]["flag"]
                if point_flag is not None and point_flag >= 0:
                    rows.append(f"setVar:pr{slot}=-1 -when=f{point_flag}==0;")
            rows.append(f"jumpLabel:{following_slot};")
    rows.append("label:mp_pr_done;")
    for page in pages:
        rows.append(f"jumpLabel:map_show{page} -when=mapPage=={page};")
    rows.append(f"jumpLabel:map_show{pages[0]};")
    for index, entries in enumerate(ctx.map_points):
        page = ctx.map_ui[index]["page"]
        point_flag = ctx.map_ui[index]["flag"]
        rows += [f"label:mp{index};", f"setVar:lastMap={index + 1};"]
        if point_flag is not None and point_flag >= 0:
            rows.append(f"jumpLabel:map_p{page} -when=f{point_flag}==0;")
        # get_map_scenario walks person_map_point[0..5] in slot order and takes
        # the first slot whose point matches and whose schedule record still
        # passes the flag tests; only then does it use the location table.
        person_entries = [(slot, record_index)
                          for slot, records in enumerate(persons)
                          for record_index, record in enumerate(records)
                          if record["point"] == index]
        for number, (slot, record_index) in enumerate(person_entries):
            rows.append(f"jumpLabel:mp{index}_p{number} -when=pr{slot}=={record_index};")
        rows.append(f"jumpLabel:mp{index}_loc;")
        for number, (slot, record_index) in enumerate(person_entries):
            record = persons[slot][record_index]
            following_entry = (f"mp{index}_p{number + 1}"
                               if number + 1 < len(person_entries) else f"mp{index}_loc")
            rows.append(f"label:mp{index}_p{number};")
            if record["setf"] is not None:
                rows.append(f"jumpLabel:{following_entry} -when=f{record['setf']}==1;")
            if record["testf"] is not None:
                rows.append(f"jumpLabel:{following_entry} -when=f{record['testf']}==0;")
            point_flag = ctx.map_ui[index]["flag"]
            if point_flag is not None and point_flag >= 0:
                rows.append(f"jumpLabel:{following_entry} -when=f{point_flag}==0;")
            rows.append(f"setVar:f{record['setf']}=1;")
            rows.append(f"callScene:L_{record['scen']}.txt;")
            rows += ["setVar:lastMapScene=lastMap;", f"jumpLabel:map_p{page};"]
        rows.append(f"label:mp{index}_loc;")
        if point_flag is not None and point_flag >= 0:
            rows.append(f"jumpLabel:map_p{page} -when=f{point_flag}==0;")
        # Descending: the last threshold <= key wins, exactly like the original
        # walk in get_map_scenario.
        for slot, (threshold, _label) in reversed(list(enumerate(entries))):
            rows.append(f"jumpLabel:mp{index}_{slot} -when=mapKey>={threshold};")
        rows += ["这里今天没什么特别的。;", f"jumpLabel:map_p{page};"]
        for slot, (threshold, label) in enumerate(entries):
            if label is None:
                rows += [f"label:mp{index}_{slot};",
                         "这里今天没什么特别的。;",
                         f"jumpLabel:map_p{page};"]
                continue
            shop = shops_by_scene.get(label)
            rows += [f"label:mp{index}_{slot};",
                     f"callScene:L_{label}.txt;",
                     "setVar:lastMapScene=lastMap;"]
            if shop is None:
                rows.append(f"jumpLabel:map_p{page};")
            else:
                # The S_02 scene itself ends with scenario_function 6; after
                # its greeting the shop list opens (sfunc_shop 0x161380).
                rows += [f"setVar:shopPoint={index + 1};",
                         f"jumpLabel:shop{shop['id']};"]
    # Shops: str_shop_menu (0x2e08e0) rows, drawn by map-screen.js from
    # game/shop.json.  The hidden choose keeps the state machine in the script
    # and is what a mouse/touch click on a row forwards to.
    for shop in ctx.shops:
        sid = shop["id"]
        items = shop["items"]
        buy = shop["buy"][0] if shop["buy"] else ""
        after = [text for text in shop["after"] if text.strip()]
        leave = shop["leave"][0] if shop["leave"] else ""
        rows += [f"label:shop{sid};",
                 f"setVar:shopId={sid};",
                 "setVar:shopOpen=1;",
                 "setVar:shopSel=-1;",
                 "choose:" + " | ".join(
                     [f"商品 {i}:shop{sid}_{i}" for i in range(len(items))]
                     + [f"出店:shop{sid}_exit"])
                 + ";"]
        for i, item in enumerate(items):
            rows += [f"label:shop{sid}_{i};",
                     f"setVar:shopSel={i};",
                     f"setVar:shopPrice={item['price']};",
                     f"setVar:shopCount={item['count']};",
                     f"jumpLabel:shop{sid}_confirm;"]
        rows += [f"label:shop{sid}_confirm;",
                 "setVar:shopOpen=0;",
                 f"店员「{shop_dialog(buy, ctx.translations, '{shopPrice}')}」;",
                 f"choose:购买:shop{sid}_pay | 放弃:shop{sid}_no;",
                 f"label:shop{sid}_pay;",
                 "setVar:shopMoney=m0+m1;",
                 f"jumpLabel:shop{sid}_poor -when=shopMoney<shopPrice;"]
        for text in after:
            rows.append(f"店员「{shop_dialog(text, ctx.translations)}」;")
        # sfunc_shop 0x161984 spends the price from the first purse and then
        # from the second (pay_money / pay_money+4 via scenario_money_div).
        rows += ["setVar:shopSpend=shopPrice;",
                 "setVar:shopSpend=m0 -when=m0<shopPrice;",
                 "setVar:m0=m0-shopSpend;",
                 "setVar:shopRest=shopPrice-shopSpend;",
                 "setVar:m1=m1-shopRest -when=shopRest>0;"]
        # 0x161864: item_count_add(c1, c3) when c1 is in flag2count_data,
        # otherwise fctrl_set(c1) at 0x161888.
        for i, item in enumerate(items):
            flag_id = item["item"]
            if flag_id in ctx.flag_to_item:
                slot = ctx.flag_to_item[flag_id]
                # item_count_add (0x14a230) maps flag -> count slot 0..50,
                # clamps to 0..100, and keeps the flag synchronized for that item only.
                rows += [
                    f"setVar:it{slot}=it{slot}+{item['count']} -when=shopSel=={i};",
                    f"setVar:it{slot}=0 -when=shopSel=={i}&&it{slot}<0;",
                    f"setVar:it{slot}=100 -when=shopSel=={i}&&it{slot}>100;",
                    f"setVar:f{flag_id}=0 -when=shopSel=={i}&&it{slot}<=0;",
                    f"setVar:f{flag_id}=1 -when=shopSel=={i}&&it{slot}>0;",
                ]
            else:
                rows.append(f"setVar:f{flag_id}=1 -when=shopSel=={i};")
        rows.append(f"店员「{shop_dialog(leave, ctx.translations)}」;")
        rows += ["setVar:shopId=0;", "jumpLabel:map_back;",
                 f"label:shop{sid}_poor;",
                 f"店员「{shop_dialog(shop['poor'], ctx.translations)}」;",
                 f"jumpLabel:shop{sid};",
                 f"label:shop{sid}_no;",
                 f"店员「{shop_dialog(shop['cancel'], ctx.translations)}」;",
                 f"jumpLabel:shop{sid};",
                 f"label:shop{sid}_exit;",
                 f"店员「{shop_dialog(leave, ctx.translations)}」;",
                 "setVar:shopId=0;",
                 "jumpLabel:map_back;"]
    rows.append("label:map_back;")
    rows += [f"jumpLabel:map_p{page} -when=mapPage=={page};" for page in pages]
    rows.append(f"jumpLabel:map_p{pages[0]};")
    rows += ["label:home;", "setVar:mapPage=-1;"]
    if "S_00_300" in labels:
        rows.append("callScene:L_S_00_300.txt -when=chiAct==1;")
    rows += ["setVar:hour=22;", "setVar:tc=2;",
             "回家了。;", "changeScene:D_end.txt;"]
    put("D_out.txt", rows)

    def room_bg_rows(area_num: int) -> list[str]:
        return [
            f"changeBg:room_area{area_num}.jpg -enterDuration=120 -exitDuration=120 -next;",
            f"changeBg:room_area{area_num}_eve.jpg -enterDuration=120 -exitDuration=120 -when=tc==1 -next;",
            f"changeBg:room_area{area_num}_night.jpg -enterDuration=120 -exitDuration=120 -when=tc>=2 -next;",
            "changeFigure:none -next;",
            "miniAvatar:none -next;",
        ]

    icon_order = [
        (901, "食物点心"), (902, "书籍"), (903, "录像带"), (904, "购入物品"),
        (905, "服装换装"), (906, "日用品"), (907, "贵重物品"), (900, "属性数值"),
    ]
    rows = [";; room (mainroom unified PS2 view)",
            "playEffect:none -id=se_2;", "playEffect:none -id=se_1;",
            "setVar:fxFace=-1;", "setVar:fxFaceAnm=-1;", "setVar:fxEnv=-1;",
            "setVar:fxFade=0;", "setVar:fxCam=0;", "setVar:fxBgZoom=100;", "setVar:fxTint=8421504;",
            "setVar:fxRumble=0;",
            "jumpLabel:touch -when=inRoomTouch==1;",
            "label:menu;",
            f"bgm:bgm05.ogg -volume=35 -unlockname={audio.track_title(5)} -series=原声音乐 -next;",
            "setVar:inRoomTouch=0;",
            "setVar:roomHotspotArea=2 -when=roomHotspotArea<1;",
            "jumpLabel:hub_area0 -when=roomHotspotArea==1;",
            "jumpLabel:hub_area1 -when=roomHotspotArea==2;",
            "jumpLabel:hub_area2 -when=roomHotspotArea==3;"]
    used_icon_scenes = []
    seen_icon_scenes = set()
    for index in range(3):
        area = ctx.room_hits[index] if index < len(ctx.room_hits) else []
        area_opts = ["结束今天:end", "查看参数:stat",
                     "左房间:go_area1", "中房间:go_area2", "右房间:go_area3"]
        area_opts += [f"{name}:hub_{target}" for name, target in (
            ("耳部", "touch0"), ("头部", "touch1"), ("身体", "touch2"), ("发带", "touch3")
        )]
        area_opts += [f"{label}:hub_icon{num}" for num, label in icon_order]
        area_opts += [f"{obj['name']}:rh{index}_{obj['slot'] - 1}" for obj in area]
        rows += [f"label:hub_area{index};",
                 *room_bg_rows(index + 1)]
        for menu_cfg in ctx.icon_menus:
            menu_id = menu_cfg["id"]
            rows.append(f"jumpLabel:hub_cat_{index}_{menu_id} -when=openIcon=={menu_id};")
        rows.append("choose:" + " | ".join(area_opts) + ";")
        for menu_cfg in ctx.icon_menus:
            menu_id = menu_cfg["id"]
            scene_opts = []
            cat_seen = set()
            for item in menu_cfg.get("items", []):
                sc = item.get("scene")
                if sc and sc in labels and sc not in cat_seen:
                    cat_seen.add(sc)
                    scene_opts.append(f"{item['zh']}:hub_use_{sc}")
                    if sc not in seen_icon_scenes:
                        seen_icon_scenes.add(sc)
                        used_icon_scenes.append(sc)
            rows += [
                f"label:hub_cat_{index}_{menu_id};",
                "choose:" + " | ".join(area_opts + ["关闭菜单:hub_close_icon"] + scene_opts) + ";",
            ]
    for area_num in (1, 2, 3):
        rows += [f"label:go_area{area_num};",
                 "setVar:openIcon=0;",
                 f"setVar:roomHotspotArea={area_num};",
                 "jumpLabel:menu;"]
    rows += ["label:stat;",
             "setVar:openIcon=0;",
             "请在画面右下角「参数」或底部控制栏「状态」查看图形化参数总览。;",
             "jumpLabel:menu;",
             "label:end;",
             "setVar:openIcon=0;",
             "setVar:hour=22;", "setVar:tc=2;", "changeScene:D_end.txt;"]
    # -- original room touching: anm_chi_scenario_set hit 0..3 -> S_05_004/001/002/003
    rows += ["label:touch;",
             "setVar:inRoomTouch=1;", *room_bg_rows(2),
             "choose:部位 1（hit0 → S_05_004）:touch0 | 部位 2（hit1 → S_05_001）:touch1 | "
             "部位 3（hit2 → S_05_002）:touch2 | 部位 4（hit3 → S_05_003）:touch3 | 返回:menu;"]
    for hit, label in ((0, "S_05_004"), (1, "S_05_001"), (2, "S_05_002"), (3, "S_05_003")):
        rows += [f"label:touch{hit};",
                 (f"callScene:L_{label}.txt;" if label in labels else "setVar:p0=p0;"),
                 "jumpLabel:touch;",
                 f"label:hub_touch{hit};",
                 "setVar:openIcon=0;",
                 (f"callScene:L_{label}.txt;" if label in labels else "setVar:p0=p0;"),
                 "jumpLabel:menu;"]
    # -- original icon menu entries: S_06_900..907 (8 categories)
    rows += ["label:icons;", *room_bg_rows(2),
             "图标菜单（S_06_900..907）;",
             "choose:返回:menu | "
             + " | ".join(f"{label}:icon{num}" for num, label in icon_order) + ";"]
    # Exact PS2 S_06_901 (0x19f380) recipe availability calculation without blocking dialogue
    recipe_calc_901 = [
        "setVar:f44=0;", "setVar:f24=0;", "setVar:f17=0;", "setVar:f25=0;", "setVar:f22=0;",
        "setVar:f36=0;", "setVar:f6=0;", "setVar:f23=0;", "setVar:f7=0;", "setVar:f10=0;",
        "setVar:f33=0;", "setVar:f37=0;", "setVar:f49=0;", "setVar:f2=0;", "setVar:f3=0;",
        "setVar:f45=0;", "setVar:f46=0;", "setVar:f20=0;", "setVar:f47=0;", "setVar:f1=0;",
        "setVar:f29=0;",
        "jumpLabel:r901_bf -when=!(f21==1);",
        "setVar:f44=1;", "setVar:f24=1;", "setVar:f17=1;", "setVar:f22=1;", "setVar:f23=1;",
        "jumpLabel:r901_a3 -when=!(f12==1);",
        "setVar:f37=1;",
        "jumpLabel:r901_2d -when=!(f186==1);",
        "setVar:f47=1;",
        "label:r901_2d;",
        "jumpLabel:r901_45 -when=!(f232==1);",
        "jumpLabel:r901_45 -when=!(f182==1);",
        "setVar:f20=1;",
        "label:r901_45;",
        "jumpLabel:r901_5d -when=!(f178==1);",
        "jumpLabel:r901_5d -when=!(f224==1);",
        "setVar:f1=1;",
        "label:r901_5d;",
        "jumpLabel:r901_75 -when=!(f183==1);",
        "jumpLabel:r901_75 -when=!(f181==1);",
        "setVar:f29=1;",
        "label:r901_75;",
        "jumpLabel:r901_a3 -when=!(f179==1);",
        "setVar:f2=1;",
        "jumpLabel:r901_a3 -when=!(f184==1);",
        "setVar:f3=1;",
        "jumpLabel:r901_a3 -when=!(f185==1);",
        "setVar:f45=1;", "setVar:f46=1;",
        "label:r901_a3;",
        "jumpLabel:r901_b1 -when=!(f32==1);",
        "setVar:f36=1;",
        "label:r901_b1;",
        "jumpLabel:r901_bf -when=!(f184==1);",
        "setVar:f6=1;",
        "label:r901_bf;",
        "jumpLabel:r901_d7 -when=!(f8==1);",
        "jumpLabel:r901_d7 -when=!(f186==1);",
        "setVar:f7=1;",
        "label:r901_d7;",
        "jumpLabel:r901_fd -when=!(f14==1);",
        "jumpLabel:r901_fd -when=!(f186==1);",
        "setVar:f10=1;",
        "jumpLabel:r901_fd -when=!(f180==1);",
        "setVar:f33=1;",
        "label:r901_fd;",
        "jumpLabel:r901_1f -when=!(f184==1);",
        "jumpLabel:r901_1f -when=!(f186==1);",
        "jumpLabel:r901_1f -when=!(f185==1);",
        "setVar:f49=1;",
        "label:r901_1f;",
        "jumpLabel:r901_2d2 -when=!(f32==1);",
        "setVar:f25=1;",
        "label:r901_2d2;",
    ]
    for number, label in icon_order:
        name = f"S_06_{number}"
        call = f"callScene:L_{name}.txt;" if name in labels else "setVar:p0=p0;"
        rows += [f"label:icon{number};",
                 f"setVar:lastIcon={number};",
                 call,
                 "jumpLabel:icons;",
                 f"label:hub_icon{number};",
                 f"setVar:lastIcon={number};",
                 f"setVar:openIcon={number};",
                 *(recipe_calc_901 if number == 901 else []),
                 "jumpLabel:menu;"]
    rows += ["label:hub_close_icon;",
             "setVar:openIcon=0;",
             "jumpLabel:menu;"]
    for sc in used_icon_scenes:
        rows += [f"label:hub_use_{sc};",
                 "setVar:openIcon=0;",
                 f"callScene:L_{sc}.txt;",
                 "jumpLabel:menu;"]
    # -- original room background clicks: mainroom_hit_data areas -> S_05_005..013
    if any(ctx.room_hits):
        for index, area in enumerate(ctx.room_hits):
            if not area:
                continue
            for obj in area:
                slot = obj["slot"] - 1
                name = obj["scenario"]
                rows += [f"label:rh{index}_{slot};",
                         "setVar:openIcon=0;",
                         f"setVar:lastRoomHit={index * 10 + slot};",
                         (f"callScene:L_{name}.txt;" if name in labels else "setVar:p0=p0;"),
                         "jumpLabel:menu;"]
    put("D_room.txt", rows)

    # -- day end (states 80/81) -------------------------------------------------
    rows = [";; day end: S_DAY_END and the activity's fatigue adjustment",
            "callScene:L_S_DAY_END.txt;",
            f"setVar:s5c=s5e-15 -when=act=={ACT_ROOM};",
            f"setVar:s5e=s5e+2 -when=act=={ACT_ROOM};",
            f"setVar:s5c=s5e-10 -when=act=={ACT_OUT}||act=={ACT_OUT_CHII};",
            f"setVar:s5e=s5e-10 -when=act=={ACT_OUT}||act=={ACT_OUT_CHII};"]
    rows += clamp("s5c", 0, 1024) + clamp("s5e", 0, 1024)
    rows += ["setVar:act=0;", "setVar:chiAct=0;",
             "changeScene:W_plan.txt -when=wd==6;", "changeScene:D_next.txt;"]
    put("D_end.txt", rows)

    # -- next day ----------------------------------------------------------------
    rows = [";; next day (scenario_time_set(0) at 23:59)", "setVar:dn=dn+1;", "setVar:wd=(dn)%7;"]
    rows += date_advance("mo", "dy", "nx")
    rows += [f"setVar:date={bcd_date('mo', 'dy')};",
             "setVar:mi1=mo-4;", "setVar:mi1=1 -when=mi1<1;",
             "setVar:pmo=mo;", "setVar:pmo=mo-12 -when=mo>12;"]
    rows += [f"setVar:wdn={WEEKDAY[i]} -when=wd=={i};" for i in range(7)]
    rows += ["changeScene:D_finish.txt -when=mo>15;", "changeScene:D_day.txt;"]
    put("D_next.txt", rows)
    put("D_finish.txt", [";; legacy calendar recovery. New games reach S_08 via S_DAY_START.",
                         "changeScene:L_S_08_503.txt;"])
    credit_bonus = []
    for idx in range(37, 44):
        ctx.flags.add(326 + idx)
        credit_bonus.extend([
            f"unlockCg:{ending.album_name(idx)} -name={ending.ALBUM_ZH_TITLES[idx]} -series=default -order={idx + 1} -thumb={ending.album_thumb_name(idx)};",
            f"setVar:f{326 + idx}=1;",
        ])
    credit_bgm_bonus = [
        f"unlockBgm:{audio.track_name(t)} -name={audio.track_title(t)} -series=原声音乐;"
        for t in (0, 3, 15, 44)
    ]
    put("D_credits.txt", [";; End of this playthrough",
                          "playEffect:none -id=se_2;", "playEffect:none -id=se_1;",
                          "setVar:fxFace=-1;", "setVar:fxFaceAnm=-1;", "setVar:fxEnv=-1;",
                          "setVar:fxFade=0;", "setVar:fxCam=0;", "setVar:fxBgZoom=100;", "setVar:fxTint=8421504;",
                          "setVar:fxRumble=0;",
                          "changeFigure:none -next;", "miniAvatar:none -next;",
                          *credit_bgm_bonus,
                          f"bgm:bgm48.ogg -volume=35 -unlockname={audio.track_title(48)} -series=原声音乐 -next;",
                          *credit_bonus,
                          "choose:返回标题:ending_close;",
                          "label:ending_close;", "bgm:none -next;", "end;"])

    # -- weekly planner (weekly_setting) -----------------------------------------
    def day_condition(special: dict) -> str:
        return f"tdate=={special['mo'] // 10 * 4096 + special['mo'] % 10 * 256 + special['dy'] // 10 * 16 + special['dy'] % 10}"

    exam_days = [s for s in specials if s["style"] == 2]
    forced_days = [s for s in specials if s["style"] >= 4]
    notes = [s for s in specials if s["label"] and s["label"] in labels]
    if notes:
        put("W_notes.txt", [
            ";; Play date-specific notes once when drafting the weekly plan.",
            "jumpLabel:done -when=weekRedo==1;",
            *[f"callScene:L_{note['label']}.txt -when={day_condition(note)};" for note in notes],
            "label:done;",
        ])

    def style_rows() -> list[str]:
        # sty = flag402 + special style, clamped to 4
        rows = ["setVar:sty=0;", "setVar:sty=1 -when=f402==1;"]
        for special in exam_days:
            rows.append(f"setVar:sty=sty+2 -when={day_condition(special)};")
        for special in forced_days:
            rows.append(f"setVar:sty=4 -when={day_condition(special)};")
        return rows

    ctx.flags.add(402)
    ctx.flags.add(403)
    plan = [";; weekly planner (weekly_setting) over sunset room",
            "playEffect:none -id=se_2;", "playEffect:none -id=se_1;",
            "setVar:fxFace=-1;", "setVar:fxFaceAnm=-1;", "setVar:fxEnv=-1;",
            "setVar:fxFade=0;", "setVar:fxCam=0;", "setVar:fxBgZoom=100;", "setVar:fxTint=8421504;",
            "setVar:fxRumble=0;"]
    if "S_00_051" in labels:
        plan.append("callScene:L_S_00_051.txt;")
    plan += [f"bgm:bgm19.ogg -volume=35 -unlockname={audio.track_title(19)} -series=原声音乐 -next;",
             "changeBg:room_area3_eve.jpg -next;", "changeFigure:none -next;", "miniAvatar:none -next;",
             "choose:转轮排期（原版）:slot | 逐日安排:manual | 和上周一样:same | 随机安排:random | 交给小唧:chi;"]
    for mode in ("manual", "random", "chi", "same"):
        plan.append(f"label:{mode};")
        plan += ["setVar:tmo=mo;", "setVar:tdy=dy;"]
        for k in range(7):
            plan += date_advance("tmo", "tdy", "nx")
            plan.append(f"setVar:tdate={bcd_date('tmo', 'tdy')};")
            plan += style_rows()
            if mode == "manual":
                plan.append(f"setVar:cb{k}=0;")
                for note in notes:
                    plan.append(f"callScene:W_notes.txt -when={day_condition(note)};")
                plan.append("setVar:tpm=tmo;")
                plan.append("setVar:tpm=tmo-12 -when=tmo>12;")
                plan.append(f"{{tpm}}月{{tdy}}日（星期{WEEKDAY[k]}）安排什么？;")
                options = []
                for act in (ACT_EXAM, ACT_SCHOOL, ACT_JOB, ACT_BOTH, ACT_OUT_CHII, ACT_OUT, ACT_ROOM):
                    if act == ACT_OUT_CHII:
                        cond = "sty!=4&&f402==1"
                    else:
                        styles = [i for i, acts in enumerate(STYLE_LISTS) if act in acts]
                        # '|' splits choose options, so spell the condition with ==/!= only
                        cond = "&&".join(f"sty!={i}" for i in range(5) if i not in styles)
                    target = f"m{k}_{act}"
                    options.append((f"({cond})->" if cond else "") + f"{ACT_NAME[act]}:{target}")
                plan.append("choose:" + " | ".join(options) + ";")
                for act in (ACT_EXAM, ACT_SCHOOL, ACT_JOB, ACT_BOTH, ACT_OUT_CHII, ACT_OUT, ACT_ROOM):
                    plan += [f"label:m{k}_{act};", f"setVar:a{k}={act};", f"jumpLabel:m{k}_done;"]
                plan.append(f"label:m{k}_done;")
            elif mode in ("random", "chi"):
                lists = STYLE_LISTS if mode == "random" else CHI_STYLE_LISTS
                for index, acts in enumerate(lists):
                    plan.append(f"setVar:rnd=random(0,{len(acts) - 1}) -when=sty=={index};")
                    for position, act in enumerate(acts):
                        plan.append(f"setVar:a{k}={act} -when=sty=={index}&&rnd=={position};")
                plan += [
                    f"setVar:cb{k}=0;",
                    "setVar:rnd=random(0,3);",
                    f"setVar:cb{k}=1 -when=f403==1&&a{k}!=5&&a{k}!=6&&rnd==0;",
                ]
            else:  # Reuse only activities allowed by the upcoming date.
                plan.extend(reused_activity_rows(k))
                plan.append(f"setVar:cb{k}=0 -when=f403!=1||a{k}==5||a{k}==6;")
        plan.append("jumpLabel:done;")
    plan.extend(weekly_review_rows())
    # -- weekly_slot_machine: seven stops, max-count (slotBest) and Chii-badge (slotChis) bonuses
    plan += ["label:slot;",
             "setVar:slotDay=0;", "setVar:slotBest=0;", "setVar:slotPrev=-1;",
             "setVar:slotJobs=0;", "setVar:slotStreak=0;", "setVar:slotBonus=0;",
             "setVar:slotAct=0;", "setVar:slotCnt=0;", "setVar:slotChi=0;", "setVar:slotChis=0;",
             *[f"setVar:cb{d}=0;" for d in range(7)],
             "setVar:tmo=mo;", "setVar:tdy=dy;", "changeBg:room_area3_eve.jpg -next;",
             "changeFigure:none -next;", "miniAvatar:none -next;",
             "label:slot_spin;",
             *date_advance("tmo", "tdy", "nx"), f"setVar:tdate={bcd_date('tmo', 'tdy')};",
             *style_rows(),
             "choose:停下转轮:slot_stop;",
             "label:slot_stop;"]
    for style, acts in enumerate(STYLE_LISTS):
        cards = [act for act in SLOT_CARDS if act in acts]
        plan.append(f"setVar:rnd=random(0,{len(cards) - 1}) -when=sty=={style};")
        for index, act in enumerate(cards):
            plan.append(f"setVar:slotAct={act} -when=sty=={style}&&rnd=={index};")
    for day in range(7):
        plan.append(f"setVar:a{day}=slotAct -when=slotDay=={day};")
    plan += ["setVar:slotChi=0;",
             "setVar:rnd=random(0,3);",
             "setVar:slotChi=1 -when=f403==1&&slotAct!=5&&slotAct!=6&&rnd==0;"]
    for day in range(7):
        plan.append(f"setVar:cb{day}=slotChi -when=slotDay=={day};")
    plan += ["setVar:slotChis=cb0+cb1+cb2+cb3+cb4+cb5+cb6;",
             "setVar:slotBest=0;"]
    for act in (ACT_JOB, ACT_SCHOOL, ACT_BOTH, ACT_OUT, ACT_OUT_CHII, ACT_ROOM, ACT_EXAM):
        plan.append("setVar:slotCnt=0;")
        for day in range(7):
            plan.append(f"setVar:slotCnt=slotCnt+1 -when=a{day}=={act};")
        plan.append("setVar:slotBest=slotCnt -when=slotCnt>slotBest;")
    plan += ["setVar:slotDay=slotDay+1;",
             "jumpLabel:slot_spin -when=slotDay<7;",
             "label:slot_settle;",
             "setVar:slotBest=0;"]
    for act in (ACT_JOB, ACT_SCHOOL, ACT_BOTH, ACT_OUT, ACT_OUT_CHII, ACT_ROOM, ACT_EXAM):
        plan.append("setVar:slotCnt=0;")
        for day in range(7):
            plan.append(f"setVar:slotCnt=slotCnt+1 -when=a{day}=={act};")
        plan.append("setVar:slotBest=slotCnt -when=slotCnt>slotBest;")
    plan += ["setVar:slotChis=cb0+cb1+cb2+cb3+cb4+cb5+cb6;",
             "setVar:slotBonus=0;",
             "setVar:slotBonus=100 -when=slotBest>=4;",
             "setVar:slotBonus=500 -when=slotBest>=5;",
             "setVar:slotBonus=1000 -when=slotBest>=6;",
             "setVar:slotBonus=3000 -when=slotBest>=7;",
             "setVar:slotBonus=slotBonus+100 -when=slotChis==3;",
             "setVar:slotBonus=slotBonus+300 -when=slotChis==4;",
             "setVar:slotBonus=slotBonus+500 -when=slotChis==5;",
             "setVar:slotBonus=slotBonus+1000 -when=slotChis==6;",
             "setVar:slotBonus=slotBonus+2000 -when=slotChis==7;",
             "setVar:m0=m0+slotBonus;",
             "label:slot_result;",
             "choose:确认日程:slot_commit;",
             "label:slot_commit;", "jumpLabel:commit_week;",
             # A pre-calendar reel save stores the stopped days, but not the
             # date cursor consumed by the newer spin loop.
             "label:slot_resume;",
             "setVar:tmo=mo;", "setVar:tdy=dy;", "setVar:slotResumeOffset=0;",
             "label:slot_resume_day;",
             "jumpLabel:slot_spin -when=slotResumeOffset>=slotDay;",
             *date_advance("tmo", "tdy", "nx"),
             "setVar:slotResumeOffset=slotResumeOffset+1;",
             "jumpLabel:slot_resume_day;"]
    put("W_plan.txt", plan)
    return written


# ---------------------------------------------------------------------------


def _script_texts(elf: ElfImage, vaddr: int, limit: int = 0x800) -> list[str]:
    """Text records of an inline scenario script, up to its 0x00 terminator."""
    start = vaddr - DELTA
    texts = []
    for item in decode_range(elf.data, start, start + limit):
        if item.kind == "text":
            texts.append(elf.data[item.pos:item.pos + item.size - 2]
                         .decode("cp932", errors="replace"))
        elif item.kind == "end":
            break
    return texts


def _script_count_vars(elf: ElfImage, vaddr: int, limit: int = 0x800) -> dict[int, int]:
    """``11 14..1b`` assignments (scenario_count c0..c7) of an inline script.

    The row scripts carry c1 = item id (+2), c2 = price (+4), c3 = count (+6)
    and c4 = help voice (+8); sfunc_shop reads them back at 0x161850..0x1618c0.
    """
    start = vaddr - DELTA
    out: dict[int, int] = {}
    for item in decode_range(elf.data, start, start + limit):
        if item.kind == "end":
            break
        if item.kind == "cmd" and 0x14 <= item.sub <= 0x1B and len(item.data) >= 3:
            out[item.sub - 0x14] = int.from_bytes(item.data[:2], "big", signed=True)
    return out


def _script_label(elf: ElfImage, vaddr: int) -> str:
    """The 0x12 string a shop row script starts with (scenario_get_strp, -1)."""
    start = vaddr - DELTA
    if elf.data[start] != 0x12:
        return ""
    end = elf.data.index(b"\0", start + 1)
    return elf.data[start + 1:end].decode("cp932", errors="replace")


def _shop_label_script(elf: ElfImage, vaddr: int) -> int:
    """Follow the ``11 3b`` story jump a shop row pointer starts with."""
    raw = elf.read(vaddr, 4)
    if raw[0] == 0x11 and raw[1] == 0x3B:
        target = elf.u32(STORY_CHANGE_TABLE + (((raw[2] << 8) | raw[3]) * 4))
        if target:
            return target
    return vaddr


def _norm_text(text: str) -> str:
    return "".join(text.replace("～", "〜").split())


def _shop_item_label(label: str, translations: dict[str, str]) -> str:
    """Resolve Simplified Chinese shop label from overrides or script corpus."""
    return SHOP_LABEL_ZH.get(label) or translations.get(_norm_text(label), label)


def _clean_shop_line(text: str) -> str:
    parts = [part.strip() for part in text.replace("\r", "").splitlines() if part.strip()]
    joined = ""
    for part in parts:
        if not joined:
            joined = part
        elif joined[-1] in "。！？…）】》」』":
            joined += part
        else:
            joined += " " + part
    return joined.replace(";", "；").replace("|", "｜")


def shop_dialog(text: str, translations: dict[str, str], price: int | None = None) -> str:
    """Chinese line for a shop script text (falls back to the ROM text).

    The PC corpus stores the buy prompt without its ``《%d`` price prefix, so
    the first few characters are tried as a head that is kept verbatim (with
    %d substituted) in front of the translated tail.
    """
    for cut in range(0, min(len(text), 4) + 1):
        tail = translations.get(_norm_text(text[cut:]))
        if tail is not None:
            head = text[:cut].replace("%d", str(price)) if price is not None else text[:cut]
            line = head + tail
            # The corpus line still ends with the original button hints; the
            # ported prompt shows them as WebGAL choices instead.
            marker = line.find("【")
            if marker > 0:
                line = line[:marker]
            return _clean_shop_line(line)
    if price is not None:
        text = text.replace("%d", str(price))
    return _clean_shop_line(text)


def _script_story_texts(elf: ElfImage, vaddr: int, limit: int = 0x800) -> list[str]:
    """First text of every ``11 3b`` story jump inside an inline script.

    The buy prompt jumps to a short story for "not enough money" and another
    for "never mind"; the order is the code order at 0x161808..0x16181c.
    """
    start = vaddr - DELTA
    out = []
    for item in decode_range(elf.data, start, start + limit):
        if item.kind == "end":
            break
        if item.kind == "cmd" and item.sub == 0x3B and len(item.data) >= 2:
            index = int.from_bytes(item.data[:2], "big")
            target = elf.u32(STORY_CHANGE_TABLE + index * 4)
            texts = _script_texts(elf, target) if target else []
            out.append(texts[0] if texts else "")
    return out


def read_shops(elf: ElfImage) -> list[dict]:
    """Decode str_shop_menu and the inline scripts behind each record."""
    shops = []
    for index in range(STR_SHOP_ENTRIES):
        base = STR_SHOP_MENU + index * STR_SHOP_STRIDE
        count = elf.read(base + 2, 1)[0]
        labels = elf.u32(base + 4)
        items = []
        for row in range(count):
            script = _shop_label_script(elf, elf.u32(labels + row * 4))
            texts = _script_texts(elf, script)
            counters = _script_count_vars(elf, script)
            items.append({
                "label": _script_label(elf, script),
                "desc": texts[0] if texts else "",
                # menu_help_set (0x160db0) runs the row script over the live
                # c1..c4, so a row that skips 11 16/17 keeps the value the
                # S_02 scene set before scenario_function 6.  The rental rows
                # (0x0d00..0x0d05, 140 records) have no c2/c3 of their own.
                "price": counters.get(2, 0),
                "price_set": 2 in counters,
                "item": counters.get(1, 0),
                "count": counters.get(3, 0),
                "count_set": 3 in counters,
                "voice": counters.get(4, 0),
            })
        jumps = _script_story_texts(elf, elf.u32(base + 8))
        shops.append({
            "id": elf.s16(base),
            "items": items,
            "buy": _script_texts(elf, elf.u32(base + 8)),
            "after": _script_texts(elf, elf.u32(base + 0xC)),
            "leave": _script_texts(elf, elf.u32(base + 0x10)),
            "poor": jumps[0] if jumps else "",
            "cancel": jumps[1] if len(jumps) > 1 else "",
            "scene": None,
        })
    return shops


STR_PULL_DOWN_MENU = 0x2CA1C0
ICON_MENU_META = (
    (901, "点心 / 料理", "准备食物点心。", "尚未解锁食谱或缺少食材，在商店购入点心/食材或推进剧情后即可使用。"),
    (902, "书籍阅读", "查看持有的书籍。", "当前尚未收集任何书籍（可在「山谷书店」购买或触发日常剧情获得）。"),
    (903, "录像带", "查看持有的录像带。", "当前尚未收集任何录像带（可在「王牌影音店」购买或租借获得）。"),
    (904, "购入物品", "查看购入的食杂与书籍道具。", "当前尚未收集任何购入物品（可在商店街各店铺购买获得）。"),
    (905, "服装换装", "为小唧更换服装与饰品。", "当前尚未收集其他服装（4月4日收到日比谷小姐的「红白连衣裙」或前往服饰店购买即可换装）。"),
    (906, "日用品", "查看持有的日常用品与家电。", "当前尚未收集额外的日用品（可在商店街店铺购买洗护用品与电器）。"),
    (907, "贵重物品", "存放地图与剧情重要道具。", "当前尚未收集贵重物品（4月2日起将陆续获得「去稔家的地图」等关键道具）。"),
    (900, "系统与参数", "查看角色数值、日程安排与系统设定。", ""),
)
PDM_ITEM_ZH = {
    "イカ焼き": "烤鱿鱼",
    "お好み焼き": "御好烧",
    "お好み焼き・豚玉": "御好烧·猪肉玉子",
    "カツО": "猪排丼",
    "カレー": "咖喱",
    "銀杏ごはん": "银杏焖饭",
    "クリームシチュー": "奶油炖菜",
    "栗ごはん": "板栗焖饭",
    "小麦粉": "小麦粉",
    "スクランブルエッグ": "美式炒蛋",
    "たこ焼き": "章鱼烧",
    "たまごかけごはん": "生鸡蛋拌饭",
    "玉子チャーハン": "蛋炒饭",
    "玉子焼き": "煎蛋卷",
    "トースト": "烤吐司",
    "年越しそば": "跨年荞麦面",
    "ネギ焼き": "葱花烧",
    "ビーフシチュー": "炖牛肉",
    "ぶどうごはん": "葡萄饭",
    "フレンチトースト": "法式吐司",
    "ホットケーキ": "厚松饼",
    "ポテチ定食": "薯片定食",
    "松茸ごはん": "松茸饭",
    "みそ汁": "味增汤",
    "目玉焼き": "煎荷包蛋",
    "モダン焼き": "摩登烧",
    "モダン焼き定食": "摩登烧定食",
    "もんじゃ焼き": "文字烧",
    "ヤキソバ": "日式炒面",
    "牛肉": "牛肉",
    "豚肉": "猪肉",
    "１２日の木曜日": "１２号星期四",
    "生きるかな": "能活下去吗",
    "エエヤン": "异形赞",
    "お子様のランチ": "儿童套餐",
    "キャロル・エクササイズ": "卡萝尔健身操",
    "氷の爆笑": "冰之爆笑",
    "コヌモヌ": "科努莫努",
    "ちぃさな変な物語": "小小奇妙故事",
    "ツインポークス": "双峰猪",
    "時計仕掛けの俺ん家": "发条我家",
    "バッタモン": "山寨侠",
    "ハリケーン": "飓风",
    "ＤＱ－ＰＯＰ・増刊号": "DQ流行·增刊号",
    "秋の新婚クッキング": "秋日新婚烹饪",
    "キューピッド・増刊号": "丘比特·增刊号",
    "堕天使・増刊号": "堕天使·增刊号",
    "ナイトメア・増刊号": "梦魇·增刊号",
    "ＶＩＶＡ・増刊号": "VIVA·增刊号",
    "わかる数学": "通俗数学",
    "お笑いホームラン": "爆笑全垒打",
    "世界の混浴": "世界混浴巡礼",
    "ダイナマイ！五十嵐えつこ": "活力四射！五十岚悦子",
    "赤白ふわふわワンピース": "红白蓬松连衣裙",
    "赤白ワンピース": "红白连衣裙",
    "薄いピンクのドレス": "浅粉色礼服裙",
    "薄い水色のドレス": "浅水蓝色礼服裙",
    "クリーム色のドレス": "奶油色礼服裙",
    "セーラー服": "水手服",
    "チロル制服": "奇洛儿店员制服",
    "トランクス": "平角短裤",
    "ピンクのワンピース": "粉色连衣裙",
    "水着": "泳装",
    "浴衣": "浴衣",
    "Ｙシャツ": "白衬衫",
    "？？？ドレス": "？？？礼服裙",
    "充電アダプター": "充电适配器",
    "ちぃの給料袋": "唧的工资袋",
    "チロル五周年チラシ": "奇洛儿五周年传单",
    "稔邸への地図": "去稔家的地图",
    "パラメータ": "状态参数",
    "オプション": "系统选项",
    "メモリーカードЛМН": "存档 / 读档",
    "ゲームをやめる": "返回标题",
}


def _decode_strp(elf: ElfImage, vaddr: int) -> str | None:
    """Follow inline scenario_get_strp control opcodes to extract a 0x12 CP932 string."""
    if not CODE_START - 0x20000 <= vaddr - DELTA < len(elf.data):
        pos = vaddr - DELTA
    else:
        pos = vaddr - DELTA
    if pos < 0 or pos >= len(elf.data):
        return None
    for _ in range(32):
        if pos >= len(elf.data):
            return None
        op = elf.data[pos]
        if op == 0x00:
            return ""
        if op == 0x10:
            pos += 4
        elif op == 0x11:
            if pos + 4 <= len(elf.data) and elf.data[pos + 1] == 0x3B:
                idx = (struct.unpack_from("b", elf.data, pos + 2)[0] << 8) | elf.data[pos + 3]
                target = elf.u32(STORY_CHANGE_TABLE + idx * 4)
                if not target:
                    return None
                pos = target - DELTA
            else:
                return None
        elif op == 0x12:
            end = elf.data.index(b"\x00", pos + 1)
            return elf.data[pos + 1:end].decode("cp932", errors="replace")
        elif op in (0x13, 0x14):
            pos += 1
        elif op == 0x15:
            pos += 2
        else:
            return None
    return None


def read_icon_menus(elf: ElfImage, names_by_vaddr: dict[int, str], labels: set[str],
                    shop_by_flag: dict[int, str], translations: dict[str, str],
                    flag_to_item: dict[int, int]) -> list[dict]:
    """Decode PS2 str_pull_down_menu (0x2ca1c0) categories, items, flags, and S_07_* targets."""
    menus = []
    for index, (icon_id, title, caption, empty_hint) in enumerate(ICON_MENU_META):
        base = STR_PULL_DOWN_MENU + index * 20
        flag0, count, str_ptr, _ad_ptr, _sc_ptr, _meta = struct.unpack_from("<HHIIII", elf.read(base, 20))
        items = []
        for slot in range(count):
            sp1 = elf.u32(str_ptr + slot * 8) if str_ptr else 0
            sp2 = elf.u32(str_ptr + slot * 8 + 4) if str_ptr else 0
            ja = _decode_strp(elf, sp1) if sp1 else None
            if not ja:
                continue
            flag = flag0 + slot
            zh = PDM_ITEM_ZH.get(ja) or shop_by_flag.get(flag) or translations.get(_norm_text(ja)) or ja
            scene_name = names_by_vaddr.get(sp2) if sp2 else None
            if scene_name and scene_name not in labels:
                scene_name = None
            entry = {"flag": flag, "ja": ja, "zh": zh, "scene": scene_name}
            if flag in flag_to_item:
                entry["item"] = flag_to_item[flag]
            items.append(entry)
        menus.append({
            "id": icon_id,
            "title": title,
            "caption": caption,
            "emptyHint": empty_hint,
            "items": items,
        })
    return menus


def build(elf: ElfImage, lines: list, game: Path, helpers: dict) -> dict:
    labels = scenario_labels(elf)
    labels_by_offset = {label.start: label.name for label in labels}
    names_by_vaddr = {label.start + DELTA: label.name for label in labels}
    change_names = {}
    for change_id in range(flow.STORY_TABLE_ENTRIES):
        vaddr = elf.u32(flow.STORY_TABLE_ADDR + change_id * 4)
        if vaddr in names_by_vaddr:
            change_names[change_id] = names_by_vaddr[vaddr]
    # Some ``story_change_table`` entries point into the middle of a block
    # (24 jumps, e.g. S_01_0912's tail and the S_02_*_I* item events): give
    # each such target its own entry scene running to the next label.
    starts = sorted(labels_by_offset)
    for change_id in range(flow.STORY_TABLE_ENTRIES):
        vaddr = elf.u32(flow.STORY_TABLE_ADDR + change_id * 4)
        offset = vaddr - DELTA
        if change_id in change_names or not CODE_START <= offset < STREAM_END:
            continue
        if offset not in labels_by_offset:
            index = bisect.bisect_right(starts, offset)
            end = starts[index] if index < len(starts) else offset + 0x100
            name = f"X{offset:06x}"
            labels.append(Label(name=name, start=offset, end=end))
            labels_by_offset[offset] = name
            names_by_vaddr[vaddr] = name
        change_names[change_id] = labels_by_offset[offset]
    labels.sort(key=lambda label: label.start)
    ctx = Ctx(labels_by_offset, change_names)
    ctx.albums = ending.read_all_albums(elf)
    ctx.ending_albums = {k: v for k, v in ctx.albums.items() if k >= 45}
    ending.write_staff_data(elf, game)
    # Room background clicks: mainroom_hit_data (0x26d7a0) holds three areas of
    # {rect table, count, scenario pointer table}; mainroom_main (0x135580)
    # runs hitchk_HIT_DT on the rects and calls scenario_set on the matching
    # pointer, so the click -> dialogue mapping is this table verbatim.
    for area in range(3):
        rects = elf.u32(ROOM_HIT_DATA + area * 12)
        count = elf.u32(ROOM_HIT_DATA + area * 12 + 4)
        table = elf.u32(ROOM_HIT_DATA + area * 12 + 8)
        objects = []
        for index in range(count):
            vaddr = elf.u32(table + index * 4)
            label = labels_by_offset.get(vaddr - DELTA)
            if not label:
                continue
            # hitchk_HIT_DT reads 12-byte records: two flag bytes, the hit
            # object index (3 for the room plane), then x/y/w/h as s16 in the
            # object's coordinate space (0x15d65c..0x15d694).
            rect = rects + index * 12
            shape_byte = elf.read(rect, 1)[0]
            objects.append({
                "slot": index + 1,
                "scenario": label,
                "name": ROOM_HIT_NAMES.get(label, "物件"),
                "shape": "circle" if shape_byte == 2 else "rect",
                "x": elf.s16(rect + 4),
                "y": elf.s16(rect + 6),
                "w": elf.s16(rect + 8),
                "h": elf.s16(rect + 10),
            })
        ctx.room_hits.append(objects)
    # Outing map: map_point_ptr -> per-location tables of (date key, scenario
    # id), map_scenario_ptr -> script. get_map_scenario (0x137090) walks the
    # table while threshold <= key and keeps the last match; key is
    # (month << 9) | (day << 5) | time slot, capped at 608.
    sym_size_by_va = {vaddr: size for _name, vaddr, size in read_symbols(elf) if size > 0}
    for point in range(26):
        table = elf.u32(MAP_POINT_PTR + point * 4)
        table_size = sym_size_by_va.get(table, 0)
        row_count = (table_size - 2) // 4 if table_size >= 6 and table_size % 4 == 2 else 512
        entries = []
        for index in range(row_count):
            threshold = elf.s16(table + index * 4)
            scenario = elf.s16(table + index * 4 + 2)
            if threshold < 0 or scenario < 0:
                break
            if entries and threshold < entries[-1][0]:
                break
            if scenario == 0:
                label = None
            else:
                vaddr = elf.u32(MAP_SCENARIO_PTR + scenario * 4)
                label = labels_by_offset.get(vaddr - DELTA)
            entries.append((threshold, label))
        ctx.map_points.append(entries)

    # Person schedules: variable-length records walked by person_mp_search.
    # ``key`` carries bit 0x1000 when a fifth field (a flag that must already be
    # set) follows; a point index >= 26 is a 6-byte "nobody" record.  The walk
    # keeps the last record whose key <= the date key, then rejects it when the
    # played flag is already set, the required flag is missing, or the point
    # itself carries a flag id that is not set.
    for slot in range(PERSON_SLOTS):
        table = elf.u32(PERSON_POINT_PTR + slot * 4)
        records = []
        cursor = table
        for _ in range(96):
            word = elf.u16(cursor)
            threshold = word & 0x0FFF
            extra = bool(word & 0x1000)
            point = elf.u16(cursor + 2)
            if point >= 26:
                records.append({"key": threshold, "point": None, "scen": None,
                                "setf": None, "testf": None})
                cursor += 6
            elif extra:
                records.append({"key": threshold, "point": point,
                                "scen": elf.u16(cursor + 4),
                                "setf": elf.u16(cursor + 6),
                                "testf": elf.u16(cursor + 8)})
                cursor += 10
            else:
                records.append({"key": threshold, "point": point,
                                "scen": elf.u16(cursor + 4),
                                "setf": elf.u16(cursor + 6),
                                "testf": None})
                cursor += 8
            if threshold >= 608:
                break
        for record in records:
            if record["setf"] is not None:
                ctx.flags.add(record["setf"])
            if record["testf"] is not None:
                ctx.flags.add(record["testf"])
            if record["scen"] is not None:
                vaddr = elf.u32(MAP_SCENARIO_PTR + record["scen"] * 4)
                record["scen"] = labels_by_offset.get(vaddr - DELTA)
            # A record whose scenario does not resolve (index 0 -> NULL, the
            # 608 terminator, or a non-label pointer) is not playable: the
            # original rejects key >= 608 outright and would run a NULL script
            # otherwise, so treat it as "nobody here".
            if record["scen"] is None or record["key"] >= 608:
                record["point"] = None
                record["setf"] = None
                record["testf"] = None
        ctx.person_tables.append(records)

    # Map points: point_data holds (name offset, icon size, flag id, x, y,
    # group); the name is a 16-byte SJIS record at MAP_NAME_BASE + offset.
    for index in range(26):
        record = POINT_DATA + index * 12
        offset = elf.u16(record)
        raw = elf.read(MAP_NAME_BASE + offset, 16).split(b"\x00")[0]
        ja_name = raw.decode("cp932", errors="replace")
        ctx.map_ui.append({
            "id": index + 1,
            "name": MAP_POINT_ZH.get(ja_name, ja_name),
            "icon": elf.u16(record + 2),
            "flag": elf.s16(record + 4),
            "x": elf.u16(record + 6),
            "y": elf.u16(record + 8),
            "page": elf.u16(record + 10),
        })
    for point in ctx.map_ui:
        if point["flag"] is not None and point["flag"] >= 0:
            ctx.flags.add(point["flag"])
    # Shops: str_shop_menu (0x2e08e0). The argument sfunc_shop receives is
    # (high << 8) | low from scenario_function (0x15d25c), so the S_02_* scene
    # whose scenario_function 6 call carries that id is the shop's entrance.
    ctx.shops = read_shops(elf)
    shop_scenes = {label for entries in ctx.map_points for _threshold, label in entries if label}
    shop_scenes.update(record["scen"] for records in ctx.person_tables
                       for record in records if record["scen"])
    by_name = {label.name: label for label in labels}
    ctx.item_flags = {index: flag for index, flag in
                      enumerate(struct.unpack("<51H", elf.read(FLAG2COUNT, 102)))}
    ctx.flag_to_item = {flag: idx for idx, flag in ctx.item_flags.items()}
    counts = set(ctx.item_flags.values())
    for name in sorted(shop_scenes):
        label = by_name.get(name)
        if label is None:
            continue
        # c2/c3 as the scene leaves them when it calls the shop.
        defaults: dict[str, int] = {}
        for item in decode_range(elf.data, label.start, label.end):
            if item.kind != "cmd":
                continue
            if item.sub in (0x16, 0x17) and len(item.data) >= 2:
                value = int.from_bytes(item.data[:2], "big", signed=True)
                defaults["price" if item.sub == 0x16 else "count"] = value
                continue
            if item.sub != 0x3A or len(item.data) < 12:
                continue
            if int.from_bytes(item.data[0:4], "big") != SHOP_FUNC_ID:
                continue
            shop_id = (int.from_bytes(item.data[4:8], "big") << 8) | \
                int.from_bytes(item.data[8:12], "big")
            for shop in ctx.shops:
                if shop["id"] == shop_id and shop["scene"] is None:
                    shop["scene"] = name
                    shop["defaults"] = dict(defaults)
    ctx.shops = [shop for shop in ctx.shops if shop["scene"]]
    for shop in ctx.shops:
        carried = shop.get("defaults") or {}
        for item in shop["items"]:
            if not item["price_set"] and "price" in carried:
                item["price"] = carried["price"]
            if not item["count_set"] and "count" in carried:
                item["count"] = carried["count"]
            # get_item_count_index (0x14a1e0) only finds items listed in
            # flag2count_data (mapped to count slots it0..it50); the rest are
            # plain flags (fctrl_set at 0x161888).
            if item["item"] in ctx.flag_to_item:
                ctx.items.add(ctx.flag_to_item[item["item"]])
            ctx.flags.add(item["item"])
    map_json = {"stage": [640, 480],
                "islands": ui_assets.MAP_ISLAND_RECTS,
                "pages": [
        {"page": page, "points": [
            {key: point[key] for key in ("id", "name", "icon", "x", "y")}
            for point in ctx.map_ui if point["page"] == page]}
        for page in sorted({point["page"] for point in ctx.map_ui})]}
    # Person schedule, slot by slot: personSlots[slot][record] = point id
    # (1-based, 0 = nobody).  map-screen.js reads the pr0..pr5 variables the
    # script recomputes on every map page and marks those points, like the
    # faces point_face_set (0x137400) draws at person_map_point.
    map_json["personSlots"] = [
        [(record["point"] + 1) if record["point"] is not None else 0
         for record in records]
        for records in ctx.person_tables]
    map_json["pointFlags"] = {str(point["id"]): point["flag"]
                              for point in ctx.map_ui
                              if point["flag"] is not None and point["flag"] >= 0}
    (game / "map.json").write_text(json.dumps(map_json, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    # Shop menu data for map-screen.js: the labels are the exact 0x12 strings
    # of each row script, the numbers are c2 (price) / c1 (item id) / c3 (count)
    # as sfunc_shop reads them back, and the dialog lines are the buy / after /
    # farewell scripts of the same record.
    translations: dict[str, str] = {}
    for line in lines:
        if line.ja and line.zh:
            translations.setdefault(_norm_text(line.ja), line.zh.strip("\n"))
    ctx.translations = translations
    ctx.count_ids = counts
    shop_json = {"shops": [
        {"id": shop["id"], "scene": shop["scene"],
         "items": [{"label": _shop_item_label(item["label"], translations),
                    "price": item["price"],
                    "item": item["item"], "count": item["count"]}
                   for item in shop["items"]]}
        for shop in ctx.shops]}
    (game / "shop.json").write_text(json.dumps(shop_json, ensure_ascii=False, indent=1),
                                     encoding="utf-8")

    hit_json = {"stage": [640, 240], "areas": [
        {"area": index + 1, "objects": objects}
        for index, objects in enumerate(ctx.room_hits)]}
    (game / "room-hit.json").write_text(json.dumps(hit_json, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    ctx.covered = set()
    flag_to_item = ctx.flag_to_item
    shop_by_flag: dict[int, str] = {}
    for shop in shop_json["shops"]:
        for s_item in shop["items"]:
            flag = s_item["item"]
            if flag:
                shop_by_flag.setdefault(flag, s_item["label"])
    ctx.icon_menus = read_icon_menus(
        elf, names_by_vaddr, {label.name for label in labels}, shop_by_flag, translations, flag_to_item
    )
    for menu_cfg in ctx.icon_menus:
        for item in menu_cfg["items"]:
            ctx.flags.add(item["flag"])
            if "item" in item:
                ctx.items.add(item["item"])
    (game / "icon-menu.json").write_text(
        json.dumps({"menus": ctx.icon_menus}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    rows = sorted(lines, key=lambda line: line.offset)
    row_offsets = [line.offset for line in rows]
    scene_dir = game / "scene"
    for old in scene_dir.glob("L_*.txt"):
        old.unlink()
    for old in list(scene_dir.glob("D_*.txt")) + list(scene_dir.glob("W_*.txt")):
        old.unlink()
    total_lines = 0
    with se_synth.SeValidator(elf) as se_val:
        ctx.se_valid = se_val.is_valid
        for index, label in enumerate(labels):
            label.ins = decode_range(elf.data, label.start, label.end)
            following = labels[index + 1] if index + 1 < len(labels) else None
            next_name = following.name if following and following.start == label.end else None
            writer = LabelWriter(ctx, helpers, label, rows, row_offsets, elf.data, next_name)
            out = writer.write()
            visual.group_figure_clears(out)
            total_lines += writer.lines_written
            (scene_dir / f"L_{label.name}.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
    specials = special_days(elf, names_by_vaddr)
    driver = write_driver(game, specials, ctx, {label.name for label in labels})
    uncovered = [line for line in lines if line.index not in ctx.covered]
    return {
        "labels": len(labels),
        "label_lines": total_lines,
        "lines_covered": len(ctx.covered),
        "lines_uncovered": len(uncovered),
        "uncovered_sample": [f"0x{line.offset:06x}" for line in uncovered[:12]],
        "flags": len(ctx.flags),
        "items": len(ctx.items),
        "driver_scenes": driver,
        "buttons": ctx.buttons,
        "functions": len(ctx.functions),
        "special_days": specials,
        "extra_voices": sorted(ctx.extra_voices),
        "bgm_tracks": sorted(ctx.bgm_tracks),
        "se_codes": sorted([c, int(lp)] for c, lp in ctx.se_codes),
        **ctx.stats,
    }
