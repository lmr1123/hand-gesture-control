"""
PyQt5 HUD 窗口模块
提供透明、置顶的HUD显示，支持实时状态更新
"""
import sys
import os
from typing import Optional, Dict, Any

# 在导入 Qt 之前设置环境变量
try:
    import PyQt5
    qt_path = os.path.dirname(PyQt5.__file__)
    plugins_path = os.path.join(qt_path, 'Qt5', 'plugins')
    if os.path.exists(plugins_path):
        os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = plugins_path
except:
    pass

from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QFrame, QGridLayout
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject, QPoint
from PyQt5.QtGui import QColor, QFont, QPalette


class HUDSignals(QObject):
    """信号类用于线程间通信"""
    update_signal = pyqtSignal(dict)


class PyQt5HUDWindow(QWidget):
    """PyQt5 HUD窗口类 - 透明置顶显示"""

    def __init__(self):
        super().__init__()
        self.signals = HUDSignals()
        self.signals.update_signal.connect(self._update_ui)

        # HUD配置
        self.enabled = False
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

        # 标签引用
        self.labels = {}
        self.setup_ui()

    def setup_ui(self):
        """设置UI"""
        # 设置窗口属性 - 使用更强的置顶标志
        self.setWindowFlags(
            Qt.FramelessWindowHint |      # 无边框
            Qt.WindowStaysOnTopHint |     # 置顶
            Qt.Tool |                      # 工具窗口
            Qt.WindowDoesNotAcceptFocus   # 不接收焦点（防止被其他窗口遮挡）
        )
        self.setAttribute(Qt.WA_TranslucentBackground)  # 透明背景
        self.setAttribute(Qt.WA_ShowWithoutActivating)  # 显示但不激活
        self.setWindowOpacity(self.opacity)

        # 创建主布局
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(10)

        # 创建状态面板
        state_frame = QFrame()
        state_frame.setStyleSheet("""
            QFrame {
                background-color: rgba(20, 20, 20, 200);
                border-radius: 10px;
                border: 1px solid rgba(100, 100, 100, 150);
            }
        """)
        state_layout = QVBoxLayout()
        state_layout.setContentsMargins(15, 10, 15, 10)
        state_layout.setSpacing(8)

        # 创建标签
        labels_config = [
            ('mode', 'Mode: OFF', '#FF6666'),
            ('tracking', 'Tracking: ❌', '#66FF66'),
            ('gesture', 'Gesture: None', '#FFFFFF'),
            ('last_action', 'Last Action: -', '#FFFFFF'),
            ('warnings', '', '#FF9900'),
        ]

        font = QFont()
        font.setPointSize(self.font_size)
        font.setFamily("Monospace")

        for key, text, color in labels_config:
            label = QLabel(text)
            label.setFont(font)
            label.setStyleSheet(f"color: {color}; background: transparent;")
            label.setTextFormat(Qt.PlainText)
            state_layout.addWidget(label)
            self.labels[key] = label

        state_frame.setLayout(state_layout)
        main_layout.addWidget(state_frame)
        self.setLayout(main_layout)

        # 设置固定大小
        self.setFixedSize(300, 200)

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

        # 更新窗口属性
        self.setWindowOpacity(self.opacity)

        # 更新字体
        font = QFont()
        font.setPointSize(self.font_size)
        font.setFamily("Monospace")
        for label in self.labels.values():
            label.setFont(font)

    def start(self):
        """启动HUD窗口"""
        if not self.enabled:
            return False

        # 计算并设置位置
        self._position_window()

        # 显示窗口
        self.show()
        return True

    def _position_window(self):
        """根据配置设置窗口位置"""
        screen = QApplication.primaryScreen()
        screen_geometry = screen.availableGeometry()
        margin = 20

        window_width = 300
        window_height = 200

        if self.position == "top-left":
            x = margin
            y = margin
        elif self.position == "top-right":
            x = screen_geometry.width() - window_width - margin
            y = margin
        elif self.position == "bottom-left":
            x = margin
            y = screen_geometry.height() - window_height - margin
        else:  # bottom-right
            x = screen_geometry.width() - window_width - margin
            y = screen_geometry.height() - window_height - margin

        self.move(x, y)

    def update(self, state: dict):
        """更新HUD显示（线程安全）"""
        if not self.isVisible():
            return

        # 确保窗口始终在最上层
        self.raise_()

        # 通过信号更新UI（线程安全）
        self.signals.update_signal.emit(state)

    def _update_ui(self, state: dict):
        """在主线程中更新UI"""
        # 确保窗口始终在最顶层
        self.raise_()

        # 更新状态
        self.state.update(state)

        # Mode
        mode = self.state.get('mode', 'OFF')
        mode_color = self._get_mode_color(mode)
        if 'mode' in self.labels:
            self.labels['mode'].setText(f"Mode: {mode}")
            self.labels['mode'].setStyleSheet(f"color: {mode_color}; background: transparent;")

        # Tracking
        tracking = self.state.get('tracking', False)
        tracking_text = f"Tracking: {'✅' if tracking else '❌'}"
        tracking_color = '#66FF66' if tracking else '#FF6666'
        if 'tracking' in self.labels:
            self.labels['tracking'].setText(tracking_text)
            self.labels['tracking'].setStyleSheet(f"color: {tracking_color}; background: transparent;")

        # Gesture
        gesture = self.state.get('gesture', 'None')
        if 'gesture' in self.labels:
            self.labels['gesture'].setText(f"Gesture: {gesture}")

        # Last Action
        action = self.state.get('last_action', '-')
        if 'last_action' in self.labels:
            self.labels['last_action'].setText(f"Last Action: {action}")

        # Warnings
        warnings = self.state.get('warnings', [])
        warnings_text = " | ".join(warnings) if warnings else ""
        if 'warnings' in self.labels:
            self.labels['warnings'].setText(warnings_text)
            if warnings:
                self.labels['warnings'].setStyleSheet("color: #FF9900; background: transparent;")
            else:
                self.labels['warnings'].setStyleSheet("color: #FFFFFF; background: transparent;")

    def _get_mode_color(self, mode: str) -> str:
        """获取模式的颜色"""
        colors = {
            'OFF': '#FF6666',    # 红色
            'SCROLL': '#66FF66',  # 绿色
        }
        return colors.get(mode, '#FFFFFF')

    def stop(self):
        """停止HUD窗口"""
        self.close()


# 全局HUD实例
_hud_instance: Optional[PyQt5HUDWindow] = None
_qapp_instance: Optional[QApplication] = None


def get_hud_instance() -> Optional[PyQt5HUDWindow]:
    """获取HUD单例实例"""
    global _hud_instance, _qapp_instance

    if _qapp_instance is None:
        try:
            _qapp_instance = QApplication.instance()
            if _qapp_instance is None:
                _qapp_instance = QApplication(sys.argv)

            # 设置应用程序样式
            _qapp_instance.setStyle('Fusion')

        except Exception as e:
            print(f"⚠️ PyQt5 初始化失败: {e}")
            return None

    if _hud_instance is None:
        try:
            _hud_instance = PyQt5HUDWindow()
        except Exception as e:
            print(f"⚠️ HUD 窗口创建失败: {e}")
            return None

    return _hud_instance


def cleanup_hud():
    """清理HUD资源"""
    global _hud_instance, _qapp_instance

    if _hud_instance:
        _hud_instance.stop()
        _hud_instance = None

    if _qapp_instance:
        _qapp_instance.quit()
        _qapp_instance = None
