"""
手势滚动器应用入口
两态模式 + Pinch-to-Move: OFF / SCROLL
"""
import cv2
import time
import sys
import numpy as np
import ctypes
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.camera import Camera
from src.tracking import HandTracker
from src.config import config
from src.permissions import PermissionDetector
from src.gestures import GestureStateMachine, GestureRecognizer
from src.injection import ScrollInjector, MouseInjector
from src.hud import HUDWindow, PYQT5_AVAILABLE, get_hud_instance, cleanup_hud


class GestureScroller:
    """手势滚动器主类 - 两态模式 + Pinch-to-Move"""

    # 窗口配置
    WINDOW_NAME = 'Gesture Scroller'
    WINDOW_POSITION = 'top-left'  # 摄像头窗口位置（避免与右上角的HUD重叠）

    def __init__(self):
        self.camera = Camera()
        self.tracker = None
        self.permission_detector = PermissionDetector()
        self.state_machine = GestureStateMachine()
        self.gesture_recognizer = GestureRecognizer()
        self.scroll_injector = ScrollInjector()
        self.mouse_injector = MouseInjector()

        # HUD - 优先使用PyQt5，否则使用终端模式
        self.pyqt5_hud = None
        self.hud = HUDWindow()  # 终端模式备用
        self.use_pyqt5_hud = False

        self.running = False
        self.last_print_time = time.time()
        self.print_interval = 1.0  # 每秒打印一次
        self.injection_disabled = False  # 注入功能禁用标志
        self.last_action = "-"  # 最后执行的动作
        self.last_hud_update = time.time()  # 上次HUD更新时间

        # 胜利手势状态（用于关闭窗口）
        self._last_back_time = 0.0
        self._back_cooldown_ms = 800

        # 点击反馈动画状态
        self._click_feedback = []  # 存储点击反馈信息 [(x, y, start_time), ...]
        self._click_feedback_duration = 0.5  # 反馈显示时长(秒)

        # 配置热更新支持
        self._last_config_check_time = time.time()
        self._config_check_interval = 0.5  # 每0.5秒检查一次配置更新

        # 从配置加载参数
        self._load_config()

        # 注册配置重载回调
        config.add_reload_callback(self._on_config_reload)

    def _load_gesture_config(self):
        """从配置加载手势参数"""
        self.state_machine.debounce_frames = config.get('gestures', 'debounce_frames')
        self.state_machine.mode_switch_hold_ms = config.get('gestures', 'mode_switch_hold_ms')
        self.state_machine.mode_switch_cooldown_ms = config.get('gestures', 'mode_switch_cooldown_ms')
        self.state_machine.deadzone = config.get('gestures', 'deadzone')
        self.gesture_recognizer.finger_threshold_extended = config.get('gestures', 'finger_threshold_extended')
        self.gesture_recognizer.finger_threshold_curled = config.get('gestures', 'finger_threshold_curled')
        self.gesture_recognizer.thumb_threshold = config.get('gestures', 'thumb_threshold')
        self.gesture_recognizer.pinch_threshold = config.get('gestures', 'pinch_threshold')

    def _load_config(self):
        """从配置加载所有参数"""
        self._load_gesture_config()

        # 加载HUD配置
        hud_config = config.get('hud')
        self.hud.configure(hud_config or {})

        # 尝试使用PyQt5 HUD
        if PYQT5_AVAILABLE and hud_config.get('enabled', False):
            try:
                self.pyqt5_hud = get_hud_instance()
                if self.pyqt5_hud:
                    self.pyqt5_hud.configure(hud_config or {})
                    self.use_pyqt5_hud = True
                    print("✅ 将使用 PyQt5 图形HUD")
            except Exception as e:
                print(f"⚠️ PyQt5 HUD 初始化失败，使用终端模式: {e}")
                self.use_pyqt5_hud = False

        # 加载滚动注入配置
        injection_config = {
            'deadzone': config.get('injection', 'deadzone'),
            'alpha': config.get('injection', 'alpha'),
            'max_scroll': config.get('injection', 'max_scroll'),
            'max_hz': config.get('injection', 'max_hz'),
            'invert_direction': config.get('injection', 'invert_direction'),
            'back_cooldown_ms': config.get('injection', 'back_cooldown_ms'),
            # 分页滚动模式参数
            'pagination_mode': config.get('injection', 'pagination_mode'),
            'scroll_lines': config.get('injection', 'scroll_lines'),
            'scroll_cooldown_ms': config.get('injection', 'scroll_cooldown_ms'),
            'required_hold_time_ms': config.get('injection', 'required_hold_time_ms'),
            'swipe_threshold': config.get('injection', 'swipe_threshold'),
            'swipe_min_duration_ms': config.get('injection', 'swipe_min_duration_ms'),
            'swipe_max_duration_ms': config.get('injection', 'swipe_max_duration_ms'),
        }
        self.scroll_injector.configure(injection_config)

        # 加载鼠标注入配置
        mouse_config = {
            'cursor_smoothing_alpha': config.get('move', 'cursor_smoothing_alpha'),
            'edge_padding_px': config.get('move', 'edge_padding_px'),
            'tracking_lost_timeout_ms': config.get('move', 'tracking_lost_timeout_ms'),
        }
        self.mouse_injector.configure(mouse_config)

        # 加载点击配置
        self.state_machine.click_cooldown_ms = config.get('click', 'click_cooldown_ms')

    def _on_config_reload(self, new_config: dict):
        """配置重载回调函数"""
        print("🔄 重新加载配置中...")
        self._load_config()

    def check_permissions(self) -> bool:
        """
        检测系统权限

        Returns:
            是否可以继续运行（相机权限必须）
        """
        print("\n" + "=" * 50)
        print("🔍 检测系统权限...")
        print("=" * 50)

        # 检测所有权限
        permissions = self.permission_detector.check_all()

        # 打印权限状态
        self.permission_detector.print_status(permissions)

        # 更新配置
        config.set('permissions', 'camera_status', value=permissions['camera'].value)
        config.set('permissions', 'accessibility_status', value=permissions['accessibility'].value)
        config.set('permissions', 'injection_allowed', value=permissions['injection_enabled'])

        # 设置注入禁用标志
        self.injection_disabled = not permissions['injection_enabled']

        # 配置注入器
        self.scroll_injector.set_permission(permissions['injection_enabled'])
        self.mouse_injector.set_permission(permissions['injection_enabled'])

        if self.injection_disabled:
            print("\n⚠️  ACCESSIBILITY PERMISSION MISSING (injection disabled)")
            print("   原因: 缺少辅助功能权限")
            print("   手势检测功能正常运行")

        return True  # 即使没有辅助功能权限，也可以运行（只是禁用注入）

    def initialize(self) -> bool:
        """初始化各个组件"""
        print("=" * 50)
        print("🎯 手势滚动器 - 初始化 (两态模式 + Pinch-to-Move)")
        print("=" * 50)

        # 1. 检测权限
        if not self.check_permissions():
            return False

        # 2. 打开摄像头
        if not self.camera.open():
            return False

        # 3. 初始化手势追踪
        try:
            self.tracker = HandTracker()
        except Exception as e:
            print(f"❌ 初始化手势追踪失败: {e}")
            self.camera.close()
            return False

        # 4. 启动HUD窗口
        if self.use_pyqt5_hud and self.pyqt5_hud:
            self.pyqt5_hud.start()
            print(f"✅ PyQt5 HUD 窗口已启动 (位置: {self.pyqt5_hud.position})")
        elif self.hud.enabled:
            self.hud.start()
            print(f"✅ HUD 状态显示已启用 (终端模式, 位置: {self.hud.position})")

        # 5. 创建并定位摄像头窗口
        self._setup_camera_window()

        print("=" * 50)
        print("✅ 初始化完成")
        print(f"   模式控制: Open Palm→SCROLL, Fist→OFF")
        print(f"   Pinch-to-Move: 捏合按住移动光标，快速捏合点击")
        print(f"   V Sign: 关闭窗口")
        print(f"   手势保持: {self.state_machine.mode_switch_hold_ms}ms 切换模式")
        print(f"   冷却时间: {self.state_machine.mode_switch_cooldown_ms}ms")
        if self.injection_disabled:
            print("⚠️  运行模式: 仅手势检测 (注入功能已禁用)")
        print("=" * 50)
        return True

    def process_gestures(self):
        """处理手势识别和状态机更新"""
        # 获取手部关键点
        landmarks = self.tracker.get_landmarks()

        current_time = time.time()
        tracking_detected = landmarks and len(landmarks) > 0

        # 用于日志输出的手势名称
        gesture_log = None

        if tracking_detected:
            # 检查 landmarks 是否有足够的数据（至少21个关键点）
            if len(landmarks[0]) < 21:
                # 无手部检测时重置注入器
                self.scroll_injector.reset()
                self.mouse_injector.reset()
                return gesture_log

            # 优先检测 V Sign（最高优先级）
            action_gesture = self.gesture_recognizer.recognize_action_gesture(landmarks[0])

            # 处理胜利手势（关闭窗口）
            if action_gesture == 'victory' and not self.injection_disabled:
                time_since_last = (current_time - self._last_back_time) * 1000
                if time_since_last >= self._back_cooldown_ms:
                    triggered = self._inject_close_window()
                    if triggered:
                        self._last_back_time = current_time
                        print("✌️ V Sign! 关闭窗口")
                        gesture_log = "VSign"
            else:
                # 没有 V Sign 时才检测模式切换手势
                mode_gesture = self.gesture_recognizer.recognize_mode_gesture(landmarks[0])

                # 更新状态机
                new_state = self.state_machine.update(mode_gesture)

                # 如果状态发生变化，打印日志
                if new_state:
                    self._log_state_change(new_state)

                # 检测 Pinch（用于 MOVE 子状态）
                pinch_distance = self.gesture_recognizer.get_pinch_distance(landmarks[0])

                # 添加滞回区间，避免阈值附近抖动
                # 使用两个阈值：进入阈值（较严格）和退出阈值（较宽松）
                pinch_enter_threshold = self.gesture_recognizer.pinch_threshold
                pinch_exit_threshold = self.gesture_recognizer.pinch_threshold * 1.5  # 退出阈值是进入的1.5倍

                # 使用状态变量来跟踪当前捏合状态
                if not hasattr(self, '_is_currently_pinching'):
                    self._is_currently_pinching = False

                # 状态转换逻辑（带滞回）
                if not self._is_currently_pinching:
                    # 当前未捏合，需要满足严格条件才进入捏合状态
                    is_pinching = pinch_distance < pinch_enter_threshold
                    if is_pinching:
                        self._is_currently_pinching = True
                else:
                    # 当前已捏合，只有明显松开才退出
                    is_pinching = pinch_distance < pinch_exit_threshold
                    if not is_pinching:
                        self._is_currently_pinching = False

                # 获取食指位置（landmarks[0][8] 是第一只手的食指尖）
                index_x, index_y = landmarks[0][8][0], landmarks[0][8][1]

                # 获取当前平滑后的光标屏幕位置(用于点击检测)
                current_cursor_pos_px = self.mouse_injector.get_current_position_px()

                # 更新 MOVE 子状态(传入光标屏幕位置)
                enter_move, exit_move = self.state_machine.update_move_substate(is_pinching, (index_x, index_y), current_cursor_pos_px)

                if exit_move:
                    # 只有从 PINCHING/MOVE 状态退出（即曾经捏合过）才检查点击
                    # 不是从 IDLE 退出的（即从未捏合过）
                    was_pinching = self.state_machine.pinch_start_time is not None

                    if was_pinching:
                        # 检查是否应该触发点击
                        pinch_duration_ms = self.state_machine.get_pinch_duration_ms()

                        # 使用平滑后的光标位置计算移动距离,而不是手指位置
                        # 这样可以避免手指抖动导致移动距离过大而无法触发点击
                        move_distance_px = self.state_machine.get_cursor_move_distance_px(current_cursor_pos_px)

                        # 从配置读取点击参数
                        click_hold_ms = config.get('click', 'click_hold_ms')
                        click_move_threshold_px = config.get('click', 'click_move_threshold_px')

                        # 使用 should_trigger_click 方法判断（会自动更新冷却时间）
                        should_click = self.state_machine.should_trigger_click(pinch_duration_ms, move_distance_px)

                        if should_click:
                            if not self.injection_disabled:
                                if self.mouse_injector.click():
                                    print("🖱️ CLICK TRIGGERED")
                                    # 添加点击反馈（使用当前光标位置）
                                    click_pos = self.mouse_injector.get_current_position_px()
                                    if click_pos:
                                        self._click_feedback.append((click_pos[0], click_pos[1], current_time))
                                    self.last_action = "点击"
                                    gesture_log = "Pinch_Click"
                            else:
                                print("⚠️ CLICK SKIPPED (injection disabled)")

                    # 点击检测完成后重置捏合状态
                    self.state_machine.reset_pinch_state()

                # 根据状态执行相应注入
                self._handle_injection(landmarks[0], current_time, is_pinching, mode_gesture)
        else:
            # 无手部检测时重置注入器和状态
            self.scroll_injector.reset()
            self.mouse_injector.reset()
            # 重置捏合状态，防止追踪丢失后状态卡住
            if self.state_machine.is_pinching():
                self.state_machine.reset_pinch_state()
                self._is_currently_pinching = False

        return gesture_log

    def _handle_injection(self, landmarks, current_time: float, is_pinching: bool, mode_gesture: str):
        """根据当前状态处理输入注入"""
        # 检查 landmarks 是否有效
        if not landmarks or len(landmarks) < 21:
            self.scroll_injector.reset()
            self.mouse_injector.reset()
            return

        # OFF 状态：不注入任何输入
        if self.state_machine.is_off():
            self.scroll_injector.reset()
            self.mouse_injector.reset()
            return

        # 获取手腕和食指位置
        wrist_y = landmarks[0][1]
        index_x, index_y = landmarks[8][0], landmarks[8][1]

        # SCROLL 状态
        if self.state_machine.is_scrolling() and not self.injection_disabled:
            # 如果在 MOVE 子状态，只注入鼠标移动，暂停滚动
            if self.state_machine.is_moving():
                self.mouse_injector.move_cursor((index_x, index_y), current_time)
                # 不重置 scroll_injector，保持累积状态
            else:
                # 不在 MOVE 子状态，正常滚动
                # 传递landmarks用于手掌朝向检测
                self.scroll_injector.inject(wrist_y, landmarks)
                # 只有不捏合时才重置鼠标注入器
                if not is_pinching:
                    self.mouse_injector.reset()

    def _inject_close_window(self) -> bool:
        """注入 Cmd+W 关闭窗口"""
        return self.scroll_injector._inject_close_window()

    def _setup_camera_window(self):
        """创建并定位摄像头窗口到屏幕右上角"""
        # 创建命名窗口（允许调整大小，但我们会固定位置）
        cv2.namedWindow(self.WINDOW_NAME, cv2.WINDOW_NORMAL)

        # 获取屏幕尺寸
        try:
            # macOS 方式
            from AppKit import NSScreen
            screen = NSScreen.mainScreen()
            screen_width = int(screen.frame().size.width)
            screen_height = int(screen.frame().size.height)
        except:
            # 备用方式：使用假设值
            screen_width = 1920
            screen_height = 1080

        # 获取摄像头画面尺寸
        cam_width = config.get('camera', 'width')
        cam_height = config.get('camera', 'height')

        # 计算窗口位置（右上角）
        margin = 10
        if self.WINDOW_POSITION == 'top-right':
            x = screen_width - cam_width - margin
            y = margin
        elif self.WINDOW_POSITION == 'top-left':
            x = margin
            y = margin
        elif self.WINDOW_POSITION == 'bottom-right':
            x = screen_width - cam_width - margin
            y = screen_height - cam_height - margin
        else:  # bottom-left
            x = margin
            y = screen_height - cam_height - margin

        # 移动窗口到指定位置
        cv2.moveWindow(self.WINDOW_NAME, x, y)

        # 设置为固定大小（用户无法调整）
        cv2.setWindowProperty(self.WINDOW_NAME, cv2.WND_PROP_ASPECT_RATIO, cam_width / cam_height)

        print(f"📷 摄像头窗口已定位: {self.WINDOW_POSITION} ({x}, {y})")

    def _log_state_change(self, new_state):
        """记录状态变化（简化版）"""
        # 已简化：状态切换信息现在主要通过HUD显示

    def draw_state(self, frame, gesture_log: str = None):
        """在画面上绘制当前状态"""
        if not config.get('display', 'show_state'):
            return

        h, w = frame.shape[:2]

        # 状态文本
        state_text = f"Mode: {self.state_machine.current_state.value}"
        substate_text = f"Sub: {self.state_machine.move_substate.value}"

        # 状态颜色
        state_colors = {
            "OFF": (0, 0, 255),       # 红色
            "SCROLL": (0, 255, 0),    # 绿色
        }
        substate_colors = {
            "IDLE": (200, 200, 200),
            "PINCHING": (255, 165, 0),    # 橙色
            "MOVE": (255, 0, 255),        # 紫色
        }
        state_color = state_colors.get(self.state_machine.current_state.value, (255, 255, 255))
        substate_color = substate_colors.get(self.state_machine.move_substate.value, (200, 200, 200))

        # 绘制状态背景
        cv2.rectangle(frame, (10, h - 100), (400, h - 10), (0, 0, 0), -1)

        # 绘制状态文本
        cv2.putText(frame, state_text, (20, h - 70),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.8, state_color, 2)
        cv2.putText(frame, substate_text, (20, h - 40),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, substate_color, 2)

        gesture_display = gesture_log if gesture_log else "None"
        cv2.putText(frame, f"Gesture: {gesture_display}", (20, h - 20),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        # 绘制点击反馈
        self._draw_click_feedback(frame)

        # 如果有手势保持，显示进度条
        if self.state_machine._current_mode_gesture:
            hold_duration = self.state_machine.get_gesture_hold_duration() * 1000
            progress = min(1.0, hold_duration / self.state_machine.mode_switch_hold_ms)
            bar_width = int(200 * progress)
            cv2.rectangle(frame, (w - 220, h - 30), (w - 20, h - 20), (50, 50, 50), -1)
            cv2.rectangle(frame, (w - 220, h - 30), (w - 220 + bar_width, h - 20), (0, 255, 255), -1)

        # 在SCROLL模式下显示滑动指示器
        if self.state_machine.current_state.value == "SCROLL" and not self.injection_disabled:
            self._draw_swipe_indicator(frame, w, h)

    def _draw_swipe_indicator(self, frame, w: int, h: int):
        """绘制滚动方向指示器（增强版）"""
        swipe_status = self.scroll_injector.get_swipe_status()

        # 指示器位置(右侧中心)
        center_x = w - 80
        center_y = h // 2
        radius = 70

        # 获取配置
        hold_time_ms = self.scroll_injector.required_hold_time_ms
        scroll_lines = self.scroll_injector.scroll_lines

        # 绘制半透明背景圆
        overlay = frame.copy()
        cv2.circle(overlay, (center_x, center_y), radius, (30, 30, 40), -1)
        cv2.circle(overlay, (center_x, center_y), radius, (80, 80, 100), 2)
        cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)

        # 冷却中显示
        if swipe_status['cooldown_remaining'] > 0:
            cooldown_sec = swipe_status['cooldown_remaining'] / 1000

            # 绘制冷却进度环 (使用 cv2.ellipse 兼容格式)
            angle = int(360 * (1 - min(1.0, cooldown_sec / 1.5)))  # 假设最大冷却1.5秒
            axes = (radius - 10, radius - 10)
            cv2.ellipse(frame, (center_x, center_y), axes, 0, 0, angle, (100, 100, 255), 3)

            # 冷却文本
            cv2.putText(frame, f"{cooldown_sec:.1f}s", (center_x - 20, center_y + 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (100, 200, 255), 2)
            cv2.putText(frame, "COOLDOWN", (center_x - 45, center_y + 25),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.35, (150, 150, 200), 1)
            return

        # 绘制方向箭头和进度
        if swipe_status['is_tracking']:
            progress = swipe_status['progress']
            direction = swipe_status['direction']
            hold_ms = progress * hold_time_ms

            if direction == "up":
                # 向上滚动（手指朝下）
                color = (0, 255, 0) if progress >= 1.0 else (255, 200, 0)

                # 绘制向上箭头
                arrow_size = int(35 * min(1.0, progress + 0.3))
                pts = [
                    (center_x, center_y - arrow_size),  # 顶点
                    (center_x - arrow_size + 10, center_y),  # 左下
                    (center_x + arrow_size - 10, center_y),  # 右下
                ]
                cv2.fillPoly(frame, [np.array(pts)], color)

                # 进度环 (使用 cv2.ellipse 兼容格式)
                angle = int(360 * progress)
                axes = (radius - 5, radius - 5)
                cv2.ellipse(frame, (center_x, center_y), axes, 0, 270, 270 + angle, color, 4)

                # 进度文本
                if progress < 1.0:
                    cv2.putText(frame, f"{int(hold_ms)}ms", (center_x - 20, center_y + 40),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
                    cv2.putText(frame, f"{int(progress * 100)}%", (center_x - 20, center_y + 55),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.35, (200, 200, 200), 1)
                else:
                    cv2.putText(frame, "SCROLL!", (center_x - 30, center_y + 45),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

                # 滚动行数提示
                cv2.putText(frame, f"{scroll_lines} lines", (center_x - 35, center_y - radius + 15),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.35, (150, 255, 150), 1)

            elif direction == "down":
                # 向下滚动（手指朝上）
                color = (0, 255, 0) if progress >= 1.0 else (255, 200, 0)

                # 绘制向下箭头
                arrow_size = int(35 * min(1.0, progress + 0.3))
                pts = [
                    (center_x, center_y + arrow_size),  # 顶点
                    (center_x - arrow_size + 10, center_y),  # 左上
                    (center_x + arrow_size - 10, center_y),  # 右上
                ]
                cv2.fillPoly(frame, [np.array(pts)], color)

                # 进度环 (使用 cv2.ellipse 兼容格式)
                angle = int(360 * progress)
                axes = (radius - 5, radius - 5)
                cv2.ellipse(frame, (center_x, center_y), axes, 0, 90, 90 + angle, color, 4)

                # 进度文本
                if progress < 1.0:
                    cv2.putText(frame, f"{int(hold_ms)}ms", (center_x - 20, center_y + 40),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
                    cv2.putText(frame, f"{int(progress * 100)}%", (center_x - 20, center_y + 55),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.35, (200, 200, 200), 1)
                else:
                    cv2.putText(frame, "SCROLL!", (center_x - 30, center_y + 45),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

                # 滚动行数提示
                cv2.putText(frame, f"{scroll_lines} lines", (center_x - 35, center_y - radius + 15),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.35, (150, 255, 150), 1)
            else:
                # 检测中但无明确方向
                cv2.putText(frame, "DETECTING", (center_x - 40, center_y + 5),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, (150, 150, 150), 1)
        else:
            # 等待手势
            cv2.putText(frame, "HOLD", (center_x - 20, center_y - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 100, 150), 1)
            cv2.putText(frame, "POSITION", (center_x - 35, center_y + 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.35, (80, 80, 120), 1)

    def _draw_click_feedback(self, frame):
        """绘制点击反馈动画（波纹效果）"""
        current_time = time.time()
        h, w = frame.shape[:2]

        # 移除过期的反馈
        self._click_feedback = [
            (x, y, t) for x, y, t in self._click_feedback
            if current_time - t < self._click_feedback_duration
        ]

        for click_x, click_y, start_time in self._click_feedback:
            # 计算动画进度
            elapsed = current_time - start_time
            progress = elapsed / self._click_feedback_duration

            if progress >= 1.0:
                continue

            # 计算半径和透明度
            max_radius = 50
            radius = int(max_radius * progress)
            alpha = int(255 * (1 - progress))

            # 绘制波纹圆圈
            # OpenCV 不直接支持透明度，需要使用混合模式
            overlay = frame.copy()
            cv2.circle(overlay, (int(click_x), int(click_y)), radius, (0, 255, 0), 3)
            cv2.circle(overlay, (int(click_x), int(click_y)), max(1, radius - 10), (0, 255, 0), 1)

            # 混合图像
            cv2.addWeighted(overlay, 0.5, frame, 0.5, 0, frame)

            # 绘制中心点
            cv2.circle(frame, (int(click_x), int(click_y)), 5, (0, 255, 0), -1)

            # 绘制 "CLICK" 文本
            if progress < 0.5:
                cv2.putText(frame, "CLICK", (int(click_x) + 10, int(click_y)),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1)

    def run(self):
        """运行主循环"""
        self.running = True

        print("\n📹 按 'q' 键退出程序\n")

        try:
            while self.running:
                # 检查配置文件更新
                current_time = time.time()
                if current_time - self._last_config_check_time >= self._config_check_interval:
                    if config.check_for_updates():
                        print("✅ 配置已热更新")
                    self._last_config_check_time = current_time

                # 读取摄像头帧
                ret, frame = self.camera.read()

                if not ret or frame is None:
                    print("⚠️  无法读取摄像头帧")
                    break

                # 手势追踪
                self.tracker.process(frame)

                # 手势识别与状态机更新
                gesture_log = self.process_gestures()

                # 绘制关键点（传入状态信息用于增强可视化）
                is_pinching = self.state_machine.is_pinching()
                move_substate = self.state_machine.move_substate.value
                landmarks = self.tracker.get_landmarks()
                pinch_dist = None
                if landmarks and len(landmarks) > 0:
                    pinch_dist = self.gesture_recognizer.get_pinch_distance(landmarks[0])
                self.tracker.draw(frame, pinch_distance=pinch_dist, is_pinching=is_pinching, move_substate=move_substate)

                # 镜像显示
                if config.get('display', 'mirror_display'):
                    frame = cv2.flip(frame, 1)

                # 显示 FPS
                fps = self.camera.get_fps()
                cv2.putText(
                    frame,
                    f"FPS: {fps:.1f}",
                    (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1,
                    (0, 255, 0),
                    2
                )

                # 绘制状态
                self.draw_state(frame, gesture_log)

                # 更新HUD
                self._update_hud(gesture_log)

                # 每秒打印一次信息
                current_time = time.time()
                if current_time - self.last_print_time >= self.print_interval:
                    self._print_status(fps, gesture_log, current_time)
                    self.last_print_time = current_time

                # 显示图像
                cv2.imshow(self.WINDOW_NAME, frame)

                # 检查退出键
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    print("\n🛑 用户请求退出")
                    break

        except KeyboardInterrupt:
            print("\n\n⚠️  收到中断信号")

        except Exception as e:
            print(f"\n❌ 运行时错误: {e}")
            import traceback
            traceback.print_exc()

        finally:
            self.cleanup()

    def _get_gesture_log(self, mode_gesture: str, is_pinching: bool) -> str:
        """获取手势日志名称"""
        if mode_gesture == 'fist':
            return 'Fist'
        elif mode_gesture == 'open_palm':
            return 'OpenPalm'
        elif is_pinching:
            return 'Pinch'
        return 'None'

    def _print_status(self, fps: float, gesture_log: str, current_time: float):
        """打印状态信息（简化版 - 只显示关键信息）"""
        mode = self.state_machine.current_state.value
        tracking = "✅" if self.tracker.is_hand_detected() else "❌"
        gesture_display = gesture_log if gesture_log else "None"
        print(f"[{time.strftime('%H:%M:%S')}] FPS:{fps:.0f} | {mode} | 追踪:{tracking} | 手势:{gesture_display}")

    def cleanup(self):
        """清理资源"""
        print("\n" + "=" * 50)
        print("🧹 清理资源...")

        self.running = False

        # 停止PyQt5 HUD
        if self.use_pyqt5_hud:
            cleanup_hud()
        # 停止终端HUD
        elif self.hud:
            self.hud.stop()

        if self.tracker:
            self.tracker.close()

        self.camera.close()
        cv2.destroyAllWindows()

        print("=" * 50)
        print("👋 程序已退出")
        print("=" * 50)

    def _update_hud(self, gesture_log: str):
        """更新HUD显示"""
        # 限制更新频率(每100ms最多一次)
        current_time = time.time()
        if current_time - self.last_hud_update < 0.1:
            return
        self.last_hud_update = current_time

        # 收集警告
        warnings = []
        if self.injection_disabled:
            warnings.append("无辅助功能权限")
        if not self.tracker.is_hand_detected():
            warnings.append("追踪丢失")

        # 构建HUD状态
        hud_state = {
            'mode': self.state_machine.current_state.value,
            'tracking': self.tracker.is_hand_detected(),
            'gesture': gesture_log if gesture_log else "None",
            'last_action': self.last_action,
            'warnings': warnings
        }

        # 优先使用PyQt5 HUD
        if self.use_pyqt5_hud and self.pyqt5_hud:
            self.pyqt5_hud.update(hud_state)
        elif self.hud.is_running:
            self.hud.update(hud_state)


def main():
    """主函数"""
    app = GestureScroller()

    if app.initialize():
        app.run()
    else:
        print("❌ 初始化失败，程序退出")
        sys.exit(1)


if __name__ == "__main__":
    main()
