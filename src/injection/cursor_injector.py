"""
光标移动注入模块
使用 Quartz/CGEvent 实现系统级鼠标光标移动
"""
import time
from typing import Optional, Dict, Tuple
import numpy as np

try:
    from Quartz.CoreGraphics import (
        CGEventCreateMouseEvent,
        kCGEventMouseMoved,
        kCGHIDEventTap,
        CGEventPost,
        CGPoint,
    )
    QUARTZ_AVAILABLE = True
except ImportError:
    QUARTZ_AVAILABLE = False
    CGPoint = None
    print("⚠️  Quartz 模块不可用，光标注入功能被禁用")

# macOS 常量
try:
    from AppKit import NSScreen
    APPKIT_AVAILABLE = True
except ImportError:
    APPKIT_AVAILABLE = False


class CursorInjector:
    """光标移动注入器"""

    # 鼠标按钮常量
    kCGMouseButtonLeft = 0
    kCGMouseButtonRight = 1
    kCGMouseButtonCenter = 2

    def __init__(self):
        self.enabled = False
        self.permission_granted = False

        # 配置参数
        self.smoothing_alpha = 0.3              # 平滑系数
        self.gain = 1.0                          # 灵敏度倍率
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
        self.smoothing_alpha = config.get('smoothing_alpha', 0.3)
        self.gain = config.get('gain', 1.0)
        self.edge_padding_px = config.get('edge_padding_px', 30)
        self.tracking_lost_timeout_ms = config.get('tracking_lost_timeout_ms', 500)

    def set_permission(self, granted: bool):
        """设置权限状态"""
        self.permission_granted = granted
        self.enabled = granted and QUARTZ_AVAILABLE

        if not self.enabled:
            if not QUARTZ_AVAILABLE:
                print("⚠️  光标注入功能不可用: Quartz 模块未安装")
            elif not granted:
                print("⚠️  光标注入已禁用: 缺少辅助功能权限")

    def inject(self, index_finger_pos: Tuple[float, float], current_time: float) -> bool:
        """
        根据食指位置注入鼠标移动事件

        Args:
            index_finger_pos: 食指指尖 (x, y) 归一化坐标 (0-1)
            current_time: 当前时间

        Returns:
            是否成功注入
        """
        if not self.enabled:
            print(f"⚠️ 光标注入未启用 (enabled={self.enabled}, quartz={QUARTZ_AVAILABLE})")
            return False

        if not QUARTZ_AVAILABLE:
            return False

        # 检查追踪丢失
        time_since_last = (current_time - self._last_tracking_time) * 1000
        if time_since_last > self.tracking_lost_timeout_ms:
            # 追踪丢失超时，重置平滑状态
            self._smoothed_x = None
            self._smoothed_y = None
            return False

        self._last_tracking_time = current_time

        x_norm, y_norm = index_finger_pos

        # 归一化坐标转屏幕坐标（应用 gain 和 edge padding）
        usable_width = self._screen_width - 2 * self.edge_padding_px
        usable_height = self._screen_height - 2 * self.edge_padding_px

        # 应用 gain：从中心点的偏移 * gain
        center_x = 0.5
        center_y = 0.5

        offset_x = (x_norm - center_x) * self.gain
        offset_y = (y_norm - center_y) * self.gain

        # 转换为屏幕坐标
        target_x = center_x * self._screen_width + offset_x * usable_width
        target_y = center_y * self._screen_height + offset_y * usable_height

        # EMA 平滑
        if self._smoothed_x is None:
            self._smoothed_x = target_x
            self._smoothed_y = target_y
        else:
            self._smoothed_x = self.smoothing_alpha * target_x + (1 - self.smoothing_alpha) * self._smoothed_x
            self._smoothed_y = self.smoothing_alpha * target_y + (1 - self.smoothing_alpha) * self._smoothed_y

        # 限制在屏幕范围内
        final_x = max(0, min(self._screen_width, self._smoothed_x))
        final_y = max(0, min(self._screen_height, self._smoothed_y))

        # 注入鼠标移动事件
        try:
            # 创建 CGPoint 坐标
            point = CGPoint(final_x, final_y)

            event = CGEventCreateMouseEvent(
                None,  # event source
                kCGEventMouseMoved,  # event type
                point,  # mouse position as CGPoint
                0  # button
            )

            CGEventPost(kCGHIDEventTap, event)

            self._total_moves += 1
            return True

        except Exception as e:
            print(f"❌ 光标移动注入失败: {e}")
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
            'screen_size': f"{self._screen_width}x{self._screen_height}",
        }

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
            return f"光标控制: {status} ({reason})"

        return f"光标控制: 启用 | 屏幕: {self._screen_width}x{self._screen_height}"
