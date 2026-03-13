# 手势滚动器 (Gesture Scroller)

基于摄像头和 MediaPipe 的手势识别工具，用于 macOS 平台。

## 功能特性

- ✅ 打开摄像头并实时捕获视频
- ✅ 使用 MediaPipe Hands 进行手部检测（最多跟踪 1 只手）
- ✅ 实时显示 FPS、手部检测状态和关键点坐标
- ✅ 可视化手部关键点和连接线
- ✅ **两态手势状态机 + Pinch-to-Move**: OFF / SCROLL
- ✅ **手势保持模式**: 保持手势 200ms 触发模式切换
- ✅ **冷却时间**: 状态切换后 500ms 冷却期
- ✅ 屏幕显示当前状态和手势保持进度条
- ✅ 自动检测 macOS 相机和辅助功能权限
- ✅ **Pinch-to-Move 鼠标控制**:
  - 捏合（食指+拇指）按住 120ms 进入 MOVE 模式
  - 移动食指控制光标位置
  - 快速捏合（<350ms，移动<25px）触发点击
  - 点击冷却时间 600ms
- ✅ **系统滚动注入**: 使用 Quartz/CGEvent 实现系统级滚动
  - 仅在 SCROLL 状态且有辅助功能权限时启用
  - 单向累积模式：返回原位不会反向滚动
  - 频率限制 <=30Hz
  - MOVE 子状态时暂停滚动
- ✅ **V Sign 关闭窗口**: 食指中指伸直呈 V 字触发关闭窗口
  - 注入 Cmd+W 键盘事件
  - 800ms 冷却时间避免连发
  - 优先级最高（覆盖其他手势）
- ✅ 权限缺失时自动禁用输入注入功能

## 系统要求

- macOS 10.15+
- Python 3.10+ (推荐使用 pyenv 安装)
- 摄像头设备

## macOS 权限设置

程序启动时会自动检测以下权限：

### 1. 相机权限
**路径**: 系统设置 → 隐私与安全性 → 相机

**操作**: 确保「终端」(Terminal) 的开关已打开

**影响**: 没有相机权限时，程序无法打开摄像头

### 2. 辅助功能权限
**路径**: 系统设置 → 隐私与安全性 → 辅助功能

**操作**: 确保「终端」(Terminal) 的开关已打开

**影响**:
- **有权限**: 可以使用系统滚动注入和鼠标控制功能
- **无权限**: 自动进入 `INJECTION_DISABLED` 状态，手势检测功能正常运行

**注意**: 修改权限后需要重启终端应用程序

## 安装步骤

### 1. 安装 Python 3.10 (推荐使用 pyenv)

```bash
# 安装 pyenv (如果未安装)
brew install pyenv

# 安装 Python 3.10
pyenv install 3.10.16
pyenv global 3.10.16
```

### 2. 创建虚拟环境

```bash
cd /Users/liminrong/手势刷屏
~/.pyenv/versions/3.10.16/bin/python -m venv venv310
```

### 3. 激活虚拟环境

```bash
source venv310/bin/activate
```

### 4. 安装依赖 (MediaPipe 需要从 Google 索引安装)

```bash
pip install opencv-python
pip install 'mediapipe>=0.10.0,<0.10.10' --find-links https://google.github.io/mediapipe/
pip install numpy
pip install pyobjc-core pyobjc-framework-Quartz
```

或者使用 requirements.txt:

```bash
pip install -r requirements.txt
```

### 5. 设置系统权限

按照上述「macOS 权限设置」说明，授予终端相机和辅助功能权限

## 运行

```bash
source venv310/bin/activate
python main.py
```

### 启动输出示例

```
==================================================
🎯 手势滚动器 - 初始化 (两态模式 + Pinch-to-Move)
==================================================

==================================================
🔍 检测系统权限...
==================================================
✅ 相机权限: 已授予
✅ 辅助功能权限: 已授予
   输入注入功能: ✅ 已启用

==================================================
🔍 打开摄像头 device_id=0, backend=1200...
   发现Mac 内置摄像头 device_id=0: 1280x720
   选择 Mac 内置摄像头: device_id=0, 分辨率=1280x720
✅ 摄像头已打开
   设备ID: 0
   分辨率: 1280x720
✅ MediaPipe Hands 已初始化 (legacy API)
   最大手部数: 1
   检测置信度: 0.7
==================================================
✅ 初始化完成
   模式控制: Open Palm→SCROLL, Fist→OFF
   Pinch-to-Move: 捏合按住移动光标，快速捏合点击
   V Sign: 关闭窗口
   手势保持: 200ms 切换模式
   冷却时间: 500ms
==================================================
```

### 退出程序

在摄像头窗口中按 `q` 键或在终端按 `Ctrl+C`

## 手势控制

| 手势 | 动作 | 说明 |
|------|------|------|
| ✋ Open Palm (张开手掌) | → SCROLL | 保持 200ms 触发滚动状态 |
| ✊ Fist (握拳) | → OFF | 保持 200ms 关闭所有输入注入 |
| 👌 Pinch (食指+拇指捏合) | 移动/点击 | 按住 120ms 进入 MOVE，快速捏合触发点击 |
| ✌️ Victory (V字) | 关闭窗口 | 食指和中指伸直呈 V 字，触发 Cmd+W |

**手势优先级**: Fist (OFF) > V Sign (关闭窗口) > Pinch (移动/点击) > Open Palm (SCROLL)

### 两态模式说明

#### OFF 模式（⏹️ 红色）
- **触发方式**: 握拳 (✊) 保持 200ms
- **功能**: 禁用所有输入注入
- **用途**: 休息状态或不需要控制时

#### SCROLL 模式（📜 绿色）
- **触发方式**: 张开手掌 (✋) 保持 200ms
- **功能**:
  - 根据手腕上下位置进行滚动
  - 支持 Pinch-to-Move（捏合移动光标）
- **MOVE 子状态**: 捏合时暂停滚动，进入光标控制模式

### Pinch-to-Move 详解

#### 进入 MOVE 模式
1. 先进入 SCROLL 模式（张开手掌）
2. 食指和拇指捏合（靠近）
3. 保持捏合 120ms，屏幕显示 "🖱️ MOVE ACTIVE"
4. 移动食指控制光标

#### 快速点击
- 捏合后快速松开（<350ms）
- 且光标移动距离 <25px
- 触发鼠标左键点击
- 屏幕显示 "🖱️ CLICK TRIGGERED"

#### 冷却时间
- 点击后 600ms 冷却期
- 冷却期内可以继续 MOVE，但不触发点击

### 滚动控制

**滚动模式：单向累积**

在 SCROLL 状态下（且不在 MOVE 子状态）：
- 手腕向上移动累积向上滚动
- 手腕向下移动累积向下滚动
- 返回原位不会产生反向滚动（方向锁定）

**使用技巧**：
- 想向下滚动：手掌向下挥动
- 想向上滚动：手掌向上挥动
- 想停止滚动：握拳切换到 OFF 状态
- 想控制光标：在 SCROLL 状态下捏合手指

### V Sign 关闭窗口控制

**触发条件**：
- 食指和中指伸直
- 无名指和小指弯曲
- 拇指可以任意位置
- 需要辅助功能权限
- **优先级最高**，覆盖其他手势

**使用场景**：
- 关闭微信详情页，返回列表页
- 关闭浏览器标签页
- 任何支持 Cmd+W 的应用

**冷却时间**: 800ms，避免连发

## 配置文件

配置文件位于 `~/.gesture_scroller/config.json`，首次运行会自动创建。

```json
{
  "camera": {
    "device_id": 0,
    "width": 1280,
    "height": 720,
    "fps": 30
  },
  "tracking": {
    "max_hands": 1,
    "min_detection_confidence": 0.7,
    "min_tracking_confidence": 0.5,
    "model_complexity": 1
  },
  "gestures": {
    "debounce_frames": 6,
    "mode_switch_hold_ms": 200,
    "mode_switch_cooldown_ms": 500,
    "deadzone": 0.1,
    "finger_threshold_extended": 0.7,
    "finger_threshold_curled": 0.3,
    "thumb_threshold": 0.5,
    "pinch_threshold": 0.08
  },
  "move": {
    "pinch_start_ms": 120,
    "cursor_smoothing_alpha": 0.3,
    "edge_padding_px": 30,
    "tracking_lost_timeout_ms": 500
  },
  "click": {
    "click_hold_ms": 350,
    "click_move_threshold_px": 25,
    "click_cooldown_ms": 600
  },
  "injection": {
    "deadzone": 0.01,
    "alpha": 0.3,
    "max_scroll": 50,
    "max_hz": 30,
    "invert_direction": false,
    "back_cooldown_ms": 800
  },
  "display": {
    "show_landmarks": true,
    "show_connections": true,
    "mirror_display": true,
    "show_state": true
  },
  "permissions": {
    "camera_status": "unknown",
    "accessibility_status": "unknown",
    "injection_allowed": false
  }
}
```

### 配置字段说明

#### 手势配置 (`gestures`)
- `debounce_frames`: 防抖帧数，连续 N 帧一致才触发状态切换 (默认: 6)
- `mode_switch_hold_ms`: 模式切换手势保持时间（毫秒）(默认: 200)
- `mode_switch_cooldown_ms`: 模式切换冷却时间（毫秒）(默认: 500)
- `deadzone`: 手势判定死区 (默认: 0.1)
- `pinch_threshold`: 捏合判定阈值（食指尖与拇指尖距离）(默认: 0.08)

#### 移动配置 (`move`)
- `pinch_start_ms`: 捏合持续多久进入 MOVE 子状态（毫秒）(默认: 120)
- `cursor_smoothing_alpha`: 光标平滑系数，0-1，越小越平滑 (默认: 0.3)
- `edge_padding_px`: 边缘内边距（像素），防止光标卡在边缘 (默认: 30)
- `tracking_lost_timeout_ms`: 追踪丢失超时（毫秒）(默认: 500)

#### 点击配置 (`click`)
- `click_hold_ms`: 快速点击最大持续时间（毫秒）(默认: 350)
- `click_move_threshold_px`: 快速点击最大移动距离（像素）(默认: 25)
- `click_cooldown_ms`: 点击冷却时间（毫秒）(默认: 600)

#### 滚动注入配置 (`injection`)
- `deadzone`: 移动死区阈值 (默认: 0.01)
- `alpha`: 平滑系数 (默认: 0.3)
- `max_scroll`: 单次最大滚动量（像素）(默认: 50)
- `max_hz`: 最大注入频率 (默认: 30)
- `invert_direction`: 是否反向滚动 (默认: false)
- `back_cooldown_ms`: 关闭窗口冷却时间（毫秒）(默认: 800)

## 测试 Pinch-to-Move

### 测试滚动

1. **确保辅助功能权限已授予**
   - 系统设置 → 隐私与安全性 → 辅助功能 → 确保「终端」已打开
   - 重启终端应用程序

2. **打开微信或浏览器**
   - 打开任意聊天窗口、公众号文章或长网页

3. **启动手势滚动器**
   ```bash
   source venv310/bin/activate
   python main.py
   ```

4. **开始测试 SCROLL 模式**
   - 张开手掌 (✋) 并保持 200ms → 状态切换到 SCROLL
   - 在 SCROLL 状态下：
     - 手腕**向下挥动** → 内容**向下滚动**
     - 手腕**向上挥动** → 内容**向上滚动**
   - 握拳 (✊) 保持 200ms → 状态切换到 OFF，停止滚动

### 测试 Pinch-to-Move（鼠标控制）

1. **打开微信列表页或任何需要点击的应用**
   - 微信聊天列表、Finder、Dock 等

2. **确保已在 SCROLL 模式**
   - 如果在 OFF 模式，先张开手掌切换到 SCROLL

3. **测试光标移动**
   - 食指和拇指**捏合**（靠近）
   - 保持捏合约 120ms，屏幕显示 "🖱️ MOVE ACTIVE"
   - 移动**食指**控制光标位置
   - 光标会跟随食指移动，带平滑处理

4. **测试快速点击**
   - 捏合后**快速松开**（<350ms）
   - 如果光标移动距离 <25px
   - 屏幕显示 "🖱️ CLICK TRIGGERED"
   - 光标位置会触发一次鼠标左键点击

5. **退出测试**
   - 握拳 (✊) 保持 200ms → 切换回 OFF 模式

**提示**:
- 光标移动有 30px 边缘内边距，防止光标卡在边缘
- 如果光标抖动，可以调整 `move.cursor_smoothing_alpha`（越小越平滑）
- 如果捏合检测不灵敏，可以调整 `gestures.pinch_threshold`（越大越容易触发）

## 常见问题

### 1. 摄像头无法打开

**错误信息**: `❌ 摄像头打开失败 (device_id=0)`

**解决方案**:
- 系统设置 > 隐私与安全性 > 摄像头 > 确保「终端」开关已打开
- 重启终端应用程序

### 2. 辅助功能权限检测失败

**错误信息**: `⚠️  ACCESSIBILITY PERMISSION MISSING (injection disabled)`

**说明**: 这不是错误，程序仍然可以正常运行手势检测功能

**如需启用输入注入**:
- 系统设置 > 隐私与安全性 > 辅助功能 > 确保「终端」开关已打开
- 重启终端应用程序
- 重新运行程序

### 3. 捏合检测不灵敏

**解决方案**:
- 调整 `gestures.pinch_threshold`（增大阈值更容易触发）
- 确保食指和拇指指尖在摄像头视野内
- 增加环境亮度

### 4. 光标控制不灵敏

**解决方案**:
- 确认已授予辅助功能权限并重启终端
- 确认状态已切换到 SCROLL
- 使用食指指尖（landmark 8）控制光标

**调整光标参数**:
- 光标抖动: 减小 `move.cursor_smoothing_alpha` (如 0.2)
- 光标移动太慢: 增大 `move.cursor_smoothing_alpha` (如 0.5)
- 光标卡在边缘: 增大 `move.edge_padding_px` (如 50)

### 5. 点击不触发

**解决方案**:
- 捏合后快速松开（<350ms）
- 确保松开时光标移动距离 <25px
- 检查是否在点击冷却期内（600ms）

**调整点击参数**:
- 点击太容易触发: 减小 `click.click_hold_ms`
- 点击不容易触发: 增大 `click.click_hold_ms`
- 移动时误触发点击: 减小 `click.click_move_threshold_px`

## 项目结构

```
手势刷屏/
├── src/
│   ├── __init__.py
│   ├── app/
│   │   ├── __init__.py
│   │   └── gesture_scroller.py    # 应用入口（两态模式 + Pinch-to-Move）
│   ├── camera/
│   │   ├── __init__.py
│   │   └── camera.py              # 摄像头管理
│   ├── config/
│   │   ├── __init__.py
│   │   └── settings.py            # 配置管理
│   ├── gestures/                  # 手势模块
│   │   ├── __init__.py
│   │   ├── state_machine.py       # 两态状态机 + MOVE 子状态
│   │   └── recognizer.py          # 手势识别（含 Pinch 检测）
│   ├── injection/                 # 输入注入模块
│   │   ├── __init__.py
│   │   ├── scroll_injector.py     # 滚动注入
│   │   └── mouse_injector.py      # 鼠标移动和点击注入（新增）
│   ├── permissions/
│   │   ├── __init__.py
│   │   └── detector.py            # 权限检测
│   └── tracking/
│       ├── __init__.py
│       └── hand_tracker.py        # 手势追踪
├── venv310/                        # Python 3.10 虚拟环境
├── main.py                         # 主入口
├── requirements.txt                # 依赖列表
└── README.md                       # 说明文档
```

## 许可证

MIT License
