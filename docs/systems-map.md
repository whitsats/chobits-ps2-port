# 游戏系统与剧本的静态解析（2026-11-21）

本文只记录**从本盘字节直接得到**的结论：ELF 符号表（`SLPM_652.55` 保留 `.symtab`，6,804 个命名符号）、符号分组、以及它们对应的数据块地址。没有运行证据的推断会明确标注。
机器可读结果：`local/analysis/elf-systems.json`（符号 + 地址 + 大小）、`local/analysis/asset-map.json`（素材分组与声音库映射）、`local/analysis/slot-machine-disasm.txt`（转轮反汇编）。
复跑：`python -B -m tools.assets.systems`。

地址均为 ELF 虚拟地址，换算文件偏移需按节表映射（`tools/ps2/*` 与 `local/tmp/disasm.py` 里有现成实现）。

## 1. 周计划（weekly）

调用链（按函数体交叉引用与既有反汇编一致）：

| 地址 | 符号 | 大小 | 作用（由调用关系判断） |
| --- | --- | ---: | --- |
| `0x001408F0` | `weekly_init` | 360 | 周计划初始化 |
| `0x00140C70` | `weekly_date_set` | 540 | 日期推进与显示 |
| `0x001412C0` | `weekly_every` | 1,292 | 每周主循环 |
| `0x00141C60` | `weekly_setting` | 2,368 | 行动选择（补习／打工／外出／休息） |
| `0x001425F0` | `weekly_menu` | 1,436 | 周菜单 |
| `0x00142BD0` | `weekly_slot_machine` | 1,024 | 转轮；调用 `rand`、`SetSE`、`slot_bonus_check`、`weekly_menu_finish` |
| `0x00142FD0` | `slot_bonus_check` | 608 | 奖励判定（独立于周循环，可单独测） |
| `0x001434E0` | `weekly_randam_set` | 628 | 随机数准备 |
| `0x00143760` | `weekly_chi_set` | 1,228 | 唧的状态／成长结算 |

数据与全局量：`weekly_fix_data`（`0x0029EF30`，560 B）、`WEEKLY_FS_OBJ`（`0x0029DE50`，720 B）、`weekly_bonus`（`0x002E9CA8`，2 B）、`weekly_count`（`0x002E9CB0`）、`weekly_status`（`0x002E9CB4`）、`week_target_style$1436`。
`weekly_scenario_set`（`0x00140A60`）把周计划结果写入剧本选择，`comobj_weekly_style`（`0x0013C400`）是周界面的 UI 对象。

**仍缺运行证据**：首次触发周、金钱增减、奖励范围与写入时机。奖励表已解出（见 `slot-machine-disasm.txt`），但未与实机数值对齐。

## 2. 转轮与奖励（slot）

- `weekly_slot_machine` → `slot_bonus_check`；随机源为 `srand`(`0x00120BC8`)/`rand`(`0x00120BE0`)。
- 三条奖励 UI 字符串：`str_slot_bonus0`(`0x0029F160`,48 B)、`str_slot_bonus1`(`0x0029F190`,60 B)、`str_slot_bonus2`(`0x0029F1D0`,56 B)。
- `bonus_album_no$467`(`0x002E3830`,14 B) 把奖励与鉴赏编号关联；`port_slot`/`ocSlot`/`slot_no` 保存本次结果。

**可验证点**：抽样时点（按键前／后）、能否读档重掷、奖励与实际金钱/道具的差值。移植端必须复刻同一抽样顺序才能对齐结果。

## 3. 金钱、道具与商店

| 符号 | 地址 | 备注 |
| --- | --- | --- |
| `money_fix_data` | `0x0029E440` | 144 B，初始金钱／上限表 |
| `money_add` / `money_inout` / `money_display` | `0x0013E500` / `0x0013E360` / `0x0013E1B0` | 增减、结算动画、显示 |
| `item_count_add` | `0x0014A230` | 道具计数（移植端唯一的写入口） |
| `get_item_count_index` | `0x0014A1E0` | 道具 ID → 槽位 |
| `sfunc_shop` | `0x00161380` | 商店流程（1,880 B） |
| `ITEM_BOOK_OBJ` / `ITEM_FOOD_OBJ` | `0x002D0ED0` / `0x002D1290` | 道具表（960 / 888 B） |
| `str_shop_menu` | `0x002E08E0` | 商店文本 |

## 4. 鉴赏、影片与结局

- 影片播放走 Sony `MoviePlay2_*`：`MoviePlay2_start`(`0x00126290`)、`MoviePlay2_part1/2`、`MoviePlay2_end`、`MoviePlay2_FileClose`。
- 全局量 `MovieWidth`/`MovieHeight`/`MovieFrame`/`MovieCansel_trig`（`0x002E9A28` 起）正是 640×240、29.97 fps 的播放参数，与 `local/assets/video/` 提取结果一致。
- `album_data`(`0x002D01F0`,720 B)、`album_complete_check`(`0x00154690`)、`album_count`/`album_page`/`album_mode` 决定鉴赏完成度；`movie_complete_check`(`0x0014EF90`) 管影片解锁。
- 16 种结局由日期脚本决定。2 月 8 日及 22 日分别进入成绩脚本 `S_08_501/503`，后续 `S_08_997/998` 选出 15 个结局插图场景。11 月 14 日可进入 `S_01_1114B_00BB` 的主线结局。编译和浏览器验收见 [WebGAL 构建与交互验收](webgal-build-and-interaction.md)。

## 5. 剧本与事件

- 事件菜单：`event_menu`(`0x0014F730`,2,200 B)、`event_menu_fix_data`(`0x002CDC20`,544 B)、`str_event_menu`(`0x002CDE40`,960 B)、`EVENT_OBJ`(`0x002CD270`,600 B)。
- 场景选择：`weekly_scenario_set`、`sel_change_scenario`(`0x00141B40`)、`schedule_scenario`(`0x0026D660`)、`map_scenario_ptr`(`0x00296E80`)、`last_scenario_ptr`、`hit_scenario_interval`。
- 文本本体仍在 ELF 的定长文本区：`tools/script/extract.py` 已抽出 **13,011 条**候选（`data/translation.jsonl` 与 `local/script/translation-inventory.jsonl` 一一对应），其中 12,930 条按 Shift-JIS 与盘内字节逐字吻合，70 条自定义字库、11 条索引不符。

**尚未打通**：场景脚本如何以 ID 引用 `A0xx` 素材（贴图／语音／影片）。这需要运行期 trace（现有 PCSX2 + PINE + 虚拟手柄链路已经可用），静态上只能看到 `map_scenario_ptr` 这类指针表。

## 6. 素材与系统的对应

`local/analysis/asset-map.json` 给出可直接使用的分组结论：

| 组 | 内容 |
| --- | --- |
| `A000` | 标题／系统贴图、两段音效样本、乐器库与一首 MIDI 歌曲（`A000/A016`） |
| `A020` | 事件贴图包（`A020/A020` 336 张、`A021` 159 张）+ 10 组「声音库＋采样＋序列」 |
| `A040`–`A240` | 16 组 BGM／音效：每组 32 个文件，按「库（Vers/Head/Vagi/Setb）→ 采样 ADPCM → 序列（Sequ/Sesq）」循环 |
| `A900`/`A920`/`A940` | 67 段影片 |
| `A980` | 18 个长语音库，头部第二 u32 为片段数（合计 965 段） |

声音库到采样文件的映射由 `Head` 块里的字节大小确定（184/184 全部命中），见 `asset-map.json` 的 `iecs_banks[].companions`。

## 7. 建议的下一步（按性价比）

1. 用 PCSX2 实跑首周，记录金钱、随机结果与 `weekly_bonus` 的变化，把静态奖励表变成可对账的数据。
2. 在 `slot_bonus_check` 下断点／打日志，确认抽样顺序与读档行为。
3. 用场景切换时的文件读取日志（PCSX2 EmuLog 已能记录 `A900A900.;1` 这类文件名）建立「场景 → 素材组」映射。
4. 若要做 BGM 复刻，再逆 `Sequ` 事件流；否则直接用录制音频。
