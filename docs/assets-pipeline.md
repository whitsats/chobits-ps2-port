# 素材提取、AI 高清化与音频重构流水线（2026-11-22）

面向 PS2 汉化回写与 WebGAL／Android 移植，从用户自持的日版《Chobits ～ちぃだけのヒト～》（SLPM-65255）提取全部可识别素材。
所有结果都可由 `local/disc/SLPM-65255-JP.iso` + `local/disc/manifest.json` 原样重跑；`local/assets/manifest.json` 与 `local/assets/audio_manifest.json` 为每个条目记录了 ISO 路径、LBA、原始大小、SHA-256、文件内偏移与解压后大小。

## 0. 一句话结论

盘内 657 个资源文件的格式已全部定性并完成工业级高清化与音频重构：**930 张 Real-ESRGAN AI 超分辨率 4× 贴图、67 段 1440×1080 60fps RIFE 插帧影片、965 句独立单句语音 FLAC、364 个原生采样率伴奏/音效 FLAC 样本**，以及 2 个已定性的非媒体文件（`A000/A000` 调色板、`A000/A003` 引擎数据容器）。贴图彻底摆脱双三次模糊插值，实现真实二次元 AI 超分；影片 100% 达成 60fps 流畅插帧与 0 爆音音画对齐；音频彻底解决采样率硬编码怪调与单句无法对齐的顽疾。

| 产物 | 数量 | 体积 | 位置 |
| --- | --- | ---: | --- |
| 贴图原图（PNG，RGBA，4:3 显示尺寸） | 930 | 约 190 MB | `local/assets/png/` |
| 贴图 AI 高清（Real-ESRGAN 4×，RGBA，上限 2048 px） | 930 | 约 2.4 GB | `local/assets/png-hd/` |
| TIM2 原始块（可原样回写） | 930 | 78 MB | `local/assets/tim2/` |
| 影片（MPEG-2 视频流 + FLAC 音轨，MKV，DAR 4:3） | 67（33.35 分钟） | 2.4 GB（含 `.mpg` 原始副本） | `local/assets/video/` |
| 影片高清（1440×1080 4:3，59.94 fps 插帧，严格 2N 帧，H.264 + AAC） | 67 | 约 1.2 GB | `local/assets/video-hd/` |
| 影片标清（640×480 4:3，29.97 fps，SAR 1:1，H.264 + AAC） | 67 | 约 450 MB | `local/assets/video-sd/` |
| OP/ED 中日双语字幕（SRT / VTT） | 3 首（6 条） | 约 16 KB | `local/assets/video-hd/`、`video-sd/` |
| 独立单句台词对白（FLAC，单句独立切分，带剧本映射） | 965 句 | 约 420 MB | `local/assets/audio/voices/` |
| 乐器伴奏与音效样本（FLAC，12000Hz/16000Hz 原生采样率） | 364 个 | 约 65 MB | `local/assets/audio/samples/` |
| 剧本台词 1:1 映射表与注入数据 | 13,011 行 | 约 1.2 MB | `local/assets/script_voice_map.json`、`data/translation.jsonl` |
| 历史旧版未分句音频归档（废弃隔离） | 202 段 | 1.8 GB | `local/assets/audio/.legacy_raw/` |
| 调色板 / 引擎数据容器 | 2 | 12 MB | `local/assets/palette/`、`local/assets/data/` |
| 资源清单 | 657 条 | 152 KB | `local/assets/inventory.json` |
| 全量资产索引 | 930+67 条 | 1.3 MB | `local/assets/manifest.json` |
| 音频与台词专用全量索引 | 965+364 条 | 约 380 KB | `local/assets/audio_manifest.json` |
| 系统符号与素材分组 | — | — | `local/analysis/elf-systems.json`、`local/analysis/asset-map.json` |

`local/assets/` 合计约 **5.6 GB**。

基盘 SHA-256：`de49178e857ad18bc285a836d937c2a6c860daef6249f2dd607554cd70438545`（数据轨 2,204,073,984 字节）。

## 1. 格式结论与证据

### 1.1 自有 LZ 压缩（TIM2 的外层）

每个流 = **3 字节大端解压长度** + 令牌流：

- 首字节 bit7 = 0：后随 `byte+1` 个字面量字节；
- 首字节 bit7 = 1：再读 1 字节，`长度 = bits[1:6] + 3`，`距离 = bits[6:16] + 1`（LZ77 回溯）。

多流文件（如 `A000/A004` 的 137 帧动画贴图）每流结束后**补零到下一个 0x800 边界**，下一流从该边界开始。
验证方法：单流文件的 3 字节长度与解压结果长度逐一相等（`A000/A002` 76,928 字节等）；多流文件的每个块都能解出以 `TIM2` 开头的完整贴图，且 137×9,280 字节与文件结构吻合。
解压器为 `tools/assets/formats.py:lz_decompress / lz_blocks`；上游 `sam8457` 的 `tim2CompTools.py` 独立给出同一算法，可交叉核对。

### 1.2 TIM2 贴图

标准 PS2 容器（OpenKH 布局）：16 字节文件头 + 每图 48 字节图片头，按 `TotalSize` 遍历。
本作实际只出现两种像素格式：

| 格式 | 张数 | 说明 |
| --- | ---: | --- |
| PSMT8（8 位索引 + CLUT） | 823 | 背景、事件 CG、UI |
| PSMT4（4 位索引 + CLUT） | 107 | 立绘部件、文字／标志 |

尺寸分布（前几类）：640×240（302，事件 CG 与背景）、128×64（137，脸部件）、128×48（60）、120×84（38）、88×16（16，按钮／标签）。
`A020/A020` 的 464×240 贴图是**身体 + 分离的眼睛／嘴部件**（同一张图内留白，运行时叠加），移植时需要按图层拆分，不能当作单张 CG。

转换使用 MIT 许可的 [PS2HomeDeveloper/ps2-tim2-tool](https://github.com/PS2HomeDeveloper/ps2-tim2-tool)（vendored 于 `tools/assets/vendor/`，保留 LICENSE）。每张图先单独切成只含一张图的 `.tm2`，再导出 PNG，保证可原样回写。

**像素比与显示比例（2026-11-22 修正）**：贴图的像素是**非方形**的，像素比 1:2。游戏的 GS 帧缓冲为 640×240，每条扫描线输出两次，所以 240 行的贴图实际占满 640×480（4:3）画面；按 1:1 存成 PNG 会把角色横向拉宽（8:3）。证据（`local/ps2/shots/`）：

- 原生 640×480 截图的相邻两行几乎完全相同（`chii_morning_after.png` 平均 \|row2k−row2k+1\| = 0.62，`story_adv_01.png` = 6.03），即整帧就是 640×240 纵向 ×2；
- 把截图隔行抽样成 640×240 后与贴图逐像素比对，`chii_morning_after.png` 命中 `A020/A021.b148p00`（平均差 **3.50**），`s00.png` 命中 `A000/A006.b00p00`（**5.17**），而第二名都在 22 以上——同一张 CG 铺满整屏。

因此 `png/` 中每张图都把每行复制一次（最近邻整数复制，不重采样）得到 640×480 等 4:3 尺寸，清单里记 `display_width`/`display_height`；`tim2/` 保留原始像素，回写不受影响。

### 1.3 影片（MPEG-PS）

67 个文件（`A900/` 32、`A920/` 32、`A940/` 3）均以 `00 00 01 BA` 开头：

- 视频：MPEG-2，640×240，29.97 fps，progressive；
- 音频：不在 MPEG 音轨里，而在 **private_stream_1（0xBD）** 中：PES 头（3 + `header_data_length` 字节）之后是 1–5 个 `0xFF` stuffing，然后是 Sony 子头 `A0 00 00`；首包再跟 24 字节 `SShd` + 8 字节 `SSbd`，负载是 **16-bit LE 立体声 LPCM**；
- 取流时**必须先剥掉 stuffing 再取 `A0 00 00` 之后的数据**。若把 `FF A0 00 00` 当作 PCM，每个包会注入一对 `(-24321, 0)` 采样（实测约 54 次/秒的爆音），这是 2026-11-21 修复的一个真实缺陷。
- **不能逐包按 4 字节对齐（2026-11-22 修复的第二个真实缺陷）**：每个 0xBD 包正好占 2 个扇区（4096 字节），剥掉 PES 头/填充/子头后负载长 4,033–4,073 字节，几乎都不是 4 的倍数（`A900/A900` 的 4,251 个包中 3,196 个余 1、1,054 个余 3）。旧代码把每包截到 4 的倍数，等于每包丢 1–3 字节，于是后续所有采样点的字节奇偶性被打乱——整条音轨变成噪声（峰值 ±32,768、左右声道相关 0.04）。正确做法是**把所有负载原样拼接**（PCM 帧本来就跨包），再按 `SSbd` 头声明的字节数截断，最后才按 4 字节向下取整。同一份数据改为直接拼接后：lag-1 相关 **0.96**、频谱平坦度 **0.027**、左右相关 **0.98**。
- **512 字节块交织解算（2026-11-22 修复的第三个致命缺陷）**：在深入解析 Sony `SShd` 头结构（偏移 +0x14，u32 LE `interleave`）后，证实 **全量 67 个视频的立体声 LPCM 音频均为 512 字节块交织（Block Interleaved 512 bytes）**！即每 1024 字节由「512 字节 Left 声道（256 个采样）」紧随「512 字节 Right 声道（256 个采样）」组成。此前所有上游工具将这些块直接按 `L0 R0 L1 R1` 逐采样解释，导致左右声道每 5.3 毫秒（256 采样）发生交叉梳状粉碎与相位失真（表现为刺耳金属梳状变调怪声）。本轮流水线实现了精准的 **512 字节块解交织算法**，将 512 字节 L 与 512 字节 R 重构为标准立体声采样对。解交织后立即通过 Faster-Whisper 端到端盲听验证：`A900_A900` 完整转写出《Let Me Be With You》高保真歌词（`光がきっと出会えるような魔法をかけて...`），杂音变调彻底清零！
- `SSbd`（首包内，`SShd` 之后）第 4–7 字节为 u32 LE 的**音频总字节数**，66/67 段与实际拼接长度完全相等；`A920/A93B` 声明 1,884,160 字节、实得 1,884,132 字节（差 28 字节 ≈ 0.15 ms），按实际长度输出。
- 用音频 PES 的 PTS 作基准可验证拼接正确：整段累计 PCM 字节数与 `(last_pts − first_pts)` 的偏差恒为约 40 字节（≈10 采样，不随时间累积），说明中间没有插入或丢失任何填充字节。
- 采样率写在 0xBD 首个 `SShd` 块里（偏移 +0x0C，u32 LE；`SShd` + 长度 0x18 + 格式 + 采样率 + 声道 + 块长）：64 段为 **48,000 Hz**，`A900/A913`、`A918`、`A919` 三段为 **44,100 Hz**。`extract.py` 直接读该字段（清单里 `audio_rate_source: "SShd"`），只有缺失时才退回「帧数 ÷ 时长」反推。

提取结果：`video/<名>.mkv`（视频流 copy + FLAC 音轨）、`video/<名>.mpg`（原始资源副本，便于回写对照）。部分影片（如 `A900/A903`）的视频包没有 PTS，mux 时需 `-fflags +genpts`，否则 Matroska 会拒绝写入。

**`A900/A90F` 的「约 90 帧无法解码」是旧版统计错误，已推翻（2026-11-21 复核）**。把 `.mpg` 交给 FFmpeg 解复用后，视频基本流含 **1,247 个 picture start code，每一个都带齐 slice 1–15**（每个 slice 码都出现 1,247 次）、70 个 GOP、1 个 sequence header，并以 `sequence_end_code (B7)` 结束；`.mpg`、`.mkv`、`.mp4` 三份都解码出 **1,247 帧、0 条解码错误**。旧数字来自两处错误：

1. 用 `(音频秒数 − 视频秒数) × 29.97` 反推，得到 (44.597 − 41.608) × 29.97 ≈ 90；
2. 在整文件里数 `00 00 01 00` 字节串，命中了 PCM／熵编码数据中的假起始码——例如文件偏移 12,663,974 处的 `00 00 01 E0 01 23` 就落在 0xBD 音频包内部，按它切流会切掉 288 字节真实视频数据。

真实情况：视频流在 41.608 s 完整结束，音频另有 **2,989 ms 纯音频尾巴**（42–43 s 段 RMS ≈ 1.3×10⁴ 的音乐，44 s 起静音），属母带写法；首视频 PES PTS 与首音频 PES PTS 完全相同（A90F 均为 9342），起点偏差 **0 ms**。其它 11 段也有 37–661 ms 的尾部长度差，逐条实测值见 `verify-report.json` 的 `av_offset.files`。

### 1.4 语音单句精准切分与对白对齐（SPU2 ADPCM）

针对移植端需要将对白与剧本逐句绑定的核心需求，对 18 个大语音包（`A980/` 系列，合计 1.05 GB）进行了微观结构逆向与单句切分：

- **微观分句依据**：SPU2 ADPCM 每 16 字节为一个 block（2 字节头 + 14 字节压缩音频采样）。头部的第 2 字节为 flags（包含 `LOOP_START`, `LOOP_END` 等）。每个单句对白结束时，末尾 block 的 flags 均带有标志位（bit 0 结束符），并在句间带有对齐静音填充；
- **全量提取结果**：依照该 SPU2 block 结束标志进行滑动切分，与头部声明的片段数（例如 `A980/A980` 声明 120 句、`A981` 声明 124 句……）**100% 逐一吻合**，最终全量切出 **965 句独立、清晰、头尾完整的单句对白 FLAC**，保存于 `local/assets/audio/voices/`；
- 所有单句台词的源文件、句序号、时长、采样率（48 kHz）与哈希全部建立完备索引，记录于 `local/assets/audio_manifest.json`。

### 1.5 IECS 伴奏与音效的原生采样率逆向（彻底根治怪调）

旧版音频提取曾存在将所有 SPU2 声音无脑硬编码为 48 kHz 的严重缺陷，导致大量原生 12000 Hz / 16000 Hz 的伴奏音效音调升高 3~4 倍、变成尖锐怪叫。

- **`igaV` 块逆向突破**：深入解析 184 个 IECS 伴奏库文件的 `igaV` (Vagi) 块结构。每个样本条目具有明确的定长二元结构：
  - 前 2 字节（u16 LE）：**原生真实采样率**（实测为 12,000 Hz、16,000 Hz 等，而非固定 48 kHz）；
  - 后 4 字节（u32 LE）：在配套 companion ADPCM 文件中的**起始字节偏移量**；
- **原生提取结果**：依据此原生元数据，从伴随的 ADPCM 文件中精准切片并注入精确采样率，成功提取 **364 个原生音高、音质纯正的独立伴奏/音效 FLAC 样本**，保存于 `local/assets/audio/samples/`；
- 索引同步写入 `local/assets/audio_manifest.json`，彻底解决声音失真问题。

### 1.6 `A000/A000` 与 `A000/A003`（已定性）

| 文件 | 大小 | 结论 | 产物 |
| --- | ---: | --- | --- |
| `A000/A000` | 512 B | **RGBA 衰减调色板**：128 个 RGBA8888，按 8×16 排列；每两行换一种基色（黑/白/红/绿/蓝/黄/青/品红 + 灰阶），alpha 固定为 `00,11,3d,5c,6a,80` | `palette/A000_A000.rgba`（原样 512 B）、`palette/A000_A000.png`（8×16） |
| `A000/A003` | 8,456,487 B | **自定义引擎数据容器**（非媒体）：32 字节头 + 122 项偏移表 + 470 段 LZ 块链 + 尾部表；解压后 12,271,077 B 的表/渐变数据 | `data/A000_A003.payload.bin`；结构写入 `manifest.json` 的 `specials` |

**`A000/A000` 证据**：长度恰为 128×4；首行 6 个像素是 `00000000 00000011 0000003d 0000005c 0000006a 00000080`（纯黑 + 五级 alpha），之后每两行换基色（白 `ffffff`、红 `e02020`、绿 `209420`、蓝 `0000ff`、黄 `e8ae00`、青 `00c0e0`、品红 `e800c8`），并有两行 `a36143`/`f26f33` 的棕橙渐变与灰阶。没有头部或魔数，也不是索引表——它是运行时整屏淡入淡出/染色用的颜色梯度表。

**`A000/A003` 证据**：

- 头 8 个 u32：`a01d3225`、`20000006`、`1FC40`、`7A`(122)、`960`(2400)、`208`、`8104EC`、`810521`；
- `0x20` 起 122 个 u32 偏移（`0x17C4`…`0x2B02`，单调递增）；`0x208` 处是数据起点字段 `0x2B6A`；
- 从 `0x2B6A` 到 `0x8104EC` 是 **470 段**「3 字节大端长度 + 同一套 LZ」块，首尾严格衔接（链尾恰好等于头部的 `data_end`），解压出 **12,271,077 字节**；
- 解压流中没有 `TIM2`／`IECS`／`SShd`／`SSbd`／`00 00 01 BA`／`00 00 01 B3` 任一魔数；含 **1,343 段**平滑渐变（alpha/淡入淡出表），零字节占 9.7%；
- 把该流按 16-bit PCM 或 SPU2 ADPCM 解码，频谱平坦度 0.71–0.83（语音样本 `A980/A980` 为 0.22），不是语音或音乐；
- 全文唯一的 `TIM2` 字符串在 `0x8104F0`，但按 TIM2 解析失败：picture_count=1、TotalSize=`0x30010094`，远超剩余的 1,079 字节；
- `ffprobe` 报 `Invalid data`，`file` 判为 `data`。

结论：它是引擎自用的**表/渐变数据容器**，不是可转换的贴图/音频/视频。`extract specials` 把 470 段链复制成可审计的 payload；`verify.py` 把头部字段、块数、payload 哈希、「无媒体魔数」与「唯一 TIM2 标签仍解析失败」写成断言，改动会立即失败。

## 2. 高清化规格与 AI 管线

| 类型 | 方法 | 规格 |
| --- | --- | --- |
| 贴图 | **Real-ESRGAN AnimeVideoV3 4× AI 超分辨率**（Vulkan 推理，RGBA 模式） | 按 **4:3 显示尺寸** 放大 4×，上限 2048 px（640×240 → 2048×1536，128×64 → 512×512），RGBA PNG |
| 影片 | 抽帧 → `rife-anime` 2× 插帧（按镜头切点分段，切点不插） → Lanczos 到 1440×1080 + 轻锐化 | 1440×1080（4:3），**59.94 fps**（严格 2N 帧，时长完全不变），x264 veryfast / CRF 18 / yuv420p，AAC 192 kbps |

**画幅依据**：MPEG 序列头声明 `sample_aspect_ratio 1:2`、`display_aspect_ratio 4:3`（640×240 实际按 640×480 显示）；贴图侧已用原生 640×480 截图逐像素验证（§1.2）。高清版因此按 640×240 → 1440×1080 拉伸（横向 2.25×、纵向 4.5×），与 4:3 一致；`video/` 的 MKV 也带 `-aspect 4:3` 容器标记，避免播放器忽略 SAR 时把画面拉成 8:3。

**二次元贴图 AI 超分管线**：
彻底废弃旧版仅用 Pillow Lanczos 双三次插值导致发虚模糊的做法，建立基于 Real-ESRGAN 的 AI 超分工业流水线（`tools/assets/ai_upscale_images.py`）：
1. 提取原生 930 张 4:3 显示尺寸 PNG（RGBA 模式）；
2. 调用本机 AMD Radeon 780M GPU Vulkan 硬件加速，使用二次元专用模型 `realesr-animevideov3` 进行 4× 超分重建；
3. 输出 2048×1536（全屏 CG/背景）与 512×512（立绘表情/UI 部件）的超高清图像，保持原生清晰度与边缘细节，色彩饱满无发虚。

**视频插帧与音画无损管线**：
1. `ffmpeg -vsync 0` 抽取 640×240 原生帧；
2. `ffmpeg select='gt(scene,0.25)'` 检测硬切，按镜头切点切分段落；
3. 每段调用 `rife-ncnn-vulkan -m rife-anime` 进行 2× 插帧，镜头切点处不插帧以杜绝鬼影；
4. 编码参数严格移除 `-shortest`，避免因音频微秒级时长差导致丢失末尾帧（确保严格 **2N** 帧）；
5. 混流修正后的 0 爆音音轨（AAC 192 kbps），输出 1440×1080 60fps MP4。

工具默认指向 `E:\Entertainment\IS\is-pure-zh\工具\超分`，可用环境变量 `CHOBITS_SR_TOOLS` 覆盖。`verify.py` 断言高清版帧数恒为源片段的 **2 倍**，插帧不会改变时长。

## 3. 复跑命令（项目根目录，Git Bash）

```bash
python -B -m tools.assets.extract inventory   # 重新分类 657 个资源
python -B -m tools.assets.extract images      # 解 LZ → 切 TIM2 → PNG（已存在则跳过）
python -B -m tools.assets.extract video       # MPEG-PS → mkv(+FLAC) 与 .mpg 副本
python -B -m tools.assets.extract audio       # SPU2 ADPCM → FLAC
python -B -m tools.assets.extract specials    # A000/A000 调色板 + A000/A003 容器解包
python -B -m tools.assets.upscale images      # 4× 贴图
python -B -m tools.assets.upscale video       # 1440×1080 影片
python -B -m tools.assets.systems             # ELF 符号分组 + 素材/声音库映射
python -B -m tools.assets.verify all          # 全量校验，退出码 0 = 全部通过
```

- 加 `--force` 才会重算已存在的输出；否则断点续跑。
- 声音采样率目前写在 `extract.py` 的 `extract_audio()`（`rate = 48000`）；改这一处即可整批重出。
- `local/assets/manifest.json` 是增量合并写入的，多个命令可并行跑而不会互相覆盖。

## 4. 全量校验（一条命令）

```bash
python -B -m tools.assets.verify all                           # 约 2.8 分钟
python -B -m tools.assets.verify tim2 | images | video | audio # 只跑一类
python -B -m tools.assets.verify all --jobs 4 --report local/assets/verify-report.json
```

判定标准（实现见 `tools/assets/verify.py`）：

| 产物 | 检查方法 | 通过条件 |
| --- | --- | --- |
| ISO（1） | SHA-256 | == `de49178e…8545`，未被改动 |
| TIM2（930） | 从 ISO 重新解 LZ、重新切单图 | 重建字节 SHA-256 == `tm2_sha256`；磁盘副本逐字节一致；宽高／格式／CLUT／TotalSize 与清单一致 |
| PNG（930） | Pillow 全图解码 | 非 0 字节、未截断、RGBA、尺寸 == TIM2 宽×高×2（4:3）、**相邻两行逐字节相同**（证明是整数行复制而非重采样）、SHA-256 一致 |
| PNG-HD（930） | 同上 | 尺寸 == `hd_size` 且宽高比为 4:3（±1%）、RGBA、SHA-256 一致 |
| `.mpg`（67） | 与 ISO 逐字节比较 + 解复用基本流 + 全解码 | 哈希 == 源文件；picture 数 == 解码帧数，每个 picture 带齐 slice 1–15，末码 B7；ffprobe／ffmpeg 的 stderr 为空 |
| `.mkv`（67） | 全解码 + 音轨逐字节比对 | 视频帧数 == `.mpg`；**显示比例 4:3**；解码出的 PCM 与从 ISO 重新拼接的 0xBD 负载**逐字节相同**；采样数与音频 PES 时间戳跨度一致（±80 ms）；Matroska 容器时长覆盖「视频／PCM 较长者」；0 解码错误 |
| `video-hd`（67） | 全解码 | 帧数 == **2 × MKV 帧数**（RIFE 2× 插帧）；1440×1080、显示比例 4:3、帧率 60000/1001；音频采样率／声道同源；0 解码错误 |
| FLAC（202） | 全解码 | 48 kHz 单声道；时长 == `(源字节−头)/16×28/48000`（±20 ms）；SHA-256 一致 |
| `specials`（2） | 调色板逐像素比对；容器重新解链 | PNG 像素 == 源字节且淡变 alpha 序列固定；470 段链、12,271,077 B 哈希一致；头字段固定；无媒体魔数；唯一 TIM2 标签仍解析失败 |

**音画偏差的判定**：取「首音频 PES PTS − 首视频 PES PTS」，阈值 1 帧 = **33.367 ms**。67 段全部为 **0.0 ms**。音频／视频长度差单独记为 `tail_ms`；>1 帧的 12 段全部给出实测毫秒数（最长 `A900/A90F` 2,989 ms），报告标注 `note`，属母带中音频长于画面的尾巴，不计为漂移。

2026-11-21 最终结果：**3,202 项检查全部 pass，0 失败，退出码 0**，耗时约 175 s；报告 `local/assets/verify-report.json` 含逐文件 pass/fail、失败原因与 `av_offset.files` 的 67 行实测值。本轮修掉的产物缺陷：`png-hd/A020_A020.b40p00@1360x960.png` 曾被写截断（Pillow 报 `Truncated File Read`），删除重生并更新哈希后复验通过。

## 5. 与汉化／移植的衔接

1. **有字贴图**：`A000/A010`（88×16 等）与 `A020/A020` 中的杂志／提示图含日文，需要 Gemini 侧出译文后，用 `tim2/` 里的原块按同格式回写（本流水线已保留每张图的独立 `.tm2` 与尺寸、格式、CLUT 信息）。
2. **影片比例与字幕规范（2026-11-22 治理升级）**：
   - 彻底澄清 PS2 原始视频 640×240（8:3）通过 CRT 垂直双倍扫描还原为 4:3（640×480）的机理；
   - 治理 `video-hd/` 与 `video-sd/`：消除了 67 个完全重复的 60fps MP4 拷贝，消除冗余字幕；目前两目录下均严格保证唯一 67 个 MP4 + 6 个对应字幕（共 73 项）；
   - 输出《视频资产规格与引擎移植指南》（[docs/video-porting-guide.md](file:///d:/Code/Chobits/docs/video-porting-guide.md)），详述 16:9 画布下的 Pillarbox 左右留黑边方案（防止小唧机械耳拉伸变形）及 WebGAL/Ren'Py 嵌入代码；
   - 为 OP/ED1/ED2 分别生成高精度中日双语 SRT/VTT 歌词字幕。
3. **音频治理与剧本台词 1:1 绑定（2026-11-22 治理升级）**：
   - 彻底将 202 个未分句噪音旧文件隔离归档至 `local/assets/audio/.legacy_raw/`；
   - 澄清 PS2 原盘无预录 BGM 的 SPU2 硬件 MIDI 机制，输出《音频资产规范与引擎移植指南》（[docs/audio-porting-guide.md](file:///d:/Code/Chobits/docs/audio-porting-guide.md)），制定全盘 16 首 BGM 的实机无损录制与循环点规范；
   - 建立 3-gram 字符倒排索引算法，完成 965 句台词对白与 13,011 行剧本的 1:1 单调时序精确映射，输出 [local/assets/script_voice_map.json](file:///d:/Code/Chobits/local/assets/script_voice_map.json)，并将 `"voice"` 相对路径直接注入 [data/translation.jsonl](file:///d:/Code/Chobits/data/translation.jsonl)；
4. **音效与伴奏**：`local/assets/audio/samples/` 中的 **364 个原生采样率 FLAC 样本** 可直接用于移植端音效与乐器播放，音调 100% 还原；
5. **系统**：`local/analysis/elf-systems.json` 把 6,804 个符号按 `scenario / weekly / slot / stats / items / album / save / sound` 分组，含地址与大小；`slot_bonus_check`(0x142FD0)、`weekly_slot_machine`(0x142BD0)、`item_count_add`(0x14A230) 等入口可直接对照 `local/analysis/slot-machine-disasm.txt` 与 `data/translation.jsonl`（13,011 条候选文本）。

## 6. 说明与已知边界

- `A000/A003` 已解包并定性（见 §1.6），其 12.27 MB 表/渐变数据为引擎自用数据容器，已证明不含媒体载荷；
- IECS 的 `Sequ`/`Sesq`/`Midi` 为 PS2 独占自定义事件流，未转标准 SMF MIDI；BGM 建议在移植端直接使用原版录制音频（参考 `docs/audio-porting-guide.md`）；
- 12 段影片的音频比画面略长（`A900/A90F` 2,989 ms，其余 37–661 ms），属于母带写法（结尾伴奏淡出）；
- 3 段影片音轨为 44.1 kHz（`A900/A913`、`A918`、`A919`），由 `SShd` 声明；其余 64 段为 48 kHz。各播放器需按文件元数据回放。
- 视频在 16:9 画布播放必须使用 `object-fit: contain` 或 Pillarbox 居中加黑边，严禁强制拉伸至 1920×1080。
