# Chobits ～只属于唧的人～ WebGAL 与安卓移植工程

将 PlayStation 2 日版《ちょびっツ ～ちぃだけのヒト～》（`SLPM-65255`）的场景剧本、日程养成状态机、4× 超分画面、60fps 影片、SPU2 音频与小游戏系统移植到 WebGAL 4.6.6 与 Android 离线外壳。本仓库对标 [whitsats/is-pure-port](https://github.com/whitsats/is-pure-port)，只提供反汇编解码、音画重构与编译脚本、引擎补丁、安卓原生外壳源码、离线测试与技术文档。

[项目图文主页](https://whitsats.github.io/chobits-ps2-port/) · [最新源码发布](https://github.com/whitsats/chobits-ps2-port/releases/latest) · [PS2 原机简体中文汉化](https://github.com/whitsats/chobits-ps2-zh)（[图文页](https://whitsats.github.io/chobits-ps2-zh/)） · [GBA 同作汉化](https://github.com/whitsats/chobits-gba-zh)（[图文页](https://whitsats.github.io/chobits-gba-zh/)） · [同类移植 I’s Pure](https://whitsats.github.io/is-pure-port/)

> 本仓库**不提供**日版原盘 ISO、从盘内提取的媒体素材、简体中文译文全文（请从 `whitsats/chobits-ps2-zh` 获取）、个人漫画页图、第三方字体及编译后的 WebGAL 运行束或 APK。完整构建需自备合法持有的日版原盘与授权素材；仓库内的纯算法单元测试可在无任何原盘和媒体的情况下直接运行。

## 目录导览

| 想了解什么 | 入口 |
| --- | --- |
| 怎么准备原盘、译文、WebGAL 基线与构建安卓包 | [构建与本地素材](docs/构建与本地素材.md) |
| WebGAL 全流程交互、16 条结局与浏览器回归 | [webgal-build-and-interaction.md](docs/webgal-build-and-interaction.md) |
| 原盘剧本指令流解码（`SLPM_652.55`）与立绘/小头像合成 | [webgal-port.md](docs/webgal-port.md)、[weekly-system.md](docs/weekly-system.md) |
| TIM2 超分、MPEG-PS 512B 块解交织与 SPU2 音频管线 | [assets-pipeline.md](docs/assets-pipeline.md)、[audio-porting-guide.md](docs/audio-porting-guide.md)、[video-porting-guide.md](docs/video-porting-guide.md) |
| 小游戏复刻规范（7 轴周日程转轮 / 房间触碰交互） | [转轮指南](docs/minigame-slot-machine-porting-guide.md)、[房间触碰指南](docs/minigame-interactive-touching-porting-guide.md) |
| 核心移植管线与运行壳源码 | [tools/port/](tools/port/)、[tools/assets/](tools/assets/)、[port/webgal/](port/webgal/)、[port/android/](port/android/) |
| 无需原盘即可运行的纯算法单测 | [tests/test_port_offline.py](tests/test_port_offline.py) |

## 快速检验（纯离线源码检查）

```powershell
# 运行无需 ISO/媒体的单元测试
python -m pytest tests/test_port_offline.py -v

# 检查自定义运行时钩子 JS 语法
node --check tools/port/engine_hooks.js
```

## 仓库结构

```
docs/         逆向分析、音画超分管线、小游戏复刻规范与《构建与本地素材》
port/
  webgal/     Chobits 定制外壳覆写层（index.html、交互运行态、小游戏与界面模块，不含 game/、assets/、icons/）
  android/    Android WebView 离线容器工程（dev.chobits.webgal，含流式 ZIP 导入与横竖屏桥接，不含图标与游戏包）
site/         GitHub Pages 图文项目页（index.html + images/*.webp）
tests/        纯算法离线单元测试
tools/
  disc/       ISO 9660 目录与盘体 SHA-256 校验工具
  assets/     原盘资源解包、LZ77/TIM2、MPEG-PS 音频块解交织、RIFE/Real-ESRGAN 超分与语音对齐管线
  port/       ELF 控制流解码、日历/日程编译器、立绘/小头像/BGM/SE 合成、WebGAL 增量补丁与安卓打包脚本
```

## 版权与免责

仅供技术研究与学习交流。原版游戏《ちょびっツ ～ちぃだけのヒト～》文本、图像、语音、影片与音乐版权归原著作权人所有；WebGAL 引擎部分遵循上游 OpenWebGAL `MPL-2.0` 许可，请在使用和二次分发时一并遵守相关开源许可条款。
