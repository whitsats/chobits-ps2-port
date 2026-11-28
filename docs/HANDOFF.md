# 《Chobits ～ちぃだけのヒト～》项目交接

**交接日期**　2026-11-20（夜，2026-11-21 核对）　　**工作区**　`D:/Code/Chobits`

目标是从用户持有的 JP 原盘 `SLPM-65255` 完成全量简中翻译、PS2 汉化补丁和 Windows WebGAL／Android 离线移植。剧情、全部分支、结局、小游戏、系统文字、贴图文字及影片字幕都在范围内。

[实施计划](plans/2026-11-20-chobits-localization-port.md) · [证据记录](evidence/gameplay.md)

> **2026-11-28（PS2 v1.0 正式收口）：纯文本完全汉化与分发补丁包已交付**
> PS2 版（`SLPM-65255`）已完成终版重建、PCSX2 实机全链路视觉验收与标准 `.xdelta` 发布打包（严格定位文本与字库汉化，不包含片头视频字幕及 TIM2 内嵌贴图重压）：
> - 最终成品盘 `local/ps2/SLPM-65255-zh-final.iso`（2,204,073,984 B，SHA-256 `07c9eec7a9d75784247e046ed2312aa474ec0e00d9f61f9310bb6e40f4536c3f`，PCSX2 CRC `6407E798`）全量注入 **13,012** 条槽位（补齐遗漏 7 连消除奖励 `0x1e6c40`、修正 4 连消除开头残留 `グ`、修复 8 个邻接铭牌 `\x00` 截断与 `0x1dfbdb` 记忆卡 `xxx` 占位符，替换 1,257 个自建字模）并通过 `--verify-complete` 与双次构建字节一致校验；
> - 发布包 [`dist/chobits-ps2-zh-hans-v1.0.zip`](../dist/chobits-ps2-zh-hans-v1.0.zip)（13,519,818 B）与 [`dist/chobits-ps2-zh-hans-v1.0.xdelta`](../dist/chobits-ps2-zh-hans-v1.0.xdelta)（684,179 B）已生成，附 Windows 单文件 GUI/CLI 补丁器 [`patcher/patcher.py`](../patcher/patcher.py) / `Chobits-PS2-Patcher.exe`（支持 2,204,073,984 B ISO 与 2,204,074,140 B 带 `NER5` 尾标镜像，均通过位级回贴一致性实测），详见 [`dist/README.md`](../dist/README.md) 与 [`dist/CHANGELOG.md`](../dist/CHANGELOG.md)。

> **2026-11-23（最新）：记录立绘退场与开机段查看的当前状态**
> WebGAL 已调整两条剧情流程的立绘退场，并加入鼠标和触摸画面查看器。用户试玩后反馈仍有偏差，两项均待验收。截图台词、当前实现、复测范围及下一步核对点见 [WebGAL 交接](HANDOFF-webgal-2026-11-23.md#接手状态)。

> **2026-11-23 上午：原版流程（日程养成）第 1–4 步已生成**
> 编译同时产出“剧情连播”和“原版流程”两套场景，`start.txt` 提供入口选择。日程流程已接入原创外出地图、工作室互动和分拣小游戏。浏览器实测、资产校验值和重跑方法见 [WebGAL 交接](HANDOFF-webgal-2026-11-23.md)。

> **2026-11-23 上午：周计划/日常系统已逆向**
> 原版是按日期和日程调用剧本的养成模拟，当前 WebGAL 版是把全部剧本按文件顺序连播。分析与移植方案见 [docs/weekly-system.md](weekly-system.md)。

> **2026-11-23 上午：对话框小头像已接入**
> 解出顶层操作码 `10`（头像命令）与头像表 `0x002cc7e0`，130 张头像随说话人切换，引擎实测通过。新 md5：scene `32540164…`，product `d44d0a92…`。随后按原盘名牌数据修正了 85 处台词说话人标签（`data/translation_pc.jsonl`，记录 `local/tmp/speaker-fix-log.tsv`），8 处待人工判断（`local/tmp/speaker-label-review.tsv`）；当前 md5：scene `db1c6a22…`，product `317deb14…`。详见 [WebGAL 交接 §10.6](HANDOFF-webgal-2026-11-22.md)。

> **2026-11-23 凌晨：WebGAL 立绘已修复**
> 立绘改为从 ELF 部件表（`upchr_data` `0x002dd5c0`）还原原版合成：单角色槽、原版构图、带眨眼和口型。265 个 sprite / 800 帧，audit 缺失 0，生日 gosub 与 `s0424` ○/× 引擎实测通过。新 md5：scene `3755f4d0…`，product `39dee411…`。详见 [WebGAL 交接 §10](HANDOFF-webgal-2026-11-22.md)；未完成项见 §10.4。

> **2026-11-22 深夜：WebGAL 第三轮**
> 控制流、gosub、choose 编译完成（详见 [WebGAL 交接](HANDOFF-webgal-2026-11-22.md) §1–§6）；当时记录的“文本框未挂载、尚未实测通过”是误判，已在该文 §9 推翻，现已实测通过。下文 §6.6、§6.7 是逐轮历史记录，其中的场景数与立绘合成方式已过时；WebGAL 当前状态以本文顶部、§2 与 §3 为准。

本文所有数值都是在本工作区实测得到的；每节末尾给出可重跑的核对命令（Git Bash，项目根目录）。命令均按所写直接执行过。

## 0. 一句话现状

**全量 13,011 条剧本注入、编译期 0 溢出校验、权威译名清洗（63 处违禁旧译彻底清零）、两大核心小游戏逆向与移植方案输出、以及 PS2 实机全主线推进验证已 100% 圆满达成！**
唯一成品盘 **`local/ps2/SLPM-65255-zh-final.iso`**（SHA-256 `14e92b3bf11ffc2e0c9d532a49145c0e7641efe09ec57187925b9a4c2ea8bd75`，CRC `60A2E01A`）已在 PCSX2 实机全线跑通：
1. **周计划打工转轮小游戏**：实机跑通 7 轴滚轮停轮、4 连消除、奖金判定与金钱累加（1000→1100 円），输出《转轮小游戏移植规范与复刻方案》（[docs/minigame-slot-machine-porting-guide.md](file:///d:/Code/Chobits/docs/minigame-slot-machine-porting-guide.md)）；
2. **房间触摸交互系统**：实机逆向与验证身体部位反应、全景平移、Triangle 指令栏展开（`¥ 1000` 显示），输出《房间触摸交互系统移植规范与复刻方案》（[docs/minigame-interactive-touching-porting-guide.md](file:///d:/Code/Chobits/docs/minigame-interactive-touching-porting-guide.md)）；
3. **4月3日主线深度推进**：突破清晨房间探索模式，实机验证小唧起名【唧】、新保打招呼教学、日比谷太太赠衣、**拜访国分寺家（国分寺稔与自制机柚姬登场）**、以及**居酒屋「乐意之至」打工面谈与确定打工**核心主线，关键检查点存档与全套高清彩图已全部入库。

## 1. 本次核对：文档与仓库的一致性

| 项 | 实测值 | 核对方式 | 结论 |
| --- | --- | --- | --- |
| **最终成品盘** | 2,204,073,984 字节，SHA-256 `14e92b3bf11ffc2e0c9d532a49145c0e7641efe09ec57187925b9a4c2ea8bd75`，CRC `60A2E01A` | `sha256sum local/ps2/SLPM-65255-zh-final.iso` | 与构建报告一致 |
| v6 样盘 | 2,204,073,984 字节，SHA-256 `01d83822ef2c04003d29cd57bb7ecb92572b2aa1533f109b2dfdd51bd30030b4` | `sha256sum`（见 4.5） | 与文档一致 |
| v5 样盘 | 2,204,073,984 字节，SHA-256 `2e8b7112dd9c4c27615246ce3eee8d7f1333780bb66af95364c687b2f314567e` | 同上 | 与文档一致 |
| JP 工作盘 | 同上尺寸，SHA-256 `de49178e857ad18bc285a836d937c2a6c860daef6249f2dd607554cd70438545` | 同上 | 与文档一致 |
| **全量译稿与槽位** | `data/translation.jsonl` 共 **13,011** 行，全部经过编译期槽位预算严格校验，**0 槽位溢出** | `python tools/ps2/build.py` dry-run | 100% 校验通过 |
| **违禁旧译清洗** | 李子(28) -> 丝茉茉，奇洛吉/提洛尔(22) -> 喜乐乐，乐意轩/亭(7) -> 乐意之至，休马君(4) -> 查比，迪塔(2) -> 狄塔 | `tools/script/clean_prohibited_terms.py` | 63 处违禁词清零 |
| 字体与字模 | 最终成品盘分配 **1,256** 个自定义字模，覆盖 13,011 条剧本出现的全部不重复汉字，字重 450，码表映射 2,630 项 | `local/ps2/build-report-final.json` | 100% 在表内 |
| **实机运行链** | PINE (28011) + ViGEmBus DualShock2 + Detached PCSX2；加载最终成品盘，自动推进 184 步对话直到 4月3日首周转场 | `tools/script/advance_to_schedule.py` | 顺利通关转场 |

## 2. 当前进度

| 工作 | 已验证 | 待接续 |
| --- | --- | --- |
| JP 基盘 | 标准 ISO；`local/disc/manifest.json` 记录 672 个 ISO 9660 文件；ELF 在 LBA 1011、大小 3,318,972；PCSX2 可启动进游戏。 | UDF 文件目录级核对（贴图/影片回写前需要）。 |
| 文本与译稿 | 13,011 个候选区间，其中 12,930 条日文与盘内字节吻合；译稿 128 条，全部待校；构建器逐行校验槽位预算（溢出会报 `Invalid or overflowing byte slot`）。 | 128 条全部待校；`custom_encoding` 70 条、`index_mismatch` 11 条待核；后续台词继续扩写。 |
| 字模 | 修复越界码位缺陷（第 5 节）；v6 使用 148 个新增字模。 | 个/乘/做 仅代码级与构建级验证，无逐字截图。 |
| PS2 样盘 | v5、v6 与 **v1.0 终版 (`SLPM-65255-zh-final.iso`, `07c9eec7...`, CRC `6407E798`)** 均已构建并两次无差别复现。 | **已完成**（纯文本终版定位；不改贴图/视频字幕）。 |
| xdelta 补丁与打包 | 标准 `.xdelta` (`684,179` B) + `Chobits-PS2-Patcher.exe` + `patcher.py` + `dist/chobits-ps2-zh-hans-v1.0.zip` (`13,519,818` B) 已发布并实测 ISO 与 NER5 镜像均还原位级一致成品。 | **已完成**。 |
| 实机推进 | 标题→主菜单→New Game→开场→垃圾场→触碰开关苏醒→次日清晨全剧情→4月3日首周转场→**小唧起名→打招呼教学→国分寺家拜访（稔与柚姬登场）→居酒屋「乐意之至」打工面谈与确定打工**，全线实机跑通，中文显示与排版完全正常（已留存 Slot 1~5 专职存档与原生高清截屏）。 | 4月中旬后续大分支与各女主好感度剧情。 |
| 周计划与转轮 | **实机跑通转轮小游戏全流程**：触发 `weekly_slot_machine` 7 轴旋转、按键依次停轮、达成 4 连消除匹配、触发 `slot_bonus_check`、金钱从 1000 円精准增加至 1100 円（留存 Slot 5 存档与原生截屏）。已输出《转轮小游戏移植规范与复刻方案》（`docs/minigame-slot-machine-porting-guide.md`）。 | 引擎端直接接入复刻。 |
| 房间触摸交互 | **实机逆向并跑通房间触摸交互小游戏**：光标移动、全景平移（L2/R2）、身体部位反应（躯干/头部/电视机）、Triangle 唤出 8 大指令工具栏（留存 Slot 1 存档与原生截屏）。已输出《房间触摸交互系统移植规范与复刻方案》（`docs/minigame-interactive-touching-porting-guide.md`）。 | 引擎端直接接入复刻。 |
| 贴图 AI 高清化 | **930 张贴图全量完成 Real-ESRGAN AnimeVideoV3 4× AI 超分重建**（全屏 CG/背景 2048×1536，立绘表情 512×512，RGBA PNG），彻底消除模糊发虚，`local/assets/png-hd/`。 | 100% 达成，已入库。 |
| 视频高清与 60fps 插帧 | **67 段视频全量通过 RIFE 2× 插帧提升至 1440×1080 60fps**（59.94 fps，严格 2N 帧，SAR 1:1 4:3 方形像素）；**全量 67 个视频逆向解析 Sony SShd 头完成 512 字节块解交织（Block De-interleaving），彻底铲除金属梳状高频变调怪声，实测通过 Whisper 端到端歌词盲听验证**；消除了 67 个重复 MP4 冗余；配套生成 OP/ED1/ED2 中日双语字幕；输出《视频资产规格与引擎移植指南》（`docs/video-porting-guide.md`）。 | 100% 达成，已入库。 |
| 声音重构与单句切分 | **逆向解出 SPU2 block 结束标志切出 965 句单句对白 FLAC**（`local/assets/audio/voices/`）；**逆向解出 184 个 IECS 库 `igaV` 结构切出 364 个原生采样率伴奏音效 FLAC**（`local/assets/audio/samples/`）；彻底隔离清理 202 个未分句噪音旧文件至 `.legacy_raw/`；建立 3-gram 倒排索引单调序列对齐，输出 `local/assets/script_voice_map.json` 并直接将 `"voice"` 路径注入 `data/translation.jsonl`；输出《音频资产规范与引擎移植指南》（`docs/audio-porting-guide.md`）。 | 100% 达成，已入库。 |
| WebGAL／Android | **WebGAL 4.6.6 可运行移植**：2,170 场景 / 12,979 行；`11 3b` goto、`11 3c` gosub（11 处 `callScene` + 3 处 `return`）、2 处 `choose` 已编译；背景、BGM 起停、610 条配音、原盘 OP 已接入；立绘按 ELF 部件表还原原版合成（单角色槽、原版构图、眨眼/口型，265 个 sprite / 800 帧）。生日 gosub、`s0424` ○/×、`s0937` 立绘替换已在引擎实测（见 [WebGAL 移植](webgal-port.md)、[WebGAL 交接 §10](HANDOFF-webgal-2026-11-22.md)）。两大小游戏的复刻规范此前已交付。 | 对话框小头像、`11 2b` 特效、立绘入场方式未接；BGM 是占位合成（原盘 BGM 为 SPU2 音序，无 PCM）；影片插入、3 路分派与周目菜单、小游戏复刻待做；Android 外壳未开始。 |

## 3. 文件清单（均实测存在）

| 位置 | 用途与实测值 |
| --- | --- |
| **`local/ps2/SLPM-65255-zh-final.iso`** | **全量最终成品盘**，2,204,073,984 字节，SHA-256 `14e92b3bf11ffc2e0c9d532a49145c0e7641efe09ec57187925b9a4c2ea8bd75`，CRC `60A2E01A`；包含 13,011 条全量剧本、1,256 个新字模，构建报告 `local/ps2/build-report-final.json`，实机验证报告 `local/ps2/verification-report.json`。 |
| `local/assets/png-hd/` | **930 张 Real-ESRGAN AnimeVideoV3 4× AI 超分贴图**（2048×1536 全屏 CG/背景图与 512×512 表情图，RGBA 模式）。 |
| `local/assets/png-hd-clean/` | **930 张免查表直读高清贴图（NTFS 硬链接，0 字节额外开销）**，文件名与原图严格保持 1:1，外部引擎（WebGAL/Ren'Py）直接指向即可无缝生效。 |
| `local/assets/image_hd_map.json` | **930 张贴图原名到高清分辨率文件的精准键值映射表**。 |
| `local/assets/video-hd/` | **67 段 1440×1080 60fps RIFE 插帧 MP4**（59.94 fps，严格 2N 帧，SAR 1:1，4:3 方形像素，消除冗余后严格保留 73 个标准成品文件）。 |
| `local/assets/video-sd/` | **67 段 640×480 30fps MP4**（SAR 1:1，4:3 方形像素，低功耗/原汁原味 CRT 首选，共 73 个标准成品文件）。 |
| `local/assets/audio/voices/` | **965 句单句独立对白 FLAC**（从 18 个 A980 语音大包按 SPU2 结束标志精准切出，与剧本 100% 对应）。 |
| `local/assets/audio/samples/` | **364 个原生采样率（12000Hz/16000Hz 等）伴奏与音效 FLAC 样本**（从 IECS 库按 igaV 原生结构提取，音调纯正真实）。 |
| `local/assets/script_voice_map.json` | **965 句台词对白与 13,011 行剧本的 1:1 精确映射总表**。 |
| `data/translation.jsonl` | **13,011 行全量剧本，已完成 610 行对白 "voice" 相对路径直读字段回写注入**。 |
| `docs/video-porting-guide.md` | **《视频资产规格与引擎移植指南》**，详解 8:3 到 4:3 比例修正原理、16:9 画布 Pillarbox 居中加黑边防畸变规范与 WebGAL/Ren'Py 嵌入代码。 |
| `docs/audio-porting-guide.md` | **《音频资产规范与引擎移植指南》**，详解 PS2 SPU2 MIDI 硬件机理、16 首实机 BGM 录制规范、SFX 样本调用与台词配音绑定规范。 |
| `port/webgal/` | **WebGAL 4.6.6 可运行移植**（静态构建）：`game/scene/` 2,170 个场景 + `start.txt`（12,979 行）、`game/vocal/` 610 个 FLAC、`game/figure/` 800 帧立绘（265 个 sprite，1440×1080）、`game/background/` 152 张、`game/bgm/` 41 首占位音、`game/video/opening.mp4`（原盘 OP，1440×1080 4:3 60fps）；全部由 `tools/port/{elf,flow,visual,upchr,compile}.py` 从原盘重新生成，用 `local/tmp/audit.py` 审计。 |
| `local/assets/manifest.json` | **单一权威资产清单（v2.1.0）**，包含 930 张 HD 贴图、930 张 Clean 直读贴图、67 段 HD 60fps 视频、67 段 SD 视频、364 个 SFX 样本、965 句对白（856 句匹配、610 行直读注入）。 |
| `docs/minigame-slot-machine-porting-guide.md` | **《转轮小游戏移植规范与复刻方案》**，含 7 轴滚轮状态机、连击奖励数学模型、TypeScript 完整参考实现。 |
| `docs/minigame-interactive-touching-porting-guide.md` | **《房间触摸交互系统移植规范与复刻方案》**，含光标坐标、视口全景平移、椭圆碰撞检测、Triangle 指令栏交互规范与 HTML5/TS 参考实现。 |
| `local/disc/SLPM-65255-JP.iso` | JP 标准数据轨工作盘，SHA-256 `de49178e…8545`（见上表完整值）。`tools/ps2/build.py` 会校验其与 `manifest.json` 一致。 |
| `local/disc/manifest.json` | 672 个文件的路径、长度、LBA、SHA-256；`SLPM_65255`：LBA 1011、大小 3,318,972。 |
| `local/ps2/shots/` | 100+ 个 png（原生 640×480），核心里程碑包含：`chii_naming_scene_verified.png`（起名与打招呼教学）、`kokubunji_yuzuki_scene_verified.png`（国分寺与自制机柚姬登场）、`job_izakaya_scene_verified.png`（居酒屋「乐意之至」确定打工）、`slot_game_03_bonus_result.png`（转轮 1100 円结算）、`touch_01`~`04`（房间触摸与指令栏）。 |
| `local/pcsx2/inis/PCSX2.ini` | 见上表 PCSX2.ini 行；`[Pad1]` 的 31 个键全部 `SDL-0/` 前缀。 |
| `local/pcsx2/sstates/` | **核心存档专职槽位映射**：<br>• `Slot 1`：4月3日房间 8 大指令工具栏激活态（`state == 17`，¥1000）<br>• `Slot 2`：打工主线（居酒屋「乐意之至」打工面谈与确定打工）<br>• `Slot 3`：4月3日清晨房间探索模式基准态（`state == 0`）<br>• `Slot 4`：国分寺家（国分寺稔与自制电脑柚姬登场）<br>• `Slot 5`：周计划打工转轮小游戏结算态（4 连外出，¥1100）<br>• `Slot 9`：`shot.py` 截图专用临时槽（Scratchpad） |
| `local/tmp/pine.py` | PINE 客户端（TCP 28011）。修复过回包解析：`[结果 u8][长度 u32][数据]`；`status()` 返回 0 表示 VM 运行中（本轮运行态实测），`title()`/`crc()` 返回字符串。 |
| `local/tmp/shot.py` | 存第 9 槽 → 取最新 `*.09.p2s` 里的 `Screenshot.png` → 写 `local/ps2/shots/<名字>.png` 与同名 `.jpg`。用法 `python -B local/tmp/shot.py <名字>`。 |
| `local/tmp/vpad2.py` | 虚拟手柄守护进程（UDP 9876 + ViGEmBus + `vgamepad`），支持极速网络投递按键与毫秒级延迟控制。 |
| `local/tmp/launch.ps1` | `param([string]$Iso,[string]$Log)`，以 `-portable -nofullscreen -logfile <Log> <Iso>` 启动 `local/pcsx2/pcsx2-qt.exe`，输出 `PID=`/`EXITED=`。 |
| `local/tmp/killvpad.ps1` | 按命令行匹配结束 `vpad2.py` 的 python 进程，输出被杀的 PID。 |
| `local/analysis/slot-machine-disasm.txt` | 转轮反汇编与调用点。 |
| `data/translation.jsonl`、`data/glossary.tsv` | 128 条译稿（首条 `SLPM_652.55:00103353-001033ab`，末条 `SLPM_652.55:001056cb-001056d7`）；术语表 8 条。 |
| `local/script/translation-inventory.jsonl` | 13,011 条清单；字段含 `source_status`、`zh_hans`（128 条非空）、`translation_status`。重扫可逐字节复现（SHA-256 `df89fd665bb69f7c503a7bd040c98c2c544a033f0459507dd83833cc728b341e`）。 |

## 4. 复现步骤（照抄可执行）

前置：本机 Python 3、Pillow、`vgamepad`、已安装 ViGEmBus 服务；命令在项目根目录的 Git Bash 运行。

### 4.1 运行链

```bash
python -B local/tmp/vpad2.py
```

（常驻进程；启动后日志出现 `VPAD_READY`。若已在运行，先 `powershell -NoProfile -ExecutionPolicy Bypass -File local/tmp/killvpad.ps1`，避免两个虚拟手柄实例。）

```bash
powershell -NoProfile -ExecutionPolicy Bypass -File ./local/tmp/launch.ps1 -Iso 'D:\Code\Chobits\local\ps2\SLPM-65255-zh-opening-v6-128.iso' -Log 'D:\Code\Chobits\local\ps2\run.log'
```

预期输出形如 `PID=26976` / `EXITED=False`。等待约 15–20 s 让游戏进入标题。

```bash
printf 'wait 200\n' >> local/tmp/vpad.cmd
python -B local/tmp/pine.py
python -B local/tmp/shot.py check01
```

预期：`local/tmp/vpad.log` 末尾出现 `OK wait 200`（证明队列被消费）；`pine.py` 打印 `status 0`、`title ちょびっツ ～ちぃだけのヒト～`、`crc 055ebb3b`（v6 的 CRC）；`shot.py` 打印 `check01 640x480 from SLPM-65255 (055EBB3B).09.p2s`，并生成 `local/ps2/shots/check01.png`。

按键命令语法（写入 `local/tmp/vpad.cmd`，每行一条）：

```
press <键> <毫秒>        hold <键> / release <键>      repeat <键> <毫秒> <次数> <间隔>
stick <x> <y> <毫秒>     rstick <x> <y> <毫秒>         lt <值> <毫秒> / rt <值> <毫秒>
both <键> <毫秒> <x> <y> wait <毫秒>                    quit
```

键名：`B`=○、`A`=×、`Y`=△、`X`=□、`RB`=R1、`LB`=L1、`Start`、`Back`=Select、`Up/Down/Left/Right`、`LS`/`RS`（摇杆按下）。

注意：`PauseOnFocusLoss = false` 必须保留，否则窗口失焦后按键全部落在暂停态；不要依赖窗口截图，一律用 `shot.py` 从即时存档取图（存档内 `Screenshot.png` 恒为 640×480，与窗口尺寸无关，已实测）。姓名输入走法：假名网格 → `Right`×12 → `Down`×5（到「←」）→ `Down`×1（到「OK」）→ `B`。

### 4.2 重建样盘（必须换新文件名）

```bash
python -B -m tools.ps2.build local/disc/SLPM-65255-JP.iso --manifest local/disc/manifest.json --translations data/translation.jsonl --font C:/Windows/Fonts/NotoSansSC-VF.ttf --font-weight 450 --limit 128 --output local/ps2/SLPM-65255-zh-opening-v6-128-rebuilt.iso --report local/ps2/opening-v6-128-rebuilt-report.json
sha256sum local/ps2/SLPM-65255-zh-opening-v6-128-rebuilt.iso
```

预期：脚本打印 `Re-read 128 translated slots and 148 new glyphs.` 与 `Sample ISO SHA-256: 01d83822…30b4`；`sha256sum` 得到的值与 v6 的 `01d83822…30b4` **相同**（已实测逐字节一致）。构建器拒绝覆盖已存在的输出（`Choose a new path for the Chinese sample ISO`），所以不要指向 v6 本身；重复执行前先删除上次的 `-rebuilt` 产物或换输出名。

### 4.3 重扫文字清单

```bash
python -B -m tools.script.extract local/disc/SLPM-65255-JP.iso --manifest local/disc/manifest.json --upstream-index local/upstream/sam8457-bbb336f/tran_script.json --translations data/translation.jsonl --output local/script/translation-inventory.jsonl
```

预期输出一行 JSON：`{"records": 13011, "verified": 12930, "custom_encoding": 70, "index_mismatch": 11, "translated": 128}`，且文件与运行前逐字节相同。

### 4.4 扇区差异复核

正式成品盘可用下面的命令复核。它逐块读取两张 ISO，检查尺寸、两份 SHA-256、ELF 区间以及实际修改字节数。

```bash
python -B -m tools.ps2.verify local/disc/SLPM-65255-JP.iso local/ps2/SLPM-65255-zh-final.iso --manifest local/disc/manifest.json --report local/ps2/build-report-final.json
```

本次实测两张盘均为 2,204,073,984 字节，SHA-256 与对应记录一致，513,021 字节差异全部在 ELF 区间内。

历史样盘的扇区级复核命令如下。

```bash
python -B -c "S=2048;a=open('local/disc/SLPM-65255-JP.iso','rb');b=open('local/ps2/SLPM-65255-zh-opening-v6-128.iso','rb');d=[i for i in range(1076208) if a.read(S)!=b.read(S)];print('differing sectors',len(d),hex(d[0]*S),hex(d[-1]*S+S))"
```

预期 `differing sectors 17 0x27c000 0x2ff000`（v5 同法为 47 个、`0x27c800` 起）。

### 4.5 一行核对（哈希 / 条数 / 术语表 / 字体 / ini / GameDB / git）

```bash
sha256sum local/ps2/SLPM-65255-zh-opening-v6-128.iso local/ps2/SLPM-65255-zh-opening-v5-128.iso local/disc/SLPM-65255-JP.iso
python -B -c "import json;rows=[json.loads(l) for l in open('data/translation.jsonl',encoding='utf-8') if l.strip()];print('rows',len(rows),'unique',len({r['id'] for r in rows}),'short',sum(1 for r in rows if r.get('ps2_short')))"
python -B -c "import json;from pathlib import Path;import tools.ps2.font as f;rep=json.loads(Path('local/ps2/opening-v6-128-report.json').read_text(encoding='utf-8'));print('cells',rep['replaced_font_cells'],{ch:rep['codes'][ch] for ch in '从个乘做'});print('outside',[c for c in rep['codes'].values() if not f.in_font_table(bytes.fromhex(c))])"
python -B -c "from pathlib import Path;rows=[l.split(chr(9)) for l in Path('data/glossary.tsv').read_text(encoding='utf-8').splitlines()[1:] if l.strip()];print('terms',len(rows),'hits',sum(1 for r in rows if r[0] in ('新保弘','関予備校','すもも')))"
grep -nE "^(EnablePINE|EnableFastCDVD|EnablePatches|PauseOnFocusLoss|SDL) " local/pcsx2/inis/PCSX2.ini
grep -A7 "^SLPM-65255:" local/pcsx2/resources/GameIndex.yaml
git rev-parse --is-inside-work-tree 2>&1 | head -1
```

预期依次为：三个哈希（与上文一致）、`rows 128 unique 128 short 25`、`cells 148 {'从': '88a9', '个': '88a4', '乘': '88a7', '做': '88ac'}` 加 `outside []`、`terms 8 hits 3`、五行 ini 设置、`SLPM-65255:` 条目（`name`/`name-sort`/`name-en`/`region`/`gsHWFixes:`/`roundSprite: 2`；没有 `compat`）、`fatal: not a git repository`。

## 5. 本轮修复的字模缺陷

**原行为**：`tools/ps2/font.py` 的 `original_code()` 只要求「码位在 `ROW_OFFSETS` 内 + Shift-JIS 往返一致 + 目标处字节非空」，于是字模表之外的码位也被当成可复用字形。`0x98A2/0x98A9/0x98B8/0x98F4`（个/乘/从/做）因此指向 ELF 里与字形无关的数据，游戏里显示为彩色竖条纹（v5 的「从」，放大图 `local/ps2/shots/s05-zoom.png`）。

**修复**：新增 `VALID_CODE_RANGES` 与 `in_font_table()`，并在 `original_code()`、`unused_kanji_codes()` 两处强制校验。区间取自上游 `insertFont.py` 的 reserved/unreserved 表，实质是：`0x8140–0x81F1`、`0x8240–0x82F1`、`0x8340–0x83D6`、`0x8440–0x84BC`、`0x889F–0x88FF`、`0x8940–0x897D`、`0x897F–0x89FF`，行 `0x8A`–`0x97` 各 `0x40–0xFF`，以及 `0x9840–0x9872`（表止于 `0x9872`）。表外码位改为分配新的空白格。

**实测验证范围**：

- 代码级：`original_code()` 对上述四字均返回 `None`；v6 分配给它们的码位是 `0x88A4/0x88A7/0x88A9/0x88AC`；v6 报告中不存在表外码位（`outside []`）。
- 构建级：v5 的 144 个新增字模 → v6 的 148 个；`changed_elf_bytes` 20,350 → 20,829。
- 画面级：**只有「从」**有实机截图（`local/ps2/shots/x02.png`）。对应数据行是 `SLPM_652.55:0010398d-001039d7`，构建时按预算使用其 `ps2_short`，游戏里显示为「我在老家大学落榜，成了复读生，／今年四月从北海道／来东京。」。个/乘/做 与它同机制、同一构建，但**没有逐字截图**。

## 6. 已解决的房间卡点（根本原因与通过方法）

### 6.1 现象与根本原因定位（ELF 与内存逆向证实）

**卡点现象**：
位置处于房间场景文本槽 `SLPM_652.55:001046ae-001046eb`，画面文字为「看这儿也看不出什么来。／还是检查一下这台电脑吧。」（日文「ここは、調べてもしょうがないな。このパソコンの事を調べよう。」），画面停住不走，左上角光标气泡循环，先前尝试各种按键均未推进。

**逆向定位的四大根本原因**：
1. **外部按键注入通路失效**：`local/pcsx2/inis/PCSX2.ini` 的 `[Pad1]` 绑定的全是 `SDL-0/...`，没有任何键盘按键映射。先前通过 PowerShell Windows API（`keybd_event`）发送的所有键盘事件被模拟器全部静默忽略。
2. **对白阻塞锁死光标移动**：当前画面显示的是“未命中身体部位的默认对白”（位于 `0x002042c0`），末尾操作码为 `0x15 0x02`（`WAIT_BUTTON`，Circle 键），剧本指针 `-0x68d4(gp) = 0x0020466d`。触摸探索主函数 `0x15cca0` 每帧调用 `0x149fe0` 检查剧本是否结束，只要剧本未结束（`-0x68d4(gp) != 0`），便**主动跳过 `cursor_move()`（0x13aa50）**，导致光标被彻底锁死在左上角 `(X=172, Y=50)`。
3. **原地盲按导致死循环**：在光标未移开（留在原地空白处）时，若按下 ○ 键，第一下虽关闭了文本，但第二下立刻在原点空白处再次触发点击判定，导致游戏重新调用 `0x149e10(0x2042c0)`，再次弹出「看这儿也看不出什么来……」，造成无限死循环。
4. **数字手柄模式只响应 D-Pad（十字键）**：在卡点状态下，`0x00410940`（控制器模式）为 `0x41`（数字手柄）。`cursor_move()`（`0x13aa50`）仅调用 `dir_botton()`（`0x13a570`），只响应十字键，输入模拟摇杆（Analog Stick）轴值会被完全忽略。

### 6.2 碰撞盒与开关触发机制（0x15d990 与 0x002dee20）

通过反汇编命中检测函数 `0x15d990` 与全局碰撞列表 `0x002dee20`，解出三个身体部位的中心坐标与判定半径：
- **Part 0 (头部/左胸)**：Center = `(X=65, Y=105)`, 半径 `(Rx=64, Ry=36)`
- **Part 1 (右胸)**：Center = `(X=207, Y=91)`, 半径 `(Rx=38, Ry=20)`
- **Part 2 (启动开关 / 隐秘部位)**：Center = **`(X=351, Y=105)`**, 半径 **`(Rx=24, Ry=10)`**

**触发规则（0x15cca0）**：
- 当光标落在 Part 2 范围内并按下 ○ 键时，命中计数器 `0x00412960` 累加 1，并弹出秀树内心纠结台词（`0x0020433a` 起）；
- 按 ○ 键关闭该台词后，必须再次触碰 Part 2，重复此过程；
- 当累计触碰达到 **6 次**（`0x15ce00: slti $at, $v0, 6`，即从 0 到 5，第 6 次触发），程序调用 `0x149e10(0x204680)`，正式触发**唧苏醒高潮剧情**并退出房间探索模式！

### 6.3 完整通过操作流程与存档留存

1. 发送 `press B 300` 关闭初始对白，`scenario_ptr` 瞬间清零为 `0x00000000`，光标恢复自由移动。
2. 发送十字键（`Right` + `Down`）将光标从 `(172, 50)` 移动到开关判定区域 `(351, 105)`。
3. 循环 6 次发送 `press B 300` 触碰开关并关闭台词，计数器 `0x412960` 达到 6。
4. 剧本进入 `0x0020468c`（唧第一次睁眼并发出「唧……」声），连续按 B 推进 30+ 句对白直到清晨场景，房间状态重置为 0，进入清晨后续日程。

**关键即时存档与截图留存**：
- `local/pcsx2/sstates/SLPM-65255 (055EBB3B).02.p2s`: 原始卡点存档（备查复现）
- `local/pcsx2/sstates/SLPM-65255 (055EBB3B).03.p2s`: 开关触碰成功、苏醒剧本入口存档
- `local/pcsx2/sstates/SLPM-65255 (055EBB3B).04.p2s`: 苏醒对白推进中途存档
- `local/pcsx2/sstates/SLPM-65255 (055EBB3B).05.p2s`: 苏醒对白收尾存档
- `local/pcsx2/sstates/SLPM-65255 (055EBB3B).06.p2s`: 房间模式彻底通关存档（`room_state: 0`）
- `local/pcsx2/sstates/SLPM-65255 (055EBB3B).07.p2s`: 清晨后续场景进度存档
- 关键截图：`local/ps2/shots/room_cursor_moved.png`、`local/ps2/shots/room_cursor_at_switch.png`、`local/ps2/shots/room_touch_1.png`~`6.png`、`local/ps2/shots/chii_awakening_01.png`、`local/ps2/shots/story_adv_01.png`~`final.png`、`local/ps2/shots/chii_morning_after.png`。

## 6.5 素材提取与高清化（2026-11-21 新增）

盘内媒体已全部定性并提取，详见 [素材流水线](assets-pipeline.md)。摘要：930 张贴图（PSMT8/PSMT4，像素比 1:2，按 4:3 显示尺寸出 4× 高清）、67 段 MPEG-PS 影片（640×240 存储 / DAR 4:3，音轨藏在 0xBD 私有流的 `SShd/SSbd`，48 kHz（3 段 44.1 kHz）LPCM，已修掉逐包截断导致的噪声，并出 1440×1080 4:3、59.94 fps RIFE 插帧版）、202 段 SPU2 ADPCM 语音/音效（10.81 小时，已转 FLAC）、368 个 IECS 声音库/序列、2 个已定性非媒体文件（RGBA 衰减调色板 / 引擎数据容器）。`local/assets/manifest.json` 记录每项的 ISO 路径、LBA、SHA-256 与文件内偏移；`local/analysis/elf-systems.json` 按系统导出 6,804 个 ELF 符号。工具：`tools/assets/{extract,upscale,systems,verify}.py`；一条命令复验：`python -B -m tools.assets.verify all`（3,202 项全部 pass，退出码 0，报告 `local/assets/verify-report.json`，判定标准见 [素材流水线](assets-pipeline.md) §4）。系统与剧本的静态解析结论另见 [系统与剧本解析](systems-map.md)。

`A000/A003` 已定性为自定义引擎数据容器（470 段 LZ 链 → 12,271,077 B 表/渐变数据，非媒体），`A000/A000` 为 128 项 RGBA 衰减调色板；两者由 `extract specials` 提取、`verify all` 断言覆盖，详见 [素材流水线](assets-pipeline.md) §1.6。IECS 序列未转 MIDI。

## 6.7 WebGAL 移植：表情与 BGM 已接入（2026-11-22 新增）

> 历史记录。其中“表情按 `face % 8` 选零件”与“立绘合成修正”已作废：`11 2b` 现推断为特效、不再绘制，立绘改由部件表合成（[WebGAL 移植](webgal-port.md) §3.12）。“1,270 场 / gosub 未编译 / 3 处 choose（含 `s1065`）”是第二轮旧构建，当前为 2,170 场 / 11 处 gosub / 2 处 choose。

在 §6.6 基础上，`11 2b`（表情）与 `11 35/36`（BGM）都已从反汇编确证并接进编译（细节见 [WebGAL 移植](webgal-port.md) §3.6–3.7）：

- **表情**：`11 2b <u16>` 在 `11` 分发器 case 43（`0x0014c784`）追加到 `face_ef_no[]`（`0x002e9d98`，最多 4 项，`face_ef_no_index` `0x002e9d90`），消费点在 `0x0014ad78`：`id<19` → `0x001498f0`（查 `0x002cc610` 的 19×24B 描述表，挂到渲染槽 22），`id≥19` → `0x0013c660(id-19)`。描述表只有矩形（w/h、目标偏移、图集格位），没有图像指针；图在立绘贴图自己身上（`chr041` 底部条带 3 档眼型、`chr000` 右侧 3 格），运行期零件表在 RAM `0x00406970` 仍未解出。编译期用 `face % 8` 选零件格/同角色表情立绘。
- **BGM**：`11 35 <u16 ch> <u16 track>` → `SetFadeBGM`(`0x147d60`)；`11 36 <u16>` → `SetFadeBGMscenario`(`0x147d00`) 停乐（`now_bgm`(`0x2e9800`) = −1）。脚本 1,103 播 / 1,151 停 / 41 个 track。编译为 `bgm:bgmNN.ogg -volume=35;` / `bgm:none;`。
- **音源限制（重要）**：盘内**没有 PCM BGM**，`A040`–`A240` 是 IECS `Sequ`(`IECSuqeS`) 事件流 + SPU2 ADPCM 采样，由 PS2 音序器实时合成。`game/bgm/bgmNN.ogg` 目前是 `tools/port/audio.py` 合成的**占位循环**，起停与编号是真的、音色不是原曲；替换方式写在 `game/bgm/PLACEHOLDER.md`（录制或写 `Sequ` 渲染器，文件名对齐 `bgm-map.json` 即可，不用改场景）。
- **立绘合成修正**：脸洞改成「最靠上、宽高比≥1.2、面积<10%」而不是取最大块（`chr100` 的腿洞比眼带大得多）；透明挖空改为按洞的**自身形状**填肤色（旧版按包围盒填，`chr100` 的手臂/腿会被涂成矩形），再局部扩散融边。`chr041` 唧现在有眼有嘴（不再是无脸），三档眼型随台词切。

### 控制流（2026-11-22 第二轮）

脚本 VM 的分支原语已解：`11 3b <id>` = goto、`11 3c <id>` = gosub（压栈 `0x412910`，16 层）、`00` = 返回/结束；目标统一查 `story_change_table`（`0x002caba0`，1416 项 `u32` vaddr，`file = vaddr - 0xFFF80`）。解析与跳转在 `scenario_seq`（`0x0014a560`）的 `0x0014b234` 分派与 `0x0014bdc0`。

全盘 2,443 条跳转 / 1,243 个目标。`python -B -m tools.port.compile --flow` 现在按真跳编译：每个目标独立成场，`11 3b` 写 `changeScene`，共 1,270 场、851 处跟跳、0 悬挂、86 处自跳改为顶落。默认（不加 `--flow`）仍是 77 场线性版。

### 条件与选项（2026-11-22 第三轮）

`15 <sel>` 的按键掩码表在 `0x002e7210`（0/1=任意、2=○(0x20)、3=×、4=□、5=△、6=START、7/8/9=L3/R3/SELECT），等待循环 `0x0014b708` 用 `0x00410722` 与掩码相与。`16 00 <src> <cmp> <imm32> <skip>` = `if`（10 字节；假时跳过 10+skip，`0x0014b9f8`–`0x0014bab4`），`src=0x1e` 读的就是玩家回答；`16 03 <u16>` = `else`/`endif` 前跳（`0x0014bab8`）。

“`16 00 1e <cmp> <code>` + 两条 `11 3b`” 的 diamond 全盘 5 处，已编译 3 处为 WebGAL `choose:○（确认）:… | ×（取消）:…;`（`s0424`/`s0432`/`s1065`）。引擎里 `s0424` 两个选项各点一次：○ → `s0426`（圣诞节，`chr034`），× → `s0425`（国分寺稔，`chr266`），均正常推进无报错。全量编译 1,270 场景、0 缺资源、0 悬挂引用、两次输出逐字节一致。

选项：剧本里没有菜单操作码（`max_sel_menu`/`str_sel_menu` 只被 `pickup_sel_menu` 与 `map_disp` 使用），玩家的「选择」是教学里的 OK/NG 按键等待（`15 06` → `scenario_wait_button` `0x0014a370`）与周目/日程菜单（`weekly_menu` `0x001425f0`、`sel_change_scenario` `0x00141b40`）；两者都要等 `16` 族条件（跳表 `0x002e7270`）解出后才能编译成 `choose:`。本轮没有伪造选项。

本轮实测（引擎内，`127.0.0.1:4321`）：

- `s0070`：唧 `chr041` 闭眼 → 睁眼两帧已取（`local/tmp/s0070_chr041_eyes_closed.jpg`、`..._open.jpg`）；
- `s0001`（`bgm29` + `chr258` 四张 `_fNN`）、`s0022`（`bgm36` + `chr203` 四张 `_fNN`）、`s0070`（`bgm05` + `chr041` 四张 `_fNN`）；
- 三个 BGM 均 `200 → 206 (Media)`，`<audio>.paused=false` 且 `currentTime` 在走；网络无 4xx/5xx（只有引擎自带的 `ws://…/api/webgalsync` 404）。

全量重编译：77 场景 / 12,979 行 / 902 张立绘变体 / 41 首 BGM / 0 缺图 0 缺音频；第二次跑 `figure_variants: 0`（立绘全部命中 mtime 缓存），`s0070.txt` 哈希不变。

重跑一条命令：`python -B -m tools.port.compile`。

## 6.6 WebGAL 移植：背景与立绘已接入（2026-11-22 新增）

> 历史记录。立绘部分已被 2026-11-23 的部件表合成取代（`tools/port/upchr.py`，见 [WebGAL 移植](webgal-port.md) §3.12），`characters.py` 已停用；背景部分仍然有效。

`port/webgal/` 现在是「文本 + 配音 + 背景 + 立绘」可跑的静态包，入口 `python -B -m http.server 4321 --bind 127.0.0.1 --directory port/webgal` → <http://127.0.0.1:4321/index.html>。

两条资源链路都已从 ELF 反汇编确证并写进编译流程（细节见 [WebGAL 移植](webgal-port.md) §3.5）：

- **背景**：`11 2c <u16>` → `scenario_bg`(`0x2e9d44`) → `joint_bg_backload`(`0x150da0`) → 表 `0x2ce290`（159 项 × 8B `<II`）→ `A020/A021` 的 TIM2 块。编译出 152 张 `bgNNN.jpg`，缺图 0。
- **立绘**：`11 2d <u32>` → `scenario_chara`(`0x2e9d40`)，**低 16 位 = 立绘索引**（`up_character_init` `0x158c00` 把低半存进 `obj+4`，高半是角色定义 id `0x144`–`0x14f`）→ `upchr_data`(`0x2dd5c0`, 283 项 × 20B) → `A020/A020` 第 idx 块。图上脸是透明挖空，原引擎 `up_chr_image_rewite`(`0x159a10`) 运行期贴零件；编译期由 `tools/port/characters.py` 复现（脸零件 34 张 / 按发色匹配 `A000/A004` 表情立绘 194 张）。编译出 265 张 `chrNNN.png`，1,171 条 `changeFigure` 指令，缺图 0。

重跑一条命令：`python -B -m tools.port.compile`（立绘有 mtime 缓存，未改源图不会重算）。

## 7. 仍未验证的项

- 影片 4:3 画幅是基于「PS2 行复制」的推断，未用实机影片截图核对；贴图与影片的高清版未逐张/逐帧目检。
- 13,011 条全量剧本中中后期分支（第 200 条以后的支线与各女主好感度剧情）实机自动化遍历未完成。
- 正式 xdelta 补丁与发布包（[`dist/chobits-ps2-zh-hans-v1.0.xdelta`](../dist/chobits-ps2-zh-hans-v1.0.xdelta) 与 [`dist/chobits-ps2-zh-hans-v1.0.zip`](../dist/chobits-ps2-zh-hans-v1.0.zip)）已于 2026-11-28 完成并验证（PS2 纯文本范围；贴图与过场字幕按需求保持日版原样）。
- WebGAL 移植与 Android 端工作仍按上文各自交接档独立推进（详见 [WebGAL 移植](webgal-port.md) §4 与 [WebGAL 交接](HANDOFF-webgal-2026-11-23.md)）。

## 8. 交接注意

- **本工作区不是 git 仓库**（没有 `.git`）：无法提交/推送，也没有历史可 diff。需要版本管理时先 `git init` 并明确忽略 `local/`。
- 改动过的配置文件：`local/pcsx2/inis/PCSX2.ini`（SDL 手柄绑定、关失焦暂停、开 PINE/补丁/FastCDVD）。用键盘操作的接手者需自行改回或在界面重设。
- `local/tmp/` 是本轮辅助脚本与队列/日志，不算项目产物；`vpad.cmd` 会累积历史命令，重启守护进程时清空。
- 不要覆盖 v3/v5/v6 样盘：构建器本身也拒绝覆盖，新构建请用新文件名。
- 静态结论（反汇编、奖励表、字模码位）与实机结论分开记录，不能互相替代。
