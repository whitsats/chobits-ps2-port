# WebGAL 构建与交互验收

更新于 2026-11-24。当前可玩的入口是 `port/webgal/index.html`。这份记录覆盖本轮修正的构建链、开机探索、房间交互、周日程转轮与外出地图。

## 构建和运行

参照 IS 的做法，场景由转换器生成，引擎改动有固定输入和补丁，浏览器验收脚本随仓库保存。

- `tools/port/simflow.py` 生成开机探索、房间和周日程。编译输出与 `port/webgal/game` 中的发布文件应一致。
- `tools/port/engine.py` 使用 IS 本机 WebGAL 4.6.6 的 `dist/assets/index-DTMOf1_E.js` 和同目录的四个分块。它校验 SHA-256，再应用 Chobits 钩子和模块引用修改，生成 `assets/chobits.*.js`。从上游源码重新打包得到的文件可能有不同哈希。
- `port/webgal/interaction-runtime.js` 订阅引擎舞台和选项生命周期。触摸、房间物件、地图、商店和转轮按剧本目标提交原生选项。静态站点会跳过编辑器 WebSocket。改过的引擎和分块使用 Chobits 自己的 URL，沿用 IS 缓存规则缓存其余带哈希的资源。

从项目根目录启动本地服务。

```powershell
python -B -m http.server 4321 --bind 127.0.0.1 --directory port/webgal
```

运行后打开 [本地试玩](http://127.0.0.1:4321/)。已有 `port/webgal` 产物的试玩无需读取 IS 或原盘。

下面两条命令分别校验引擎入口和重新生成场景。

```powershell
$is = 'E:/Entertainment/IS/is-pure-port/移植验证/WebGAL移植'
$base = "$is/engine/packages/webgal/dist/assets/index-DTMOf1_E.js"
python -B -m tools.port.engine $base --check
python -X utf8 -B -m tools.port.compile --scripts-output .tmp/compiled-game
```

去掉 `--check` 会重建引擎及四个相关分块。脚本单独编译需要本地 ISO、剧本数据以及现有的 `game/figure/chr-map.json`，只写指定输出目录。完整媒体和场景生成仍使用 `python -X utf8 -B -m tools.port.compile`。部署时应让缓存层重新验证 `index.html`、`assets/chobits.*.js`、自定义 JS/CSS 和场景。

## 当前操作

- **开机探索**。点击小唧的脸庞、绷带、开关或其他有像素的部位，推进当前反应后继续检查。六次有效命中进入苏醒剧情。ELF `0x15cddc` 检查命中标志 `0x2`。该标志由 `0x15da44` 在像素采样有效后设置，区域编号在高字节，供反应对白使用。此前实机只重复按了开关，因此验证了这条路线可以到达苏醒。
- **房间**。直接点立绘，或从左侧进入触摸模式。顶部八项指令一按即进入对应剧本。房间物件从左侧进入三区域调查。触摸反应结束后由既有场景调用栈返回，生成器无需为 280 个场景额外追加跳转。坐姿图未画出双手，第四类原有反应的入口标在发带附近。
- **周日程**。点击高亮转轮或下方按钮，每次停一格。已停格显示实际结果，剩余格继续滚动。活动受日期和打工解锁状态约束。第七格结算，点确认后开始本周；奖金只发放一次。滚动动画用于展示，落点由游戏剧本抽取。
- **外出**。地图点位、翻页、回家、商品行与离开商店采用同一套选项提交逻辑。购买确认仍使用 WebGAL 的选择界面。

## 浏览器验收

`tools/port/browser-check.mjs` 默认启动独立的本地 HTTP 服务和干净的 Chrome 配置。也可用 `WEBGAL_URL` 指向已有服务。脚本通过真实鼠标和 Chromium 触屏事件操作控件。定点用例只替换剧情起点或随机结果；`wake-full` 从原版流程入口正常推进。截图位于 `.tmp/browser/`。

| 已复验 | 结果 |
| --- | --- |
| 生成产物 | 两次脚本编译和发布目录的 4,822 个生成文件逐项一致。4,821 个发布场景的标签、调用和素材引用检查通过。 |
| 旧缓存升级 | 浏览器先由旧版 Service Worker 缓存五个旧模块，升级页面后首次打开可跳过片头并停下第一格转轮。切换到新版 Service Worker 后旧缓存清理通过。 |
| 桌面鼠标 | 有声片头可播放和跳过。从新游戏进入唤醒并推进到 4 月 2 日。房间触摸、八项指令、物件调查与周转轮通过。 |
| 竖屏触控模拟 | 唤醒和房间交互通过。6 连打工结算 +2000 円，来自连击和打工天数各 +1000 円。 |
| 横屏触控模拟 | 26 个地图点位、商店购买扣款、七格转轮、2 月 10–12 日强制考试和打工解锁限制通过。 |
| 七天打工固定输入 | 7 连与 7 天打工合计 +5000 円。确认日程后金额保持，周计数只增加 1。 |

## 结局与旧版存档

- **2 月 8 日、22 日成绩分支**由原有 `S_DAY_START`、`S_08_501/503` 和 `S_08_997/998` 判定。本轮接通了 15 张结局插图、制作人员名单和返回标题。15 个分支逐一通过浏览器验收，每个用例从对应前一天进入日期循环，再由原有数值条件选中路线。矩阵用例缩短了插图停留时间。代表性用例完整执行了停留时间，刷新后核对了图鉴解锁和结局记录。
- **11 月 14 日主线结局**经同一天的 `f411` 分支进入 `S_01_1114B_00BB`。实测影片有声播放、结束进入制作人员名单并返回标题。验收提高了影片播放速率，由浏览器正常发出播放结束事件。
- **长程周目**从新游戏运行到次年 2 月 22 日结局并返回标题。实测 15,861 次推进，逐日核对了从 4 月 1 日起的 328 天及星期。其余结局由对应日期的定点用例覆盖。
- **原盘资料**。结局插图索引由 `11 2e` 取自 `LOC_AL_BN_R00` 和 `album_data`，素材来自 `A000/A00B`。主线结局的 `11 2f 8935` 指向 `A920/A935`。制作人员按 `name_data` 的 105 行时序读取 `A000/A010` 的贴图，沿用网页舞台布局和当前的 BGM 48 占位音轨。
- **旧档**。从旧场景实存转轮第 3 格、旧版已发奖和房间反应对白，再刷新并从标题继续。已停安排和原余额保留，旧版已发奖金不重复入账，房间对白正常出栈。用无版本标记的开机反应对白存档验证了命中数与返回位置。新存档和回想记录标注场景版本。兼容逻辑使用旧选项目标、旧结算文字和场景调用关系定位。
- **结局素材核查**。105 行制作人员时序与 16 个结局画面或影片均有对应文件。

复验命令沿用上面的 `WEBGAL_PLAYWRIGHT`。

```powershell
node tools/port/browser-check.mjs ending-early ending-late ending-main ending-rollover ending-matrix
node tools/port/browser-check.mjs legacy-slot-mid legacy-slot-paid legacy-room legacy-wake
node tools/port/browser-check.mjs calendar-full
```

## 交互复验命令

```powershell
$env:WEBGAL_PLAYWRIGHT = "$is/浏览器测试环境/node_modules/playwright"
node tools/port/browser-check.mjs release-upgrade opening wake-full room slot map

$env:WEBGAL_VIEW = 'portrait'
$env:WEBGAL_SLOT_SEQUENCE = '2,2,2,2,2,2,3'
node tools/port/browser-check.mjs wake room slot

Remove-Item Env:WEBGAL_SLOT_SEQUENCE
$env:WEBGAL_VIEW = 'landscape'
node tools/port/browser-check.mjs map slot slot-exams
```

`WEBGAL_SLOT_SEQUENCE` 的普通日抽取索引为补习班 0、休息 1、打工 2、外出 3。七个 2 可验证 7 连 +3000 円与 7 天打工 +2000 円。

Chromium 的 iPhone 视口模拟已通过开机、房间、转轮和主线结局。当前没有可连接的实体手机。按用户要求结束 Android 虚拟设备验收。
