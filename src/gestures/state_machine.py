"""
手势状态机模块
管理两态模式 (OFF / SCROLL) 和 MOVE 子状态
"""
import time
from enum import Enum
from typing import Optional


class GestureState(Enum):
    """手势状态枚举"""
    OFF = "OFF"           # 关闭状态（不注入任何输入）
    SCROLL = "SCROLL"     # 滚动状态（允许滚动和 Pinch-to-Move）


class MoveSubState(Enum):
    """移动子状态枚举"""
    IDLE = "IDLE"         # 空闲（不在 MOVE 模式）
    PINCHING = "PINCHING" # 捏合中（等待达到 pinch_start_ms）
    MOVE = "MOVE"         # 移动模式（已达到 pinch_start_ms）


class GestureStateMachine:
    """两态手势状态机 + MOVE 子状态"""

    def __init__(self):
        # 主状态
        self.current_state = GestureState.OFF
        self.previous_state = GestureState.OFF
        self.state_start_time = time.time()
        self.last_state_change = 0

        # MOVE 子状态
        self.move_substate = MoveSubState.IDLE
        self.pinch_start_time: Optional[float] = None
        self.pinch_start_pos: Optional[tuple] = None  # 记录 pinch 开始时的手指位置(归一化坐标)
        self.pinch_start_cursor_pos: Optional[tuple] = None  # 记录 pinch 开始时的光标屏幕位置(像素)
        self.move_start_cursor_pos: Optional[tuple] = None  # 记录进入MOVE状态时的光标位置(用于点击检测)

        # 配置参数（从 config 读取）
        self.debounce_frames = 6                 # 防抖帧数
        self.mode_switch_hold_ms = 200           # 模式切换手势保持时间（毫秒）
        self.mode_switch_cooldown_ms = 500       # 模式切换冷却时间（毫秒）
        self.deadzone = 0.1                      # 手势判定死区

        # 手势保持跟踪（用于模式切换）
        self._gesture_start_time: Optional[float] = None
        self._current_mode_gesture: Optional[str] = None

        # 点击相关
        self.last_click_time = 0                 # 上次点击时间
        self.click_cooldown_ms = 600             # 点击冷却时间

    def update(self, detected_gesture: Optional[str]) -> Optional[GestureState]:
        """
        更新状态机（基于手势保持时间）

        Args:
            detected_gesture: 检测到的模式手势 ('open_palm', 'fist', None)

        Returns:
            新状态（如果状态发生变化），否则返回 None
        """
        current_time = time.time()

        # 跟踪手势保持时间（用于模式切换）
        if detected_gesture and detected_gesture in ('open_palm', 'fist'):
            if self._current_mode_gesture == detected_gesture:
                # 同一手势持续
                hold_duration_ms = (current_time - self._gesture_start_time) * 1000
                if hold_duration_ms >= self.mode_switch_hold_ms:
                    # 达到保持时间，检查是否需要切换状态
                    target_state = self._get_target_state(detected_gesture)
                    if target_state and target_state != self.current_state:
                        # 检查冷却时间
                        if (current_time - self.last_state_change) * 1000 >= self.mode_switch_cooldown_ms:
                            return self._change_state(target_state)
            else:
                # 新的手势，开始计时
                self._current_mode_gesture = detected_gesture
                self._gesture_start_time = current_time
        else:
            # 无有效手势，重置跟踪
            self._current_mode_gesture = None
            self._gesture_start_time = None

        return None

    def update_move_substate(self, is_pinching: bool, index_pos: tuple, cursor_screen_pos: Optional[tuple] = None) -> tuple:
        """
        更新 MOVE 子状态

        Args:
            is_pinching: 是否在捏合
            index_pos: 食指位置 (x, y) 归一化坐标
            cursor_screen_pos: 当前光标屏幕位置 (x, y) 像素坐标 (可选)

        Returns:
            (enter_move, exit_move) 是否进入/退出 MOVE 子状态
        """
        current_time = time.time()
        enter_move = False
        exit_move = False

        if self.current_state != GestureState.SCROLL:
            # 只有在 SCROLL 状态下才能进入 MOVE 子状态
            if self.move_substate != MoveSubState.IDLE:
                exit_move = True
            self.move_substate = MoveSubState.IDLE
            self.pinch_start_time = None
            self.pinch_start_pos = None
            self.pinch_start_cursor_pos = None
            self.move_start_cursor_pos = None
            return (enter_move, exit_move)

        if is_pinching:
            if self.move_substate == MoveSubState.IDLE:
                # 开始捏合，记录时间和位置
                self.move_substate = MoveSubState.PINCHING
                self.pinch_start_time = current_time
                self.pinch_start_pos = index_pos
                # 记录当前光标屏幕位置(用于点击检测)
                self.pinch_start_cursor_pos = cursor_screen_pos
            elif self.move_substate == MoveSubState.PINCHING:
                # 检查是否达到进入 MOVE 的条件
                pinch_duration_ms = (current_time - self.pinch_start_time) * 1000
                # TODO: 从配置读取 pinch_start_ms
                if pinch_duration_ms >= 120:
                    self.move_substate = MoveSubState.MOVE
                    # 记录进入MOVE状态时的光标位置(用于点击检测)
                    self.move_start_cursor_pos = cursor_screen_pos
                    enter_move = True
        else:
            # 松开捏合 - 在重置 pinch_start_time 之前先检查是否需要触发点击
            if self.move_substate != MoveSubState.IDLE:
                exit_move = True
            # 延迟重置，让点击检测先获取 pinch_duration
            # 注意：点击检测会在 exit_move=True 时立即执行
            # 我们在 should_trigger_click 之后才真正重置
            # 所以这里暂时不重置，而是在检测完点击后由调用方重置

        return (enter_move, exit_move)

    def reset_pinch_state(self):
        """重置捏合状态（在点击检测后调用）"""
        self.move_substate = MoveSubState.IDLE
        self.pinch_start_time = None
        self.pinch_start_pos = None
        self.pinch_start_cursor_pos = None
        self.move_start_cursor_pos = None

    def should_trigger_click(self, pinch_duration_ms: float, move_distance_px: float) -> bool:
        """
        判断是否应该触发点击

        Args:
            pinch_duration_ms: 捏合持续时间（毫秒）
            move_distance_px: 光标移动距离（像素）

        Returns:
            是否应该触发点击
        """
        current_time = time.time()

        # 检查冷却时间
        if (current_time - self.last_click_time) * 1000 < self.click_cooldown_ms:
            return False

        # 从配置读取参数（如果配置模块可用）
        try:
            from src.config.settings import config
            click_hold_ms = config.get('click', 'click_hold_ms')
            click_move_threshold_px = config.get('click', 'click_move_threshold_px')
        except:
            click_hold_ms = 350
            click_move_threshold_px = 25

        if pinch_duration_ms < click_hold_ms and move_distance_px < click_move_threshold_px:
            # 触发点击，更新冷却时间
            self.last_click_time = current_time
            return True

        return False

    def get_pinch_duration_ms(self) -> float:
        """获取当前捏合持续时间（毫秒）"""
        if self.pinch_start_time is None:
            return 0.0
        return (time.time() - self.pinch_start_time) * 1000

    def get_move_distance_px(self, current_pos: tuple) -> float:
        """
        获取从 pinch 开始到当前的移动距离（像素）
        计算归一化坐标的欧氏距离，然后转换为像素（假设屏幕宽度 1920）

        Args:
            current_pos: 当前光标位置 (x, y) 归一化坐标 (0-1)

        Returns:
            移动距离（像素）
        """
        if self.pinch_start_pos is None:
            return 0.0

        # 计算归一化坐标的欧氏距离
        dx = current_pos[0] - self.pinch_start_pos[0]
        dy = current_pos[1] - self.pinch_start_pos[1]
        normalized_distance = (dx ** 2 + dy ** 2) ** 0.5

        # 转换为像素（使用屏幕宽度作为参考，大约 1920px）
        # 这样 0.01 的归一化距离 ≈ 19px
        return normalized_distance * 1920

    def get_cursor_move_distance_px(self, current_cursor_pos: tuple) -> float:
        """
        获取从进入MOVE状态开始到当前的光标移动距离（像素）
        使用平滑后的光标屏幕位置计算,避免手指抖动影响

        Args:
            current_cursor_pos: 当前光标屏幕位置 (x, y) 像素坐标

        Returns:
            移动距离（像素）
        """
        # 优先使用 move_start_cursor_pos（进入MOVE时的位置）
        # 如果不存在（快速点击未进入MOVE），则使用 pinch_start_cursor_pos
        start_pos = self.move_start_cursor_pos if self.move_start_cursor_pos is not None else self.pinch_start_cursor_pos

        if start_pos is None or current_cursor_pos is None:
            return 0.0

        # 计算屏幕像素的欧氏距离
        dx = current_cursor_pos[0] - start_pos[0]
        dy = current_cursor_pos[1] - start_pos[1]
        return (dx ** 2 + dy ** 2) ** 0.5

    def _get_target_state(self, gesture: str) -> Optional[GestureState]:
        """
        根据手势获取目标状态

        Args:
            gesture: 手势类型

        Returns:
            目标状态
        """
        if gesture == 'open_palm':
            return GestureState.SCROLL
        elif gesture == 'fist':
            return GestureState.OFF
        return None

    def _change_state(self, new_state: GestureState) -> GestureState:
        """
        执行状态切换

        Args:
            new_state: 新状态

        Returns:
            新状态
        """
        self.previous_state = self.current_state
        self.current_state = new_state
        self.last_state_change = time.time()
        self.state_start_time = time.time()

        # 重置手势跟踪
        self._current_mode_gesture = None
        self._gesture_start_time = None

        # 切换到 OFF 时重置 MOVE 子状态
        if new_state == GestureState.OFF:
            self.move_substate = MoveSubState.IDLE
            self.pinch_start_time = None
            self.pinch_start_pos = None

        return new_state

    def get_state(self) -> GestureState:
        """获取当前状态"""
        return self.current_state

    def is_off(self) -> bool:
        """是否处于 OFF 状态"""
        return self.current_state == GestureState.OFF

    def is_scrolling(self) -> bool:
        """是否处于 SCROLL 状态"""
        return self.current_state == GestureState.SCROLL

    def is_moving(self) -> bool:
        """是否处于 MOVE 子状态"""
        return self.move_substate == MoveSubState.MOVE

    def is_pinching(self) -> bool:
        """是否正在捏合"""
        return self.move_substate in (MoveSubState.PINCHING, MoveSubState.MOVE)

    def get_state_duration(self) -> float:
        """获取当前状态持续时长（秒）"""
        return time.time() - self.state_start_time

    def get_gesture_hold_duration(self) -> float:
        """
        获取当前手势保持时长（秒）

        Returns:
            保持时长，如果没有手势则返回 0
        """
        if self._gesture_start_time is None:
            return 0
        return time.time() - self._gesture_start_time

    def reset(self):
        """重置状态机"""
        self.current_state = GestureState.OFF
        self.previous_state = GestureState.OFF
        self.state_start_time = time.time()
        self.last_state_change = time.time()
        self._current_mode_gesture = None
        self._gesture_start_time = None
        self.move_substate = MoveSubState.IDLE
        self.pinch_start_time = None
        self.pinch_start_pos = None
        self.last_click_time = 0

    def get_debug_info(self) -> dict:
        """
        获取调试信息

        Returns:
            调试信息字典
        """
        return {
            'current_state': self.current_state.value,
            'previous_state': self.previous_state.value,
            'state_duration': self.get_state_duration(),
            'current_gesture': self._current_mode_gesture,
            'gesture_hold_duration': self.get_gesture_hold_duration(),
            'switch_hold_threshold_ms': self.mode_switch_hold_ms,
            'move_substate': self.move_substate.value,
            'pinch_duration_ms': self.get_pinch_duration_ms(),
        }
