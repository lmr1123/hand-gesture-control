"""
系统滚动注入模块
使用 Quartz/CGEvent 实现系统级滚动注入和键盘注入

滚动模式：单向累积
- 手腕向上移动累积向上滚动
- 手腕向下移动累积向下滚动
- 返回原位不产生反向滚动（有方向锁定）

关闭窗口：胜利手势
- 食指和中指伸直呈 V 字，无名指和小指弯曲
- 注入 Cmd+W 键盘事件（关闭当前窗口）
"""
import time
from typing import Optional, Dict, Tuple
from collections import deque

try:
    from Quartz.CoreGraphics import (
        CGEventCreateScrollWheelEvent,
        kCGScrollEventUnitPixel,
        kCGScrollEventUnitLine,
        CGEventCreateKeyboardEvent,
        CGEventPost,
        kCGHIDEventTap,
        CGEventSetFlags
    )
    QUARTZ_AVAILABLE = True
    # 虚拟键码常量（定义自 HIToolbox/Events.h）
    kVK_Command = 0x37
    kVK_ANSI_W = 0x0D  # W 键
    kCGEventFlagMaskCommand = 0x100000
except ImportError:
    QUARTZ_AVAILABLE = False
    kVK_Command = 0x37
    kVK_ANSI_W = 0x0D
    kCGEventFlagMaskCommand = 0x100000
    print("⚠️  Quartz 模块不可用，滚动注入功能被禁用")


class ScrollInjector:
    """滚动注入器 - 支持两种模式:
    1. 分页滚动模式(默认): 手势触发一次滚动一屏/半屏,适合阅读
    2. 连续滚动模式: 手腕位置控制滚动速度
    """

    def __init__(self):
        self.enabled = False
        self.permission_granted = False

        # 滚动参数（从配置加载）
        self.deadzone = 0.05          # 移动死区阈值
        self.alpha = 0.7              # 平滑系数
        self.max_scroll = 80          # 单次最大滚动量（像素）
        self.max_hz = 30              # 最大频率限制
        self.invert_direction = False # 是否反向滚动
        self.back_cooldown_ms = 800   # 关闭窗口冷却时间（毫秒）

        # 分页滚动模式参数
        self.pagination_mode = True   # True=分页模式, False=连续模式
        self.scroll_lines = 30        # 每次滚动行数(约半屏到一屏)
        self.scroll_cooldown_ms = 1500  # 分页滚动冷却时间(毫秒)
        self.swipe_threshold = 0.15   # 触发滑动手势的位移阈值
        self.swipe_min_duration_ms = 150  # 最小滑动持续时间(毫秒)
        self.swipe_max_duration_ms = 800  # 最大滑动持续时间(毫秒)

        # 连续滚动模式状态变量
        self._base_y: Optional[float] = None     # 基准位置
        self._peak_y: Optional[float] = None      # 峰值位置
        self._direction = 0            # 当前滚动方向: 1=向下, -1=向上, 0=无
        self._last_injection_time = 0
        self._injection_count = 0
        self._count_window_start = time.time()

        # 分页滚动模式状态变量
        self._swipe_start_y: Optional[float] = None   # 滑动开始时的手腕Y位置
        self._swipe_start_time: Optional[float] = None # 滑动开始时间
        self._swipe_detected = False   # 是否检测到有效的滑动手势
        self._last_page_scroll_time = 0  # 上次分页滚动时间
        self._current_swipe_delta = 0.0  # 当前滑动距离(用于UI显示)

        # 手掌朝向检测状态
        self._current_hand_direction = None  # 当前手掌朝向: "up", "down", None
        self._hand_direction_start_time = None  # 手掌朝向开始时间
        self._required_hold_time_ms = 500  # 需要保持朝向的时间(毫秒)

        # 关闭窗口状态变量
        self._last_back_time = 0.0     # 上次关闭窗口触发时间

        # 统计数据
        self._total_injections = 0
        self._scroll_amounts = deque(maxlen=100)
        self._back_trigger_count = 0   # 关闭窗口触发次数
        self._page_scroll_count = 0    # 分页滚动次数

    def configure(self, config: Dict):
        """从配置加载参数"""
        self.deadzone = config.get('deadzone', 0.05)
        self.alpha = config.get('alpha', 0.7)
        self.max_scroll = config.get('max_scroll', 80)
        self.max_hz = config.get('max_hz', 30)
        self.invert_direction = config.get('invert_direction', False)
        self.back_cooldown_ms = config.get('back_cooldown_ms', 800)

        # 分页滚动模式配置
        self.pagination_mode = config.get('pagination_mode', True)
        self.scroll_lines = config.get('scroll_lines', 30)
        self.scroll_cooldown_ms = config.get('scroll_cooldown_ms', 1500)
        self.swipe_threshold = config.get('swipe_threshold', 0.15)
        self.swipe_min_duration_ms = config.get('swipe_min_duration_ms', 150)
        self.swipe_max_duration_ms = config.get('swipe_max_duration_ms', 800)
        self.required_hold_time_ms = config.get('required_hold_time_ms', 500)

    def set_permission(self, granted: bool):
        """设置权限状态"""
        self.permission_granted = granted
        self.enabled = granted and QUARTZ_AVAILABLE

        if not self.enabled:
            if not QUARTZ_AVAILABLE:
                print("⚠️  滚动注入功能不可用: Quartz 模块未安装")
            elif not granted:
                print("⚠️  滚动注入已禁用: 缺少辅助功能权限")

    def _detect_hand_direction(self, wrist_y: float, landmarks: list) -> Optional[str]:
        """
        检测手掌朝向(基于手指指向)

        Args:
            wrist_y: 手腕Y坐标
            landmarks: MediaPipe手部关键点

        Returns:
            "up", "down", 或 None
        """
        if not landmarks or len(landmarks) < 21:
            return None

        # 获取手腕和中指根部位置
        wrist = landmarks[0]  # 手腕
        middle_finger_mcp = landmarks[9]  # 中指根部
        middle_finger_tip = landmarks[12]  # 中指尖

        # 计算手指向量(从手腕到指尖)
        finger_vector_y = middle_finger_tip[1] - wrist[1]

        # 判断朝向
        # 负值表示手指向上(y坐标减小),正值表示手指向下
        if finger_vector_y < -0.06:  # 手指明显向上(降低阈值以提高灵敏度)
            return "up"
        elif finger_vector_y > 0.06:  # 手指明显向下(降低阈值以提高灵敏度)
            return "down"

        return None

    def inject(self, wrist_y: float, landmarks: list = None) -> bool:
        """
        根据手腕位置或手掌朝向注入滚动事件

        Args:
            wrist_y: 手腕 Y 坐标 (0-1 范围)
            landmarks: MediaPipe手部关键点(可选,用于手掌朝向检测)

        Returns:
            是否成功注入
        """
        if not self.enabled or not QUARTZ_AVAILABLE:
            return False

        current_time = time.time()

        # 根据模式选择不同的处理逻辑
        if self.pagination_mode:
            return self._inject_pagination_by_direction(wrist_y, current_time, landmarks)
        else:
            return self._inject_continuous(wrist_y, current_time)

    def _inject_pagination_by_direction(self, wrist_y: float, current_time: float, landmarks: list) -> bool:
        """
        分页滚动模式 - 基于手掌朝向检测(新方法)

        逻辑:
        1. 检测手掌朝向(手指向上=向上滚动,手指向下=向下滚动)
        2. 保持朝向达到指定时间后触发滚动
        3. 有冷却时间,避免误触

        优势:
        - 不依赖手的位置,只看朝向
        - 避免来回切换的问题
        - 更直观,符合直觉
        """
        # 检查冷却时间
        time_since_last_scroll = (current_time - self._last_page_scroll_time) * 1000
        if time_since_last_scroll < self.scroll_cooldown_ms:
            # 冷却期内
            self._current_swipe_delta = 0.0
            self._current_hand_direction = None
            self._hand_direction_start_time = None
            return False

        # 检测手掌朝向
        hand_direction = self._detect_hand_direction(wrist_y, landmarks)
        self._current_hand_direction = hand_direction

        # 如果检测到明确的朝向
        if hand_direction in ["up", "down"]:
            if self._hand_direction_start_time is None:
                # 开始计时
                self._hand_direction_start_time = current_time
                self._current_swipe_delta = 0.5 if hand_direction == "up" else -0.5  # 用于UI显示
                return False

            # 检查是否保持足够长时间
            hold_duration_ms = (current_time - self._hand_direction_start_time) * 1000
            progress = min(1.0, hold_duration_ms / self.required_hold_time_ms)

            if hold_duration_ms >= self.required_hold_time_ms:
                # 触发滚动
                # 手指向下=向上滚动(像手机), 手指向上=向下滚动
                direction = 1 if hand_direction == "down" else -1  # 手指向下→向上滚动, 手指向上→向下滚动
                if self.invert_direction:
                    direction = -direction

                success = self._inject_page_scroll(direction)

                if success:
                    self._last_page_scroll_time = current_time
                    self._page_scroll_count += 1

                # 重置状态
                self._hand_direction_start_time = None
                self._current_swipe_delta = 0.0

                return success
            else:
                # 更新进度显示
                self._current_swipe_delta = (0.5 * progress) if hand_direction == "up" else (-0.5 * progress)
                return False
        else:
            # 没有明确的朝向,重置
            self._hand_direction_start_time = None
            self._current_swipe_delta = 0.0
            return False

    def _inject_pagination(self, wrist_y: float, current_time: float) -> bool:
        """
        分页滚动模式 - 检测滑动手势,触发一次滚动一屏

        手势识别逻辑:
        1. 检测手腕快速上下移动
        2. 移动距离超过阈值
        3. 持续时间在合理范围内
        4. 有冷却时间,避免误触
        """
        # 检查冷却时间
        time_since_last_scroll = (current_time - self._last_page_scroll_time) * 1000

        if time_since_last_scroll < self.scroll_cooldown_ms:
            # 冷却时间内,不检测新的滑动手势
            # 更新当前滑动距离为0(表示冷却中)
            self._current_swipe_delta = 0.0
            return False

        # 初始化滑动开始位置
        if self._swipe_start_y is None:
            self._swipe_start_y = wrist_y
            self._swipe_start_time = current_time
            self._swipe_detected = False
            self._current_swipe_delta = 0.0
            return False

        # 计算滑动距离
        swipe_delta = wrist_y - self._swipe_start_y
        swipe_duration_ms = (current_time - self._swipe_start_time) * 1000

        # 更新当前滑动距离(用于UI显示)
        self._current_swipe_delta = swipe_delta

        # 超时重置(滑动时间太长,不是有效滑动)
        if swipe_duration_ms > self.swipe_max_duration_ms:
            self._swipe_start_y = wrist_y
            self._swipe_start_time = current_time
            self._swipe_detected = False
            self._current_swipe_delta = 0.0
            return False

        # 检测滑动手势
        if not self._swipe_detected:
            # 判断是否为有效滑动
            is_valid_swipe = (
                abs(swipe_delta) >= self.swipe_threshold and  # 距离足够
                self.swipe_min_duration_ms <= swipe_duration_ms <= self.swipe_max_duration_ms  # 时间合理
            )

            if is_valid_swipe:
                self._swipe_detected = True
                # 确定滚动方向 (手腕向上=向上滚动=负值,手腕向下=向下滚动=正值)
                direction = -1 if swipe_delta > 0 else 1
                if self.invert_direction:
                    direction = -direction

                # 执行分页滚动
                success = self._inject_page_scroll(direction)

                if success:
                    self._last_page_scroll_time = current_time
                    self._page_scroll_count += 1

                # 重置滑动状态,开始冷却期
                self._swipe_start_y = None
                self._swipe_start_time = None
                self._swipe_detected = False
                self._current_swipe_delta = 0.0

                return success

        return False

    def _inject_page_scroll(self, direction: int) -> bool:
        """
        注入分页滚动事件(滚动指定的行数)

        Args:
            direction: 滚动方向, -1=向上, 1=向下
        """
        try:
            # 使用Line单位滚动,每次滚动scroll_lines行
            # 负值=向上滚动(内容向上,查看下方内容)
            # 正值=向下滚动(内容向下,查看上方内容)
            scroll_amount = -direction * self.scroll_lines

            event = CGEventCreateScrollWheelEvent(
                None,
                kCGScrollEventUnitLine,
                1,  # 一个轴
                scroll_amount
            )

            CGEventPost(kCGHIDEventTap, event)

            direction_str = "⬆️ 向上" if direction == -1 else "⬇️ 向下"
            print(f"📄 分页滚动: {direction_str} {self.scroll_lines}行")

            # 更新统计
            self._total_injections += 1
            self._scroll_amounts.append(scroll_amount)

            return True

        except Exception as e:
            print(f"❌ 分页滚动注入失败: {e}")
            return False

    def _inject_continuous(self, wrist_y: float, current_time: float) -> bool:
        """
        连续滚动模式 - 单向累积模式(原始逻辑)
        """
        # 初始化基准位置
        if self._base_y is None:
            self._base_y = wrist_y
            self._peak_y = wrist_y
            return False

        # 计算与基准位置的位移
        delta = wrist_y - self._base_y

        # 更新峰值位置（记录最远位置）
        if abs(delta) > abs(self._peak_y - self._base_y):
            self._peak_y = wrist_y

        # 反向处理
        effective_delta = -delta if self.invert_direction else delta

        # 死区过滤
        if abs(effective_delta) < self.deadzone:
            return False

        # 计算滚动量（使用峰值位置的位移，这样返回原位不会反向滚动）
        peak_delta = self._peak_y - self._base_y
        effective_peak_delta = -peak_delta if self.invert_direction else peak_delta

        # 确定方向
        direction = 1 if effective_peak_delta > 0 else -1

        # 方向锁定：只有超出当前位移的 150% 才改变方向
        if self._direction != 0:
            if direction != self._direction:
                change_threshold = abs(effective_peak_delta) * 0.5 + self.deadzone
                # 如果反方向移动不够，保持原方向
                if abs(effective_delta) < change_threshold:
                    direction = self._direction

        self._direction = direction

        # 计算滚动量（只使用与当前方向一致的位移）
        scroll_delta = effective_peak_delta if (effective_peak_delta * direction > 0) else 0
        scroll_delta = scroll_delta * 300  # 缩放因子
        scroll_delta = max(-self.max_scroll, min(self.max_scroll, scroll_delta))

        scroll_delta_int = int(scroll_delta)
        if abs(scroll_delta_int) < 1:
            return False

        # 注入滚动事件
        try:
            event = CGEventCreateScrollWheelEvent(
                None,
                kCGScrollEventUnitPixel,
                1,
                scroll_delta_int
            )

            CGEventPost(kCGHIDEventTap, event)

            # 更新统计
            self._last_injection_time = current_time
            self._injection_count += 1
            self._total_injections += 1
            self._scroll_amounts.append(scroll_delta_int)

            return True

        except Exception as e:
            print(f"❌ 滚动注入失败: {e}")
            return False

    def _inject_close_window(self) -> bool:
        """
        注入 Cmd+W 键盘事件（关闭当前窗口）

        Returns:
            是否成功注入
        """
        try:
            # 创建 Cmd 键按下事件
            cmd_down = CGEventCreateKeyboardEvent(None, kVK_Command, True)

            # 创建 W 键按下事件（带着 Cmd 按下状态）
            w_down = CGEventCreateKeyboardEvent(None, kVK_ANSI_W, True)
            CGEventSetFlags(w_down, kCGEventFlagMaskCommand)

            # 创建 W 键抬起事件
            w_up = CGEventCreateKeyboardEvent(None, kVK_ANSI_W, False)
            CGEventSetFlags(w_up, kCGEventFlagMaskCommand)

            # 创建 Cmd 键抬起事件
            cmd_up = CGEventCreateKeyboardEvent(None, kVK_Command, False)

            # 发送事件序列
            CGEventPost(kCGHIDEventTap, cmd_down)
            CGEventPost(kCGHIDEventTap, w_down)
            CGEventPost(kCGHIDEventTap, w_up)
            CGEventPost(kCGHIDEventTap, cmd_up)

            print("❌ CLOSE TRIGGERED (Cmd+W)")
            return True

        except Exception as e:
            print(f"❌ 关闭窗口注入失败: {e}")
            return False

    def get_stats(self) -> Dict:
        """获取滚动统计信息"""
        current_time = time.time()
        if current_time - self._count_window_start >= 1.0:
            self._injection_count = 0
            self._count_window_start = current_time

        avg_scroll = 0
        if self._scroll_amounts:
            avg_scroll = sum(self._scroll_amounts) / len(self._scroll_amounts)

        delta = 0
        if self._base_y is not None and self._peak_y is not None:
            delta = self._peak_y - self._base_y

        return {
            'enabled': self.enabled,
            'permission_granted': self.permission_granted,
            'quartz_available': QUARTZ_AVAILABLE,
            'injections_per_second': self._injection_count,
            'total_injections': self._total_injections,
            'average_scroll_amount': avg_scroll,
            'current_direction': self._direction,
            'delta': delta,
        }

    def reset(self):
        """重置状态"""
        self._base_y = None
        self._peak_y = None
        self._direction = 0
        self._last_injection_time = 0
        self._injection_count = 0
        self._count_window_start = time.time()
        self._total_injections = 0
        self._scroll_amounts.clear()

        # 重置分页滚动状态
        self._swipe_start_y = None
        self._swipe_start_time = None
        self._swipe_detected = False
        self._last_page_scroll_time = 0
        self._page_scroll_count = 0
        self._current_swipe_delta = 0.0

        # 重置手掌朝向状态
        self._current_hand_direction = None
        self._hand_direction_start_time = None

    def get_info_string(self) -> str:
        """获取信息字符串"""
        if not self.enabled:
            status = "禁用"
            if not QUARTZ_AVAILABLE:
                reason = "Quartz 不可用"
            elif not self.permission_granted:
                reason = "无辅助功能权限"
            else:
                reason = "未知原因"
            return f"滚动注入: {status} ({reason})"

        if self.pagination_mode:
            return (f"📄 分页滚动模式 | "
                    f"每次: {self.scroll_lines}行 | "
                    f"冷却: {self.scroll_cooldown_ms}ms")
        else:
            stats = self.get_stats()
            return (f"滚动注入: 启用 | "
                    f"频率: {stats['injections_per_second']}/s | "
                    f"平均滚动量: {stats['average_scroll_amount']:.1f}px")

    def get_swipe_status(self) -> dict:
        """
        获取当前滑动状态(用于UI显示)

        Returns:
            dict包含:
            - is_tracking: 是否正在跟踪滑动
            - delta: 当前滑动距离(负值=向上,正值=向下)
            - progress: 滑动进度(0-1,达到阈值时为1)
            - direction: 滑动方向("up"/"down"/None)
            - cooldown_remaining: 冷却剩余时间(毫秒)
        """
        current_time = time.time()
        time_since_last_scroll = (current_time - self._last_page_scroll_time) * 1000
        cooldown_remaining = max(0, self.scroll_cooldown_ms - time_since_last_scroll)

        # 使用手掌朝向检测
        is_tracking = self._hand_direction_start_time is not None and cooldown_remaining == 0
        direction = self._current_hand_direction

        # 计算进度
        progress = 0.0
        if is_tracking and self._hand_direction_start_time:
            hold_duration_ms = (current_time - self._hand_direction_start_time) * 1000
            progress = min(1.0, hold_duration_ms / self.required_hold_time_ms)

        return {
            'is_tracking': is_tracking,
            'delta': self._current_swipe_delta,
            'progress': progress,
            'direction': direction,
            'cooldown_remaining': cooldown_remaining,
            'threshold': 1.0  # 保持手势的阈值
        }
