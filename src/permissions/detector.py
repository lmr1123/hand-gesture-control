"""
macOS 权限检测模块
检测相机权限和辅助功能权限
"""
import sys
import subprocess
from enum import Enum
from typing import Optional


class PermissionStatus(Enum):
    """权限状态"""
    GRANTED = "granted"           # 已授权
    DENIED = "denied"             # 未授权
    UNKNOWN = "unknown"           # 未知/无法检测


class PermissionDetector:
    """macOS 权限检测器"""

    # 辅助功能权限相关的 Bundle ID
    ACCESSIBILITY_APPS = [
        "com.apple.Terminal",      # 终端
        "com.apple.dt.Xcode",      # Xcode
        "com.jetbrains.pycharm",   # PyCharm
        "com.microsoft.VSCode",    # VS Code
    ]

    def __init__(self):
        self._camera_status: Optional[PermissionStatus] = None
        self._accessibility_status: Optional[PermissionStatus] = None
        self._is_macos = sys.platform == 'darwin'

    def check_all(self) -> dict:
        """
        检测所有权限

        Returns:
            权限状态字典
        """
        result = {
            'camera': self.check_camera_permission(),
            'accessibility': self.check_accessibility_permission(),
            'injection_enabled': self.is_injection_enabled()
        }
        return result

    def check_camera_permission(self) -> PermissionStatus:
        """
        检测相机权限
        macOS 无法直接检测相机权限，需要通过尝试打开摄像头来判断
        这里返回 UNKNOWN，实际检测由 camera 模块完成
        """
        if not self._is_macos:
            return PermissionStatus.GRANTED

        # macOS 无法通过 API 直接检测相机权限
        # 实际检测在 Camera.open() 中完成
        return PermissionStatus.UNKNOWN

    def check_accessibility_permission(self) -> PermissionStatus:
        """
        检测辅助功能权限
        使用 tccutil 检测或尝试调用 macOS API
        """
        if not self._is_macos:
            return PermissionStatus.GRANTED

        # 方法1: 使用 tccutil 检测
        status = self._check_with_tccutil()
        if status != PermissionStatus.UNKNOWN:
            return status

        # 方法2: 尝试使用 PyObjC 检测
        status = self._check_with_pyobjc()
        if status != PermissionStatus.UNKNOWN:
            return status

        # 无法确定
        return PermissionStatus.UNKNOWN

    def _check_with_tccutil(self) -> PermissionStatus:
        """使用 tccutil 检测辅助功能权限"""
        try:
            # 尝试获取辅助功能权限列表
            result = subprocess.run(
                ['tccutil', 'list', 'Acessibility'],
                capture_output=True,
                text=True,
                timeout=5
            )

            output = result.stdout + result.stderr

            # 检查是否包含当前应用
            for app_id in self.ACCESSIBILITY_APPS:
                if app_id.lower() in output.lower():
                    return PermissionStatus.GRANTED

            return PermissionStatus.UNKNOWN

        except (subprocess.TimeoutExpired, FileNotFoundError, PermissionError):
            return PermissionStatus.UNKNOWN

    def _check_with_pyobjc(self) -> PermissionStatus:
        """使用 PyObjC 检测辅助功能权限"""
        try:
            # 尝试新版导入方式
            try:
                from ApplicationServices.ApplicationServices import (
                    AXIsProcessTrusted,
                )
            except ImportError:
                # 旧版导入方式
                from ApplicationServices import (
                    AXIsProcessTrusted,
                )

            # 检查进程是否被信任（有辅助功能权限）
            trusted = AXIsProcessTrusted()

            if trusted:
                return PermissionStatus.GRANTED
            else:
                return PermissionStatus.DENIED

        except ImportError:
            # PyObjC 未安装，尝试安装
            return PermissionStatus.UNKNOWN
        except Exception:
            return PermissionStatus.UNKNOWN

    def is_injection_enabled(self) -> bool:
        """
        判断是否允许输入注入
        只有辅助功能权限已授予时才返回 True
        """
        if not self._is_macos:
            return True

        accessibility = self.check_accessibility_permission()

        # 只有明确授予权限才允许注入
        return accessibility == PermissionStatus.GRANTED

    def get_permission_instructions(self) -> str:
        """
        获取权限开启说明

        Returns:
            权限开启说明文本
        """
        if not self._is_macos:
            return "非 macOS 系统，无需特殊权限"

        instructions = [
            "\n" + "=" * 50,
            "📋 macOS 权限设置说明",
            "=" * 50,
            "",
            "1️⃣  相机权限",
            "   路径: 系统设置 > 隐私与安全性 > 相机",
            "   操作: 确保「终端」(Terminal) 的开关已打开",
            "",
            "2️⃣  辅助功能权限 (用于输入注入)",
            "   路径: 系统设置 > 隐私与安全性 > 辅助功能",
            "   操作: 确保「终端」(Terminal) 的开关已打开",
            "",
            "⚠️  注意:",
            "   • 修改权限后需要重启终端应用",
            "   • 没有辅助功能权限时，输入注入功能将被禁用",
            "   • 手势检测功能不受影响",
            "",
            "=" * 50,
        ]

        return "\n".join(instructions)

    def print_status(self, permissions: dict):
        """
        打印权限状态

        Args:
            permissions: check_all() 返回的权限字典
        """
        print("\n" + "=" * 50)
        print("🔍 权限检测")
        print("=" * 50)

        # 相机权限
        camera = permissions['camera']
        if camera == PermissionStatus.GRANTED:
            print("✅ 相机权限: 已授予")
        elif camera == PermissionStatus.DENIED:
            print("❌ 相机权限: 未授予")
        else:
            print("⚠️  相机权限: 未知 (将在打开摄像头时检测)")

        # 辅助功能权限
        accessibility = permissions['accessibility']
        if accessibility == PermissionStatus.GRANTED:
            print("✅ 辅助功能权限: 已授予")
            print("   输入注入功能: ✅ 已启用")
        elif accessibility == PermissionStatus.DENIED:
            print("❌ 辅助功能权限: 未授予")
            print("   输入注入功能: ⛔ 已禁用 (INJECTION_DISABLED)")
        else:
            print("⚠️  辅助功能权限: 未知")
            print("   输入注入功能: ⚠️  禁用 (权限状态未知)")

        print("=" * 50)

        # 如果权限缺失，显示说明
        if (permissions['camera'] == PermissionStatus.DENIED or
            permissions['accessibility'] == PermissionStatus.DENIED):
            print(self.get_permission_instructions())
