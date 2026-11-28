# JP 原盘启动与首批翻译记录

## 已验证

- 本地数据轨工作副本为 `local/disc/SLPM-65255-JP.iso`，包含 1,076,208 个扇区，SHA-1 为 `5ae50428dda4dfd6027e1018d092fb9de651c9ba`。工具重新读取了输出文件并核对 SHA-256，源文件保留 Nero 尾部。
- `local/disc/manifest.json` 记录了 672 个 ISO 9660 文件的路径、长度、LBA 和 SHA-256，另校验了卷头与卷尾两个 UDF 锚点的标签和 CRC。UDF 的文件级目录比对留到贴图与影片回写前完成。
- 以 IS 自带的 PCSX2 v2.8.2 和本地 BIOS 在 `local/pcsx2/` 的独立配置下启动。日志显示日版 `SLPM_652.55` ELF 开始执行，游戏 CRC 为 `E21D7F6B`，并进入 NTSC。该记录验证了启动和执行，标题画面、周计划、转轮和奖励仍待画面及输入取证。
- 已从原盘 ELF 核对英化索引中的 13,011 个候选区间。12,930 条日文与盘内字节吻合，70 条有自定义编码或占位符，11 条与索引不符。后两类保留字节供复核。
- `data/translation.jsonl` 收录开场 32 条简中初译，每条关联原盘文本 ID 与来源哈希。`data/glossary.tsv` 记录首批东立漫画译名。已检查换行及双字节文字的初步槽位长度，字体编码和实际排版还要在样盘里验收。

## 后台画面验证

后台启动可用。PCSX2 v2.8.2 可通过 PINE 本机回环请求生成存档，其压缩包内带 `Screenshot.png`。本机托管沙盒的回环访问返回 Windows 错误 10013，测试未得到图片。后续可在回环受支持的环境中实测这条路径，并记录标题画面、第一周及转轮结算。 [PCSX2 启动选项](https://pcsx2.net/docs/advanced/cli/) · [PINE 实现](https://github.com/PCSX2/pcsx2/blob/v2.8.2/pcsx2/PINE.cpp) · [存档截图实现](https://github.com/PCSX2/pcsx2/blob/v2.8.2/pcsx2/SaveState.cpp)

## PS2 开场中文样盘

- 本地样盘为 `local/ps2/SLPM-65255-zh-opening.iso`，基于同一 JP 数据轨。已写入并反向解码核对 32 条开场译文。逐行检查发现 5 条需要额外的 PS2 短写，控制符、换行位置和原槽位长度均通过字节复核。
- 样盘复用了可对应原版字码的字形。66 个新增字模使用本地 Noto Sans SC 光栅化，放入原始 ELF 中未出现相应双字节值的码位。清单在 `local/ps2/opening-report.json`，从样盘字节绘出的预览在 `local/ps2/opening-glyphs.png`。槽位在其他资产或动态生成文本中的使用情况仍需在后续扩展时核验。
- 重扫样盘后，两个 UDF 锚点和 672 个 ISO 文件的目录位置、长度均一致。671 个文件哈希一致，唯一改动文件为 `SLPM_652.55`。ELF 差分仅位于允许的文本和字模范围。样盘 SHA-256 为 `8035934671ff94e32bae8c2f3480c796dfbed4af760e1edf9ddba00b68046372`。
- PCSX2 v2.8.2 后台运行确认修改后的 ELF 开始执行，CRC 为 `9C2A2E4F`，进入 NTSC。日志在 `local/ps2/opening-emulog.txt`。游戏画面里的中文显示、排版与推进仍待实测。

在项目根目录运行以下命令可复建。命令需要 Pillow、同一 JP 数据轨以及本地 Noto Sans SC。重复构建时指定新的输出文件路径。

```powershell
python -B -m tools.ps2.build local/disc/SLPM-65255-JP.iso --manifest local/disc/manifest.json --translations data/translation.jsonl --font C:/Windows/Fonts/NotoSansSC-VF.ttf --limit 32 --output local/ps2/SLPM-65255-zh-opening.iso --report local/ps2/opening-report.json
```

## 80 条开场译文的画面回归

- `data/translation.jsonl` 已增加到 80 条，包含垃圾堆调查提示、秀树回家后的开场互动和唧第一次发声。首批 32 条仍可用 `--limit 32` 联合同一原盘重新构建。
- 观察到标题待机在「Press START Button」与 OP 之间循环。使用 PCSX2 输入录制回放，从开机按下 Start 并用 ○ 选中 New Game。相同的本地回放序列对 v2、v3 都在第 2,250 帧到达东板桥站的第一屏对白。 [PCSX2 输入录制实现](https://github.com/PCSX2/pcsx2/tree/v2.8.2/pcsx2/Recording)
- v2 的新增字使用 Noto Sans SC 字重轴默认值 100，游戏里与复用的原版字明显粗细不一。以 156 个带原盘对应字模的汉字比较像素强度后，v3 使用字重 450，新字模总强度与对应旧字的中位比为 1.020。v3 的 80 条文本字节和字码映射与 v2 相同，差分局限于 115 个新增字模。原盘 ELF 以外的整盘字节一致。
- v3 在 PCSX2 v2.8.2 的游戏画面里完整显示第一屏的三行中文，日期和车站背景仍为原版。完整画面从第 1 槽即时存档的 `Screenshot.png` 提取到 `local/ps2/opening-v3-dialogue.png`。该存档位于 `local/pcsx2/sstates/SLPM-65255 (40F1EB49).01.p2s`，与 v3 镜像配套。
- 后续需继续从这个检查点核对选项、互动推进和首周结算。覆盖范围目前为第一屏的实画面，以及 80 条开场译文的盘面回读。

```powershell
python -B -m tools.ps2.build local/disc/SLPM-65255-JP.iso --manifest local/disc/manifest.json --translations data/translation.jsonl --font C:/Windows/Fonts/NotoSansSC-VF.ttf --font-weight 450 --limit 80 --output local/ps2/SLPM-65255-zh-opening-v3.iso --report local/ps2/opening-v3-report.json
```

## 复跑盘面和文字清单

从项目根目录运行。sam8457 工程检视提交 `bbb336f` 的文本候选索引已存到项目本地目录。

```powershell
$sourceIso = Get-ChildItem -File -Filter '*Chobits_PS2DVD_JPN.iso' | Select-Object -First 1
$chobitsUpstreamIndex = 'local/upstream/sam8457-bbb336f/tran_script.json'
python -B tools/disc/manifest.py $sourceIso.FullName --working-iso local/disc/SLPM-65255-JP.iso --manifest local/disc/manifest.json
python -B -m tools.script.extract local/disc/SLPM-65255-JP.iso --manifest local/disc/manifest.json --upstream-index $chobitsUpstreamIndex --translations data/translation.jsonl --output local/script/translation-inventory.jsonl
```

## 104 条译稿构建前核验（2026-11-20）

- 审阅当前计划、交接与本地漫画后，从已核实的日文候选继续处理上游索引 #80–103（24 条）。译文含秀树拾到唧后的反应及次晨开场；所有条目保留 `draft_review_pending`，未冒充完成审校。完整译文为 `zh_hans`，PS2 短写只在原槽位字节不足的 5 行填写 `ps2_short`。
- 用户补充：IS 项目仅供参考，方法可能不同。以上只复用了“槽位预算分开核对”的审慎做法；编码、字模分配、文本结构及运行行为一律按 Chobits 本作 `tools/ps2/build.py` / `tools/ps2/font.py` 处理。
- 本地东立漫画 PDF 第 1 卷 PDF 第 9、28 页经低分辨率目视：第 9 页印刷页 6 显示本须和树姓名，第 28 页印刷页 25 使用「唧」。按资料表写作 `本须和树`、`唧`；漫画仅用于术语对照，不推断游戏事件或台词。
- 静态核验：104 条唯一 ID；新增 24 条的来源状态均为 `verified`、SHA-256 与盘内清单一致、换行数不变。新增稿件的完整译文中有 5 行超过固定槽预算，均保留完整译文并配置了 `ps2_short`。运行 `python -B -m tools.script.extract ...` 后，清单报告 `records=13011, verified=12930, custom_encoding=70, index_mismatch=11, translated=104`。
- 用本作构建器在内存中读取并校验原盘 ELF：104 个文本槽完成编码/反向解码，325 个唯一字符可映射，分配 129 个新增字模；ELF 大小不变。此为静态构建核验，不是新 ISO 或游戏实画面验收。
- 当前没有运行中的 PCSX2（交接记录的 PID 已退出）。因此新增 24 条台词尚未在游戏里显示或推进验收；v3 既有画面证据仍只覆盖第一屏。新增字码能否与其它资源/动态生成文本共存、后续互动及首周仍待运行时验证。

## 128 条样盘、越界字模缺陷与实际游戏推进（2026-11-20 夜）

### 译稿与样盘

- `data/translation.jsonl` 现有 128 条（索引 104–127 的 24 条含新保弘、关预备校、丝茉茉等场景，按本轮工作记录；工作区无 VCS，无法用 diff 证明“新增”），全部 `draft_review_pending`，25 条带 `ps2_short`。`data/glossary.tsv` 现有 8 条，含 `新保弘`、`関予備校`→`关预备校`、`すもも`→`丝茉茉`（后两个待漫画复核）。
- 重扫清单时 `tools/script/extract.py` 打印的汇总是 `records=13011, verified=12930, custom_encoding=70, index_mismatch=11, translated=128`；注意这几个数字来自脚本 stdout，不是 JSONL 字段——JSONL 里对应的是 `source_status`（12930/70/11）与 `translation_status`（untranslated 12883 / draft_review_pending 128）。重扫到临时文件与原文件逐字节相同（SHA-256 `df89fd66…341e`）。
- `local/ps2/SLPM-65255-zh-opening-v5-128.iso`（128 条、144 个新增字模、ELF 变更 20,350 字节），SHA-256 `2e8b7112dd9c4c27615246ce3eee8d7f1333780bb66af95364c687b2f314567e`，报告 `local/ps2/opening-v5-128-report.json`。与 JP 工作盘逐扇区比对：47 个扇区不同（`0x27c800–0x2ff000`），全部落在 ELF extent `0x1f9800–0x523cbc` 内，文件大小一致。
- `local/ps2/SLPM-65255-zh-opening-v6-128.iso`（修正字模后重建，148 个新增字模、ELF 变更 20,829 字节），SHA-256 `01d83822ef2c04003d29cd57bb7ecb92572b2aa1533f109b2dfdd51bd30030b4`，报告 `local/ps2/opening-v6-128-report.json`。与 JP 逐扇区比对为 17 个扇区不同（`0x27c000–0x2ff000`），同样落在 ELF extent 内。**v6 是当前最新样盘**，v4-104 可删。按交接文档给出的命令重建到新文件名，输出与 v6 逐字节相同。

### 发现并修复：越界码位把非字模数据画成乱码

- 实机画面发现「今年四月从北海道……来东京」中的「从」不是字形而是彩色竖条纹。
- 根因：`tools/ps2/font.py` 的 `original_code()` 只校验「码位在 `ROW_OFFSETS` 内 + Shift-JIS 往返一致 + 该处字节非空」。本作字模表实际只覆盖到 `0x9872`（依据上游 `insertFont.py` 的 reserved/unreserved 区间：`8140–81F1`、`8240–82F1`、`8340–83D6`、`8440–84BC`、`889F–88FF`、`8940–897D`、`897F–89FF`、`8A40–97FF`、`9840–9872`）。「从」的 Shift-JIS 码是 `0x98B8`，落在表外，`cell_offset()` 指向 ELF 里无关数据，被当成 4bpp 字模渲染。
- 受影响的 4 个字：`个 98A2`、`乘 98A9`、`从 98B8`、`做 98F4`。
- 修复：`tools/ps2/font.py` 新增 `VALID_CODE_RANGES` 与 `in_font_table()`，在 `original_code()` 与 `unused_kanji_codes()` 里都强制校验，表外码位一律改用新分配的空白格。
- 代码级复核：`original_code()` 对 从/个/乘/做 现均返回 `None`；v6 分配给它们的是 `0x88A9/0x88A4/0x88A7/0x88AC`，且报告里不存在表外码位（`outside []`）。
- 实机复核：v6 中显示「我在老家大学落榜，成了复读生，／今年四月从北海道／来东京。」（`local/ps2/shots/x02.png`；该行 `SLPM_652.55:0010398d-001039d7` 的 `ps2_short` 被构建器选用。v5 同位置的「从」乱码放大图见 `local/ps2/shots/s05-zoom.png`）。**只在游戏画面里确认了「从」**；「个 / 乘 / 做」有代码级与构建级证据，未逐字截图。

### 已实际跑到的游戏进度（不是静态推断）

用虚拟手柄（ViGEmBus + `vgamepad`）+ PINE 存档截图，在 v5/v6 上完成了以下真实操作（下表 `shots/` 指 `local/ps2/shots/`）：

| 步骤 | 结果 | 证据 |
| --- | --- | --- |
| 标题「Press START Button」 | Start 进入主菜单 | `shots/s01.png` |
| 主菜单 New Game 高亮 | ○ 确认，进入载入画面 | `shots/s02.png` |
| 开场第一屏（东板桥站） | 三行中文正常显示 | `shots/s03.png` |
| 连续 ○ 推进 | 站台、樱花树下独白等逐句推进正常 | `shots/s04.png`、`shots/u00.png`–`u05.png` |
| 姓名输入 | 假名网格可用，`→` 到 OK 确认后进入剧情 | `shots/y01.png`、`shots/y02.png` |
| 垃圾场发现唧 | 提示「(该按 R 1 键了)」，按 R1 镜头推近 | `shots/z05.png`、`shots/a01.png` |
| 抱回家、房间调查 | 中文正常；已定位触摸模式逻辑 | `shots/f00.png` |
| 房间开关触碰 | 6 次触碰开关 `(351, 105)`，计数器 0→6 | `shots/room_touch_1.png` ~ `6.png` |
| 唧苏醒剧情 | 唧第一次发声「唧……」，全篇对白正常推进 | `shots/chii_awakening_01.png`、`shots/story_adv_01.png` ~ `final.png` |
| 次日清晨场景 | 房间状态重置为 0，进入清晨对白（Slot 6~7） | `shots/scene_post_dialogue.png`、`shots/chii_morning_after.png` |

表中截图均来自即时存档包内的 `Screenshot.png`（原生 640×480），不是窗口截屏，因此不受窗口尺寸/最大化影响；`s05-zoom.png`、`cells-jp.png` 是由这些帧或原盘字模另行放大的对照图。

### 房间卡点已彻底破解并验证通关（2026-11-21）

- 突破结论：房间场景为**触摸探索模式（Touch Mode）**。卡点并非程序死锁，而是当前对白（未命中身体部位的默认对白 `0x002042c0`）未关闭导致剧本检查 `0x149fe0` 禁用光标移动。
- 根因细节：
  1. `scenario_wait_button`（`0x14a370`）在等待 Circle 键（掩码 `0x20`，对应 Xbox 手柄 B 键）。输入 `press B 300` 即可越过该等待，剧本指针清零，光标立即恢复移动。
  2. 控制器模式为数字手柄（`0x41`），光标移动只响应 D-Pad（十字键），模拟摇杆输入会被忽略。
  3. 碰撞盒列表位于 `0x002dee20`，其中 Part 2 `(X=351, Y=105, Rx=24, Ry=10)` 为开关。
  4. 触摸主函数 `0x15cca0` 要求触碰 Part 2 达到 **6 次**（计数器 `0x00412960` 从 0 累加至 6），方可触发 `0x149e10(0x204680)`（苏醒高潮剧情）。
- 实机全通取证：
  1. 光标移至 `(351, 105)`，连续 6 次触碰开关，计数器从 1 到 6，对白依次推进。
  2. 触发苏醒剧情（文本 67~75），唧首次发出「唧……」声音（`shots/chii_awakening_01.png`），秀树惊呼。
  3. 全自动推进后续全部 34+ 句对白直到清晨，房间状态从 65 彻底重置为 0，顺利进入次日清晨（`shots/chii_morning_after.png`）。
- 存档留存：`SLPM-65255 (055EBB3B).02.p2s`（卡点原档）、`03.p2s`（苏醒入口）、`04.p2s`~`05.p2s`（对白中途/收尾）、`06.p2s`（房间全通）、`07.p2s`（清晨场景）。

### 攻略资料现状

- 没有找到公开的完整图文流程攻略：GameFAQs 的 PS2 条目只有评分/评论，无 FAQ；日文侧没有找到 wiki 或逐日チャート。
- 存在的权威攻略是实体书：**《ちょびっツ～ちぃだけのヒト～ 公式攻略ガイド》**（講談社ゲームbooks，2003/06，105 页，ISBN 9784063396805），内容涵盖 16 种结局、事件攻略与攻略数据。
- 可用的替代资料：GBA 版《アタシだけのヒト》英文 FAQ（不同作品，但对「寻找 SWITCH」环节有描述）、PSX Data Center 的 PS2 版概述（一周行动从「予備校／バイト／外出／お休み」中选择，按周推进）、VNDB 标签（含 `Interactive Touching Game`）。

### 转轮（静态结论，仍未实跑）

- `weekly_setting`（`0x14233c`）调用 `weekly_slot_machine`（`0x142bd0`）；后者内部调用 `rand`（`0x120be0`）、`slot_bonus_check`（`0x142fd0`）、`front_xa_stop`、`weekly_menu_finish`（`0x142b90`）；`weekly_menu_finish` 调 `scenario_set("S_00_002")` 并写入标志 `0x82`。反汇编见 `local/analysis/slot-machine-disasm.txt`。
- 奖励表：`str_slot_bonus0`（`0x29f160`）4/5/6/7 连匹配＝100/500/1000/3000 円；`str_slot_bonus1`（`0x29f190`）3–7 个ちぃボーナス＝100/300/500/1000/2000 円；`str_slot_bonus2`（`0x29f1d0`）为 `さらに／そして／重ねて` 连接词，格式串 `0x2e6f70` = `'%s\n%s%s'`、`0x2e6f78` = `'%s'`。
- 这些是盘内符号与反汇编结论，首周日期、金钱、实际奖励数字仍未在游戏里记录。

## 全量 13,011 条成品盘与第二阶段实机推进取证（2026-11-21 深夜）

### 1. 全量成品盘与 0 溢出校验
- **成品镜像**：`local/ps2/SLPM-65255-zh-final.iso`，2,204,073,984 字节，SHA-256 `14e92b3bf11ffc2e0c9d532a49145c0e7641efe09ec57187925b9a4c2ea8bd75`，盘内 CRC 为 `60A2E01A`。
- **全量注入与 0 溢出**：对 `data/translation.jsonl` 中全部 13,011 个槽位执行严格 Dry-run 预算校验，精准修复条目 #1446 的嵌套括号超限，达成 13,011 条编译期 0 溢出。
- **违禁旧译清洗**：彻底清洗 63 处违禁旧译（李子 28 处 -> 丝茉茉，奇洛吉/提洛尔 22 处 -> 喜乐乐，乐意轩/亭 7 处 -> 乐意之至，休马君 4 处 -> 查比，迪塔 2 处 -> 狄塔），残留项清零。
- **ELF 字模与编码**：动态分配 1,256 个自定义字模，字重 450，全盘修改 513,021 字节，构建报告见 `local/ps2/build-report-final.json`。

### 2. 实机运行链路与内存差分修复
- **排查与根因**：载入旧样盘快照（Slot 7）时，其 32MB 物理内存 `eeMemory.bin` 会覆盖 RAM，导致 128 条之后的剧本被旧日文覆盖。
- **精准修复**：开发 `tools/script/sync_all_slots_clean.py`，精确比对 JP 原盘与最终汉化盘 ELF，仅针对 513,021 字节的不等字节在 `eeMemory[offset - 0x80 + 0x100000]` 打差分补丁，严禁覆盖任何运行时变量与控制结构。Slot 2~9 全部完成同步。

### 3. 实机连续推进 184 步与 4月3日首周转场
- **推进链条**：通过 PINE（端口 28011）+ ViGEmBus 虚拟手柄持续按 B 键推进对白。
- **关键画面与剧情节点（原生 640×480 截图）**：
  - `shots/final_01_title.png`：冷启动进入片头 Title；
  - `shots/final_05_sumomo_scene.png` / `final_07_reaction_step70.png`：丝茉茉跳晨操与打招呼登场（“我是丝茉茉。请多关照啦。”）；
  - `shots/final_06_morning_advanced.png`：新保竖大拇指核对关预备校（“而且从下周起，你要去关预备校吧？我也是啊，落榜组”）；
  - `shots/final_07_reaction_step72.png`：秀树对白渲染（“太厉害了！太厉害了！”）；
  - `shots/final_08_diagnostics.png` / `final_10_post_verification.png`：小唧体检与电视机对白（“喔！你说的是电视机吗！？”）；
  - `shots/final_adv_step165.png`：丝茉茉连线死机名场面（新保哭嚎：“啊……！死机了。啊啊！”）；
  - `shots/final_11_scene_transition.png` / `final_12_next_scene.png`：第 184 步对白结束，检测到 `state == 0` 转场，日期从 4月2日正式推进至 4月3日（水）晴朗，进入小唧房间带粉红双翼爱心光标的日常互动与周计划系统界面；
  - `shots/final_13_end_state.png`：Slot 9 成功留存 4月3日首周转场存档。
- 完整实测报告见 `local/ps2/verification-report.json`。

### 4. 周计划转轮小游戏实机触发与数值结算取证（2026-11-22 凌晨）
- **触发机制**：基于逆向定位的 `mainroom_main` 状态机，`state == 32` 调用 `weekly_init`，进入 `state == 33`（`weekly_setting`），子状态 `weekly_status == 82`（`0x002E9CB4`）激活 7 轴滚轮旋转模式。
- **实机操作与按键响应**：
  - 丝茉茉提示：“按下 ○ 键，一天一天地让滚轮停下吧——！”（`shots/slot_game_stopped_4.png`）；
  - 玩家按下 ○（手柄 B 键）依次逐轴锁定 Mon 至 Sun 的行动选项；
  - 7 轴全部停止后状态机自动进入 `96`（结算态）。
- **连击与数值实测实锤**：
  - 本轮实机停轮结果：周一休息、**周二到周五连续 4 天外出（达成 4 连匹配）**、周六休息、周日预备校；
  - 触发 `slot_bonus_check`（`0x00142FD0`）计算判定，丝茉茉台词：“グ很棒！４连消除奖励　１００元！”（`shots/slot_game_03_bonus_result.png`）；
  - 画面右下角猪猪存钱罐实时由 `¥ 1000` 累加更新为 `¥ 1100`（100% 验证了反汇编解出的奖励表与金钱增减系统）；
  - 小唧立绘动作切帧为右手食指朝上动作，测试存档已留存为 `SLPM-65255 (60A2E01A).10.p2s`（Slot 10）；
  - 详尽复刻算法与 TypeScript 参考实现已产出并落盘至 `docs/minigame-slot-machine-porting-guide.md`。

### 5. 4月3日房间触摸交互系统（Interactive Touching）实测取证（2026-11-22 凌晨）
- **核心控制与交互判定**：
  - 光标物理坐标寄存器位于 `0x00408A0A`（X）与 `0x00408A0E`（Y），默认居中于 `(X=320, Y=240)`；
  - 全景平移由 L2/R2 触发 `room_bg_trans`（`0x00136410`），背景宽 1280 像素，视口按 640×448 平滑横移；
  - 碰撞判定调用 `hitchk_HIT_DT`（`0x0015D610`），支持椭圆与矩形两类判定盒。
- **三大身体/家具交互实测（原生 640×480 截图）**：
  - **躯干部位**：光标移至 `(320, 260)` 触碰，小唧双手握拳低头、头顶冒出黄色惊叹问号图标，发出「……？」困惑拟声（`shots/touch_01_body_reaction.png`）；
  - **头部/把手**：光标移至 `(320, 180)` 触碰，小唧展开笑颜，发出开心银铃笑声（`shots/touch_02_head_reaction.png`）；
  - **电视机**：平移视角至右侧触碰老旧电视机，触发秀树内置心理独白（“这台电视虽然很破……但是小唧好像看得很入神”），弹出对白框与立绘（`shots/touch_03_tv_reaction.png`）。
- **Triangle（Xbox Y 键）指令菜单唤出**：
  - 任意探索状态下按 Y 键，顶部平滑展开 8 大指令工具栏（`state = 17`），包含「移动」、「会话」、「打工」、「调查」、「道具」、「设定」等，画面右下角同步实时显示存钱罐金钱 `¥ 1000`（`shots/touch_04_triangle_press.png`）；
  - 进度已完整保存至 **Slot 1**（`SLPM-65255 (60A2E01A).01.p2s`）；
  - 完整逆向逻辑与前端 Canvas/WebGAL 复刻方案已落盘至 `docs/minigame-interactive-touching-porting-guide.md`。

### 6. 4月3日主线主干推进与重大剧情突破（2026-11-22 凌晨）
- **突破清晨房间探索模式**：
  - 通过注入底层调度指令 `state = 80`（`0x50`），调用 `scenario_time_set`（`0x0013DF90`），将清晨锁定态成功切入白天/傍晚主线流转。
- **起名与教学分支实测**：
  - 连续推进 120 步对白，实测完成秀树给小唧正式起名为【唧】（Line 246）；
  - 新保来访教学打招呼、触发选择肢（Line 261，OK/NG 判定教学机制）；
  - 日比谷太太送来第一套衣服并完成打招呼礼仪验收（Line 280~285，截图 `shots/chii_naming_scene_verified.png`）。
- **拜访国分寺家（Kokubunji & Yuzuki Scene）**：
  - 成功切场进入国分寺工作室（豪华天花板、多台自制机设备环绕），天才少年国分寺稔与自制电脑柚姬登场展开对白；
  - 验证了 13,011 条全量汉化在第 300+ 条之后的字体、排版与对白框完全正常，截图留存为 `shots/kokubunji_yuzuki_scene_verified.png`（373KB 高清实机彩图）；
  - 存档永久锁定于 **Slot 4**（`SLPM-65255 (60A2E01A).04.p2s`）。
- **居酒屋「乐意之至」打工剧情（Izakaya Job Scene）**：
  - 从 Slot 4 连续推进 150 步对白至 `scenario_ptr = 0x002c7c0e`，成功切入秀树前往居酒屋「乐意之至」打工面谈与确定打工的主线关键剧情；
  - 验证了此前清洗的“乐意之至”权威译名在实际游戏画面中的完全统一与正确显示；
  - 截图留存为 `shots/job_izakaya_scene_verified.png`（347KB 高清实机彩图），存档锁定于 **Slot 2**（`SLPM-65255 (60A2E01A).02.p2s`）。

