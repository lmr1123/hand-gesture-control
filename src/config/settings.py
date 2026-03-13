"""
配置管理模块
所有配置存储在 ~/.gesture_scroller/config.json

支持配置热更新功能：
- 自动检测配置文件变化
- 提供重载配置的方法
- 支持配置变化回调
"""
import json
import os
import time
from pathlib import Path
from typing import Optional, Callable, List


class Config:
    """配置管理类（支持热更新）"""

    DEFAULT_CONFIG = {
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
            "debounce_frames": 6,               # 防抖帧数（连续N帧一致才触发）
            "mode_switch_hold_ms": 200,          # 模式切换手势保持时间（毫秒）
            "mode_switch_cooldown_ms": 500,      # 模式切换冷却时间（毫秒）
            "deadzone": 0.1,                      # 手势判定死区
            "finger_threshold_extended": 0.7,     # 手指伸直判定阈值
            "finger_threshold_curled": 0.3,       # 手指弯曲判定阈值
            "thumb_threshold": 0.5,               # 拇指判定阈值
            "pinch_threshold": 0.06,              # 捏合判定阈值（食指尖与拇指尖距离）- 调小以更精确检测捏合
        },
        "move": {
            "pinch_start_ms": 120,               # 捏合持续多久进入 MOVE 子状态（毫秒）
            "cursor_smoothing_alpha": 0.3,       # 光标平滑系数 (0-1，越小越平滑)
            "edge_padding_px": 30,                # 边缘内边距（像素）
            "tracking_lost_timeout_ms": 500      # 追踪丢失超时（毫秒）
        },
        "click": {
            "click_hold_ms": 350,                # 快速点击最大持续时间（毫秒）
            "click_move_threshold_px": 100,      # 移动距离阈值（像素）- 超过此距离不触发点击
            "click_cooldown_ms": 600             # 点击冷却时间（毫秒）
        },
        "injection": {
            "enabled": False,  # 默认关闭，需要辅助功能权限
            "scroll_speed": 1.0,
            "scroll_threshold": 0.1,
            "_permission_check_required": True,  # 内部标记：需要检查权限
            # 滚动注入参数（单向累积模式）
            "deadzone": 0.05,              # 移动死区阈值
            "alpha": 0.7,                  # 平滑系数
            "max_scroll": 80,              # 单次最大滚动量（像素）
            "max_hz": 30,                  # 最大注入频率
            "invert_direction": False,     # 是否反向滚动
            # OK 手势关闭窗口参数
            "back_cooldown_ms": 800        # 关闭窗口冷却时间（毫秒）
        },
        "display": {
            "show_landmarks": True,
            "show_connections": True,
            "mirror_display": True,
            "show_state": True               # 显示当前状态
        },
        "hud": {
            "enabled": False,                # 默认禁用HUD（摄像头可视化更直观）
            "position": "top-right",         # 位置: top-left, top-right, bottom-left, bottom-right
            "opacity": 0.85,                 # 透明度 (0-1)
            "font_size": 14                  # 字体大小
        },
        "permissions": {
            "camera_status": "unknown",  # unknown, granted, denied
            "accessibility_status": "unknown",  # unknown, granted, denied
            "injection_allowed": False  # 是否允许注入（基于辅助功能权限）
        }
    }

    def __init__(self):
        self.config_dir = Path.home() / '.gesture_scroller'
        self.config_file = self.config_dir / 'config.json'
        self.config = self._load_or_create_config()

        # 热更新支持
        self._last_mtime: Optional[float] = None
        self._reload_callbacks: List[Callable[[dict], None]] = []
        self._update_config_mtime()

    def _update_config_mtime(self):
        """更新配置文件修改时间"""
        if self.config_file.exists():
            self._last_mtime = self.config_file.stat().st_mtime

    def add_reload_callback(self, callback: Callable[[dict], None]):
        """添加配置重载回调函数

        Args:
            callback: 回调函数，接收新配置作为参数
        """
        if callback not in self._reload_callbacks:
            self._reload_callbacks.append(callback)

    def remove_reload_callback(self, callback: Callable[[dict], None]):
        """移除配置重载回调函数"""
        if callback in self._reload_callbacks:
            self._reload_callbacks.remove(callback)

    def check_for_updates(self) -> bool:
        """检查配置文件是否有更新

        Returns:
            True 如果配置已更新，False 否则
        """
        if not self.config_file.exists():
            return False

        current_mtime = self.config_file.stat().st_mtime
        if self._last_mtime is not None and current_mtime > self._last_mtime:
            # 配置文件已修改
            self.reload()
            return True
        return False

    def reload(self):
        """重新加载配置文件"""
        old_config = self.config.copy()
        self.config = self._load_or_create_config()
        self._update_config_mtime()

        # 调用所有回调函数
        for callback in self._reload_callbacks:
            try:
                callback(self.config)
            except Exception as e:
                print(f"⚠️ 配置重载回调执行失败: {e}")

        print("✅ 配置已重新加载")

    def _load_or_create_config(self) -> dict:
        """加载配置或创建默认配置"""
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    loaded_config = json.load(f)
                # 合并默认配置，确保所有字段存在
                return self._merge_config(self.DEFAULT_CONFIG, loaded_config)
            except (json.JSONDecodeError, IOError) as e:
                print(f"配置文件加载失败: {e}，使用默认配置")
                return self.DEFAULT_CONFIG.copy()
        else:
            # 创建默认配置
            return self._save_default_config()

    def _merge_config(self, default: dict, loaded: dict) -> dict:
        """递归合并配置"""
        result = default.copy()
        for key, value in loaded.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._merge_config(result[key], value)
            else:
                result[key] = value
        return result

    def _save_default_config(self) -> dict:
        """保存默认配置到文件"""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        config = self.DEFAULT_CONFIG.copy()
        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        print(f"已创建默认配置文件: {self.config_file}")
        return config

    def save(self):
        """保存当前配置"""
        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, indent=2, ensure_ascii=False)

    def get(self, *keys):
        """获取配置值"""
        value = self.config
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None
        return value

    def set(self, *keys, value):
        """设置配置值"""
        config_ref = self.config
        for key in keys[:-1]:
            if key not in config_ref:
                config_ref[key] = {}
            config_ref = config_ref[key]
        config_ref[keys[-1]] = value
        self.save()


# 全局配置实例
config = Config()
