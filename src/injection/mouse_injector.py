"""
鼠标移动和点击注入模块
使用 Quartz/CGEvent 实现系统级鼠标光标移动和点击
"""
import time
from typing import Optional, Dict, Tuple
import numpy as np

try:
    from Quartz.CoreGraphics import (
        CGEventCreateMouseEvent,
        kCGEventMouseMoved,
        kCGEventLeftMouseDown,
        kCGEventLeftMouseUp,
        kCGEventLeftMouseDragged,
        kCGHIDEventTap,
        CGEventPost,
        CGPoint,
    )
    QUARTZ_AVAILABLE = True
except ImportError:
    QUARTZ_AVAILABLE = False
    CGPoint = None
    print("⚠️  Quartz 模块不可用，鼠标注入功能被禁用")

# macOS 常量
try:
    from AppKit import NSScreen
    APPKIT_AVAILABLE = True
except ImportError:
    APPKIT_AVAILABLE = False


class MouseInjector:
    """鼠标移动和点击注入器"""

    # 鼠标按钮常量
    kCGMouseButtonLeft = 0
    kCGMouseButtonRight = 1
    kCGMouseButtonCenter = 2

    def __init__(self):
        self.enabled = False
        self.permission_granted = False

        # 配置参数
        self.smoothing_alpha = 0.3              # 平滑系数
        self.edge_padding_px = 30                # 边缘内边距
        self.tracking_lost_timeout_ms = 500     # 追踪丢失超时

        # 状态变量
        self._smoothed_x: Optional[float] = None
        self._smoothed_y: Optional[float] = None
        self._last_tracking_time = 0.0
        self._screen_width = 1920
        self._screen_height = 1080

        # 统计
        self._total_moves = 0
        self._total_clicks = 0

        # 获取屏幕尺寸
        self._update_screen_size()

    def _update_screen_size(self):
        """更新屏幕尺寸"""
        self._screen_width = 1920
        self._screen_height = 1080

        if APPKIT_AVAILABLE:
            try:
                main_screen = NSScreen.mainScreen()
                if main_screen:
                    frame = main_screen.frame()
                    self._screen_width = int(frame.size.width)
                    self._screen_height = int(frame.size.height)
            except Exception:
                pass

    def configure(self, config: Dict):
        """从配置加载参数"""
        self.smoothing_alpha = config.get('cursor_smoothing_alpha', 0.3)
        self.edge_padding_px = config.get('edge_padding_px', 30)
        self.tracking_lost_timeout_ms = config.get('tracking_lost_timeout_ms', 500)

    def set_permission(self, granted: bool):
        """设置权限状态"""
        self.permission_granted = granted
        self.enabled = granted and QUARTZ_AVAILABLE

        if not self.enabled:
            if not QUARTZ_AVAILABLE:
                print("⚠️  鼠标注入功能不可用: Quartz 模块未安装")
            elif not granted:
                print("⚠️  鼠标注入已禁用: 缺少辅助功能权限")

    def move_cursor(self, index_finger_pos: Tuple[float, float], current_time: float) -> bool:
        """
        根据食指位置移动鼠标光标

        Args:
            index_finger_pos: 食指指尖 (x, y) 归一化坐标 (0-1)
            current_time: 当前时间

        Returns:
            是否成功注入
        """
        if not self.enabled or not QUARTZ_AVAILABLE:
            return False

        # 验证输入坐标有效性（防止 NaN 或 None）
        if index_finger_pos is None or len(index_finger_pos) < 2:
            return False

        x_norm, y_norm = index_finger_pos

        # 检查坐标是否有效（防止 NaN 或超出范围）
        try:
            x_norm = float(x_norm)
            y_norm = float(y_norm)
        except (ValueError, TypeError):
            return False

        if not (0 <= x_norm <= 1 and 0 <= y_norm <= 1):
            # 坐标超出有效范围，可能是追踪错误
            return False

        # 首次调用时，初始化 _last_tracking_time
        if self._last_tracking_time == 0.0:
            self._last_tracking_time = current_time

        # 检查追踪丢失
        time_since_last = (current_time - self._last_tracking_time) * 1000
        if time_since_last > self.tracking_lost_timeout_ms:
            # 追踪丢失超时，重置平滑状态
            self._smoothed_x = None
            self._smoothed_y = None
            self._last_tracking_time = current_time  # 重置时间
            return False

        self._last_tracking_time = current_time

        # 镜像显示时需要翻转 x 坐标
        # 因为摄像头画面是镜像的，但屏幕坐标不是
        x_norm = 1.0 - x_norm

        # 归一化坐标转屏幕坐标（应用 edge padding）
        usable_width = self._screen_width - 2 * self.edge_padding_px
        usable_height = self._screen_height - 2 * self.edge_padding_px

        # 计算目标坐标
        target_x = self.edge_padding_px + x_norm * usable_width
        target_y = self.edge_padding_px + y_norm * usable_height

        # 边界检查：确保坐标在有效范围内
        target_x = max(self.edge_padding_px, min(self._screen_width - self.edge_padding_px, target_x))
        target_y = max(self.edge_padding_px, min(self._screen_height - self.edge_padding_px, target_y))

        # EMA 平滑
        if self._smoothed_x is None:
            self._smoothed_x = target_x
            self._smoothed_y = target_y
        else:
            self._smoothed_x = self.smoothing_alpha * target_x + (1 - self.smoothing_alpha) * self._smoothed_x
            self._smoothed_y = self.smoothing_alpha * target_y + (1 - self.smoothing_alpha) * self._smoothed_y

        # 限制在屏幕范围内（再次检查，确保安全）
        final_x = max(0, min(self._screen_width, self._smoothed_x))
        final_y = max(0, min(self._screen_height, self._smoothed_y))

        # 注入鼠标移动事件
        try:
            point = CGPoint(final_x, final_y)
            event = CGEventCreateMouseEvent(
                None,
                kCGEventMouseMoved,
                point,
                self.kCGMouseButtonLeft
            )
            CGEventPost(kCGHIDEventTap, event)

            self._total_moves += 1
            return True

        except Exception as e:
            print(f"❌ 鼠标移动注入失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def click(self) -> bool:
        """
        触发鼠标左键点击（down + up）
        添加延迟，确保触发真正的点击事件

        Returns:
            是否成功注入
        """
        if not self.enabled or not QUARTZ_AVAILABLE:
            return False

        try:
            import time

            # 获取当前系统光标位置作为点击位置
            from Quartz.CoreGraphics import CGEventCreate, CGEventGetLocation
            current_event = CGEventCreate(None)
            current_location = CGEventGetLocation(current_event)

            click_x, click_y = current_location.x, current_location.y

            # 如果有平滑坐标且与系统位置接近，使用平滑坐标
            if self._smoothed_x is not None and self._smoothed_y is not None:
                if abs(current_location.x - self._smoothed_x) < 100 and abs(current_location.y - self._smoothed_y) < 100:
                    click_x, click_y = self._smoothed_x, self._smoothed_y

            # 创建鼠标按下事件
            down_event = CGEventCreateMouseEvent(
                None,
                kCGEventLeftMouseDown,
                CGPoint(click_x, click_y),
                self.kCGMouseButtonLeft
            )

            # 发送按下事件
            CGEventPost(kCGHIDEventTap, down_event)

            # 延迟 80-100ms，模拟真实点击的按下时间
            # 这个延迟让系统识别为真正的按下，而不是轻触
            time.sleep(0.08)

            # 创建鼠标抬起事件
            up_event = CGEventCreateMouseEvent(
                None,
                kCGEventLeftMouseUp,
                CGPoint(click_x, click_y),
                self.kCGMouseButtonLeft
            )

            # 发送抬起事件
            CGEventPost(kCGHIDEventTap, up_event)

            self._total_clicks += 1
            return True

        except Exception as e:
            print(f"❌ 鼠标点击注入失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def reset(self):
        """重置状态"""
        self._smoothed_x = None
        self._smoothed_y = None
        self._last_tracking_time = 0.0

    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            'enabled': self.enabled,
            'permission_granted': self.permission_granted,
            'quartz_available': QUARTZ_AVAILABLE,
            'total_moves': self._total_moves,
            'total_clicks': self._total_clicks,
            'screen_size': f"{self._screen_width}x{self._screen_height}",
        }

    def get_current_position(self) -> Tuple[float, float]:
        """
        获取当前平滑后的光标位置（归一化坐标）

        Returns:
            (x, y) 归一化坐标 (0-1)
        """
        if self._smoothed_x is None or self._screen_width == 0:
            return (0.5, 0.5)
        return (self._smoothed_x / self._screen_width, self._smoothed_y / self._screen_height)

    def get_current_position_px(self) -> Optional[Tuple[float, float]]:
        """
        获取当前平滑后的光标位置（屏幕像素坐标）

        Returns:
            (x, y) 屏幕像素坐标,如果没有平滑数据则返回None
        """
        if self._smoothed_x is None or self._smoothed_y is None:
            return None
        return (self._smoothed_x, self._smoothed_y)
