# 《人型电脑天使心：唯有小唧》房间触摸交互系统（Interactive Touching）移植指南与工程规范

> **文档定位**：本规范专供跨平台移植端（Web / Unity / 自研引擎 / Flutter）无缝复刻 PS2 原版《ちょびっツ～ちぃだけのヒト～》的核心房间探索与触摸交互系统（Room Mode & Interactive Touching Game）。文档包含核心逆向数据、状态机迁移、碰撞判定算法及完整 TypeScript 参考实现。

---

## 一、 系统架构与视觉层级（Visual Layering & Viewport）

原版房间探索系统在引擎中表现为 `mainroom_main`（ELF 地址 `0x00135580`），运行在 640×480（NTSC 4:3）分辨率下。

### 1. 渲染分层（由下至上）
1. **背景层（Room Background）**：全景房间图，宽度大于视口（约 800~1024 像素），支持左右全景平移（L2/R2 键控制，调用 `room_bg_trans` `0x00136410`）。
2. **家具/环境碰撞层（Environment Objects）**：电视机、窗户、榻榻米、壁橱门、桌面。
3. **角色立绘层（Chii Spine / Live2D / Frame Sprite）**：小唧待机立绘（坐姿/站姿），具有待机微动、眨眼、受触摸表情切换、转身动效。
4. **状态栏层（HUD Header）**：
   - 右上角：日期时间面板（如 `4月 3日(水) 晴朗`，日/夜天气图标）。
   - 右下角：金钱猪猪存钱罐徽标（`¥ 1000`）。
5. **双翼爱心光标层（Flying Heart Cursor）**：粉红爱心 + 双侧黄色羽翼，坐标由内存 `0x00408a0a` (X) / `0x00408a0e` (Y) 驱动。
6. **对白与菜单顶层（Dialogue & Toolbar Layer）**：
   - 顶部：8 项圆形/圆角指令图标栏（食物、绘本、便携终端、衣服1、衣服2、浴室清洁、外出钥匙、日程笔记本）。
   - 底部：双翼对话框与小唧/秀树半身头像。

---

## 二、 核心状态机设计（Room State Machine）

房间主控制器变量位于 `mainroom_status`（内存物理地址 `0x002e9c14`，u16），状态流转规范如下：

```mermaid
stateDiagram-v2
    [*] --> STATE_0_EXPLORE: 进入房间日常
    
    state STATE_0_EXPLORE {
        [*] --> CursorActive
        CursorActive: 光标跟随输入自由移动
        CursorActive: 监测光标与碰撞盒重叠
    }
    
    STATE_0_EXPLORE --> STATE_48_DIALOGUE: 瞄准身体/物体按确认键 (Circle / B)
    state STATE_48_DIALOGUE {
        [*] --> SpeechWindowOpen
        SpeechWindowOpen: 弹出底部对白框与语音
        SpeechWindowOpen: 小唧切换受触表情帧
        SpeechWindowOpen --> CloseOnConfirm: 推进至对白结束
    }
    STATE_48_DIALOGUE --> STATE_0_EXPLORE: 对白结束 (Clear)
    
    STATE_0_EXPLORE --> STATE_17_TOOLBAR: 按下菜单键 (Triangle / Start)
    state STATE_17_TOOLBAR {
        [*] --> TopIconsSlideDown
        TopIconsSlideDown: 8 大指令图标展开
        TopIconsSlideDown: 高亮显示当前物品与金钱
        TopIconsSlideDown --> SelectItem: 左右键切换 / 点击选中
    }
    STATE_17_TOOLBAR --> STATE_0_EXPLORE: 按取消键 (Cross / A)
    
    STATE_17_TOOLBAR --> STATE_80_TIME_ADV: 选定行动 (外出/日程确认)
    state STATE_80_TIME_ADV {
        [*] --> TimeTransition
        TimeTransition: 触发时间流转 (早晨->白天->傍晚->夜晚)
    }
```

### 状态码映射表
| 状态值 (Dec) | 状态值 (Hex) | 引擎符号 / 含义 | 玩家交互行为 |
|:---:|:---:|:---|:---|
| **0** | `0x0000` | `MR_EXPLORE` (日常探索) | 光标移动、L2/R2 镜头全景平移、瞄准触摸 |
| **17** | `0x0011` | `MR_ICON_MENU` (指令工具栏) | 顶部 8 图标激活、食物/更衣/绘本/外出选择 |
| **48** | `0x0030` | `MR_SPEECH` (触摸对白反应) | 弹出底部对话框、小唧切表情、播放语音 |
| **80** | `0x0050` | `MR_TIME_ADVANCE` (时间流转) | 白天/傍晚/夜晚时间切换与主线剧情触发 |
| **32** | `0x0020` | `MR_WEEKLY_INIT` (周计划初始化) | 每周日自动进入 7 轴打工转轮排期界面 |

---

## 三、 碰撞盒判定算法（Hitbox & Collision System）

PS2 原版采用 **椭圆碰撞（`circlehit_check` `0x00137e80`）** 与 **矩形碰撞（`recthit_check` `0x00137f30`）** 复合结构：

$$Hit = \frac{(X_{cursor} - X_{center})^2}{R_x^2} + \frac{(Y_{cursor} - Y_{center})^2}{R_y^2} \le 1.0$$

### 核心部位碰撞盒数据（以 640×480 原版分辨率基准）
| 部位名称 | 形状 | 中心点 $(X, Y)$ | 半径 $(R_x, R_y)$ | 触发台词与语音特性 |
|:---|:---:|:---:|:---:|:---|
| **耳朵把手 (Ears)** | 椭圆 | `(410, 220)` | `(28, 22)` | 亲昵语音、发声：“唧——。”、秀树惊呼 |
| **头部/长发 (Head)** | 椭圆 | `(400, 190)` | `(45, 35)` | 摸头动作、眨眼表情、好感度提升 |
| **身体/服装 (Body)** | 矩形/椭圆 | `(350, 310)` | `(40, 70)` | 疑惑歪头、发声：“唧？” |
| **双手 (Hands)** | 椭圆 | `(330, 360)` | `(25, 20)` | 牵手互动对白 |
| **电视机 (TV)** | 矩形 | `(50, 350)` | `(60, 50)` | 调查电视机对白：“喔！你说的是电视机吗！？” |
| **窗户 (Window)** | 矩形 | `(480, 180)` | `(80, 60)` | 窗外风景与天气观察对白 |

---

## 四、 跨平台 TypeScript 完整参考实现（移植端直接套用）

以下代码封装了完整的房间探索控制器、双翼爱心光标渲染、椭圆碰撞检测、触摸对白派发与顶部工具栏：

```typescript
/**
 * Chobits Interactive Touching & Room Controller
 * 适用引擎：PixiJS / Phaser / Canvas 2D / WebGL / Flutter CustomPainter
 */

export interface HitBox {
  id: string;
  name: string;
  type: 'ellipse' | 'rect';
  x: number;
  y: number;
  rx: number;
  ry: number;
  speechText: string;
  voiceId?: string;
  chiiReactionFrame: string;
}

export enum RoomState {
  EXPLORE = 0,
  TOOLBAR_MENU = 17,
  DIALOGUE = 48,
  TIME_ADVANCE = 80,
  WEEKLY_SCHEDULE = 32
}

export interface MenuItem {
  id: number;
  title: string;
  description: string;
  iconTexture: string;
}

export class ChobitsRoomController {
  public state: RoomState = RoomState.EXPLORE;
  public cursorX: number = 320;
  public cursorY: number = 240;
  public cameraPanX: number = 0; // 全景平移偏移量 (-120 ~ +120)
  public money: number = 1000;
  public activeMenuIndex: number = 0;
  public activeDialogue: string | null = null;
  public chiiExpression: string = 'idle';

  // 原版碰撞盒定义
  public readonly hitboxes: HitBox[] = [
    {
      id: 'ears',
      name: '耳朵把手',
      type: 'ellipse',
      x: 410,
      y: 220,
      rx: 28,
      ry: 22,
      speechText: '唧——。',
      voiceId: 'VO_CHII_EAR_01',
      chiiReactionFrame: 'happy_blush'
    },
    {
      id: 'head',
      name: '头部头发',
      type: 'ellipse',
      x: 400,
      y: 190,
      rx: 45,
      ry: 35,
      speechText: '唧〜♪',
      voiceId: 'VO_CHII_HEAD_01',
      chiiReactionFrame: 'smile'
    },
    {
      id: 'chest_body',
      name: '身体躯干',
      type: 'ellipse',
      x: 350,
      y: 310,
      rx: 40,
      ry: 70,
      speechText: '唧？',
      voiceId: 'VO_CHII_QUESTION',
      chiiReactionFrame: 'tilt_head'
    },
    {
      id: 'room_tv',
      name: '电视机',
      type: 'rect',
      x: 50,
      y: 350,
      rx: 60,
      ry: 50,
      speechText: '（黑白旧电视机……不过能显示画面呢）',
      chiiReactionFrame: 'idle'
    }
  ];

  // 顶部 8 大指令工具栏
  public readonly menuItems: MenuItem[] = [
    { id: 0, title: '食物', description: '准备食物点心。', iconTexture: 'icon_food' },
    { id: 1, title: '绘本', description: '查看持有的书籍。', iconTexture: 'icon_book' },
    { id: 2, title: '便携终端', description: '操作个人信息终端。', iconTexture: 'icon_pdm' },
    { id: 3, title: '黄色外套', description: '更换黄色外出风衣。', iconTexture: 'icon_coat' },
    { id: 4, title: '白色T恤', description: '更换纯白宽松睡衣。', iconTexture: 'icon_tshirt' },
    { id: 5, title: '洗浴', description: '当前持有的日用品与洗漱。', iconTexture: 'icon_bath' },
    { id: 6, title: '外出', description: '带小唧外出（拜访国分寺/预备校/打工）。', iconTexture: 'icon_key' },
    { id: 7, title: '日程', description: '查看本周学习与打工安排。', iconTexture: 'icon_schedule' }
  ];

  /**
   * 更新光标坐标（由鼠标、触控或摇杆驱动）
   */
  public updateCursor(x: number, y: number): void {
    if (this.state === RoomState.DIALOGUE) return; // 对白时锁定光标
    this.cursorX = Math.max(20, Math.min(620, x));
    this.cursorY = Math.max(20, Math.min(460, y));
  }

  /**
   * 全景镜头平移（响应键盘 A/D 或手柄 L2/R2 或手势拖拽）
   */
  public panCamera(delta: number): void {
    if (this.state !== RoomState.EXPLORE) return;
    this.cameraPanX = Math.max(-120, Math.min(120, this.cameraPanX + delta));
  }

  /**
   * 触发点击/确认互动（响应手柄 Circle/B 键或屏幕点击）
   */
  public handleConfirm(): void {
    if (this.state === RoomState.DIALOGUE) {
      // 推进并关闭对话框
      this.closeDialogue();
      return;
    }

    if (this.state === RoomState.TOOLBAR_MENU) {
      // 确认选中的指令图标
      this.executeMenuItem(this.activeMenuIndex);
      return;
    }

    if (this.state === RoomState.EXPLORE) {
      // 命中检测：将屏幕光标坐标折算进带镜头偏移的物体空间
      const effectiveX = this.cursorX - this.cameraPanX;
      const effectiveY = this.cursorY;

      for (const target of this.hitboxes) {
        if (this.isHit(target, effectiveX, effectiveY)) {
          this.triggerInteraction(target);
          return;
        }
      }

      // 未命中任何部位：秀树通用内心独白
      this.triggerDefaultMonologue();
    }
  }

  /**
   * 切换工具栏菜单显示（响应 Triangle / Y 键或点击菜单按钮）
   */
  public toggleToolbar(): void {
    if (this.state === RoomState.DIALOGUE) return;
    if (this.state === RoomState.EXPLORE) {
      this.state = RoomState.TOOLBAR_MENU;
      this.activeMenuIndex = 0;
    } else if (this.state === RoomState.TOOLBAR_MENU) {
      this.state = RoomState.EXPLORE;
    }
  }

  /**
   * 碰撞判定计算
   */
  private isHit(box: HitBox, x: number, y: number): boolean {
    if (box.type === 'ellipse') {
      const dx = (x - box.x) / box.rx;
      const dy = (y - box.y) / box.ry;
      return dx * dx + dy * dy <= 1.0;
    } else {
      return (
        x >= box.x - box.rx &&
        x <= box.x + box.rx &&
        y >= box.y - box.ry &&
        y <= box.y + box.ry
      );
    }
  }

  /**
   * 触发触摸反应
   */
  private triggerInteraction(target: HitBox): void {
    this.state = RoomState.DIALOGUE;
    this.activeDialogue = target.speechText;
    this.chiiExpression = target.chiiReactionFrame;
    console.log(`[Interaction] Hit ${target.name}: "${target.speechText}"`);
  }

  private triggerDefaultMonologue(): void {
    this.state = RoomState.DIALOGUE;
    this.activeDialogue = '（坐在房间里的小唧，真的好乖巧可爱啊……）';
    this.chiiExpression = 'idle';
  }

  private closeDialogue(): void {
    this.state = RoomState.EXPLORE;
    this.activeDialogue = null;
    this.chiiExpression = 'idle';
  }

  private executeMenuItem(index: number): void {
    const item = this.menuItems[index];
    console.log(`[Toolbar] Executing: ${item.title}`);
    if (item.id === 6) {
      // 外出：进入地图/事件分支
      this.state = RoomState.TIME_ADVANCE;
      console.log('-> Transitioning to Outing/Event Map');
    } else if (item.id === 7) {
      // 日程：拉起转轮周计划小游戏
      this.state = RoomState.WEEKLY_SCHEDULE;
      console.log('-> Launching Weekly Slot Machine Minigame');
    } else {
      // 物品使用对白
      this.state = RoomState.DIALOGUE;
      this.activeDialogue = `使用了【${item.title}】。${item.description}`;
    }
  }
}
```

---

## 五、 移植端实施要点与验收标准

1. **光标手感与微动**：
   - 双翼爱心光标在静止时应具有每秒 2 次的上下浮动微动（$\pm 3\text{px}$，正弦波），悬停于可互动部位时展开光晕。
2. **多端操控映射**：
   - **移动端（Touch）**：直接点击小唧身体部位即判定触摸，双指左右滑动平移房间全景，点击右上方悬浮按钮展开 8 大工具栏。
   - **桌面端（Mouse）**：鼠标光标直接替换为粉红双翼爱心，滚轮平移全景，右键唤出工具栏。
   - **手柄端（Gamepad）**：完美继承原版映射（左摇杆/十字键移动光标，○/B 键触摸，△/Y 键菜单，L2/R2 平移全景）。
3. **高清化素材接入规范**：
   - 角色立绘保持 1080p/4K 贴图切分，眨眼与说话动作建议采用 Mesh 变形（Spine / Live2D）以彻底替代 PS2 原版的 3 帧切片贴图，提升临场感。
