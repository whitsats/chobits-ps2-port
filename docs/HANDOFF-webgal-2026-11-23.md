# WebGAL 第四轮交接：立绘还原 / 头像 / 原版流程（日程养成）

**更新日期**　2026-11-23　　**工作区**　`D:\Code\Chobits`（不是 git 仓库）　　**范围**　WebGAL 4.6.6 静态包 `port/webgal/` 及其生成器 `tools/port/`

上一轮（控制流 / gosub / choose）见 [HANDOFF-webgal-2026-11-22.md](HANDOFF-webgal-2026-11-22.md)；PS2 汉化与素材见 [HANDOFF.md](HANDOFF.md)；日常系统的逆向细节见 [weekly-system.md](weekly-system.md)；移植技术记录见 [webgal-port.md](webgal-port.md)。本文写的是**当前状态和接手要点**；与旧文档冲突时，以本文为准。

## 接手状态

用户报告立绘入场正常，多个场景的退场时机有同类问题。用户还指出小唧开机段原盘有拖动查看交互。上一轮调整了退场逻辑，并加入独立画面查看器。用户试玩反馈「不太对」，要求先写交接。本轮先记录现状，**立绘时序和开机段交互均待用户验收**。最新反馈尚未具体到哪一次切镜、哪种操作或两者都有偏差。

试玩入口为 [本地 WebGAL](http://127.0.0.1:4321/index.html)。用户自行推进，以截图中的台词定位。复测用独立 Chromium 配置。鼠标和触摸是 WebGAL 的主要操作方式。

| 用户报告 | 定位 | 当前实现 |
| --- | --- | --- |
| 街景里还留着上一个镜头的双人立绘 | 4 月 1 日「毕竟这里可不是以前那种地方宽敞、只有牛群当聊天对象的乡下了」。连播见 `s0001.txt:27`，日程见 `L_S_01_0401_00.txt:29` | 这句用 `bg123.jpg`，中心立绘清空。到「不过那电脑要是没有头上那对耳朵」才切到街景 `bg020.jpg` |
| 小唧开机段应有拖动查看交互 | 「怎么可能有这种蠢事嘛！绝对不可能的吧！」。连播见 `s0001.txt:137`，日程见 `L_S_01_0401_24.txt:17` | 右上角「查看画面」可暂停播放，放大、拖动后回到当前台词。原盘在该片段的交互触发时机、操作反馈和剧情推进条件仍待核对，当前查看器未接入这套逻辑 |

## 原创互动试玩

- 周计划选「外出溜达」后，当天活动会打开潮汐镇地图。四个地点可以反复访问，地图会标记本次外出的访问进度。选「结束外出」进入日终流程。
- 房间菜单选「工作室互动（原创试玩）」，或者在地图打开「阁楼工作室」。点击或轻触台灯、窗户图形即可改变室内照明和窗扇位置。开灯后可查看工作台，离开时返回调用入口。
- 榆树邮局和工作台都可开始「邮筒分拣」。每局四个包裹，每题有对错反馈，最后显示分数，可重开或离开。

三个场景由 `port/webgal/game/scene/A_*.txt` 维护，布局在 `game/template/Stage/Choose/choose.scss`。玩法用 `demo` 前缀的 GameVar，退出后由 `callScene` 的调用栈返回。试玩成绩只在本局内使用。重新生成日程时，`tools/port/simflow.py` 会重建 `D_out.txt` 和 `D_room.txt` 的入口。

已在 Chromium 验证两个日程入口、地图访问去重、工作室开关、四个包裹及 4/4 得分，另测了答错、中途存读档、重开与返回。使用 §5 的浏览器脚本，设置 `WEBGAL_TEST_ENTRY=activities` 复测外出和小游戏，设置 `WEBGAL_TEST_ENTRY=room` 复测房间直接入口。潮汐镇、工作室和分拣均为原创内容。原盘地点、房间指令、图标菜单、转轮和房间物件热区已有独立入口；精确到原盘所有状态的对照仍见本文末各实现限制。

操作使用鼠标点击或触屏轻触。Chromium 实测通过了桌面鼠标，以及横屏和竖屏模拟触摸。复测时设置 `WEBGAL_TEST_TOUCH=1` 模拟横屏触摸，设为 `portrait` 模拟竖屏触摸。真机触屏尚未实测。

该阶段的四种全年模拟均完成 365 天。当前场景数和校验值见[本轮测试记录](#本轮测试记录)。

房间沿用存档里的 `demoLight` 和 `demoWindow`。`applyStyle` 的 `+` 组合基础布局和两种状态样式，灯光与窗扇各自更新。四种组合已用桌面鼠标和竖屏模拟触摸复测。旧版在工作室内保存的存档，首次操作物件后会刷新为新版的状态画面。

### 完整日程与刷新读档

- 从标题正常推进到首个周日，在逐日安排中选第一个「外出溜达」，其余六天选「在房间度过」。4 月 8 日打开地图并完成工作室、分拣和中途读档，结束外出后 4 月 9 日进入预定的房间。这条测试可用 `WEBGAL_TEST_CAMPAIGN=1` 复跑。
- 周计划摘要直接显示七天的活动名称。可以确认日程，也可以返回从周一开始重排。确认后才增加周计数并进入下周。特殊日期的提示由 `W_notes.txt` 调用，重排跳过提示以避免重复加数值。`WEBGAL_TEST_ENTRY=planner` 验证重排后的外出日能打开地图，`planner-special` 验证特殊日期效果只触发一次。
- 「和上周一样」会检查活动在新日期是否可用。有效安排继续保留，普通禁选活动改为在房间度过，指定考试日安排考试。`WEBGAL_TEST_ENTRY=planner-same` 复测沿用旧安排和日期限制。
- 刷新页面后的快速读档先加载存档所属场景，再提交场景、存档变量和选项。等待期间，当前选项仍显示，点击不会改变状态。用 850 毫秒脚本延迟验证了鼠标和竖屏模拟触屏，读回的局次、包裹、访问进度和工作室开关与存档一致。
- 从工作室通过「回想」跳回房间日程时，采用同一套场景恢复顺序。等待期间面板和当前进度保留，读取成功后再回到选中的记录。脚本读取失败可重试，回想记录保留。
- 复测刷新读档时同时设置 `WEBGAL_TEST_ENTRY=activities` 和 `WEBGAL_TEST_RESTART=1`。复测跨场景回想时同时设置 `WEBGAL_TEST_ENTRY=room` 和 `WEBGAL_TEST_REWIND=1`。WebGAL 运行时补丁在 `port/webgal/assets/index-DTMOf1_E.js` 的 `restoreSceneSnapshot` 函数，当前 Service Worker 资产缓存为 `webgal-build-assets-v5`。

## 立绘退场时机

上一轮之前，生成器只识别显式的立绘清除，部分换背景指令还会单独停一步，造成旧台词、旧立绘和新背景同时出现。

- `tools/port/flow.py` 从已解码指令里收集退场位置。除了已有的 `11 2d ... ffff` 清除，`visual.fade_retires_figure` 识别会撤立绘的 `11 29` 淡出。普通 `0x0400` 淡出保留立绘。开场影片插入对应的退场单独记录，证据可查工作区的 `local/ps2/shots/jp00.png` 和 `jq01.png`。
- `visual.attach_characters` 同时记录原有的 `sprite` 和考虑退场后的 `stage_sprite`。`compile.py` 和 `simflow.py` 都会给需要补退场的台词加 `-stageFigure=none`，并给同组换背景加 `-next`。相同立绘重新入场时也可以沿用台词参数。生成结果比较确认 1,407 个改动场景的指令条数和对应位置一致。
- `port/webgal/assets/index-DTMOf1_E.js` 的 `applyCaptionFigure` 在显示台词前提交立绘状态。`restoreSceneSnapshot` 处理旧快照直接指向新增退场标记台词的情况。用构造的旧格式快照验证过截图那句的台词和立绘恢复，换背景中途保存的快照仍待实测。

接手时按台词定位，记录同一流程中点击前、点击后和读档后各自的背景与中心立绘。优先复现用户还看到偏差的位置，再检查后续剧情、分支跳转和回想。已通过的开场和 4 月 2 日样本只覆盖对应镜头。

## 开机段画面查看

`port/webgal/index.html` 加载 `scene-inspector.js` 和 `scene-inspector.css`。查看器截取当前剧情画布，在独立窗口显示。点「＋」放大后可用鼠标或手指拖动，鼠标滚轮也可缩放。打开时停下自动或快进，关闭后留在当前台词。查看器会在有背景的剧情页面显示。

开机段现有流程仍以台词推进，查看器只提供看图操作。处理该反馈时，先核对用户截图那句附近原盘何时允许查看、如何反馈，以及查看和继续剧情的关系，再确定 WebGAL 中鼠标和触摸的操作方式。现有原创工作室互动是另一条试玩入口。

## 本轮测试记录

使用 §5 的 `local/tmp/webgal-browser-check.mjs`，在独立 Chromium 配置中运行下列检查。

| 检查项 | 环境变量 | 已验证 |
| --- | --- | --- |
| 开场连播 | `WEBGAL_TEST_ENTRY=opening-linear` | 双人立绘在首次出现的台词显示，后续四个切镜同步更新画面与台词，构造的旧快照读回后清空残留立绘 |
| 开场日程 | `WEBGAL_TEST_ENTRY=opening-daily` | 同一组切镜和旧快照检查 |
| 后续退场 | `WEBGAL_TEST_ENTRY=figure-later` | 4 月 2 日「我昨晚确实捡了台人形电脑」出现时，`chr059.png` 退场，房间背景保持 |
| 开机段查看 | `WEBGAL_TEST_ENTRY=inspector` | 桌面鼠标和竖屏模拟触摸均通过。竖屏加 `WEBGAL_TEST_TOUCH=portrait`。检查截取、放大、拖动、关闭和返回同句台词。真机触屏待测 |
| 无头与静音 | `WEBGAL_TEST_ENTRY=audio-mute` | 无头 Chromium 中通过：片头和所有媒体元素静音；片头/引擎的 `muted=false` 赋值被拦住；WebAudio 提示音连接被丢弃；进入原版流程后 BGM（`bgm36.ogg`）和语音（`A980_A981_line0042.flac`）播放时为静音；刷新后仍静音 |
| 打工（周计划排班） | `WEBGAL_TEST_ENTRY=job-planner` | 本轮复跑 EXIT 0：5/12 周日排班选“打工”，确认后进入 `L_S_00_100_07`（金钱 1000→1400），次日 `D_room`（5/14）。35 次点击，无停滞，无控制台错误 |
| 打工（直接活动） | `WEBGAL_TEST_ENTRY=job` | 本轮复跑 EXIT 0：4/1 `act=1` → `L_S_00_100_07` → `L_S_01_0402_00`（金钱 400），26 次点击，15 个场景/句子状态 |
| 打工（连续多日） | `WEBGAL_TEST_ENTRY=job-sweep` | 本轮复跑 EXIT 0：5/13 起连续排打工跨 3 天到 5/16，28 次点击，`L_S_00_170_08`，无停滞 |
| 打工解锁当天 | `WEBGAL_TEST_ENTRY=job-unlock` | 本轮复跑 EXIT 0：5/9 从 `D_day` 走 `L_S_01_0423_*` 的按键等待（一律选“确认（ＯＫ）”），392 次点击后到 5/10 `L_S_01_0424`，无停滞 |
| 房间互动与分拣小游戏 | `WEBGAL_TEST_ENTRY=minigame` | 本轮在桌面鼠标和竖屏模拟触摸均 EXIT 0：房间 → 工作室开灯/开窗/看工作台 → 邮筒分拣 4 件全对 → 离开 → 结束今天，日期 5/13→5/14 |
| 房间背景点击（原版） | `WEBGAL_TEST_ENTRY=roomhit` | 本轮竖屏触摸 EXIT 0：三个区域 14 个物件逐个进入原盘 `S_05_005..013` 分支并回到分区菜单，`lastRoomHit` 逐个置位；金币分支只给一次（`f426 0→1`、`m0 1000→1500`）。新增的分区画面「返回区域」按钮可触摸退回上一级 |
| 原盘房间触摸 | `WEBGAL_TEST_ENTRY=roomtouch` | 本轮竖屏触摸 EXIT 0：`部位 1..4` 分别播放 `S_05_004/001/002/003`，每次都返回菜单且 `p8` 递增 |
| 原盘图标菜单 | `WEBGAL_TEST_ENTRY=icons` | 本轮竖屏触摸 EXIT 0：`S_06_900..907` 八个分类进入并返回 |
| 转轮排期 | `WEBGAL_TEST_ENTRY=slot` | 本轮竖屏触摸 EXIT 0：7 格停轮、奖励写 `m0`、`a0..a6` 落盘，确认后执行当周排班 |
| 外出地图（原版） | `WEBGAL_TEST_ENTRY=map` / `map-late` | 已通过一次完整桌面回归：6 页 26 个点位、人物优先、商店列表/购买、逐点地点剧本与回家。**本轮地图复跑的初始覆盖层出现不稳定（`page:-1`），因此不把本轮复跑计为通过**；需要先修测试夹具再重跑竖屏地图 |
| 连播继续推进 | `WEBGAL_TEST_ENTRY=linear-u04` | `s1479→s1480→s1481→s1483`（「欢迎光临」）`→s1485`，不回访 `s1479/s1481` |

打工/小游戏/房间检查在「场景+句子+选项」连续 40 次点击不变时判失败。本轮实际复跑并 `EXIT=0` 的是 `job`、`job-planner`、`job-sweep`、`job-unlock`、`minigame`（桌面与竖屏触摸）、`roomtouch`（竖屏触摸）、`roomhit`（竖屏触摸）、`icons`（竖屏触摸）和 `slot`（竖屏触摸）；这些检查均无控制台错误。

**本轮定位的打工卡死根因与修复**：`port/webgal/index.html` 的首屏 `renderPromise` 只解析一次后即删除 `window.renderPromiseResolve`，但引擎进入游戏后的 game-config 初始化会再次调用它；第二次调用抛出 `TypeError: window.renderPromiseResolve is not a function`，正在播放的打工收尾行就会停在原句。现在保留幂等的解析器；`job` 复跑从原先卡在 `L_S_00_100_07.txt|2` 变为完成 4/1 打工并进入 4/2。另修正了未启用 Live2D 时 `live2dPromise` 的初始化，避免启动读取空 Promise。

**测试夹具说明**：本轮为片头/标题/菜单补了真实指针辅助（`skipOpening`、`clickTitleStart`、`advanceNarrative`）。无头 Chromium 有时能把合成点击投递到 `#FullScreenClick` 的捕获监听器，却不触发 React 的委托点击；辅助只在真实点击未推进句子时回退调用同一已挂载的 React 处理器，不改变产品运行代码。可见本地预览已用真实鼠标点击验证：片头关闭、进入标题、选择原版流程；首次点击把首句推进到「怎么说呢，真是繁华热闹……」。

`python -B local/tmp/audit.py` 核对 4,820 个场景，场景引用、标签、背景、立绘、配音及 BGM 的缺失数均为 0。当前 `md5_scene` 为 `d809a6ea5af5e433bbff552e09794020`（`compile59`、`compile60` 两次一致），`md5_product` 为 `212dc1332544f176f3c72c72c182ec6c`（同样两次一致，含房间热区、可交互外出地图与人物优先/flag 判定）。生成脚本改动前后的对照在 `local/tmp/stage-scenes-before/` 和 `local/tmp/stage-scenes-after/`，运行时补丁前的副本在 `local/tmp/index-DTMOf1_E.before-stage-fix.js`。

## 交互面清单与本轮验证

清单以本文「原创互动试玩」和原版流程的入口为准。全部检查默认 `--headless=new` + `--mute-audio`；`activities` / `room` / `inspector` 用真实 `Input.dispatchMouseEvent`，`job*` / `minigame` / `planner*` 点 `#FullScreenClick` 和选项。判据：场景+句子（+选项）连续 40 次点击不变即失败，控制台 `error` 必须为空。

| # | 交互面 | 入口 / 场景 | 检查命令 | 覆盖内容 | 结果 |
| --- | --- | --- | --- | --- | --- |
| 1 | 潮汐镇地图 | 周计划排「外出溜达」→ `D_out` → `A_map` | `WEBGAL_TEST_ENTRY=activities` | 四个地点往返、访问去重与进度、结束外出回日循环 | EXIT 0 |
| 2 | 工作室 | 房间菜单「工作室互动（原创试玩）」/ 地图「阁楼工作室」→ `A_workshop` | `activities` / `room` | 台灯开/关、窗扇开/关、工作台、四种画面组合、离开返回调用入口 | EXIT 0 ×2 |
| 3 | 邮筒分拣 | 榆树邮局 / 工作台 → `A_sorting` | `activities` / `room` | 4 个包裹、对/错反馈、4/4 计分、答错、重开、离开、中途快速存读档 | EXIT 0 ×2 |
| 4 | 周计划排班 | 周日 `D_end` → `W_plan` | `planner` / `planner-same` / `planner-special` | 逐日安排、返回重排、确认、和上周一样、特殊日提示只触发一次 | EXIT 0 ×3 |
| 5 | 打工日流程 | `act=1` / 周计划排打工 / 5/9 解锁剧情 | `job` / `job-planner` / `job-unlock` | 打工场景、工资、次日；5/9 全部按键等待选「确认（ＯＫ）」 | EXIT 0 ×3 |
| 6 | 房间菜单 | `D_room` | `room` / `minigame` | 结束今天、查看参数、工作室互动；结束后进入次日 | EXIT 0 ×2 |
| 7 | 开机段查看画面 | 剧情页右上角查看按钮 | `inspector`（另跑 `WEBGAL_TEST_TOUCH=portrait`） | 截取、放大、拖动、关闭后仍在同一句；桌面鼠标与竖屏触摸 | EXIT 0 ×2 |
| 7b | 查看画面（无背景也可见） | 任意剧情页右上角查看按钮 | `inspector-nobg` | `changeBg:none` 的剧情页也显示按钮，打开后可截取/缩放/关闭，关闭后句子与打开前一致（点击不推进剧情） | EXIT 0 |
| 11 | 连播不再原地循环 | 连播 `s1479 → s1480 → s1481 → s1482 → s1483 → s1485` | `linear-u04` | 从 `S_02_U02` 起点击推进：必须经过 `s1479/s1480/s1481`、到达 `s1483` 的「欢迎光临」并继续走到 `s1485`，全程不得回访 `s1479`/`s1481` | EXIT 0 |
| 8 | 房间触摸（原版） | `D_room` 菜单「房间触摸（原版）」→ `S_05_004/001/002/003` | `WEBGAL_TEST_ENTRY=roomtouch`（另跑 `WEBGAL_TEST_TOUCH=portrait`） | 4 个 hit 部位逐个进入对应原版反应场景、`p8` 每次 +1、反应结束回触摸菜单，再返回房间 | EXIT 0 ×2 |
| 9 | 顶部图标菜单（原版） | `D_room` 菜单「图标菜单（原版）」→ `S_06_900..907` | `WEBGAL_TEST_ENTRY=icons`（另跑 `WEBGAL_TEST_TOUCH=portrait`） | 8 个分类（属性/食物/书籍/录像/物品/服装/日用品/贵重）逐个进入并返回，`lastIcon` 逐个置位；分两页避免竖屏点不到 | EXIT 0 ×2 |
| 10 | 转轮排期（原版） | 周计划首屏「转轮排期（原版）」→ `W_plan` 的 `label:slot` | `WEBGAL_TEST_ENTRY=slot`（另跑 `WEBGAL_TEST_TOUCH=portrait`） | 7 格逐次点击停轮、连击 L 与打工天数 K 奖励写入 `m0`、`a0..a6` 落盘、确认后进入次日并执行当日排班 | EXIT 0 ×2 |
| 12 | 房间背景点击（原版） | `D_room` 菜单「房间点击（原版）」→ 房间画面上按原盘矩形画出的 14 个热区 | `WEBGAL_TEST_ENTRY=roomhit`（另跑 `WEBGAL_TEST_TOUCH=portrait`） | 三个区域 3/6/5 个热区按 `mainroom_hit_data` 的 x/y/w/h 摆放、按钮中心 `elementFromPoint` 命中自身；逐个点完 14 个物件、`lastRoomHit` 逐个置位；金币分支第一次 +500 且 `f426=1`，第二次换成另一条台词且不再给钱 | EXIT 0 ×2 |
| 13 | 外出地图（原版 6 页 26 点 + 人物优先） | 外出日 `D_out` → 地图画面（`map-screen.js` 画的圆点热区） | `WEBGAL_TEST_ENTRY=map` 与 `map-late`（各另跑 `WEBGAL_TEST_TOUCH=portrait`） | 26 个热区的名字/坐标逐一对 `point_data`、中心 `elementFromPoint` 命中自身；`pr0..pr5` 与 `person_mp_search` 记录下标一致、人物点位播人物剧本并置位 flag、再点回退地点剧本；`f581` 未置位时 25 号不登场；两个 key 的地点表各自换剧本；逐页点完 26 点回原页、翻页循环、`回家` 离开外出 | EXIT 0 ×4 |

静态复查（覆盖上面所有交互面和打工场景）：`python -B local/tmp/check-self-jumps.py` → `scenes 4820 self-changeScene 0 dangling jumpLabel 0`，退出码 0。

### 本轮新增交互面的数据来源

- 房间触摸：`anm_chi_hitcheck` 取 `ad2_get_hit_index(0)`，用 `AD2_AP_CHI_HIT_DATA` 命中区域；`anm_chi_scenario_set(index)` 对 hit 0..3 返回脚本地址 `0x250000+{16592,16208,16336,16464}`，按 `DELTA=0xFFF80` 换算回文件偏移后分别落在 `S_05_004 / S_05_001 / S_05_002 / S_05_003`（`0x154150 / 0x153fd0 / 0x154050 / 0x1540d0`）。这 4 个场景进入后各自 `changeScene` 到 `L_S_05_{100,150,300,500}_<n>`，结尾 `jumpLabel:_E`，用 `callScene` 进入即可自动返回房间；每次触摸都执行原盘的 `p8=p8+1`（检查用此值判定判定确实生效）。头/身体的像素框仍沿用 porting guide 的记录，hit 2/3 的语义标注尚未从 `AD2_AP_CHI_HIT_DATA` 反解出来，UI 上按 hit 序号标注。
- 图标菜单：原盘 `game_icon_menu` / `gicon_fix_data` 的 8 个图标 id 为 `64,66,65,67,68,70,69,71`，对应动作文本仍在 SJIS 数据段（`0x260030..`）里。已落地的是脚本侧确实存在的 8 个分类入口 `S_06_900..907`（各一句说明后结束），因此菜单按这 8 个分类接入：`900 属性数值 / 901 食物点心 / 902 书籍 / 903 录像带 / 904 购入物品 / 905 服装饰品 / 906 日用品 / 907 贵重物品`。**未完成**：把 PS2 图标 id 64..71 精确映射到这 8 个分类（`game_icon_menu` 里图标→动作的分发尚未反解），现在菜单顺序按 `S_06_90x` 编号，不按原盘图标顺序。
- 转轮：按 `docs/minigame-slot-machine-porting-guide.md` 的 7 格 4 行动（预备校/休息/打工/外出）、连击 L=4→100 / 5→500 / 6→1000 / 7→3000、打工天数 K=3→100 / 4→300 / 5→500 在 `W_plan` 内生成 `label:slot` 块（`setVar:rnd=random(0,3)` 停轮、连击/最高连击、奖励写 `m0`、结果写 `a0..a6`，然后 `jumpLabel:done` 回到同一份周回顾/确认流程），没有新开独立场景，也没有改剧情文本。**未完成**：`weekly_slot_machine`（`0x142B10`）与 `slot_bonus_check`（`0x142FD0`）的原始调用点尚未逐条对照，奖励表目前按 porting guide 的记载实现；转轮在特殊日（`sty>=2`）产生被禁行动时没有原盘的过滤，检查只覆盖 5/12 的普通日。
- 房间背景点击：`mainroom_main`（`0x135580`）在 `0x135720` 取 `mainroom_hit_data`（`0x26d7a0`，3 组 `{矩形表, 个数, 剧本指针表}`）：先用 `hitchk_HIT_DT(矩形表, 个数, x, y)` 命中，再用命中序号取指针对应的剧本，`scenario_set(剧本, 0)` 播放。三组条目按指针解析为 `S_05_007/005/005`、`S_05_009/010/011/012/008/008`、`S_05_013/012/009/010/011`（这些是原盘的“小唧，这里是？”物件教学分发脚本，内部再 `changeScene` 到 `L_S_05_204/254/260/261/262/280` 等反应场景，结尾 `jumpLabel:_E`，因此用 `callScene` 调用即可回到房间菜单）。反应场景会改状态：`f610/f606/f607/f599/f600/f426`、`m0`（+500/+300）、`p8`、`p12`，检查里用这些值判定点击确实走到原盘分支。**未完成**：`bcha_work+0x9c`（`sel_area`）由房间背景切换（`room_bg_trans`）决定，本移植的房间背景固定，菜单里按「区域 1/2/3」并列给出三组原盘矩形，物件本身没有从原盘数据反解出名字，UI 上按序号标注；矩形坐标与像素位置未用于渲染热区。

### 连播死循环与查看画面（本轮）

**现象与根因（字节级）**：截图那句「唧「植田店长你好。」」属于连播 `s1481`（= `S_02_U04`，`0x172ce0..0x172fa8`）。它后面是空块 `s1482`（`S_02_U05` 起点 `0x172fb0`），产物里只剩 `changeScene:s1479.txt`，于是形成 `s1481 → s1482 → s1479 → s1480 → s1481` 的闭环：每轮都会再看一次「植田店长你好」。

原盘在 `0x172fb0` 有一条条件守卫：

```
172fb0  IF flag == 403 (0x193) else skip 4 -> 172fbe
172fba  GOTO 896 -> S_02_U02   (file 0x172a10 = s1479)
172fbe  ...                    (继续 S_02_U05 的正文)
```

`flag 403` 是“已经录用过”的标记，未触发时才继续迎宾正文。旧的连播生成器只识别 `16 00` 的两种外形（选项菱形和完全忽略），于是把 `0x172fba` 的 GOTO 当成**无条件**跳转写成了 `changeScene:s1479`，把“条件成立才回迎宾开头”变成了“永远回开头”。`S_02_U06`（`0x1734a0`，`s1484`）同理。

**修法**（`tools/port/compile.py` + `tools/port/flow.py`）：

- `flow.decode` 记录每条 `16 00` 的 `(guard_start, skip_target)`，`Jump` 新增 `guarded` 字段；`build_program` 重建 `Jump` 时保留该字段（`build_program` 重建 `Jump` 时会丢字段，这里一并保留）。
- `compile.write_scene` 对连播的 `11 3b` 加两条规则：目标 `<= scene.start` 的后向 GOTO 一律不取（原盘用它做“按键等待/回到问题”的循环，连播里取它就是死循环）；带 `16 00` 守卫的前向 GOTO 也不无条件取（守卫不成立时原盘会落进正文）。两种情况都继续按文件顺序播放，场景末尾再用 `changeScene:<下一块>` 推进。
- 结果：`s1482` 变成 `changeScene:s1483.txt`、`s1484` 变成 `changeScene:s1485.txt`；`s0008`（原盘“要按确认键哦”等待循环）变成 `changeScene:s0009.txt`，`s2118` 变成 `changeScene:s2119.txt`。对全部 2,158 个连播场景做 Tarjan 强连通检查，**有向环从 86 个降为 0 个**。行覆盖不变（`sentences per flow {'sim': 13076, 'linear': 12979}`），`check-self-jumps.py` 仍为 `self-changeScene 0 / dangling jumpLabel 0`。

**语义说明**：连播模式本来就是“按文件顺序播完所有块”。后向跳转在原盘里是等待/按键轮询，连播没有按键状态可判，若不丢弃就会永远循环；现在改为播一次就继续下一块，剧情文本不删、不改。

**查看画面不再只在特定场景出现**：`port/webgal/assets/index-DTMOf1_E.js` 里 `#FullScreenClick` 的 `data-inspect-picture` 原本是 `!!e.bgName && !t.showTitle && …`，`bgName` 为空（黑屏/过渡/无背景的剧情页）时按钮被隐藏，点击同一位置就落到了推进剧情的 `#FullScreenClick` 上——这就是“只有特定场景才有查看原画，点击却触发台词/剧情”。现在改为 `!t.showTitle && …`（不再要求有背景），按钮在剧情页始终可见，且它是独立浮层，点击只开查看器、不推进句子（`inspector-nobg` 用 `changeBg:none` 的页面断言按钮可见、关闭后 `state` 与打开前完全一致）。改前的引擎副本在 `local/tmp/index-DTMOf1_E.before-inspect-all.js`。

### 本轮：循环复查与房间物件点击

### 房间热区（真矩形 + 名字 + flag 分支）

- 数据：`mainroom_hit_data`（`0x26d7a0`）三组 `{矩形表, 个数, 剧本表}`，`hitchk_HIT_DT`（`0x15d610`）读 12 字节记录：两个标志字节、命中对象号（房间面为 3）、`x/y/w/h` 四个 s16（`0x15d65c..0x15d694` 处逐字段装配）。编译时按同一张表生成 `port/webgal/game/room-hit.json`（`stage 640×480` + 每区物件 `x/y/w/h/name/scenario`），`tools/port/elf.py` 因此补了 `s16` 读取。
- 绘制：`port/webgal/room-hotspot.js`（`index.html` 里与 `scene-inspector.js` 并列加载）在 `D_room` 且 `roomHotspotArea>=1` 且选项已出现时，把物件按 `x+320 / y+240`（原盘以房间命中面为原点、移植按 640×480 舞台归一）乘设计区 4 倍画成按钮；点按钮转发到对应的 `物件 N（名字）` 选项，场景状态机仍由脚本驱动。`room-hotspot.css` 在热区层出现时隐藏重复的选项列表（选项仍在 DOM 里，脚本与读屏仍可用）。
- 名字：取自原盘教学场景自己说出的物件——`S_05_007→L_S_05_225「这里是厨房」`、`008→254「这里是壁橱」`、`009→214「这个叫做电视机」`、`010→280「放电视机的电视柜」`、`011→243「夹克口袋里」`、`012→260「小人书秘密基地」/261「５００元硬币」`、`013→232「这里是窗户」`、`006→294「这里是卫生间」`；`S_05_005` 没有命名场景（203/204/201X 都是「你能认得吗」），UI 标「其他物件」。
- flag 影响后续台词（检查里逐条断言）：`S_05_012` 在 `f426==0` 时给 500 元并置 `f426=1`（`L_S_05_261`）；再点同一热区，`jumpLabel ... -when=!(f426==1)` 改走 `L_S_05_203`，所以第二次既不出现「５００元硬币」，钱也不再增加。整轮下来 `f426 0→1`、`m0 1000→1500`、`p12 0→40`。
- 可操作性修复（本轮）：分区画面会隐藏脚本自带的「返回」选项；每个分区的热点层现在额外绘制「返回区域」按钮，点击/轻触它触发原脚本已存在的 `返回` 分支，回到 `房间点击（原版）` 的区域选择。该按钮只是补回被隐藏的导航，没有新增玩法。
- 未覆盖：`sel_area`（`bcha_work+0x9c`）由 `room_bg_trans` 随房间背景切换，移植只有一个房间背景，所以三个区域并列成「区域 1/2/3」；原盘还会按 `Obj_table` 的缩放/抖动修正矩形，移植只做了平移归一，所以热区是「按原盘矩形的相对位置」而不是逐像素还原；区域页统一用 `bg008.jpg`，`S_05_010` 自己会切到 `bg005.jpg`。

### 外出地图（可交互地图画面 + 原盘人物优先）

- 点位数据：`point_data`（`0x299540`，26 × 12 字节）= `{名字偏移(u16), 图标尺寸(u16=46), flag id(s16), x(u16), y(u16), 显示分组(u16)}`。名字是 `0x2E0000 + 偏移` 处的 16 字节 SJIS 记录（`0x2E6948` 起可读到「ガブ城ヶ崎前 / 新保の部屋 / 千歳の部屋 …」）。`point_obj_set`（`0x1372b0`）按 `mpn_sel_menu[sel_point]` 取 `point_data` 的 `+6/+8` 作为点位屏幕坐标；`map_disp_init`（`0x1371f0`）先 `bg_set(0)` 再 `obj_sets(21, mapL_fix_data, 16, 32)`，随后调用 `person_mp_set`。
- 画面：编译时把 `point_data` 写成 `port/webgal/game/map.json`（640×480 舞台 + 六页点位 + 人物日程 + 点位 flag）；`port/webgal/map-screen.js` / `.css`（`index.html` 加载）把点位画成圆形热区，热区中心就是原盘 `x/y`（×4 进 2560×1440 设计区），旁边标原名。总控条含「地图 p/6」「上一页」「下一页」「回家」「潮汐镇（试玩）」。翻页/回家/点位都转发到隐藏选项，剧本状态机仍在 `D_out.txt` 里。
- 页：原盘不是「页」而是 `area_data`（`0x299500`，6 × 10B = `{首个点位下标(u8), 个数(u8), 光标 x(s16), 光标 y(s16), 邻居区域[4](s8)}`）把 26 个点位切成 6 个连续区段（`4..7 / 0..3 / 12..15 / 21..25 / 8..11 / 16..20`），每区在 `map_disp` 里用 `menu_obj_initial` 弹出该区的名字/图标列表，方向键可换区。移植保留 6 个显示页（8/3/7/2/4/2 个点位），但分组用 `point_data+10` 字段；**没有**照搬 `area_data`，因为那个分组把 1/2/3 号（坐标同为 `270,98`）放同一屏，热区会完全重叠、无法逐点点击。这是 UI 布局上的移植折中，不是原盘数据。
- 热区大小：原盘图标 46px，但第 21/24 号点位相距只有 20.6px，46px 会互相盖住中心；可点圆直径取 40px（半径 20 < 20.6），标签仍按 46px 占位。
- 名字证据：全部 26 个名字来自 `0x2E0000` 的原盘 SJIS 字符串，不翻译、不自造；检查逐页比对名字与坐标。
- 地点剧本：`get_map_scenario`（`0x137090`）的 `key = (年<<9)|(月<<5)|时段`，`bcha_work+0xa2/a4/a5`（初始化 3＝四月，`0x134fdc`；月份回绕后年 +1，`0x13da30..0x13da64`），每个地点在 `map_point_ptr[point]`（`0x299390`，26 个指针）里取最后一个阈值 ≤ key 的项，值再经 `map_scenario_ptr`（`0x296e80`，222 指针）换成 `S_02_*`。

#### 人物优先规则（`person_mp_search` / `person_mp_set`）

- `person_point_ptr`（`0x2979A0`，24 字节）是 **6 个指针**，指向 `map_name0_data..map_name5_data`（`0x297200/297350/2973a0/297550/2976a0/297860`）。每位角色一张按日期键递增的日程表。
- 记录是变长（`person_mp_search` `0x136e90`）：
  `{key(u16, bit 0x1000=后面多一个"前置 flag"), 点位下标(u16), 剧本下标(u16), 播完时置位的 flag(u16), [前置 flag(u16)]}`；
  点位下标 ≥ 26 的是 6 字节的「从这之后不在这」空档记录。记录长度：空档 6B、有前置 flag 10B、其余 8B（`lh 2(a2) < 26` 与 `key&0x1000` 决定，`movz` 为 0 时取 4 个 u16）。
- 判定（按原盘顺序）：取最后一个 `key ≤ mapKey` 的记录，然后依次拒绝：记录 key ≥ 608、点位下标 ≥ 26、`fctrl_tst(播完 flag) != 0`（已经演过）、有前置 flag 时 `fctrl_tst(前置) == 0`、以及 **点位自身带 flag id（`point_data+4 >= 0`）时 `fctrl_tst(flag id) == 0`**。
- `person_mp_set`（`0x136fd0`）在 `map_disp_init` 时对 slot 0..5 各调一次，把命中的点位下标写进 `person_map_point`（`0x2e9c28`，6 字节）；`point_face_set`（`0x137400`）按这 6 个下标在点位上画头像（移植用热区上的「人」角标表示）。
- `get_map_scenario` 先在 slot 0..5 里找 `person_map_point[slot] == mpn_sel_menu[sel_point]`，命中后**再**调一次 `person_mp_search`（所以演过一次后同一地点会回退），成功则 `fctrl_set(rec+6)` 并返回 `map_scenario_ptr[rec+4]`；没有任何 slot 命中才走 `map_point_ptr` 的地点表。
- 移植实现：`mapstart` 只算一次 `mapKey` 与 `pr0..pr5`（记录下标或 -1），与 `map_disp_init` 的时机一致；每个点位标签先按 slot 顺序 `jumpLabel:mp<id>_p<n> -when=pr<slot>==<record>` 分派，进入后**重新检查**播完 flag / 前置 flag / 点位 flag（对应第二次 `person_mp_search`），失败就落到下一个 slot，最后落到地点表。**注意**：原先按页重算 key，会被场景里的 `hour/tc` 改动带偏（`S_02_H96` 会把 `tc` 置 2），导致同一趟外出后半段地点选错剧本，已改为整趟只算一次。

**人物判定证据（检查里逐条断言）**

| 日期 / key | slot | 记录下标 | 地点 | 人物剧本 | 播完置位 |
| --- | --- | --- | --- | --- | --- |
| 5/13 tc=2（130） | 0 | `map_name0_data[5]`（key 128） | 1 ガブ城ヶ崎前 | `S_02_K93` | `f457` |
| 5/13 tc=2（130） | 2 | `map_name2_data[6]`（key 128） | 22 中板橋１丁目 | `S_02_S90` | `f490` |
| 5/13 tc=2（130） | 4 | `map_name4_data[6]`（key 128） | 19 デゥカリオン | `S_02_M92` | `f551` |
| 10/8 tc=1（289） | 3 | `map_name3_data[14]`（key 251） | 22 中板橋１丁目 | `S_02_Y17` | `f504` |
| 10/8 tc=1（289） | 4 | `map_name4_data[26]`（key 249） | 13 国分寺邸 | `S_02_M50` | `f539` |
| 10/8 tc=1（289） | 0 | `map_name0_data[34]`（key 288） | 25 洋羅屋 | 被 `f581` 挡下 → 不登场 | — |

同一批地点表在 289 下也会换剧本（3 号 `S_02_K01`→`S_02_H12`、7 号 `S_02_S0_03`→`S_02_S0_04`、16 号 `S_02_H43`→`S_02_S4_00`），检查同样逐点断言，用来证明 key 走表而不是固定表。

#### `point_data` 的 575..582 是 flag id，不是子菜单

旧交接把这 8 个值写成「子菜单号」，并提到 `mp22menu*`/`mp32menu*`/`mp41menu*`。本轮核对后结论是**它们不是菜单**：

- `point_data+4` 在整个 ELF 里只有一个读取点：`person_mp_search+0xe4`，取出的值直接送进 `fctrl_tst`。`pickup_sel_menu`（`0x136d90`）、`point_obj_set`、`map_disp` 都不读这个字段。
- `fctrl_tst`（`0x146ea0`）用三张 101 字节的位图（`get_flag_dim` 起）拼成 808 个 flag id，575..582 正落在合法范围内；`f575..f582` 由剧情脚本 `L_S_01_0525` 置位（每个都有 `setVar:f575=1` 这类语句），也就是「店开张/已认识」的标志。带这 8 个 flag 的点位恰好是 11 山谷書店、12 チロル、15 ゆ～ゆ～ランド、16 ブルーローズ、20 ゴールドアップ、21 フードセンター、25 洋羅屋、26 ららら。
- 符号表里没有 `mp22menu*`/`mp32menu*`/`mp41menu*` 这些符号，`local/analysis/*.txt` 里的 `[mp22menu1]` 只是我上一轮反汇编脚本对 gp 偏移的临时命名，不是原盘数据；`map_MP22_data` 是**地点剧本表**（`map_point_ptr[6]`，26 个之一），不是菜单。
- 因此这些地点的真实交互不是「弹出子项再进 S_02_*」，而是：店家的 S_02 场景里有一条 `scenario_function 00000006 ...`（`sub 0x3A`），由 `scenario_function`（`0x15d0c0`，跳表 `0x2e7f10`）分派到 `sfunc_shop`（`0x161380`）。商店 UI 的字符串表是 `str_shop_menu`（`0x2e08e0`，26 × 20B 记录，字段含菜单头 u32 与三组指针），条目数据在 `0x2dffc0`/`0x2e0000` 一带的指针数组里。**本轮没有移植 `sfunc_shop`**：`scenario_function` 仍写成 `;; scenario_function ... (not ported)`，所以这 8 个店铺点现在只播「欢迎光临」那一句就回地图。为了不编内容，没有给这些点位加任何自造子项。

- 背景：原盘地图不是 159 张剧情背景之一，而是 `MAP_OBJ` + `mapL_fix_data` 的对象合成（`obj_sets 21`），本轮没有还原美术，画面上是中性纸面底（不臆造街区）。
- 验证：`WEBGAL_TEST_ENTRY=map`（5/13 tc=2 → key 130）与 `WEBGAL_TEST_ENTRY=map-late`（10/8 tc=1 → key 289，脚本在 `webgal-browser-check.mjs` 的 `D_new2` 覆盖里设 `mo=10/dy=8/tc=1`）各跑鼠标与竖屏触摸一次，四次都 EXIT 0。检查内容：
  - 名字/坐标：第 1 页 3 号 `270,98` → 左 247、上 75；第 3 页 5 号 `119,136` → 左 96、上 113；每个热区中心 `elementFromPoint` 命中自身。
  - 人物：`pr0..pr5` 与上表记录下标逐一相等；三个（或两个）人物点位上出现「人」角标；点击播放人物剧本（首句比对）并置位 `f457/f490/f551`（或 `f504/f539`）；再次点击同一点播地点剧本（证明第二次 `person_mp_search` 因 flag 已置位而回退）；`f581` 未置位时 25 号不登场、`pr0=-1`，脚本里存在 `setVar:pr0=-1 -when=f581==0;` 与 `callScene:L_S_02_K54.txt;`。
  - 地点：逐页点完 26 个点位，全部播当日地点表对应的 `S_02_*`（两个 key 各一套首句），播完回原页；翻页循环；`回家` 离开外出。

**未覆盖**：商店/子菜单 `sfunc_shop`（`0x161380`）与 `str_shop_menu`（`0x2e08e0`）的买卖界面；原盘 `area_data` 的 6 区布局与方向换区（移植用 6 个固定显示页 + 上一页/下一页）；地图美术（`MAP_OBJ`/`mapL_fix_data` 合成）；`bcha_work+0xa5` 时段计数与移植 `tc` 的一一对应。

### 本轮修复

- `tools/port/compile.py` + `tools/port/flow.py`：连播不再把 `16 00` 守卫下的 `11 3b` 当成无条件跳转，也不再取后向 GOTO（原盘的等待/按键循环）。`s1481 → s1482 → s1479` 的「植田店长你好」闭环、`s0008`/`s2118` 的等待闭环都改为播完就进下一块；连播场景图 86 个环降为 0。
- `port/webgal/assets/index-DTMOf1_E.js`：`data-inspect-picture` 去掉 `!!e.bgName` 前置条件，查看按钮在所有剧情页出现，不再因无背景而隐藏、把点击漏给推进剧情。
- `local/tmp/webgal-linear-u04-check.mjs`：`linear-u04` 断言继续到「欢迎光临」后还要走到 `s1485`，且该段不得回访 `s1479/s1481`；`webgal-job-check.mjs` 加了 40 次停滞判据。
- `local/tmp/webgal-linear-u04-check.mjs`（新）+ `webgal-inspector-check.mjs`（扩展）：`linear-u04` 断言必须走到 `s1483` 且不回访，`inspector-nobg` 断言无背景页按钮可见、不推进句子。
- `port/webgal/room-hotspot.js` + `room-hotspot.css`（新）：按 `game/room-hit.json` 的矩形画热区按钮、转发到对应选项，热区层出现时隐藏重复列表；`port/webgal/index.html` 引入两者。
- `tools/port/simflow.py`（`D_out`）：换成原盘 6 页 26 点地图（`point_data` 坐标/名字 + `MAP_POINT_PTR`/`MAP_SCENARIO_PTR` 剧本），保留「潮汐镇（原创试玩）」入口；新增 `game/map.json`。
- `port/webgal/map-screen.js` + `map-screen.css`（新）：地图画面、圆点热区与翻页/回家控制条，`index.html` 引入。
- `tools/port/elf.py`：补 `s16`。
- `local/tmp/webgal-roomhit-check.mjs` 重写 + 新增 `local/tmp/webgal-map-check.mjs`；`webgal-activities-check.mjs` 适配 `D_out` 新菜单。
- `tools/port/simflow.py`（`D_room`）：新增「房间点击（原版）」三级菜单，条目直接由 `mainroom_hit_data`（`0x26d7a0`）三组剧本指针表生成（`ROOM_HIT_DATA`），每次点击置 `lastRoomHit`；新增初始化 `lastRoomHit=-1`。
- `local/tmp/webgal-roomhit-check.mjs`（新）：14 个物件逐个点击 + 回到分区菜单 + `lastRoomHit` 校验 + 状态改写断言；`webgal-browser-check.mjs` 注册 `roomhit` 入口。
- `tools/port/simflow.py`（`D_room`）：房间菜单新增「房间触摸（原版）」和「图标菜单（原版）」。触摸 4 项按 `anm_chi_scenario_set` 的 hit 0..3 调 `callScene:L_S_05_00x.txt`，返回后回到触摸菜单；图标 8 项分两页调 `callScene:L_S_06_900..907.txt`，每项用 `lastIcon` 记录进入的分类并显示「已查看」确认行（竖屏也点得到）。
- `tools/port/simflow.py`（`W_plan`）：首屏新增「转轮排期（原版）」，`label:slot` 用 `setVar:rnd=random(0,3)` 做 7 次停轮，连击/打工天数奖励写入 `m0`，结果写 `a0..a6` 后 `jumpLabel:done` 回到同一份周回顾，不新增独立场景。
- `local/tmp/webgal-browser-check.mjs` + 新增 `local/tmp/webgal-room-extra-check.mjs`：新增 `roomtouch` / `icons` / `slot` 三个入口，沿用 `choicePointer` 真实鼠标/触摸事件、连续 40 次点击停滞判据和控制台 error 为空；竖屏列表溢出时先 `scrollIntoView` 再点真坐标。
- 期间修掉两个真实缺陷：触摸/图标场景结束后原来 `jumpLabel:menu` 会把子菜单关掉（改为 `jumpLabel:touch` / `jumpLabel:icons`）；8 项图标在竖屏下最后几项超出可视区点不到（改两页）。
- `tools/port/simflow.py`：`11 3b` 的目标若就是当前标签（原盘的原地 GOTO），改发场景内 `jumpLabel:<首指令>`，不再发 `changeScene` 回自己。产物里自跳 `changeScene` 84 → 0。加入房间触摸/图标菜单/转轮后重新编译两次，`md5_scene` 一致（`7d2bdfcd26e8a3b7f950a99fb13d02b9`）。5/9 打工解锁的 `L_S_01_0423_*A` 就在这批场景里。
- `local/tmp/webgal-select-mode.mjs`：片头/标题启动改成与其它检查一致的三步（两次跳过片头再点开始），修好 `inspector` 检查在标题前卡住的问题（脚本问题，产物未改）。
- 新增 `local/tmp/check-self-jumps.py`：静态拦住「自跳 changeScene」和悬挂 `jumpLabel`，以后每次编译都能复跑。
- 外出人物优先（本轮）：`tools/port/simflow.py` 解析 `person_point_ptr`（`0x2979a0`）的 6 张日程表，在 `D_out` 的 `mapstart` 里按 `person_mp_search` 规则算 `pr0..pr5`，点位先按 slot 顺序分派人物剧本（并重检 flag），失败才走地点表；`map.json` 增加 `personSlots`/`pointFlags`。`port/webgal/map-screen.js` 用 `pr0..pr5` 在点位上画「人」角标（对应 `point_face_set`）。
- 修掉一个真实偏差：`mapKey` 原来每翻一页/每回地图都重算，场景改 `hour/tc` 后同趟外出后半段会选错地点剧本（10/8 第 16 点跑到「临时休业」`S_02_H96`）。现在按 `map_disp_init` 只算一次。
- `local/tmp/webgal-map-check.mjs` 重写：两个 key（130 / 289）各断言 `pr` 记录下标、人物剧本与置位 flag、同点二次点击回退地点剧本、`f581` 挡下 25 号、两套地点表与 26 点全量点击；`local/tmp/webgal-browser-check.mjs` 新增 `map-late` 入口（`mo=10/dy=8/tc=1`）。

### 仍未移植（不算进上面的清单）

原版外出地点调度（`person_mp_search` 已接入）、物品与结局判定、`scenario_function` 里除转轮以外的小游戏仍在 §2 待办。店铺买卖界面 `sfunc_shop`（`0x161380`）与 `str_shop_menu`（`0x2e08e0`）尚未接入，所以 8 个店铺点只播进门那一句。本轮已接上房间触摸、图标菜单、转轮和外出人物优先，但有三处仍未收尾（详见上面的数据来源）：

- 图标 id 64..71 → `S_06_900..907` 的精确对应还没从 `game_icon_menu` 反解出来，菜单现在按 `S_06_90x` 编号排列。
- 触摸 hit 2/3 的身体部位语义尚未从 `AD2_AP_CHI_HIT_DATA` 反解，UI 按 hit 序号标注（hit 0..3 → `S_05_004/001/002/003` 已由 `anm_chi_scenario_set` 核实）。
- 转轮在特殊日（`sty>=2`）产生被禁行动时未按原盘过滤；`weekly_slot_machine` / `slot_bonus_check` 的原始调用点尚未逐条对照，奖励表按 porting guide 实现。

## 前序 Chromium 实测（日程与读档）

使用本地 HTTP 服务和独立的 Chromium 测试配置，从标题进入日程流程。定点测试通过请求拦截设置测试入口，磁盘上的 `start.txt` 用于正常试玩。

- 按正常入口从 4 月 1 日推进到 4 月 7 日星期日，进入 `W_plan` 的四项计划菜单。这条走法的 `L_S_01_0404_00` 和 `L_S_01_0405_00` 分别在 4 月 6 日、7 日触发，与日程脚本中的顺延条件一致。
- `L_S_01_0405_00` 节点的确认、取消和保持沉默分别进入对应路径。每条路径后的快速读档均恢复到选择点，游戏变量与存档前一致。刷新页面后仍可读取同一存档。从回想回退可恢复所选台词处的变量。
- 从 4 月 7 日进入周计划后，手工排程依次显示 4 月 8 日至 14 日。4 月 8 日仅提供符合条件的三个活动。七天均选房间后，确认总结可进入 4 月 8 日星期一，七个日程值都已保存。
- `index.html` 默认跳过未安装的可选 Live2D SDK，两条启动资源 404 已消失。静态审计复核了 4,816 个场景，场景引用、标签、背景、立绘、配音和 BGM 均无缺失。全年模拟的四个种子均走完 365 天，最长连续执行 401 条不阻塞指令。

## 0. 一句话现状

一次编译同时产出两套可玩流程，`start.txt` 让玩家二选一：

```
;; entry
choose:原版流程（日程养成·试验中）:D_new.txt | 剧情连播（全部剧本）:s0001.txt;
```

- **剧情连播**（老流程，`s####.txt`，2,170 个场景 / 12,979 句）：按文件顺序播放全部剧本。立绘、头像、背景、BGM 都已接入并在引擎里实测过。
- **原版流程**（新流程，`L_*.txt` / `D_*.txt` / `W_plan.txt`，2,646 个场景）：按日运行，每周排日程，每天播当天的活动剧本。剧本里的条件分支、变量、旗标、按键答题都已编译。静态审计通过，Python 模拟器以 4 个种子走完 365 天。浏览器结果见本文顶部。

试玩接入前的产物（`local/tmp/compile12.log` 与 `compile13.log` 两次编译一致）：

| 项 | 值 |
| --- | --- |
| md5_scene | `d809a6ea5af5e433bbff552e09794020` |
| md5_product | `212dc1332544f176f3c72c72c182ec6c` |
| 场景文件 | 4,816（含 `start.txt`） |
| 台词句（audit 计数） | 原版流程 13,064 / 连播 12,979 |
| 悬挂 changeScene / callScene / choose | 0 / 0 / 0 |
| 场景内缺失标签 | 0 |
| 缺失资源（背景 / 立绘帧 / BGM / 语音） | 0 / 0 / 0 / 0（152 / 930 / 41 / 477 个文件） |

## 1. 今天完成的事

### 1.1 立绘还原（已实测）

- 根因：旧的 `characters.py` 靠启发式猜脸部位置，猜不中就按发色借别人的头像；每个角色占一个 `-id`，结果多张立绘叠在一起；`11 2d ffff`（撤下立绘）被忽略；`11 2b` 被误当成换表情。
- 新模块 `tools/port/upchr.py` 读 ELF 部件表 `upchr_data`（`0x2dd5c0`，283 项 × 20B），还原原版合成方式：一个身体部件加上眼、嘴部件，按 640×240 场坐标贴到 1440×1080 画布上，并做接缝修补。输出 265 个 sprite / 800 帧（其中 59 个有眨眼帧，238 个有口型帧），缓存在 `local/port/figcache/`（`RENDER_VERSION=3`）。
- `compile.py` 只用一个中心立绘位；每个场景首句前、每次 `callScene` 之后都重新声明立绘；输出 `-eyesOpen/-eyesClose/-mouth*`。`visual.py` 用 `HIDE_SPRITE=-1` 处理 `0xFFFF`。`characters.py` 已停用。
- 引擎实测通过：`s0937`、生日 gosub（`s1431→s1367→s1443`）、`s0424` 的 ○/×。

### 1.2 对话框小头像（已实测）

- 顶层操作码 `10 <chara> <expr> <flag>`。头像号 = `face_data[(chara-1)*28+expr]`（`0x2cc7e0`），对应 A000_A004 里的 137 张图。**`chara` 决定头像，`flag` 才是名牌（说话人）。**
- 新模块 `tools/port/portrait.py`，编译时输出 `miniAvatar:faceNNN.png;`。共 10,346 条命令、130 张头像，0 条无法解析。

### 1.3 说话人标签修正

- `data/translation_pc.jsonl` 按名牌 flag 改了 85 行（只改 `character` 字段，其中 5 行同时改了 `pc_zh`）。改动记录在 `local/tmp/speaker-fix-log.tsv`，改前备份在 `local/tmp/backup-2026-11-23/translation_pc.before-speaker-fix.jsonl`。
- **待人工判断**：8 行 flag=22（不属于 21 个已定义角色，像是别的人型电脑：居酒屋店员、植田回忆里的那台），清单在 `local/tmp/speaker-label-review.tsv`。目前仍标为"唧"。

### 1.4 原版流程第 1–4 步

新模块 `tools/port/simflow.py`，由 `compile.py` 在写完连播版之后调用（`simflow.build(...)`），并改写 `start.txt`。细节见 [weekly-system.md §6](weekly-system.md)，要点如下：

1. **剧本按标签成场**：每个 `.symtab` 里的 `S_*` 标签生成一个 `L_<标签>.txt`，共 2,614 个。`story_change_table` 中另有 21 个目标指向块中间，为它们补了 `L_X<偏移>.txt`。标签范围延伸到下一个标签地址，因为 `.symtab` 记的大小会漏掉 342 行。合计覆盖 12,978 / 12,979 行。
2. **逐条翻译字节码**：

   | VM | WebGAL |
   | --- | --- |
   | `16 00 src cmp imm skip` | 先算值，再 `jumpLabel:a<偏移> -when=!(条件)` |
   | `16 03 d` | `jumpLabel:a<偏移>;` |
   | `00` | `jumpLabel:_E;`，场景末尾是 `label:_E;`，跑完自动出栈 |
   | `11 3b id` / `11 3c id` | `changeScene:L_*.txt` / `callScene:L_*.txt` |
   | 按键轮询循环 | `choose:确认（ＯＫ）\|取消（ＮＧ）\|（保持沉默）`（170 处） |
   | 参数、金钱、物品、计数器、旗标、时间命令 | `setVar`（见 §3.3） |
   | `11 3a`（`scenario_function`，小游戏等） | 只留注释，未移植 |

3. **状态变量**：全部是 GameVar，随存档保存。由 `D_new.txt`/`D_new2.txt` 初始化，变量表写在 `D_new.txt` 开头的注释里。
4. **日循环**：`D_day` → `L_S_DAY_START` → 当天活动（`D_act`）或房间（`D_room`）→ `D_end` → `L_S_DAY_END` → 星期日进 `W_plan`，其他日子进 `D_next` → 回到 `D_day`；过了 3/31 进 `D_finish`。
5. **周计划** `W_plan`：先播 `S_00_051`，再选逐日安排 / 和上周一样 / 随机 / 交给小唧（目前等同随机）。每天可选的活动按 `sel_style_data`、旗标 402 和特殊日决定；逐日安排时，碰到特殊日会先播对应的说明剧本。

### 1.5 收尾时发现并修好的 bug

WebGAL 的 `setVar` 只替换出现在 `+ - * / ( )` 之间的变量名，`&`、`|`、`%` 后面紧跟的变量名不会被替换。原来生成的 `setVar:c2=(c2)%c1;`（4 处）因此会在运行时报错。现在改为对操作数加括号，并在除法和取余前加判零：`setVar:c2=(c2)%(c1) -when=c1!=0;`。已重新编译（就是 §0 的 md5）。

### 1.6 文档

- `docs/webgal-port.md`：顶部状态、§1–§5 重写，新增 §3.12（部件表合成）、§3.13（头像）、§3.6.1（表情特效调查）；顶部加了原版流程的说明。
- `docs/weekly-system.md`：新建，§1–§5 是逆向记录和方案，§6 是已实现部分的说明。
- `docs/HANDOFF.md`、`docs/HANDOFF-webgal-2026-11-22.md`：加了指向和过时说明。改前的原稿备份在 `local/tmp/backup-2026-11-23/docs-before-cleanup/`。

### 1.7 原地自跳不再重载场景（84 处）

- 现象与根因：`tools/port/simflow.py` 把原盘的原地 GOTO（按键/等待轮询里的 `11 3b`）一律编成 `changeScene`，目标正好是当前场景时就变成 `changeScene` 回自己。WebGAL 会无限重载同一场景；`docs/webgal-port.md` §3.8 早就写明「原地自跳不写成 `changeScene`（WebGAL 会死循环），当前构建为 0 处」，但新生成器漏了这条规则，旧产物里有 **84 个场景**命中，集中在 `L_S_01_0423_*A`（5/9 打工解锁当天的按键等待）、`L_S_01_0509_*A`、`L_S_01_0405_01D`、`L_S_07_701` 等。
- 修法：`LabelWriter.write()` 处理 `11 3b` 时先比较 `story_change_table` 的目标与当前标签；同一个标签就发 `jumpLabel:<首指令地址>`（该位置会补 `label:`），否则照旧 `changeScene`。编译统计新增 `self_gotos`。
- 结果：`self_gotos: 84`；产物里自跳 `changeScene` 84 → 0，`L_S_01_0423_00A.txt` 变成开头 `label:a10aea0;`、末尾 `jumpLabel:a10aea0;`。`audit.py` 的悬挂引用、缺失标签、缺失资源仍全为 0，两次编译 `md5_scene` 一致。
- 语义：等待轮询仍会「重问」，这是原版行为（不按 ○/× 就一直等）；差别是不再重载场景，不会闪背景、不会重置场景栈和演出收集，也不会把已挂出的选项冲掉。鼠标玩家始终可以点「确认（ＯＫ）」或「取消（ＮＧ）」继续。

## 2. 没做完 / 下一步（按建议优先级）

1. **扩充浏览器回归覆盖**。当前 Chromium 实测结果见本文顶部。后续还需验证更晚日期的流程，以及退出浏览器后重新启动并读档。
2. **第 5 步：外出地图（数据层 + 人物优先已接入）**。`D_out` 现在是原盘 26 地点的可交互地图，按 `map_point_ptr`/`map_scenario_ptr` 与 `(年<<9)|(月<<5)|时段` 选地点剧本，并先用 `person_mp_search` 判定登场人物（见「外出地图」小节）。人物优先规则（`person_mp_search`）与地点名字已完成；`point_data` 的 575..582 经核对是 flag id 而非子菜单。还差：地图背景图与地点图形、店铺买卖界面 `sfunc_shop`（`0x161380`）、`area_data` 的分区布局。
3. **第 7 步：房间与结局**。触摸小唧（已做）、房间点击（本轮已做：`mainroom_hit_data` 3 组 14 个物件 → S_05_005..013）、顶部 8 图标菜单（`game_icon_menu`，S_06_*）、物品（`str_pdm_*` 表，S_06/S_07）、结局（`album_complete_check`，判定表还没定位）。现在 `D_room` 只能查看参数和结束今天，`D_finish` 只显示一句"一年过去了"。
4. **流程里的简化项**：`day_change` 里的提示剧本（`S_00_009/010/011`）、晚归标记 `0x40`（`S_00_300` 小唧领工资）、"和小唧外出"选项（样式 178，出现条件未查）、`scenario_function` 小游戏（含转轮）、奖金。转轮的奖金数值在 `slot_bonus_check` 里找不到对应常数，要按反汇编重新核对。
5. **表情特效 `11 2b`**（webgal-port.md §3.6.1）。纹理在 VRAM 的 TBP `0x2C7C`（PSMT4，256×256），所有 TIM2 里都找不到，存档里的 VRAM 解出来也不对。需要在特效正显示的时候存档或抓 GS dump，并读 slot 22 的 CLUT。工具 `tools/port/gsvram.py` 已写好并验证过。
6. **其他遗留**：`s0027`/`s0655` 还没在引擎里补测；`s0432` 的 choose 只做了静态核对；眨眼和口型的实际效果没专门看过；BGM 还是占位音；影片插入、3 路分派（`0x1a48ec`）、Android 都没做；8 行 flag=22 的说话人待定。

## 3. 字节码与引擎事实速查（今天新确认的）

### 3.1 地址

- **gp = `0x2F05F0`**（以前写的 `0x2F05EC` 是错的，portrait.py 和 webgal-port.md 已改正）。文件偏移 = vaddr − `0xFFF80`。
- `story_change_table` `0x2caba0`（1,416 项）；`sd_date_scenario_data` `0x29ee40`（18 × 8B：`u16 (月序<<8)|日序`、`u8 样式`、`u8`、`u32 剧本`）；`sel_style_data` `0x29ef00`（5 × {ptr, count}）；`flag2count_data` `0x2cab30`（51 × u16）；`init_set_data`（初始旗标 42/220/250/252/253/254/256，以 803 结尾）。
- `scenario_get_param_value` `0x14beb0`（写入命令）；`16 00` 求值在 `0x14b840` 附近（数据源跳转表 `0x2e7260`，比较跳转表 `0x2e7240`）。

### 3.2 `16 00` 条件

- **比较运算**：0 `&`、1 `==`、2 `!=`、3 `>=`、4 `<=`、5 `>`、6 `<`。以前 `local/tmp/bc.py` 里的表是错的，已改正。条件成立就执行下一条；不成立就跳过 skip 字节。
- **数据源**：<16 为参数 `bcha_work+0x3c+2n`；16/17/18 金钱；19 物品数（imm 高 16 位是物品号）；20–27 `scenario_count`；28/29/30/36 旗标；31 日期，`scenario_get_date` 返回 BCD `MMDD`，**月份 13–15 表示次年 1–3 月**，例如 `0x1224` 是 12/24，`0x1318` 是 1/18；32 时段（小时/8）；33 `rand()&0x7fff`；34 按键；35 `get_hideki_abcde`；37/38 `bcha_work+0x5c/0x5e`。

### 3.3 写入命令（`11 xx`）

`00..0f` 参数加减（夹在 0..1024）；`10/11/12` 金钱；`13` 物品数（夹在 0..100，并同步物品旗标）；`14..1b` 计数器（模式：0 加、1 赋值、2 减、3 乘、4 除、5 余、6 与、7 或；`|0x40` 表示操作数取变量）；`1c/1e/24` 置旗标、`1d` 清旗标；`20` 设时间（0→23 点、1→8 点、2→16 点、3→1 点、4→22 点）；`25/26` 改 `s5c/s5e`；`3a` `scenario_function`；`3b/3c` goto/gosub。

### 3.4 WebGAL 4.6.6 引擎行为（从 `port/webgal/assets/index-DTMOf1_E.js` 读出）

- `callScene` 会把当前位置压入 `sceneStack`（最多 64 层）；场景跑到末尾时自动 `popFrame` 回到调用方。`changeScene` 不碰栈，所以被调用场景里的 goto 链最后跑完时，还是会回到调用方，正好对应 VM 的语义。
- 任何语句都可以加 `-when=`，在 `jumpLabel` 之前就会判断。条件按 `[+\-*/()><!]|>=|<=|==|&&|\|\||!=` 切分后替换变量名，再交给 JS 求值，所以 `when` 里可以用 `&`。
- `setVar` 的表达式只按 `[+\-*/()]` 切分，**`&`、`|`、`%` 后面不能直接跟变量名**（见 §1.5）。
- `choose` 的选项写法是 `(显示条件)[可选条件]->文字:目标`；目标不带 `.txt` 时表示本场景内的标签。选项之间用 `|` 分隔，所以**条件里不能用 `||`**，生成器改用 `&&` 和 `!=` 来写。
- 一次连续执行的不阻塞语句最多 1,000 条，超过就报"死循环"。`D_new` 已切成 400 条一段。

## 4. 文件

### 4.1 新增 / 修改的代码

| 文件 | 状态 |
| --- | --- |
| `tools/port/upchr.py` | 新：部件表合成立绘 |
| `tools/port/portrait.py` | 新：对话框头像 |
| `tools/port/gsvram.py` | 新：PS2 VRAM swizzle（PSMT4/CT32），给表情特效调查用 |
| `tools/port/simflow.py` | 新：原版流程生成器 |
| `tools/port/compile.py` | 改：单中心立绘位、头像、调用 simflow、新的 `start.txt` |
| `tools/port/flow.py`、`scenario.py`、`visual.py` | 改（头像事件、`portrait` 字段、`HIDE_SPRITE`）；**改前没有备份**，改后副本在 `local/tmp/backup-2026-11-23/after-portrait-edit/` |
| `tools/port/characters.py` | 停用（保留文件） |
| `data/translation_pc.jsonl` | 改：85 行说话人（§1.3） |

其余被改文件的改前备份都在 `local/tmp/backup-2026-11-23/`。

### 4.2 `local/tmp/` 里的工具（都是 exec 方式使用，不是正式模块）

| 文件 | 用途 |
| --- | --- |
| `audit.py` | 产物审计：引用、`jumpLabel`/`choose` 标签、资源、md5。已能识别 `-when` 和场景内标签 |
| `mips.py` | R5900 反汇编：`func`/`callers`/`refs`/`sym`/`u32`/`dis`，`SYMS`/`BYNAME`。依赖 `local/tmp/elf/SLPM_652.55` 和 `syms.json` |
| `bc.py` | 剧本字节码反汇编（先 exec mips.py）：`bc_label('S_00_100')` |
| `simtest.py` | 不读 ISO、在受限沙箱里试跑 simflow，输出到 `local/tmp/simtest/scene/` |
| `simrun.py` | 简易 WebGAL 解释器：`run(days=400, seed=1)`，模拟 `-when`/`setVar`/场景栈/`choose`，报告台词数、最长不阻塞语句链、未定义变量 |
| `weekly-disasm.txt`、`mainroom-disasm.txt`、`param-disasm.txt` | 反汇编存档 |
| `elf/syms.json` | 全部 6,804 个符号 |
| `figcheck/` | 立绘和头像的检查图 |
| `speaker-*.tsv` | 说话人修正记录和待定清单 |

## 5. 复跑与实测方法

```bash
# 全量编译（约 4–6 分钟；第二次会命中立绘缓存）。连跑两次，核对 md5 是否一致
python -B -m tools.port.compile > local/tmp/compileN.log 2>&1
python -B local/tmp/audit.py
# 静态服务
python -B -m http.server 4321 --bind 127.0.0.1 --directory port/webgal
# http://127.0.0.1:4321/index.html
```

上次用 PowerShell 在后台起的服务是 `Start-Process -WindowStyle Hidden -FilePath python -ArgumentList '-B','-m','http.server','4321','--bind','127.0.0.1','--directory','port/webgal' -PassThru`，PID 31564。重启电脑或 AWS Quick 之后不一定还在，先检查端口。

本轮实测使用 `node local/tmp/webgal-browser-check.mjs`。脚本默认用 `--headless=new` 启动 Chromium，并带 `--mute-audio`；浏览器路径依次取第一个参数、`WEBGAL_CHROME`、`CHROME_PATH`，再自动找本机 Chrome/Edge（本机为 `C:/Program Files/Google/Chrome/Application/chrome.exe`）。需要看画面时设置 `WEBGAL_HEADED=1`。默认从标题走日程流程。设置 `WEBGAL_TEST_ENTRY=branch` 可复测 `L_S_01_0405_00` 的选项、存读档和回想，设为 `planner` 可复测首个周计划，设为 `audio-mute` 复测静音，设为 `job` / `job-planner` / `job-unlock` / `minigame` 复测打工和小游戏，设为 `roomtouch` / `icons` / `slot` / `roomhit` / `map` 复测房间触摸、图标菜单、转轮、房间热区与外出地图（详见顶部检查表）。编译后先跑 `python -B local/tmp/check-self-jumps.py`（自跳 changeScene / 悬挂 jumpLabel 必须为 0），再按下列顺序跑。运行时使用临时浏览器配置，浏览器内的测试入口由请求拦截提供。

本轮复跑顺序（每个命令都应 EXIT 0）：

```bash
python -B local/tmp/check-self-jumps.py                 # 静态：self-changeScene 0 / dangling 0
WEBGAL_TEST_ENTRY=linear-u04   node local/tmp/webgal-browser-check.mjs   # 连播 s1479..s1483「欢迎光临」再走到 s1485，不回访 s1479/s1481
WEBGAL_TEST_ENTRY=roomhit     node local/tmp/webgal-browser-check.mjs   # 房间 14 个原盘矩形热区 + 金币分支
WEBGAL_TEST_ENTRY=map         node local/tmp/webgal-browser-check.mjs   # 外出地图：key 130，人物优先 + 26 地点 + 翻页/回家
WEBGAL_TEST_ENTRY=map-late    node local/tmp/webgal-browser-check.mjs   # 外出地图：key 289（10/8 tc=1），人物与地点表另一套结果
WEBGAL_TEST_ENTRY=inspector-nobg node local/tmp/webgal-browser-check.mjs  # 无背景页也能查看画面
WEBGAL_TEST_ENTRY=roomtouch node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=icons     node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=slot      node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=activities node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=room       node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=planner    node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=planner-same    node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=planner-special node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=job         node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=job-planner node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=job-unlock  node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=minigame    node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=inspector   node local/tmp/webgal-browser-check.mjs
WEBGAL_TEST_ENTRY=audio-mute  node local/tmp/webgal-browser-check.mjs
node local/tmp/webgal-browser-check.mjs                 # 默认入口：标题 → 首个周计划
# 触摸复测：在 roomhit / map / map-late / roomtouch / icons / slot / inspector 前加 WEBGAL_TEST_TOUCH=portrait
```

试玩页默认静音，由 `port/webgal/audio-mute.js`（在引擎模块之前加载）负责，刷新后仍然生效；需要声音时用 `?sound=1` 打开页面。该脚本锁定 `<audio>/<video>` 的 `muted`，所以片头挂载时的 `video.muted = false`、片头点击的“开启声音”和键盘取消静音都不会出声，并在 `play` 时把音量清零；WebAudio 连到 destination 的连接也会被丢弃。

**引擎实测步骤**（用无头浏览器）：

1. 把 `port/webgal/game/scene/start.txt` 临时改成 `;; entry\nchangeScene:<要测的场景>.txt;`，用 `fetch(url,{cache:'reload'})` 刷掉缓存，再 reload 页面。
2. 跳过片头：调两次 `_openingLoop_main` 的 onClick；点开始：`.css-u5nuln` 的 onClick；推进对话：`#FullScreenClick` 的 onClick，间隔至少 2.2 秒。
3. 读 `#textBoxMain` 里的文字。文字是三重重复的，每 3 个字符取 1 个。
4. **测完一定要恢复 `start.txt`**，恢复成 §0 的两行（现在不再是 `changeScene:s0001.txt;`）。用 Python `Path.write_text` 写回，得到 CRLF，与编译输出一致，md5 才能对上。
5. 测原版流程时，直接从 `start.txt` 选第一项就行，不用改文件。

## 6. 交接注意

- **分工（用户定的）**：代码、逆向和方案由 AWS Quick 做；Copilot（`acp-copilot`，任务名 `webgal-figures`）只负责跑命令，每次给它短指令，只要它回报 EXIT 码或一行结果。Copilot 额度有限；用户不在时，它的批准请求会一直卡着。
- **AWS Quick 的设备沙箱限制**：不能用 subprocess、importlib、`types`、`__dict__`、pickle，不能读 ISO，打不开 zstd 压缩的 zip。所以编译、audit 和 http 服务要让 Copilot 跑；能在沙箱里做的只有 exec 方式的 `simtest.py`、`simrun.py`、`audit.py`。刚用 `file_write` 写的文件，紧接着在设备上 `open` 偶尔会报找不到，重试一次就好。
- 旧 AWS Quick 会话曾报告无头浏览器卡住。本轮在本地独立 Chromium 中完成定点验证。
- 两套流程共用同一批资源（背景、立绘、头像、BGM、语音），场景文件按前缀区分：`s####` 是连播版，`L_`/`D_`/`W_` 是原版流程，`audit.py` 也按这个前缀分开统计。
- 原版流程里一个标签的台词，可能在连播版里也出现，这是正常的：两套流程是并列的两种走法，互不引用。
- `0x1584a8` 的 goto（id 1066）指向数据区 `0x1e8690`，这是 563 个只有 `11 3b` 的跳板标签之一。连播版把它记为错误（`errors` 里唯一的一条）；原版流程按标签处理，可以正常跳转。
- 星期：`what_day_of_the_week` 返回"从 4/1 起的天数 % 7"，所以 4/1 是第 0 天。`mainroom_main` 在第 6 天进周计划，`weekly_date_set` 往回找第 0 天作为一周的开始，因此 0 = 星期一、6 = 星期日（与 2002 年日历一致：2002-04-01 是星期一，4/3 是星期三）。`D_room` 显示日期用 `{pmo}`、`{dy}`、`{wdn}`，这三个变量在 `D_next` 里更新。
