"""
HUD显示模块
使用终端输出显示状态信息（不使用图形窗口）

由于macOS上PyQt5和PyObjC都有主线程限制，
这里使用简单的终端输出作为HUD替代方案
"""
import threading
import time
from typing import Optional


class HUDWindow:
    """HUD状态显示类（终端版本）"""

    def __init__(self):
        self.enabled = False
        self.is_running = False
        self.update_thread: Optional[threading.Thread] = None
        self.stop_event = threading.Event()

        # HUD配置
        self.position = "top-right"
        self.opacity = 0.85
        self.font_size = 14

        # 状态数据
        self.state = {
            'mode': 'OFF',
            'tracking': False,
            'gesture': 'None',
            'last_action': '-',
            'warnings': []
        }

        # 上次显示的状态（用于避免重复输出）
        self.last_displayed_state = {}

    def configure(self, config: dict):
        """从配置加载HUD参数"""
        if 'hud' in config:
            hud_config = config.get('hud', {})
        else:
            hud_config = config

        self.enabled = hud_config.get('enabled', True)
        self.position = hud_config.get('position', 'top-right')
        self.opacity = hud_config.get('opacity', 0.85)
        self.font_size = hud_config.get('font_size', 14)

    def start(self):
        """启动HUD显示"""
        if not self.enabled:
            return False

        self.is_running = True
        self.stop_event.clear()

        # 启动后台线程用于定期显示状态
        self.update_thread = threading.Thread(target=self._display_loop, daemon=True)
        self.update_thread.start()

        print("✅ HUD 状态显示已启用 (终端模式)")
        return True

    def _display_loop(self):
        """后台显示循环"""
        while not self.stop_event.is_set():
            self._display_status()
            time.sleep(0.5)  # 每0.5秒更新一次显示

    def _display_status(self):
        """显示当前状态"""
        # 检查状态是否变化
        if self.state == self.last_displayed_state:
            return

        self.last_displayed_state = self.state.copy()

        # 构建状态字符串
        mode = self.state.get('mode', 'OFF')
        tracking = self.state.get('tracking', False)
        gesture = self.state.get('gesture', 'None')
        last_action = self.state.get('last_action', '-')
        warnings = self.state.get('warnings', [])

        # 使用颜色代码
        GREEN = '\033[92m'
        RED = '\033[91m'
        YELLOW = '\033[93m'
        RESET = '\033[0m'
        CYAN = '\033[96m'

        mode_color = GREEN if mode == 'SCROLL' else RED
        tracking_icon = f'{GREEN}✅{RESET}' if tracking else f'{RED}❌{RESET}'

        status_lines = [
            f"\n{'='*50}",
            f"{CYAN}📊 HUD 状态{RESET}",
            f"{'='*50}",
            f"模式: {mode_color}{mode}{RESET}",
            f"追踪: {tracking_icon}",
            f"手势: {gesture}",
            f"最后操作: {last_action}",
        ]

        if warnings:
            status_lines.append(f"{YELLOW}警告: {' | '.join(warnings)}{RESET}")

        status_lines.append(f"{'='*50}")

        # 输出状态（使用 \r 覆盖上一行）
        print('\n'.join(status_lines), flush=True)

    def update(self, state: dict):
        """更新HUD显示"""
        if not self.is_running:
            return

        # 更新状态
        self.state.update(state)

        # 立即显示更新
        self._display_status()

    def stop(self):
        """停止HUD显示"""
        if not self.is_running:
            return

        self.is_running = False
        self.stop_event.set()

        if self.update_thread:
            self.update_thread.join(timeout=1)
            self.update_thread = None

        print("✅ HUD 状态显示已关闭")
