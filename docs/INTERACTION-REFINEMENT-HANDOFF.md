# 《人形电脑天使心 ～只属于唧的人～》WebGAL 移植版：交互精修与深度重构交接文档

> 此页是前一轮交接。当前实现、原版命中规则勘误和复验命令见 [WebGAL 构建与交互验收](webgal-build-and-interaction.md)。

> **交接时间**：2026-11-24  
> **编写者**：资深系统架构师 / 研发搭档  
> **面向对象**：下一任负责交互精修与体验升华的高能力架构模型 / 工程师  
> **当前工程路径**：`d:\Code\Chobits`  
> **运行环境**：Node.js v24.12.0, PowerShell 7, Chrome / Edge, Python 3 HTTP Server (`http://127.0.0.1:4321`)

---

## 一、 当前工程交互状态与完成度总览

本项目旨在将 PS2 原版经典养成互动 AVG《ちょびっツ～ちぃだけのヒト～》完整移植至 WebGAL 现代 Web 端。目前底层剧本、状态机、日程系统、数值逻辑已全线打通，并在 WebGAL 之上初步搭建了四大核心微交互模块：

| 模块名称 | 对应原版逻辑 / 脚本 | 当前实现机制 | 自动化回归状态 | 当前用户体验瓶颈 |
| :--- | :--- | :--- | :--- | :--- |
| **开机沉睡探索**<br>(Wake Exploration) | `L_S_01_0401_00.txt`<br>PS2 ELF `sfunc_0401_click` (0x0015cca0) | `touch-screen.js`<br>DOM 覆层 + `chooseOption` 代理 | `WEBGAL_TEST_ENTRY=wake`<br>**Exit 0 绿灯** | 依靠 CSS 隐去原生大白选项框，但推进对白时仍有传统 AVG 框架的跳转迟滞感；热区为矩形/椭圆，未与 Pixi 精灵实现像素级网格拾取。 |
| **小唧房间身体触摸**<br>(Room Touching) | `D_room.txt` $\to$ `L_S_05_001..004`<br>ELF `0x00137e80` / `0x00135580` | `touch-screen.js` + `touch-screen.css`<br>2560x1440 舞台空间覆层 | `WEBGAL_TEST_ENTRY=roomtouch`<br>**Exit 0 绿灯** | 5 个身体部位（头顶、双耳、胸腹、双手）已校准居中，但交互形式仍是“点击热区 $\to$ 触发 choose 选项 $\to$ 对白框打字”，缺乏原作随点随娇嗔的生动微表情与即时音效。 |
| **周日程转轮排期**<br>(Weekly Slot Machine) | `W_plan.txt`<br>ELF `0x00142FD0` (`slot_bonus_check`) | `slot-machine.js` + `slot-machine.css`<br>7 轴滚轮独立 UI | `WEBGAL_TEST_ENTRY=slot`<br>**Exit 0 绿灯** | 逻辑完整（含 6/7 天奖金结算），但在高刷屏幕上滚轮动画流畅度、停轮阻尼手感仍可进一步街机化调优。 |
| **外出 26 点地图**<br>(Map Exploration) | `D_out.txt`<br>26 地点 / 3 角色事件 / 5 商店 | `map-screen.js` + `map-screen.css` | `WEBGAL_TEST_ENTRY=map`<br>**Exit 0 绿灯** | 功能完备，翻页与扣款正常。 |
| **音频输出与片头**<br>(Audio & Opening) | `opening.mp4`<br>`currentBgm`, VOCAL, SE | 原生 HTML5 Media 播放，已彻底移除 `audio-mute.js` 拦截层 | `pure_browser_verify`<br>**Exit 0 绿灯** | 首屏受限于现代浏览器 Autoplay 策略，无用户手势时需引导点击“播放片头”按钮才能出声。 |

---

## 二、 交互层深层架构缺陷剖析（为什么用户依然感到“交互有问题”）

下一任模型在接手精修时，必须跳出“自动化测试脚本绿了就行”的误区，直面**视觉小说框架与实体模拟交互之间的结构性矛盾**：

### 1. “外挂 DOM 覆层 + 选择支代理”的机制局限
- **工作机制**：
  WebGAL 底座是基于 Pixi.js（画布）+ React（UI）的标准 GalGame 引擎，原语是 `choose: 选项A:labelA | 选项B:labelB`。
  当前实现的触摸系统是在 `#root` 下动态插入一个绝对定位的 `<div id="touch-screen-layer">`，检测到场景中出现特定选项时，把原生选项框 `#chooseContainer` 设为 `opacity: 0; pointer-events: none;`，然后在小唧对应部位浮上透明按钮，点击按钮时调用 `target.click()` 代理底层选项。
- **引发的体感问题**：
  1. **响应迟滞（Latency）**：玩家点击小唧身体后，事件先经过 DOM 覆层、再触发 React 合成事件、再驱动 WebGAL 状态机跳转脚本、再加载对白、最后由底座打字机逐字输出。这与 PS2 原作“点击身体瞬间小唧即时发出微弱可爱的声响与脸红微动”相比，体感存在明显的生硬感。
  2. **覆层重绘闪烁与生命周期断裂**：每推进一句话，WebGAL 都会重新计算 StageState。如果剧本执行了跳转，选项容器消失又出现，DOM 覆层每 160ms 轮询检测，可能出现一瞬间的热区闪烁或误判。

### 2. 物理光标与视觉反馈的精细度不足
- 此前曾尝试使用 `cursor: none` 配合粉红双翼爱心光标跟随，但在桌面鼠标环境下，爱心光标有微小跟随延迟，导致用户产生“鼠标失灵、点不准”的错觉；
- 现已恢复物理鼠标，但热区反馈仅停留在简单的 CSS `scale` 和虚线框，缺乏符合《Chobits》浪漫唯美科幻画风的流光粒子、水波涟漪与按压反馈。

### 3. 立绘透明边缘与矩形碰撞检测的误差
- 小唧坐姿立绘（`chr048.png` 1440x1080）与横卧立绘（`chr068.png` 1440x1080）含有大量透明边缘与柔软垂发。
- 当前热区使用 CSS 矩形/圆角区域定位，无法做到“指尖点到头发丝不算，必须点到皮肤/耳朵才触发”的真·像素拾取（Alpha Masking）。

---

## 三、 下一任精修切入点与推荐重构方案

针对上述痛点，向接棒模型推荐以下三级精修方案：

### 方案 A：全面重构为 Pixi.js 原生画布级交互（终极推荐，彻底消除割裂）
不再在外部 DOM 搭建 HTML 按钮覆层，而是直接深入 WebGAL 的 Pixi 舞台系统：
1. **注入 Pixi 交互容器**：
   在 `R.gameplay.pixiStage` 加载小唧立绘精灵（`fig-center`）时，为小唧容器挂载透明的 `PIXI.Container` 或带有精确 Polygon 区域的交互层；
2. **像素级 Alpha 拾取**：
   利用 Pixi 内置的 hitArea（例如 `PIXI.Polygon`）或直接读取鼠标所在像素的 Alpha 值，只有当点击处是非透明像素时才算命中！
3. **优势**：
   - 彻底免除 DOM 视口计算、免除二次缩放矩阵计算；
   - 无论窗口怎么缩放、横屏竖屏，热区与立绘 100% 绝对物理锁定，0.00 像素误差；
   - 彻底摆脱 `#chooseContainer` 的隐藏与代理。

### 方案 B：体验抛光——即时音频合成与微动反馈（就地升级，低风险高回报）
保持现有 DOM 覆层，但进行高级交互润色：
1. **零延迟 WebAudio 交互反馈**：
   不等待 WebGAL 脚本跳转，在热区 `mousedown` 发生的瞬间，立即通过 WebAudio API 合成清脆灵动的触碰提示音（例如 1046Hz 高音微蜂鸣或水滴声），消除等待感；
2. **立绘呼吸微动联动**：
   在用户触碰小唧脸庞或胸腹时，通过 CSS transform 或 Pixi 对象属性对小唧进行一瞬间的柔和缩放冲击（Impact Feedback: `scale(1.02) -> scale(1)`），营造出“真的被玩家的手触碰到而微微一颤”的真实物理肉感；
3. **半透明沉浸式气泡**：
   不要将对白压在最底部的全屏黑框里，在触摸模式下将秀树与小唧的心声变成漂浮在小唧身边的半透明气泡对白。

### 方案 C：开机探索名场面沉浸度提升
1. **开机小游戏真实感**：
   4月1日夜，小唧横卧在榻榻米上（`chr068.png`）。玩家按动隐秘开关时，界面应有电流涌动或微光闪烁特效，并在第 5 次点击后触发 PS2 名台词爆发与小唧睁眼开机；
2. **提示条设计升级**：
   目前的顶部提示条为纯色圆角矩形，可替换为带有 Chobits 标志性齿轮与发光的专属 HUD 风格。

---

## 四、 核心代码资产与文件索引

| 文件路径 | 职责说明 | 关键注意点 |
| :--- | :--- | :--- |
| [port/webgal/assets/index-DTMOf1_E.js](file:///d:/Code/Chobits/port/webgal/assets/index-DTMOf1_E.js) | WebGAL 引擎核心产物 | 末尾已内建导出 `window.inspectWebGAL`、`window.inspectWebGALBacklog`；片头播放逻辑已移除静音偷跑。 |
| [port/webgal/touch-screen.js](file:///d:/Code/Chobits/port/webgal/touch-screen.js) | 触摸交互核心控制器 | 管理 `HITBOX_CONFIG`（房间正面触摸）、`WAKE_HITBOXES`（开机横卧探索）与轮询判定。 |
| [port/webgal/touch-screen.css](file:///d:/Code/Chobits/port/webgal/touch-screen.css) | 触摸与开机 HUD 样式 | `html.wake-active #chooseContainer` 隐藏大白框；管理热区呼吸灯与爱心微动。 |
| [port/webgal/slot-machine.js](file:///d:/Code/Chobits/port/webgal/slot-machine.js) | 转轮排期小游戏 | 7 轴滚轮、停轮逻辑与奖金结算（+1000/+2000 円）。 |
| [port/webgal/map-screen.js](file:///d:/Code/Chobits/port/webgal/map-screen.js) | 外出地图交互 | 26 个地点、商店与事件。 |
| [port/webgal/game/scene/L_S_01_0401_00.txt](file:///d:/Code/Chobits/port/webgal/game/scene/L_S_01_0401_00.txt) | 开机探索剧本 | 第 120-147 行挂载探索小游戏状态机（`sfunc_0401_click`）。 |
| [port/webgal/game/scene/D_room.txt](file:///d:/Code/Chobits/port/webgal/game/scene/D_room.txt) | 房间核心调度剧本 | 管理小唧正面立绘常驻、主菜单、身体触摸与物件调查入口。 |
| [local/tmp/webgal-browser-check.mjs](file:///d:/Code/Chobits/local/tmp/webgal-browser-check.mjs) | 官方全量自动化回归框架 | 使用 Node 22 原生 WebSocket 连接 Chrome CDP 进行真机测试。 |

---

## 五、 本地运行与验证基准

1. **本地 HTTP 服务**（必须在 `port/webgal` 目录运行）：
   ```powershell
   python -B -m http.server 4321 --bind 127.0.0.1 --directory port/webgal
   ```
   访问地址：`http://127.0.0.1:4321/index.html`

2. **常用自动化测试指令**：
   - 开机唤醒探索：
     ```powershell
     $env:WEBGAL_TEST_ENTRY="wake"; node local/tmp/webgal-browser-check.mjs
     ```
   - 房间身体触摸（桌面鼠标）：
     ```powershell
     $env:WEBGAL_TEST_ENTRY="roomtouch"; node local/tmp/webgal-browser-check.mjs
     ```
   - 周日程转轮排期：
     ```powershell
     $env:WEBGAL_TEST_ENTRY="slot"; node local/tmp/webgal-browser-check.mjs
     ```

3. **关键验证产物截图存档**（已保存在构件目录）：
   - 开机探索热区实机图：`C:\Users\whits\.gemini\antigravity\brain\832d17d0-6d93-402d-abf6-d34d4ec6fd48\pure_wake_verified.png`
   - 房间触摸热区实机图：`C:\Users\whits\.gemini\antigravity\brain\832d17d0-6d93-402d-abf6-d34d4ec6fd48\verified_room_touch.png`
