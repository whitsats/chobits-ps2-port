# 《Chobits ～ちぃだけのヒト～》转轮小游戏工程移植规范与复刻方案

**文档版本**：v1.0 (2026-11-22)  
**对应模块**：PS2 原作周计划转轮系统（`weekly_slot_machine` & `slot_bonus_check`）  
**面向对象**：WebGAL / Android 引擎移植团队与游戏逻辑开发

---

## 1. 业务概述与实机基准

在《Chobits ～ちぃだけのヒト～》中，周计划转轮小游戏是贯穿全游戏养成与打工周期的核心玩法：
- **触发时机**：每周初日程排期节点（从 4/8-4/14 首周起），由丝茉茉引导进入。
- **核心机制**：7 轴（周一至周日）转轮，玩家通过按键依次让 7 天的行动滚轮停下。
- **结算结果**：根据连续相同行动（连击）或打工累计天数获得金钱 Bonus，直接影响秀树存款、小唧好感度与后续剧情分支。

实机取证截屏（原生 640×480）：
- 轮盘转动：`local/ps2/shots/slot_game_02_spinning.png`
- 停轮操作：`local/ps2/shots/slot_game_stopped_4.png`、`slot_game_stopped_7.png`
- 结算与金额变动：`local/ps2/shots/slot_game_03_bonus_result.png`（4 连外出，金钱 1000 円 -> 1100 円，奖励 100 円）

---

## 2. 状态机与流程图

```mermaid
flowchart TD
    Init["初始化 (weekly_init)<br/>加载周历 UI、小唧立绘与存钱罐"] --> Spin["7 轴滚轮启动高速旋转 (weekly_slot_machine)<br/>丝茉茉提示：'按下 ○ 键，一天一天地让滚轮停下吧——！'"]
    Spin --> WaitKey["等待玩家按键 (Circle / 触摸点击)"]
    WaitKey --> StopOne["当前轴锁定停轮，光标右移<br/>播放停轮音效 (SE: 0x600)"]
    StopOne --> CheckAll{"7 轴是否全部停止？"}
    CheckAll -- 否 --> WaitKey
    CheckAll -- 是 --> CalcBonus["结算判定 (slot_bonus_check)<br/>计算连续匹配数与打工天数"]
    CalcBonus --> ApplyMoney["金钱结算与猪猪存钱罐数值刷新<br/>播放奖励音效 (SE: 0x900)"]
    ApplyMoney --> ChiiAction["小唧切帧动作 + 丝茉茉播报奖励台词"]
    ChiiAction --> Finish["日程定格，进入该周行动循环 (weekly_menu_finish)"]
```

---

## 3. 图标与行动定义

每周 7 天（Mon..Sun）对应数组索引 0..6，每个槽位可出现 4 种基础行动：

| 行动 ID | 行动名称 | 日文原名 | 卡片色系 | 说明 |
| :---: | :---: | :---: | :---: | :--- |
| `0` | **预备校** | 予備校 | 黄色 | 补习复读学业，提升秀树应试能力 |
| `1` | **休息** | お休み | 绿色 | 在家陪伴小唧，恢复状态与互动 |
| `2` | **打工** | バイト | 粉色 | 出外打工赚钱，触发打工剧情 |
| `3` | **外出** | 外出 | 橙色/蓝色 | 街头探索、拜访新保/国分寺等 |

---

## 4. 奖励判定算法与数值表（反汇编严密还原）

判定函数对应原版 `slot_bonus_check`（`0x00142FD0`），包含两项独立计算：

### 4.1 规则一：连续相同项目匹配（Streak Bonus）
遍历 7 天行动序列 `actions[0..6]`，计算出现的最大连续相同行动长度 $L$：

$$\text{Bonus}_1 = \begin{cases} 
100 \text{ 円}, & L = 4 \\ 
500 \text{ 円}, & L = 5 \\ 
1000 \text{ 円}, & L = 6 \\ 
3000 \text{ 円}, & L = 7 \text{（全周同行动大满贯）} \\ 
0 \text{ 円}, & L < 4 
\end{cases}$$

实机对白对应：
- $L=4$：“４连消除奖励 １００元！”
- $L=5$：“５连消除奖励 ５００元！”
- $L=6$：“６连消除奖励 １０００元！”
- $L=7$：“７连消除奖励 ３０００元！”

### 4.2 规则二：打工累计天数奖励（Chi Bonus）
统计 7 天中行动为“打工”（`ID = 2`）的总天数 $K$：

$$\text{Bonus}_2 = \begin{cases} 
100 \text{ 円}, & K = 3 \\ 
300 \text{ 円}, & K = 4 \\ 
500 \text{ 円}, & K = 5 \\ 
1000 \text{ 円}, & K = 6 \\ 
2000 \text{ 円}, & K = 7 \\ 
0 \text{ 円}, & K < 3 
\end{cases}$$

### 4.3 总奖励与金钱结算
$$\text{TotalBonus} = \text{Bonus}_1 + \text{Bonus}_2$$
$$\text{CurrentMoney} \leftarrow \text{CurrentMoney} + \text{TotalBonus}$$

---

## 5. 跨平台复刻参考实现（TypeScript / JavaScript）

供 WebGAL / Android 引擎移植端直接封装复用：

```typescript
export enum ActionType {
  Yobikou = 0, // 予備校
  Oyasumi = 1, // お休み
  Baito = 2,   // バイト
  Gaishutsu = 3 // 外出
}

export interface SlotResult {
  actions: ActionType[];
  streakLen: number;
  streakAction?: ActionType;
  baitoDays: number;
  bonusStreak: number;
  bonusBaito: number;
  totalBonus: number;
  messageLines: string[];
}

export class WeeklySlotMachine {
  /**
   * 判定周转轮结果并返回奖金与台词
   */
  public static calculateResult(actions: ActionType[]): SlotResult {
    if (actions.length !== 7) {
      throw new Error("Weekly schedule must contain exactly 7 days.");
    }

    // 1. 计算最大连续长度
    let maxStreak = 1;
    let currentStreak = 1;
    let streakAction = actions[0];

    for (let i = 1; i < actions.length; i++) {
      if (actions[i] === actions[i - 1]) {
        currentStreak++;
        if (currentStreak > maxStreak) {
          maxStreak = currentStreak;
          streakAction = actions[i];
        }
      } else {
        currentStreak = 1;
      }
    }

    // 2. 统计打工天数
    const baitoDays = actions.filter(a => a === ActionType.Baito).length;

    // 3. 计算 Streak Bonus
    let bonusStreak = 0;
    if (maxStreak === 4) bonusStreak = 100;
    else if (maxStreak === 5) bonusStreak = 500;
    else if (maxStreak === 6) bonusStreak = 1000;
    else if (maxStreak === 7) bonusStreak = 3000;

    // 4. 计算 Baito Bonus
    let bonusBaito = 0;
    if (baitoDays === 3) bonusBaito = 100;
    else if (baitoDays === 4) bonusBaito = 300;
    else if (baitoDays === 5) bonusBaito = 500;
    else if (baitoDays === 6) bonusBaito = 1000;
    else if (baitoDays === 7) bonusBaito = 2000;

    const totalBonus = bonusStreak + bonusBaito;
    const messageLines: string[] = [];

    if (totalBonus > 0) {
      messageLines.push("太棒了！");
      if (bonusStreak > 0) {
        messageLines.push(`${maxStreak}连消除奖励 ${bonusStreak}元！`);
      }
      if (bonusBaito > 0) {
        messageLines.push(`打工努力奖励 ${bonusBaito}元！`);
      }
    } else {
      messageLines.push("这一周的日程决定了！");
      messageLines.push("要打起精神好好加油哦！");
    }

    return {
      actions,
      streakLen: maxStreak,
      streakAction,
      baitoDays,
      bonusStreak,
      bonusBaito,
      totalBonus,
      messageLines
    };
  }
}
```

---

## 6. UI 与动效移植要点

1. **滚轮视觉效果**：
   - 每个槽位（Mon..Sun）内部采用纵向 `translateY` 循环动画（速度约 800px/s），产生动感模糊效果；
   - 停轮时施加一个微小的惯性回弹（Overshoot Easing，向上越过 6px 再回弹锁定），复刻 PS2 物理手感。
2. **音效映射（来自 `local/assets/audio/`）**：
   - 滚轮持续旋转：循环短音效；
   - 单轴停轮按键：`SE_0x600`（清脆咔哒声）；
   - 全部停轮达成连击：`SE_0x900`（欢快奖励判定音效）；
   - 金钱累加猪猪动效：金币叮当声。
3. **触控与移动端适配**：
   - PS2 原版是按 Circle 依次停轮；在 WebGAL / Android 触控屏上，可设计为**点击屏幕任意区域**或**直接点击对应星期卡片**停轮，支持跳过与快速结算。
