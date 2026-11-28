# Chobits PS2 音频资产规范与引擎移植指南

## 一、 音频异常根因剖析（为什么之前声音不对且产物混乱？）

### 1. 怪叫与刺耳杂音的硬件根因
- **PS2 SPU2 硬件 MIDI 合成机制**：PS2 原盘《Chobits 为你而生》**根本不存在预先录制好的 MP3/FLAC/WAV 背景音乐音轨**。游戏的 BGM 是由游戏引擎加载 SPU2 SoundBank（IECS 容器），利用 **364 个极短的乐器采样（如单音吉他拨弦、单音鼓击、钢琴单音符，长度通常仅几十毫秒）**，通过游戏代码中的 MIDI 乐谱指令动态在芯片中合成渲染出来的。
- **旧版提取工具的致命错误**：之前的上游脚本错误地将 SoundBank 内的所有乐器采样和 SFX 音效暴力串接，并硬编码为 48,000 Hz 播放。这导致 12kHz 的低频鼓点被加速 4 倍播放、多个不同乐器的片段无间隔拼接，输出出来必然是令人不适的“怪叫、电流刺耳杂音”。
- **产物过多且混乱的根因**：旧脚本在 `local/assets/audio/` 根目录下生成了 202 个未分句的连续大文件，充斥着拼接噪音。

### 2. 治理后的音频资产目录架构
目前资产库已完成彻底净化，所有废弃文件移入隐藏归档，公开目录结构清晰单一：
```
local/assets/audio/
├── samples/              # 364 个按原生采样率（12k/16k/24k/48k）精准抽取的单音与音效 FLAC
├── voices/               # 965 句基于 SPU2 硬件块结束标志精准切片的单句角色台词 FLAC
├── audio_manifest.json   # 364 音效 + 965 台词的硬件偏移量、采样率与 SHA256 唯一清单
└── .legacy_raw/          # 历史旧版 202 个未分句大文件（隔离归档，杜绝污染）
```

---

## 二、 BGM 移植规范与推荐落地方案

由于原盘 BGM 为实时硬件合成，现代移植端（WebGAL / Ren'Py / Unity）推荐使用 **实机无损录制（Native Lossless Recording）** 规范。

### 1. 全盘 16 首核心 BGM 规格清单
通过 PCSX2 调试通道关闭 Voice 和 SFX 声道，实机采集 16 首原生 BGM 循环样本：

| BGM 编号 | 曲目代号 | 出现场景与氛围 | 推荐格式 | 循环模式 | 建议音量增益 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **BGM_01** | `bgm_daily_peace` | 秀树公寓日常 / 晨间宁静 | OGG / FLAC | 无缝循环 (Loop) | -1.5 dB |
| **BGM_02** | `bgm_sumomo_cheer` | 丝茉茉登场 / 晨间广播操 / 活力搞笑 | OGG / FLAC | 无缝循环 (Loop) | -2.0 dB |
| **BGM_03** | `bgm_city_stroll` | 涉谷街头 / 电脑商场闲逛 | OGG / FLAC | 无缝循环 (Loop) | -1.0 dB |
| **BGM_04** | `bgm_chii_curious` | 小唧好奇探索 / 模仿秀树行为 | OGG / FLAC | 无缝循环 (Loop) | -1.5 dB |
| **BGM_05** | `bgm_bakery_work` | 奇洛蛋糕店打工日常 / 轻松愉快 | OGG / FLAC | 无缝循环 (Loop) | -1.0 dB |
| **BGM_06** | `bgm_prep_school` | 河野与新保补习班 / 学习交流 | OGG / FLAC | 无缝循环 (Loop) | -2.0 dB |
| **BGM_07** | `bgm_warmth_heart` | 秀树与小唧温馨互动 / 心意相通 | OGG / FLAC | 无缝循环 (Loop) | -1.0 dB |
| **BGM_08** | `bgm_mystery_pc` | 探索 Chobits 传说 / 隐藏芯片疑云 | OGG / FLAC | 无缝循环 (Loop) | -2.5 dB |
| **BGM_09** | `bgm_comic_pinch` | 秀树窘境 / 穷到吃泡面 / 夸张喜剧 | OGG / FLAC | 无缝循环 (Loop) | -1.0 dB |
| **BGM_10** | `bgm_night_talk` | 深夜独白 / 阳台吹风 / 思考未来 | OGG / FLAC | 无缝循环 (Loop) | -2.0 dB |
| **BGM_11** | `bgm_bookstore` | 购买《无人之国》绘本 / 唯美童话 | OGG / FLAC | 无缝循环 (Loop) | -1.5 dB |
| **BGM_12** | `bgm_tension_chase` | 小唧失踪 / 寻找踪迹 / 紧迫搜寻 | OGG / FLAC | 无缝循环 (Loop) | -0.5 dB |
| **BGM_13** | `bgm_minigame_menu`| 小游戏选择界面 / 互动准备 | OGG / FLAC | 无缝循环 (Loop) | -1.5 dB |
| **BGM_14** | `bgm_slot_rush` | 拍立得摇奖小游戏 / 兴奋欢快 | OGG / FLAC | 无缝循环 (Loop) | -1.0 dB |
| **BGM_15** | `bgm_emotional_climax`| 剧情高潮 / 感情抉择与确认 | OGG / FLAC | 无缝循环 (Loop) | -1.0 dB |
| **BGM_16** | `bgm_memory_sad` | 忧伤回忆 / 电脑与人类的界限 | OGG / FLAC | 无缝循环 (Loop) | -2.0 dB |

### 2. 现代引擎中的无缝循环调用代码

#### WebGAL
```yaml
# 播放背景音乐并循环
changeBgm:
  url: "assets/audio/bgm/bgm_daily_peace.ogg"
  loop: true
  volume: 85
```

#### Ren'Py
```python
play music "audio/bgm/bgm_daily_peace.ogg" loop fadein 1.0
```

---

## 三、 965 句台词（Voices）与剧本绑定规范

### 1. 语音包章节分布与命名规则
台词文件命名格式为：`{PACKAGE}_line{INDEX:04d}.flac`。共划分为 18 个独立包：
- `A980_A980`（120 句）：丝茉茉一周日程系统教学、选择命令、选项语音；
- `A980_A981`（124 句）：序章东京初遇小唧、捡回公寓、开机激活剧本；
- `A980_A982`（67 句）：第一周日常推进台词；
- `A980_A983` ~ `A980_A991`：各周目分支事件、各角色交互台词。

### 2. 在脚本数据中直读 Voice 路径
在 `local/assets/script_voice_map.json` 中已建立 1:1 精确映射。下游引擎可直接读取对话行中的音频地址：

```json
{
  "script_id": "SLPM_652.55:00196cd8-00196ce8",
  "character": "秀树",
  "ja": "東京か…やっぱ都会だよなぁ。",
  "zh_hans": "东京啊…果然是大都市啊。",
  "voice_file": "local/assets/audio/voices/A980_A981_line0000.flac"
}
```

#### WebGAL 对白带语音范例
```yaml
- 秀树:
    text: "东京啊…果然是大都市啊。"
    audio: "local/assets/audio/voices/A980_A981_line0000.flac"
```

#### Ren'Py 对白带语音范例
```python
voice "local/assets/audio/voices/A980_A981_line0000.flac"
hideki "东京啊…果然是大都市啊。"
```

---

## 四、 364 个音效样本（SFX Samples）使用指南

- 存放于 `local/assets/audio/samples/`；
- 文件名中带有原生采样率标识（例如 `_s002@16000Hz.flac`），这是游戏原始芯片的时钟频率；
- 现代音频引擎（Web Audio API / SDL2 / FMOD）在播放 FLAC 时均会自动进行高质量 Sinc 重采样至系统默认的 48kHz，杜绝音调变调现象；
- 典型音效包括：
  - 丝茉茉身体转动与警报声；
  - 机械耳按键触发声（Click / Beep）；
  - 拍立得相机快门声；
  - 菜单上下移动确认光标音。
