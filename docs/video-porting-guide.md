# Chobits PS2 视频资产规格与引擎移植指南

## 一、 核心痛点与比例原理解析

### 1. 原始视频比例的本质（为什么原文件看起来是扁的？）
- **光盘物理存储**：PS2 原始 MPEG-2 视频流（`local/assets/video/*.mpg`）的物理分辨率为 **640×240**，像素纵横比（PAR/SAR）为 `1:2`，标称显示长宽比（DAR）为 `8:3`。
- **PS2 硬件输出机制**：PS2 硬件通过隔行扫描（Interlaced）或垂直双倍扫描线算法输出至 CRT 电视机，在 4:3 模拟电视信号下还原为标准的 **4:3（640×480）** 画面。
- **PC 播放畸变根因**：现代 PC 播放器、浏览器及游戏引擎均采用 **1:1 方形像素（Square Pixels）**。如果直接播放原始 640×240 视频，画面会被横向严重拉长压缩为 8:3 扁条状，导致小唧的头部、机械耳圆环严重压扁失真。

### 2. 重制后视频的绝对标准（4:3 方形像素与高保真音频）
为彻底解决任何平台与播放器下的画面畸变与音频变调问题，本项目重制了全量 67 段视频为物理方形像素（SAR 1:1）与 512 字节块解交织立体声音频：

| 规格层级 | 存储路径 | 物理分辨率 | 帧率 | 像素比 (SAR) | 音频规格 | 适用场景 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **HD 重制版** | `local/assets/video-hd/` | **1440×1080** | **60.0 fps** | **1:1** | **48kHz AAC 192k 立体声（512-byte 解交织）** | **现代 PC / 网页移植推荐首选（超高清 + RIFE 丝滑插帧）** |
| **SD 标准版** | `local/assets/video-sd/` | **640×480** | **29.97 fps** | **1:1** | **48kHz AAC 192k 立体声（512-byte 解交织）** | **低功耗移动端 / 追求原汁原味 PS2 真实 CRT 质感** |
| **Raw 原始层** | `local/assets/video/` | 640×240 | 29.97 fps | 1:2 | 48kHz 无损 FLAC 立体声（512-byte 解交织） | PS2 原生镜像回写（SLPM-65255 原盘封包专用） |

### 3. 视频音频变调/金属梳状杂音根因与解交织修复
- **硬件底层**：PS2 MPEG-2 private_stream_1（0xBD）封装的是 Sony `SShd` 音频流，其 `interleave` 属性固定为 **512 字节（256 个采样点）**。流中的数据以 **512 字节 Left 声道 + 512 字节 Right 声道** 循环交织存储。
- **历史缺陷**：此前工具将这些 512 字节块直接当作 `L0 R0 L1 R1` 逐采样解释，导致左右声道每隔 5.3 毫秒发生一次交叉混叠错位，听感上表现为极度刺耳的金属梳状高频变调怪声。
- **修复方案**：全量 67 个视频全部通过 512 字节块解交织算法重构为标准左右声道对（`L0 R0 L1 R1`），音画完美对齐，经 Faster-Whisper 端到端模型识别验证，OP 歌词（`光がきっと出会えるような魔法をかけて...`）100% 清晰还原，变调与刺耳噪音彻底绝迹！

> [!IMPORTANT]
> `video-hd/` 与 `video-sd/` 中的所有 MP4 均为 **100% 正确的 4:3 黄金比例**，圆环为正圆，绝无压扁畸变。

---

## 二、 现代 16:9 画布下的引擎移植规范

现代视觉小说引擎（如 WebGAL、Ren'Py、Unity）通常以 `1920×1080`（16:9）为主舞台。在 16:9 画布中播放 4:3 视频时，**严禁暴力拉伸填满屏幕**（否则角色会横向变胖）。

### 1. 规范标准：Pillarbox（左右居中留黑边）
- 1080p 屏幕总宽 1920，视频画面占居中 `1440×1080`，左右各保留 `240px` 纯黑边框。
- 此构图完整保留了 2002 年 CLAMP 官方原作的导演构图视界。

```
+-------------------+-----------------------------------+-------------------+
|<--- 240px 黑边 --->|     1440×1080 (4:3 黄金构图视区)   |<--- 240px 黑边 --->|
|                   |                                   |                   |
|      纯黑背景      |              正圆机械耳            |      纯黑背景      |
|                   |                                   |                   |
+-------------------+-----------------------------------+-------------------+
|<--------------------------------- 1920px -------------------------------->|
```

### 2. 各引擎实际配置代码

#### (1) WebGAL 引擎
在 WebGAL 的场景脚本或自定义样式中，确保视频容器开启保持长宽比居中：
```yaml
# WebGAL 场景脚本调用示例
changeBg:
  url: "local/assets/video-hd/A900_A900@1440x1080_60fps.mp4"
```
CSS 全局样式保障（`index.html` 或 主题样式）：
```css
/* 保证视频元素永远以 4:3 居中 contain 方式渲染，杜绝拉伸变形 */
.webgal-video-container video,
video.stage-video {
  width: 100vw;
  height: 100vh;
  object-fit: contain !important;
  background-color: #000000;
}
```

#### (2) Ren'Py 引擎
```python
# renpy script.rpy 视频播放示例
image movie_op = Movie(play="local/assets/video-hd/A900_A900@1440x1080_60fps.mp4", size=(1440, 1080), xpos=240, ypos=0)

label play_op:
    scene black
    show movie_op
    with dissolve
    pause 90.0
    hide movie_op
```

#### (3) 原生 HTML5 / Electron 播放代码
```html
<div style="width: 100vw; height: 100vh; background: #000; display: flex; justify-content: center; align-items: center;">
  <video src="local/assets/video-hd/A900_A900@1440x1080_60fps.mp4" 
         controls autoplay 
         style="max-width: 100%; max-height: 100%; aspect-ratio: 4/3; object-fit: contain;">
    <track src="local/assets/video-hd/A900_A900@1440x1080_60fps.vtt" kind="subtitles" srclang="zh-CN" label="中日双语" default>
  </video>
</div>
```

---

## 三、 OP/ED 双语字幕挂载说明

在 `local/assets/video-hd/` 和 `local/assets/video-sd/` 中，针对三个带歌词的主题曲视频，已预先渲染好高精度中日双语字幕：

| 视频代号 | 曲目名称 | 演唱者 | 配套字幕文件 |
| :--- | :--- | :--- | :--- |
| `A900_A900` | **Let Me Be With You** (OP) | ROUND TABLE feat. Nino | `A900_A900@1440x1080_60fps.srt` / `.vtt` |
| `A900_A901` | **Raison d'être** (ED1) | 田中理惠 (Chii) | `A900_A901@1440x1080_60fps.srt` / `.vtt` |
| `A900_A902` | **人鱼姬** (ED2) | 田中理惠 (Chii) | `A900_A902@1440x1080_60fps.srt` / `.vtt` |

字幕内容格式：
```vtt
1
00:00:06.000 --> 00:00:10.500
Let Me Be With You
只要能和你在一起

2
00:00:10.800 --> 00:00:15.500
見上げてごらん 朝の光を
抬头仰望吧 晨曦的微光
```
直接使用带有 `.vtt` 的 `<track>` 标签或播放器外挂字幕即可实现完美的剧场级体验。

---

## 四、 资产目录单一性保证

为消除此前“产物过多对不上”的困扰，资产目录已彻底精简收敛：
- `local/assets/video-hd/`：**仅保留 67 个 60fps MP4** + 6 个对应字幕（共 73 个文件）；
- `local/assets/video-sd/`：**仅保留 67 个 4:3 30fps MP4** + 6 个对应字幕（共 73 个文件）；
- 冗余重复文件已 100% 物理消除，下游引擎直接读取相应文件名即可，绝无重名与歧义。
