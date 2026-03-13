"""
HUD模块初始化

优先使用PyQt5 HUD（图形窗口），如果不可用则回退到终端模式
"""
try:
    from .pyqt5_hud import PyQt5HUDWindow, get_hud_instance, cleanup_hud
    PYQT5_AVAILABLE = True
except ImportError:
    PYQT5_AVAILABLE = False
    PyQt5HUDWindow = None
    get_hud_instance = None
    cleanup_hud = None
    print("⚠️ PyQt5 不可用，将使用终端模式HUD")

from .hud_window import HUDWindow

__all__ = ['HUDWindow', 'PyQt5HUDWindow', 'get_hud_instance', 'cleanup_hud', 'PYQT5_AVAILABLE']
