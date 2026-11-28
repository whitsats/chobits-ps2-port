# WebGAL 第三轮交接：控制流 / gosub / choose

**日期**　2026-11-22 深夜　　**工作区**　`D:\Code\Chobits`　　**范围**　WebGAL 4.6.6 静态包 `port/webgal/`

PS2 汉化、素材高清化、视频/音频/小游戏规范见 [`docs/HANDOFF.md`](HANDOFF.md) 与 `docs/*-porting-guide.md`；本文只覆盖 WebGAL 第三轮（控制流、gosub、choose）。

> **后续**：2026-11-23 上午的状态（立绘、头像、说话人修正、原版流程第 1–4 步、当前 md5、实测方法）见 [WebGAL 第四轮交接](HANDOFF-webgal-2026-11-23.md)；本文 §10 的 md5 与“恢复 `start.txt`”写法已过时。

## 0. 一句话现状

**编译与静态校验已完成**：命令长度表 100% 覆盖，2,170 个场景 / 12,979 行，`11 3c` 已编译为 **11 处 `callScene` + 3 处 `return`（0 退化）**，2 个 `choose`，两次全量编译 md5 完全一致，0 悬挂引用、0 缺图/缺音频。

**引擎端到端已通过（2026-11-22 夜追加）**：标题开始后先点 1–2 次结算初始 `changeBg/bgm/changeFigure` 演出，`_TextBox_` 即挂载；`s1431` 的 2 行 → `s1367` 7 行 → `return` → `s1443` 首行已逐句实测，`s0424` 的 ○/× 也都能渲染并走到 `s0426`/`s0937`。§6 的“文本框从未挂载”是上一轮误判，保留为排查记录。

**立绘问题（已修复）**：用户截图显示角色胸像以全高叠加、画面被多张巨脸占满；§9 是当时的记录，2026-11-23 已修复并实测，见 §10。

> 注意：`docs/webgal-port.md` 已于 2026-11-23 重写，§4 是当前的验证状态，旧构建的实测记录移到了该节末尾的“历史实测记录”。

## 1. 本轮完成

- 以 `scenario_get_param_value`（`0x14beb0`，a1=0）为权威重写命令长度表；旧 `visual.SUB_LEN` 里 `0x01–0x0F=22/20/16/14`、`0x3E=18` 都是错的，已修。
- 全量字节码线性解码一遍：`0x1032d4..0x1dffad`，12,979 行，0 解码错位、0 行落在块外。
- `flow.py` 改为 range/event 模型：每个 `story_change_table` 目标、每个 `00` 之后的块起点都作为场景 entry；`compile.py` 按字节码落点切场，不再按文本行猜边界。
- `11 3c <u16>` 编译为内联 `callScene:`；子块末尾 `00` 编译为 `return;`。
- 3 个子块全部编译成功，0 退化：`0x168110`（id119 生日，实际 **7 行**）、`0x1954d0`（id710 料理菜单，0 行）、`0x195720`（id712 食谱列表，39 行）。
- 2 个 `choose` 落地：`0x14f8be`（s0424）、`0x154580`（s0432，114 行后落到场景末尾）。
- `0x1a48ec` 的 3 路分派保留为跳转，未伪装成二元 `choose`；原因见 §4。
- 全量编译两次、产物 md5 逐字节一致；独立 audit 0 悬挂、0 缺资源。
- 关键场景已生成并核对：`s0424`、`s0425`、`s0426`、`s0432`、`s0501`、`s0503`、`s1367`、`s1431`、`s1442`、`s1443`、`s1453`、`s1454`、`s1763`、`s1764`。

## 2. 关键数字

### 2.1 `compile3.log`（全量编译报告）

| 项 | 实测值 |
| --- | --- |
| 场景 | 2,170（加 `start.txt` 共 2,171） |
| 台词行 | 12,979 |
| `decoded_lines` / `assigned_lines` | 12,979 / 12,979 |
| `missing_lines` | 0 |
| `decode_errors` | 0 |
| `decode_end` | `0x1dffad` |
| 跳转 | 1,777（1,766 goto + 11 gosub） |
| `gosub_scenes` / `gosub_calls_emitted` / `gosub_returns` | 3 / 11 / 3 |
| `gosub_degraded` | 0 |
| `choices_detected` / `choices_emitted` / `choices_skipped` | 5 / 2 / 3 |
| `three_way_jump` | 1 |
| `self_loops` / `goto_degraded` / `choice_degraded` | 0 / 0 / 0 |
| `block_ends` | 665 |
| `errors` | 1 条：`jump 0x1584a8 id 1066 targets data 0x1e8690` |

### 2.2 独立 audit（`local/tmp/audit.py`）

| 项 | 实测值 |
| --- | --- |
| 场景文件 | 2,171（含 `start.txt`） |
| 引用 | `changeScene` 2,164；`choose` 4 个目标；`callScene` 11 |
| 台词行 | 12,979 |
| 悬挂 `changeScene` / `callScene` / `choose` | 0 / 0 / 0 |
| 资源 | 背景 152、立绘 935、BGM 41、配音 477 |
| 缺资源 | 0 / 0 / 0 / 0 |
| `md5_scene` | `768180bbd3f4b02e7315a14bad90a2cb` |
| `md5_product` | `29a9e2a78e69b1b53e5a480311c424a4` |
| 产物字节 | 1,264,092,953 |

两次全量编译（`compile2.log` 与 `compile3.log`）的上述两个 md5 **完全一致**。`start.txt` 在引擎测试后已恢复为 `changeScene:s0001.txt;`，恢复后 audit 仍得到同一组 md5。

## 3. 地址级证据

| 主题 | 地址 / 行为 |
| --- | --- |
| `11 3c` 分派 | `0x14c750` 起 case 60；`0x14c76c` 与 60 比较；`0x14c778` `sh s1, scenario_subr_index`（`0x002e9d50`） |
| 压返回地址 | `0x14bdf8 sw s3`；`s3` 已越过 4 字节指令（含 u16 参数），即返回点是 `callScene` 的下一条指令 |
| 调用栈 | 栈 `0x00412910`；索引 `0x002e9d4c`；深度 16（`sltiu at, v0, 16`） |
| `00` 返回/结束 | `scenario_end_check` `0x14a3f0`：`*ptr == 0` 时弹栈；非 0 继续 |
| 目标表 | `story_change_table` `0x2caba0`，1,416 项 `u32` vaddr；`file = vaddr - 0xFFF80` |
| 长度权威 | `scenario_get_param_value` `0x14beb0`，a1=0；prologue `s0 += 2`，各 case 再加 payload |
| 字节码范围 | `0x1032d4..0x1dffad`；`0x1dffad..0x1e9900` 是指针/UI 数据表，不是字节码 |
| 线性 pass 跳过 | `0x153fb4` 起的二进制 dispatch table 是数据；`0x154580` diamond 由 gap scanner 找到，按 prompt 行 5517 / `0x153f5f` 挂到场景末尾 |
| `0x14f8be` | 按 prompt 行 5228 挂接，s0424 末尾 choose |
| 3 路子块 | `0x168110` 的 `00@0x1682b7`；`0x1954d0` 的 `00@0x19571e`；`0x195720` 的 `00@0x195f04` |

### 3.1 新长度表项

以 `scenario_get_param_value` 的 case 为准：

```text
0x1F / 0x21 / 0x22 / 0x32 / 0x33 : 2
0x14 .. 0x1B                    : 5
0x38                            : 5
0x37                            : 7
0x10 / 0x11 / 0x12 / 0x29 /
0x2D / 0x31 / 0x34 / 0x35       : 6
0x3A                            : 18
0x3E                            : 4 + u16(pos+2)
0x2A                            : {4,5,6,13,14,15} -> 11
                                  21 -> 9
                                  24 -> 5
                                  其余 -> 7
其余（含 0x00–0x0F）             : 4
```

旧的 `tools/port/visual.py` 中 `0x01–0x0F` 的 22/20/16/14 与 `0x3E=18` 已删除；现在 `0x3E`/`0x2A` 走动态长度，`scan_commands` 不再猜下一行文本。

## 4. 编译策略与退化项

### 4.1 gosub

| 子块 | 场景 | 行数 | 返回 |
| --- | --- | --- | --- |
| `0x168110` id119 生日短剧 | `s1367` | **7 行**（6747–6753，不是 4 行） | `return;` |
| `0x1954d0` id710 料理菜单 | `s1763` | 0 行 | `return;` |
| `0x195720` id712 食谱列表 | `s1764` | 39 行 | `return;` |

11 个调用点：`s1431`、`s1453`、`s1454`、`s1491`、`s1492`、`s1590`、`s1591`、`s1629`、`s1630`、`s1664`、`s1665`。全部生成 `callScene`；`gosub_degraded=0`。

生日调用链：

```text
s1431（2 行）
  -> callScene:s1367.txt
       s1367 7 行
       return
  -> changeScene:s1442.txt
       s1442 0 行 redirect
  -> s1443（1 行，「终于到了全国统考的日子…」）
```

即：返回点之后**没有更多 s1431 台词**，下一段内容是 `s1443`；引擎测试不要期待回到 s1431 再播两行。

`s1454`（12 行）在中间 call `s1764`，子块 39 行返回后继续播剩余 3 行；`s1763` 是 0 行子块，返回后直接继续 caller。

### 4.2 choose

| 场景 | prompt / 位置 | 目标 |
| --- | --- | --- |
| `s0424` | `0x14f8be`，1 行台词后 | ○ → `s0426`（2 行→s0940）；× → `s0425`（0 行 redirect→`s0937` 138 行→s0426） |
| `s0432` | `0x154580`，114 行后落到场景末尾 | ○ → `s0501`（0 行 redirect→`s1030` 2 行→s0503）；× → `s0503`（32 行） |

`0x154580` 的 choose 已自然落在 `s0432` 末尾并生效。测试时注意：`s0425`、`s0501` 是**空 redirect**，看到的第一个文本行来自 `s0937` / `s1030`，不是这两个文件本身。

### 4.3 3 路分派与 1 个数据区 goto

- `0x1a48ec` / `0x1a4920` / `0x1a4946` 是同一 prompt 行的 3 条分支。WebGAL 的 `choose` 只有二元「文本:目标 | 文本:目标」，不能忠实表达 3 路；当前保留为 `changeScene` 到第一条分支 target `0x1A4A10`，并在报告里计 1 个 `three_way_jump`。不要把它伪装成 2 个选项。
- `0x1584a8` id 1066 的目标是数据区 `0x1e8690`，不是有效场景。当前不发射，`goto_degraded=0`（未发射），`errors` 保留 1 条。它属于未解析/不可达项，不是静默跳过。
- 最后 242 条翻译行（地点/菜单标签）作为 tail 场景保留，以保 12,979 行覆盖率。

## 5. 文件与复跑

| 位置 | 用途 |
| --- | --- |
| `tools/port/flow.py` | 线性 decoder、权威 `command_length()`、`weekly_entries()`、`scan_choices()`、`Event/Range/Program`、`build_program()` |
| `tools/port/compile.py` | 事件流编译；`callScene` / `return` / `choose` / `changeScene`；报告 JSON |
| `tools/port/visual.py` | 修正后的 `SUB_LEN`；`0x3E`/`0x2A` 动态长度；`iter_gaps()` |
| `tools/port/scenario.py` | 旧 `load_lines`/`Line`/`Scene`，已不被 compile 使用 |
| `port/webgal/game/scene/` | 2,170 个 `s*.txt` + `start.txt`；`s1367`/`s1763`/`s1764` 含 `return;` |
| `local/tmp/audit.py` | 独立 refs/assets/sentences/md5 审计 |
| `local/tmp/compile1.log` / `compile2.log` / `compile3.log` | 编译报告；后两次 md5 一致 |
| `local/tmp/start.backup.txt` | 干净 `start.txt`（`changeScene:s0001.txt;`） |

命令：

```bash
# 全量编译（约 4–6 分钟；会重建场景文件）
python -B -m tools.port.compile

# 独立审计
python -B local/tmp/audit.py

# 引擎静态服务
python -B -m http.server 4321 --bind 127.0.0.1 --directory port/webgal
# http://127.0.0.1:4321/index.html
```

## 6. 引擎实测：上一轮排查记录（部分结论已过时）

> **2026-11-22 夜追加**：本节“文本框从未挂载”的结论已被推翻。控制组 `s0001` 在标题后点 2 次即可显示文本；生日 gosub 与 `s0424` ○/× 已在当前构建实测通过。本节保留为排查过程记录，最终状态以 §9 为准。

### 6.1 已经做到的

- `http://127.0.0.1:4321/index.html` 返回 200。
- 从标题进入游戏时，网络依次请求 `start.txt` → `s1431.txt`，并预加载 `s1367.txt`、`s1442.txt`（以及 bg065/chr016、bg120/bgm12/chr183、两段生日 vocal）。
- Redux GUI 状态：`showTitle=false`、`isEnterGame=true`、`showTextBox=true`；场景管理器 quick save 指向 `sceneName:"s1431.txt"`，`currentSentenceId` 从 4 变为 5，`sceneStack:[]`。

### 6.2 没有做到的（硬阻塞）

- 舞台文本框从未挂载：`_TextBox_` DOM 不存在；`m8` 的实时 props 是 `currentDialogKey:"initial"`、`isText:false`、`showText:""`、`showName:""`。
- quick save 的 `nowStageState` 同样是 `showText:""`、`showName:""`，`backlog` 为 0。
- 点 `#FullScreenClick` 的 React `onClick` 只让 `currentSentenceId` 4→5，仍然没有文本，也没有 backlog。
- 因此 **gosub 的“播完子块 7 行再返回”没有在引擎里看到**；`s1367`/`s1442` 的请求只是**预加载**，不能当作播放证据。`s0424` ○/× 也没有在当前构建里点过。

### 6.3 复现时容易踩的坑

1. **窗口/视口**：用 1280×720；`preview_resize` 后标题才是横排。默认的 777×777 会变成竖排，菜单和命中位置全变。
2. **片头遮罩**：标题的 `_openingLoop_main` 会拦截点击；它的 `onClick` 第一次是取消静音、第二次才是跳过。可直接把 video 的 `playbackRate` 设 16，或直接调用其 React props 的 `onClick` 两次。
3. **“开始游戏”不是可见文本层**：可见的 `开始游戏` span 可能只是装饰/重播层；真正的开始按钮是 `css-u5nuln`（横排 1280×720 时约 `(55,82)`），其 `onClick` 源码是 `()=>{BNe(),f()}`。`BNe` 才会加载 `start.txt` 并调用 `Ua()`。
4. **`title__enter-game-target` 不是开始按钮**：它的 `onClick` 只设置 `isEnterGame`，不启动场景；不要用它判断“游戏已开始”。
5. **`showStarter:true` 是红鲱鱼**：`showStarter` 在 bundle 里只出现在默认 state，没有读取点；不要围绕它排查。
6. **Redux store 取法**：`.App` 的 React fiber 向上 3 层是 Provider，`memoizedProps.store` 即 Redux store；GUI/saveData 都从这里读。
7. **推进**：`#FullScreenClick` 有 React `onClick`，可直接调用；但当前它只改 `currentSentenceId`，不改 `showText`。

### 6.4 下一步诊断（按顺序）

1. **控制组**：把 `start.txt` 临时指回 `s0001`，用同一个 `BNe` 开始，观察首句是否显示。
   - 若 `s0001` 也不显示：问题在当前构建的启动/舞台性能链，不在 s1431/gosub。
   - 若 `s0001` 显示：问题集中在 s1431 的 callScene/场景状态或子块。
2. **最小语法场景**：新建临时 `s9999.txt`，只放：
   ```text
   旁白测试;
   本须和秀树:冒号测试;
   本须和秀树「引号测试」;
   changeScene:s0001.txt;
   ```
   逐个推进并读 `showText`。确认当前引擎实际接受哪一种台词格式。
3. **读解析结果**：`R.sceneManager.sceneData.currentScene.sentenceList` 不在 window 上；可临时在 `port/webgal/index.html` 注入一个小调试钩子（或通过 React fiber/闭包）把 `sentenceList` 的 `command/content` 打出来。重点确认 s1431 的第 4/5 项到底是 `say` 还是命令。
4. **再点一次**：当前 `currentSentenceId` 可能指向“下一条待执行”，而不是“已执行的 say”；在 `s1431` 上连续调用 `#FullScreenClick` 的 `onClick`，每次读 `currentDialogKey/showText`，确认是否只是差一次推进。
5. 若确认是台词格式问题：改 `compile.py` 的输出（`Name「text」;` → `Name:text;`，或纯旁白），全量重编译两次、重算 md5、重跑 audit；这会波及全部 12,979 行，改动前先记录旧 md5。

### 6.5 验证通过的标准（下一轮）

- 生日 gosub：从 `s1431` 开始，看到 2 行 caller + **7 行**子块（6747–6753），然后进入 `s1443`，且中途不停住、不重头播。
- `s0424`：○ → `s0426` 首行“今天是圣诞节…”，× → `s0425` → `s0937` 首行“柚姬？柚姬！？”；两条都不报错。
- `s0432`：114 行后 choose 出现，○ → `s1030` 首行“知道这里是什么吗？”，× → `s0503` 首行“这里是窗户。”。
- 每次测试后恢复 `start.txt`，并重算 `md5_scene`/`md5_product`。

## 7. 文档状态

- **本文**是 WebGAL 第三轮的权威交接。
- `docs/webgal-port.md`：2026-11-23 已重写顶部状态、§1–§3、§3.5 立绘、§3.6、§3.8/§3.9 的旧结论、§4、§5，并新增 §3.12（部件表合成）；保留的排查过程都标了“历史”或“已作废”。
- `docs/HANDOFF.md`：总项目交接。2026-11-23 已更新顶部状态、§2 WebGAL 行、§3 `port/webgal/` 行与 §7；§6.6、§6.7 保留为历史记录并加了过时说明。
- `docs/HANDOFF.md` §6.6/§6.7 的场景数与立绘合成方式来自旧构建，不能直接引用（已在原处注明）。

## 8. 交接注意

- 本工作区**不是 git 仓库**，没有历史可 diff；不要依赖 `git status`。
- `start.txt` 交接时必须是 `;; entry` + `changeScene:s0001.txt;`；`local/tmp/start.backup.txt` 是同一内容。引擎测试临时改它后必须恢复并重算 md5。
- 全量编译会删除/重建 `port/webgal/game/scene/*.txt`（保留 `start.txt`）；不要在里面手工改场景。
- 引擎静态服务交接时已启动（PID **22836**，`http://127.0.0.1:4321/index.html` 返回 200）；若进程已停，按 §5 的命令重启。不要用 `pkill -f` 之类按名字杀进程，按记录的 PID 或端口确认后再停。
- `compile.py` 的 `bg_files_written=0`、`figure_variants=0` 是命中已有文件/缓存，不是缺资源；以 audit 的 `missing` 全 0 为准。
- 生日子块实际是 **7 行**，需求文字里的“4 行”与产物不符；以 `s1367` 的 7 行为准，不要为了凑 4 行删台词。

## 9. 追加（2026-11-22 夜）：文本框已通；立绘叠加视觉 bug（未修）

### 9.1 先修正 §6 的过时结论

- 控制组 `s0001`：标题 `BNe` 开始后，第 1 次点 `#FullScreenClick` 从 `currentSentenceId=2` 到 4，第 2 次到 5，`_TextBox_` 挂载，首句“本须和秀树「东京啊……果然是大都市啊……」”出现；之后每点一次推进一句。此前“文本框不挂载”只是**没有点够初始演出结算**，不是 `compile.py` 的台词格式问题，也不是 `start.txt` 结构问题。
- 生日 gosub：`s1431` 2 行 → `callScene:s1367`（backlog 记录 7 行 6747–6753：７月２８日… / 清水老师，祝您… / 祝老师生日快乐一！ / 谢谢大家啦… / 噢！ / 我就精神饱满地来点名喽一。 / 就只有这个吗…）→ `sceneStack` 1→0，`return` → `s1442`（0 行）→ `s1443` 首行“终于到了全国统考的日子…”。全程 `_TextBox_` 存在。
- `s0424`：1 行“唧「唧…我…」”后 `#chooseContainer` 渲染 `○（确认）` / `×（取消）`；○ 后载入 `s0426` 首行“今天是圣诞节…”，× 后载入 `s0937` 首行“国分寺稔「柚姬？柚姬！？」”。注意快速存档的 `sceneName` 会显示为选项文本（`○（确认）`/`×（取消）`），这是引擎把选项文本作为场景显示名，**不是**载入了同名文件；实际请求的是 `s0426.txt`/`s0937.txt`。
- 结论：**不要再用“文本框未挂载”作为阻塞项**；下一轮直接从立绘问题开始。

### 9.2 截图现象与定位

用户截图（2026-11-22 夜）里，画面被多张巨大的角色脸/胸像叠满，底部还有一条只露出眼睛的横条；台词是“丝茉茉「……」”。同一句在产物中出现三处：

| 场景 | 行 | 上下文 |
| --- | --- | --- |
| `s0027` | 73 | `changeBg:bg116` → `changeFigure:chr253_f03` → 丝茉茉「……」 |
| `s0655` | 1145 | `changeBg:bg011` → `changeFigure:chr253_f05` → 丝茉茉「……」 |
| `s0937` | 9 | `changeBg:bg046` → `changeFigure:chr253_f00`（此前 `chr266_f00` 仍在场）→ 丝茉茉「……」 |

从截图里蓝发护士帽角色（`chr266_f00`）与粉帽/丝茉茉（`chr253_f00`）同时出现、背景暗色看，**最像 `s0937` 第 9 行**；但因没有读用户当时的存档，交接时应在引擎里回放 `s0937`/`s0027`/`s0655` 三处确认，不能只凭截图断言。

### 9.3 已确认的代码/素材证据（未修）

1. **旧立绘不撤场**：`tools/port/compile.py` 的 `figure_command()` 给每个角色生成 `-id=c{index:03d}`；`write_scene()` 只在场景开头发一次 `changeFigure:none;`。WebGAL 按 `-id` 管理立绘，换一个角色就是新增一个 id，上一张不会自动消失。`s0937` 里 `chr266`（id `c266`）之后 `chr253`（id `c253`）都在场；后续还会加入 `chr100`、`chr167`、`chr092`、`chr105`、`chr110` 等，越播越多。截图的多张巨脸与此一致。
2. **最多两席的假设不成立**：`scene_cast()` 按台词数给 left/right 两席，`slots` 只记录每席当前角色；但引擎侧没有“同席替换”，所以“只上两个”只是编译器的意图，不是实际舞台状态。
3. **胸像按 1080 全高显示**：`compile.py` 的 `FIGURE_HEIGHT=1080`，素材是 920–1635×1080 的胸像；WebGAL 舞台 1920×1080，单张就占满整个高度，所以即使只有一张也显得“巨脸”。原版 640×480 的构图/缩放没有复现。
4. **素材底部条带**：抽查 `port/webgal/game/figure/chr253_f00.png`、`chr167_f00.png`，图片底部带有一条不属于主体的眼睛/脸部横条（来自源 sheet 的换脸/嘴部件带）；`tools/port/characters.py::_finish()` 只在检测到 `band_top` 时裁掉，若 `body` 包围盒已覆盖条带就不会裁。截图底部左侧那排眼睛与这个条带高度吻合；是否就是同一层仍需在 `s0937` 实机确认。

### 9.4 建议的修复顺序（本轮未实施）

1. 先改 `figure_command()` 的 id 策略：同席用稳定 id（如 `-id=left`/`-id=right`），或在换人前 `changeFigure:none;`；只在确认原版确实同屏双人时保留两席。
2. 再校 `FIGURE_HEIGHT`/位置：按原版 640×480 的胸像占比缩到约 600–720px 高，避免单张胸像占满 1080。
3. 最后修 `characters.py::_finish()` 的底部条带：对 `band_top`/主体包围盒双重裁剪，重生成受影响的 figure 资源。
4. 回归 `s0937`（`丝茉茉「……」`）、`s0027`、`s0655`，确认不再叠脸/露条带；再跑生日 gosub 与 `s0424` ○/× 防回归。
5. 改完必须全量编译两次、重算 md5、重跑 audit；本轮**没有**做这些，也没有改代码/素材。

### 9.5 本轮产物状态

- `compile4` 实际完成，报告数字与 `compile3` 一致（2,170 场景 / 12,979 行 / 0 missing / 0 gosub_degraded / 2 choose）；`start.txt` 已回到 `;; entry` + `changeScene:s0001.txt;`。
- 本轮**没有**重算 md5、没有重跑 audit；§2 的 md5 仍是前两次干净构建的值，不要把它当成 `compile4` 的校验结果。
- 引擎服务仍按 §5 启动；立绘叠加问题未修，不要把它标成已解决。

## 10. 追加（2026-11-23 凌晨）：立绘问题已修复

> 本节取代 §9.3/§9.4 的结论。§9 记录的三个现象（多张巨脸叠加、底部条带、"头像乱拼"）**都已修复，并在引擎里实测通过**。

### 10.1 根因（比 §9 更深一层）

1. **换脸合成整个方向错了。** 旧的 `tools/port/characters.py` 用图像启发式去猜脸洞和表情格，没检出时还会 `attach_portrait()`，按发色从 `A000_A004` 里挑别人的头贴上去（丝茉茉被贴成棕发头，琴子每个表情换一个人）。另外，旧代码按 `face % 8` 把 `11 2b`（`face_ef_no`）当成“换表情”，这是误读：眨眼和口型帧都在 `upchr_data` 的部件表里，表情差分是不同的 sprite 编号，`11 2b` 很可能是**特效叠加**（汗滴、红晕等，<19 查 `0x002cc610`）。最后这一点是推断，尚未用实机截图确认。
2. **原版只有一个角色对象。** `11 2d` 只写 `scenario_chara`（`0x002e9d40`）这一个变量，所以原版同一时间只显示一人，不存在左右两席。旧代码给每个角色一个 `-id=c###`，WebGAL 只在 key 相同时才替换（`addFigure` 里 `findIndex(key)` 后 `removeStageObjectByKey`），于是越叠越多。
3. **`11 2d` 低半 `0xFFFF` 是撤场。** 全剧本共 19 处，旧扫描直接忽略，导致应该消失的立绘一直留在场上。
4. **尺寸。** `addFigure` 按 `min(stageW/w, stageH/h)` 缩放，单改 `FIGURE_HEIGHT` 没用。原版身体部件的底边都对齐在第 240 行（场坐标），也就是原版胸像本来就占满全高，问题出在构图位置没还原。

### 10.2 修法：直接还原原版合成器

新模块 `tools/port/upchr.py`，替代 `characters.py`（旧文件保留但不再被 `compile.py` 引用）：

- 从 ELF 的 `upchr_data`（`0x002dd5c0`，283×20B）读每个 sprite 的部件表，供 `up_chr_image_rewite`（`0x00159a10`）使用。每条 20B：`tex0(8B) w h dx dy sx sy`，4 字节对齐，有时带填充，所以按 `xx xx 06/05 00 00 20` 签名扫描，列表在下一个 sprite 的指针处结束。第一条是身体，其余按 `(dy, h)` 分层：上层是眼睛条（眨眼/视线帧），下层是嘴条（闭→半开→全开）。
- 坐标是 640×240 场坐标。每个 sprite 直接渲染到 **1440×1080** 画布的原版位置，WebGAL 以 1:1 居中放到 1920×1080 舞台的 4:3 区域，原版构图和大小完全还原，脚本里不需要任何位置/缩放参数。
- HD 缩放：`fx = factor`，`fy = 2*factor`（取自 `image_hd_map.json`）。
- **接缝处理**：大多数脸洞是精确矩形，Real-ESRGAN 在矩形边上留下约 1 个源像素的暗色半透明晕边，直接贴会出现方框。处理分两步：一是只在需要的地方贴部件（在原版低清 `local/assets/png` 上算"身体有洞 ∪ 部件与身体确有差异"，外扩 2px 后放大成蒙版）；二是对矩形四边在 ±1.2 源像素的带内做线性插值（两侧都不透明才处理，不改轮廓）。羽化 / 边缘外推都试过，会把发丝拉出条纹，已放弃。
- **眨眼 / 口型**：眼睛条里墨迹最少、且不到基准 60% 的那一帧作为闭眼帧；51/251/253/256/264 的眼睛条只是视线变化，不生成闭眼帧。嘴条 ≥3 帧时生成半开/全开。脚本输出 WebGAL 的 `-eyesOpen/-eyesClose/-mouthClose/-mouthHalfOpen/-mouthOpen -animationFlag=on`（引擎 `swapFigureTexture` 整张换贴图，所以每帧都是整张 1440×1080）。只有带 `-vocal` 的台词才会动嘴和眨眼，这是引擎行为。
- 产物：`chr###.png` + `chr###_blink.png` / `_mouth_half.png` / `_mouth_open.png`；旧的 `chr###_fNN.png` 构建时自动删除；帧选择缓存在 `local/port/figcache/`，带 `RENDER_VERSION`（当前为 3），改了 `render()` 就把它加 1，下次构建会强制重画。

其他改动：

- `tools/port/compile.py`：删掉 `scene_cast` / 双席位 / `FACE_VARIANTS` / `FIGURE_HEIGHT`，改用默认中心位（key `fig-center`，口型同步的默认目标就是它）。每个场景在第一句台词前都会声明当前立绘（或 `none`），不管从跳转、choose、return 还是读档进入都正确；`callScene` 之后也会重新声明一次。figure 在场景之前生成。报告字段换成 `figure_sprites/frames_written/frames_cached/blink/lipsync/missing/stale_removed/unresolved` 和 `char_hides`。
- `tools/port/visual.py`：`scan_characters()` 识别 `0xFFFF` 撤场（`HIDE_SPRITE`），`attach_characters()` 遇到后把 sprite 置空。
- `local/tmp/audit.py`：`-eyes*`/`-mouth*` 参数引用的图片也计入缺失检查。
- 备份：`local/tmp/backup-2026-11-23/` 里有 `compile.py`、`characters.py`、`elf.py`、`audit.py`、两份交接文档和 `start.backup.txt`。**`visual.py` 没有备份**，它只多了上面那一处撤场逻辑。
- 调试用：ELF 已导出到 `local/tmp/elf/SLPM_652.55`（3,318,972 B，`file = vaddr - 0xFFF80`）。

### 10.3 验证结果（全部实测）

| 项 | 结果 |
| --- | --- |
| 语法 | `py_compile` 通过 |
| 全量编译 ×2 | `local/tmp/compile5.log`（重画 800 帧）与 `compile6.log`（全部命中缓存）：2,170 场景 / 12,979 行 / 0 missing / 0 decode_errors / 11 callScene + 3 return / 2 choose / 1 three_way / 0 degraded；`char_changes` 1,784、`char_hides` 19；`figure_sprites` 265、frames 800、blink 59、lipsync 238、`figure_missing` [] 、`figure_unresolved` 0；`errors` 仍只有那 1 条数据区 goto |
| audit | 2,171 场景文件；悬挂 0/0/0；资源 背景 152 / 立绘 **800** / BGM 41 / 配音 477，缺失全 0 |
| md5 | `md5_scene` **`3755f4d0de28c5564acbc6c9869e1a3a`**；`md5_product` **`39dee411313da4741cd5d1375d2717ba`**（945,457,507 B）。`start.txt` 恢复后重算得到同一组值 |
| 全部立绘目检 | 265 个 sprite 的 base 帧都已人工逐张看过（`local/tmp/figcheck/all_1..3.png`）：脸都是本人的，无条带、无肤色方块。59/60 是倒置的模糊特写，75–78 是泛白特写，看起来都是原版特效图（数据如此），未改动 |
| `s0937` | 国分寺稔→丝茉茉→琴子，逐句**只有一人在场、依次替换**，构图与原版 PS2 截图一致（`local/tmp/figcheck/engine_s0937_kotoko.png`） |
| 生日 gosub | `s1431` 2 行 → `s1367` 7 行（7月28日… / 清水老师，祝您… / 祝老师生日快乐一！ / 谢谢大家啦… / 噢！ / 我就精神饱满地来点名喽一。 / 就只有这个吗…）→ `s1443`「终于到了全国统考的日子…」✅ |
| `s0424` | ○ → `s0426`「今天是圣诞节…」✅（`engine_s0426_chii.png`）；× → `s0425` → `s0937`「柚姬？柚姬！？」✅ |

测试注意：
- 浏览器会对 `game/scene/*.txt` 做 HTTP 缓存，临时改 `start.txt` 后要先 `fetch(url, {cache:'reload'})` 再刷新页面，否则加载的还是旧场景。
- 有换背景的句子过渡较慢，自动推进时每次点击间隔 ≥2.2 s，否则会显得文本"卡住"。
- `s0027` / `s0655` 只做了生成脚本层面的核对（单槽替换，逻辑同上），没有逐句在引擎里点过去。

### 10.4 仍未完成（按建议优先级）

1. ~~**对话框小头像**~~：2026-11-23 已完成，见 §10.6。
2. **`11 2b` 特效叠加**：已确认叠在对话框头像上（`face_ef_on` → `obj_autoanm_on(22, ad_g_09_n)`），贴图集（TBP `0x2C7C` PSMT4 256×256）还没拿到，详见 `docs/webgal-port.md` §3.6.1；需要在特效显示时存档再解显存。
3. **立绘渐入渐出 / 位置动画**：`11 2d` 高半 `0x144–0x14f` 是 `0x002ded20` 定义表的 id，很可能对应入场方式，目前忽略。
4. **BGM 仍是占位合成**（见 `game/bgm/PLACEHOLDER.md`），需要录制或写 `Sequ` 渲染器。
5. **影片插入**、**3 路分派**（`0x1a48ec`，WebGAL `choose` 只有二元）、**两个小游戏**的 WebGAL 复刻（规范见 `docs/minigame-*.md`）都还没做。
6. ~~`docs/webgal-port.md` 与 `docs/HANDOFF.md` 里 WebGAL 部分的旧结论仍待重写。~~ 2026-11-23 已完成（见 §7）。另外，`s0027`、`s0655` 两处原叠脸场景只做了静态核对，建议在引擎里逐句补测。

### 10.6 追加：对话框小头像（2026-11-23 上午）

- 顶层操作码 `10 <角色> <表情> <标志>` 就是头像命令；头像号查 `0x002cc7e0`（21 个角色 × 28 个表情），对应 `A000/A004` 的 137 张头像。细节见 `docs/webgal-port.md` §3.13。
- 改动：新增 `tools/port/portrait.py`；`flow.py` 的 `Decoded` 增加 `faces`；`scenario.Line` 增加 `portrait`；`compile.py` 输出 `miniAvatar`；`audit.py` 识别 `miniAvatar`（引用计数、缺失检查，不计入台词数）。`flow.py`/`scenario.py` 改前没备份，改后的副本在 `local/tmp/backup-2026-11-23/after-portrait-edit/`，改动只有上面那几行。
- 验证：`compile7.log`、`compile8.log` 一致，10,346 条命令 / 0 无法解析 / 12,157 行带头像 / 130 张；audit 悬挂 0、缺失 0，台词数仍是 12,979，立绘目录 930 个文件（800 帧 + 130 头像）。新 md5：`md5_scene` **`325401649c071f4470b9c394c3962eee`**，`md5_product` **`d44d0a925ef6a1320169b8becc842f5f`**（985,158,918 B），`start.txt` 恢复后重算一致。引擎里 `s0937` 头像随说话人切换。
- 附带发现：约 91 处台词说话人标签与原盘 `flag` 不符（`local/tmp/speaker-label-check.tsv`）。**已修正 85 行**（`flag` = 说话人/名牌，`chara` = 头像；只改 `data/translation_pc.jsonl`，记录在 `local/tmp/speaker-fix-log.tsv`，备份 `local/tmp/backup-2026-11-23/translation_pc.before-speaker-fix.jsonl`）。剩 8 行 `flag 22` 待人工判断（`local/tmp/speaker-label-review.tsv`）。修正后 `compile9/10.log` 一致、audit 悬挂 0、缺失 0，有名牌行 10,275 → 10,273（4 行物品名改旁白、1 行旁白改唧）；新 md5：`md5_scene` **`db1c6a2252af8a818b35457c151721f3`**，`md5_product` **`317deb14b163a0d53fdea5e6792e0990`**。`s0424` 现为「本须和秀树「唧…我…」」后接 ○/× 选项。
- 静态服务：本轮由 PID **31564** 重启（3224 已不在运行）。

### 10.7 追加：周计划 / 日常系统已逆向（尚未移植）

原版是按标签调用剧本的日常模拟（周排程 → 每日活动剧本、外出地图按日期选剧本、特殊日期剧本），**当前 WebGAL 版按文件顺序连播全部剧本，并不是原版的游戏流程**。分析、数据表和分阶段移植方案见 `docs/weekly-system.md`。另：gp 的正确值是 `0x2F05F0`，此前推算的 `0x2F05EC` 会让 gp 相对变量错 4 字节（已修正 `portrait.py` 与 `webgal-port.md` 里 `face_chara`/`face_no` 的说明）。

### 10.5 交接状态

- `start.txt` 已恢复为 `;; entry` + `changeScene:s0001.txt;`（CRLF，与编译输出逐字节一致）。
- 静态服务在 4321 端口，本轮由 PID **3224** 启动；之前交接里的 22836 已不在运行。
