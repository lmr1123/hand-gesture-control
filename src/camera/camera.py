"""
摄像头管理模块
负责打开、配置和读取摄像头数据
"""
import cv2
import time
import sys
import subprocess
from typing import Optional, Tuple
from ..config import config


class Camera:
    """摄像头管理类"""

    def __init__(self):
        self.cap: Optional[cv2.VideoCapture] = None
        self.width = config.get('camera', 'width')
        self.height = config.get('camera', 'height')
        self.device_id = config.get('camera', 'device_id')
        self.last_frame_time = 0
        self.fps = 0
        self.frame_count = 0
        self.fps_update_time = time.time()

    @staticmethod
    def _check_camera_permission() -> bool:
        """检查 macOS 摄像头权限"""
        if sys.platform != 'darwin':
            return True

        try:
            # 使用 tccutil 检查摄像头权限
            result = subprocess.run(
                ['tccutil', 'list', 'Camera'],
                capture_output=True,
                text=True,
                timeout=5
            )
            # 如果命令成功执行，继续尝试打开摄像头
            return True
        except (subprocess.TimeoutExpired, FileNotFoundError):
            # tccutil 不可用时，继续尝试
            return True

    def open(self) -> bool:
        """打开摄像头"""
        try:
            # macOS 使用 AVFoundation 后端
            if sys.platform == 'darwin':
                backend = cv2.CAP_AVFOUNDATION
            else:
                backend = cv2.CAP_ANY

            print(f"🔍 打开摄像头 device_id={self.device_id}, backend={backend}...")

            # 在 macOS 上优先查找内置摄像头
            device_to_use = self.device_id
            if sys.platform == 'darwin':
                device_to_use = self._find_builtin_camera()
                if device_to_use != self.device_id:
                    # 更新 self.device_id 为实际使用的设备
                    self.device_id = device_to_use

            # 尝试多次打开摄像头（macOS 权限弹窗可能需要时间）
            for attempt in range(3):
                self.cap = cv2.VideoCapture(device_to_use, backend)

                if self.cap.isOpened():
                    break

                if attempt < 2:
                    print(f"   尝试 {attempt + 1}/3 失败，等待权限弹窗...")
                    time.sleep(1)

            if not self.cap.isOpened():
                print(f"\n❌ 摄像头打开失败 (device_id={device_to_use})")
                print("\n" + "=" * 50)
                print("📋 macOS 摄像头权限问题")
                print("=" * 50)
                print("\n请按以下步骤操作:\n")
                print("1️⃣  打开「系统设置」>「隐私与安全性」>「摄像头」")
                print("2️⃣  确保「终端」(Terminal) 的开关已打开")
                print("3️⃣  如果已经打开但仍有问题:")
                print("      • 关闭开关后重新打开")
                print("      • 或运行: tccutil reset Camera")
                print("      • 然后重启终端再次运行")
                print("\n4️⃣  重启终端应用程序")
                print("5️⃣  重新运行: python main.py")
                print("\n" + "=" * 50)
                return False

            # 设置摄像头参数
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)

            # 验证能否读取帧
            ret, frame = self.cap.read()
            if not ret or frame is None:
                print(f"❌ 摄像头已打开但无法读取画面")
                self.cap.release()
                return False

            actual_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            actual_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            actual_fps = self.cap.get(cv2.CAP_PROP_FPS)

            print(f"✅ 摄像头已打开")
            print(f"   设备ID: {device_to_use}")
            print(f"   分辨率: {actual_width}x{actual_height}")
            print(f"   帧率: {actual_fps:.1f}fps")

            return True

        except Exception as e:
            print(f"❌ 打开摄像头时出错: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _find_builtin_camera(self) -> int:
        """在 macOS 上查找内置摄像头（优先选择 Mac 内置摄像头，避免 iPhone）"""
        if sys.platform != 'darwin':
            return self.device_id

        backend = cv2.CAP_AVFOUNDATION

        # 检测策略：
        # 1. Mac 内置 FaceTime HD 摄像头通常 15-30fps，支持多种分辨率
        # 2. iPhone 摄像头通常 30fps，支持高分辨率
        # 3. 优先选择较低帧率的设备（Mac 内置通常是 15-24fps）
        # 4. 使用实际能否读取画面来判断

        test_ids = [0, 1]  # 只测试前两个设备
        seen = set()

        # 收集所有可用摄像头的信息
        available_cameras = []
        for test_id in test_ids:
            if test_id in seen:
                continue
            seen.add(test_id)

            try:
                test_cap = cv2.VideoCapture(test_id, backend)
                if test_cap.isOpened():
                    device_info = {'id': test_id, 'fps': 0, 'can_read': False, 'is_builtin': False}

                    # 设置 1280x720 并测试
                    test_cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                    test_cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                    width = int(test_cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    height = int(test_cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

                    # 获取帧率
                    fps = test_cap.get(cv2.CAP_PROP_FPS)

                    # 尝试读取画面
                    ret, frame = test_cap.read()
                    can_read = ret and frame is not None

                    test_cap.release()

                    if can_read and width >= 640 and height >= 480:
                        device_info['fps'] = fps
                        device_info['can_read'] = True
                        device_info['width'] = width
                        device_info['height'] = height

                        # 判断：Mac 内置摄像头通常帧率较低（15-24fps）
                        # iPhone 摄像头通常 30fps
                        if fps <= 24:
                            device_info['is_builtin'] = True
                        else:
                            device_info['is_builtin'] = False

                        available_cameras.append(device_info)
                        # 只在调试时打印详细信息
                        # print(f"   检测到摄像头 device_id={test_id}: {width}x{height} @ {fps}fps")
            except Exception:
                continue

        if not available_cameras:
            # 没有找到可用摄像头，返回默认值
            return self.device_id

        # 优先选择 Mac 内置摄像头
        for cam in available_cameras:
            if cam['is_builtin']:
                print(f"   ✅ 选择 Mac 内置摄像头: device_id={cam['id']}, {cam['width']}x{cam['height']} @ {cam['fps']:.1f}fps")
                return cam['id']

        # 如果没有找到内置摄像头，选择第一个可用设备
        selected = available_cameras[0]
        print(f"   ⚠️  未检测到 Mac 内置摄像头，使用外部设备: device_id={selected['id']}, {selected['width']}x{selected['height']} @ {selected['fps']:.1f}fps")
        return selected['id']

    def read(self) -> Tuple[bool, Optional[cv2.Mat]]:
        """读取一帧图像"""
        if self.cap is None or not self.cap.isOpened():
            return False, None

        ret, frame = self.cap.read()

        # 计算 FPS
        self.frame_count += 1
        current_time = time.time()
        if current_time - self.fps_update_time >= 1.0:
            self.fps = self.frame_count / (current_time - self.fps_update_time)
            self.frame_count = 0
            self.fps_update_time = current_time

        return ret, frame

    def get_fps(self) -> float:
        """获取当前 FPS"""
        return self.fps

    def is_opened(self) -> bool:
        """检查摄像头是否已打开"""
        return self.cap is not None and self.cap.isOpened()

    def close(self):
        """关闭摄像头"""
        if self.cap is not None:
            self.cap.release()
            self.cap = None
            print("✅ 摄像头已关闭")
