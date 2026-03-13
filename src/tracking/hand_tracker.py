"""
手势追踪模块
使用 MediaPipe Hands 进行手部检测和关键点追踪
"""
import cv2
import mediapipe as mp
import numpy as np
from typing import Optional, List, Dict, Any
from ..config import config


class HandTracker:
    """手势追踪类"""

    # 关键点名称映射（常用）
    LANDMARK_NAMES = {
        0: "WRIST",           # 手腕
        4: "THUMB_TIP",       # 拇指尖
        8: "INDEX_TIP",       # 食指尖
        12: "MIDDLE_TIP",     # 中指尖
        16: "RING_TIP",       # 无名指尖
        20: "PINKY_TIP"       # 小指尖
    }

    # MediaPipe 手部连接
    HAND_CONNECTIONS = [
        (0, 1), (1, 2), (2, 3), (3, 4),           # 拇指
        (0, 5), (5, 6), (6, 7), (7, 8),           # 食指
        (0, 9), (9, 10), (10, 11), (11, 12),      # 中指
        (0, 13), (13, 14), (14, 15), (15, 16),     # 无名指
        (0, 17), (17, 18), (18, 19), (19, 20),    # 小指
        (5, 9), (9, 13), (13, 17)                 # 手掌
    ]

    def __init__(self):
        # 优先检查是否有 solutions API (推荐使用)
        self.has_solutions = hasattr(mp, 'solutions')
        self.use_new_api = False  # 目前始终使用 solutions API
        self.detector = None
        self.results = None
        self.current_landmarks = None
        self.image_data = None

        # 配置参数
        self.max_hands = config.get('tracking', 'max_hands')
        self.min_detection_confidence = config.get('tracking', 'min_detection_confidence')

        self._init_tracker()

    def _init_tracker(self):
        """初始化 MediaPipe Hands"""
        try:
            if self.has_solutions:
                # 使用 mediapipe.solutions API (0.10.9 及以下)
                self._init_legacy_api()
            else:
                raise ImportError("MediaPipe 版本不支持。请安装: pip install 'mediapipe<0.10.10' --find-links https://google.github.io/mediapipe/")

        except Exception as e:
            print(f"❌ 初始化 MediaPipe Hands 失败: {e}")
            print(f"\n💡 解决方法:")
            print(f"   使用 Python 3.10 + MediaPipe 0.10.9:")
            print(f"   pip install 'mediapipe<0.10.10' --find-links https://google.github.io/mediapipe/")
            raise

    def _init_legacy_api(self):
        """使用旧版 MediaPipe Solutions API"""
        self.mp_hands = mp.solutions.hands
        self.mp_draw = mp.solutions.drawing_utils
        self.use_new_api = False

        self.detector = self.mp_hands.Hands(
            max_num_hands=self.max_hands,
            min_detection_confidence=self.min_detection_confidence,
            min_tracking_confidence=config.get('tracking', 'min_tracking_confidence'),
            model_complexity=config.get('tracking', 'model_complexity')
        )

        print(f"✅ MediaPipe Hands 已初始化 (legacy API)")
        print(f"   最大手部数: {self.max_hands}")
        print(f"   检测置信度: {self.min_detection_confidence}")

    def process(self, frame: cv2.Mat) -> bool:
        """
        处理图像帧，检测手部

        Args:
            frame: OpenCV 图像帧 (BGR 格式)

        Returns:
            是否检测到手部
        """
        if frame is None:
            return False

        self.image_data = frame

        if self.use_new_api:
            # 新版 API 处理（如果实现了）
            return self._process_new_api(frame)
        else:
            # 旧版 API 处理
            return self._process_legacy_api(frame)

    def _process_legacy_api(self, frame: cv2.Mat) -> bool:
        """使用旧版 API 处理图像"""
        # 转换 BGR 到 RGB
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # 处理图像
        self.results = self.detector.process(frame_rgb)

        return self.is_hand_detected()

    def _process_new_api(self, frame: cv2.Mat) -> bool:
        """使用新版 API 处理图像（待实现）"""
        # 新版 API 需要 mp.Image 和模型文件
        # 目前使用旧版 API
        return False

    def is_hand_detected(self) -> bool:
        """是否检测到手部"""
        if self.results is None:
            return False
        return self.results.multi_hand_landmarks is not None

    def get_landmarks(self) -> Optional[List[List[float]]]:
        """
        获取所有手部的关键点坐标

        Returns:
            手部关键点列表，每个手部包含 21 个关键点的 [x, y, z] 坐标
            坐标范围: x, y 在 [0, 1]，z 为相对深度
        """
        if not self.is_hand_detected():
            return None

        all_landmarks = []
        for hand_landmarks in self.results.multi_hand_landmarks:
            landmarks = []
            for lm in hand_landmarks.landmark:
                landmarks.append([lm.x, lm.y, lm.z])
            all_landmarks.append(landmarks)

        return all_landmarks

    def get_key_points(self) -> Optional[Dict[str, List[float]]]:
        """
        获取关键点（手腕、食指尖、拇指尖）的坐标

        Returns:
            字典，包含 'WRIST', 'INDEX_TIP', 'THUMB_TIP' 的坐标
        """
        if not self.is_hand_detected():
            return None

        # 只取第一只检测到的手
        hand_landmarks = self.results.multi_hand_landmarks[0]

        key_points = {}
        for idx, name in [(0, 'WRIST'), (8, 'INDEX_TIP'), (4, 'THUMB_TIP')]:
            lm = hand_landmarks.landmark[idx]
            key_points[name] = [lm.x, lm.y, lm.z]

        return key_points

    def draw(self, frame: cv2.Mat, pinch_distance=None, is_pinching=False, move_substate=None):
        """
        在图像上绘制手部关键点和连接线（增强版）

        Args:
            frame: OpenCV 图像帧
            pinch_distance: 捏合距离（用于可视化）
            is_pinching: 是否在捏合状态
            move_substate: MOVE子状态
        """
        if not self.is_hand_detected():
            return

        show_landmarks = config.get('display', 'show_landmarks')
        show_connections = config.get('display', 'show_connections')

        h, w = frame.shape[:2]

        for hand_landmarks in self.results.multi_hand_landmarks:
            if show_connections:
                # 绘制连接线（根据状态改变颜色）
                if move_substate == "MOVE":
                    line_color = (255, 0, 255)  # 紫色 - MOVE状态
                    line_thickness = 3
                elif is_pinching:
                    line_color = (0, 165, 255)  # 橙色 - PINCHING状态
                    line_thickness = 2
                else:
                    line_color = (0, 255, 0)  # 绿色 - 正常状态
                    line_thickness = 2

                for start_idx, end_idx in self.HAND_CONNECTIONS:
                    start_lm = hand_landmarks.landmark[start_idx]
                    end_lm = hand_landmarks.landmark[end_idx]

                    start_pos = (int(start_lm.x * w), int(start_lm.y * h))
                    end_pos = (int(end_lm.x * w), int(end_lm.y * h))

                    cv2.line(frame, start_pos, end_pos, line_color, line_thickness)

            if show_landmarks:
                # 绘制关键点（不同手指用不同颜色）
                finger_colors = [
                    (255, 0, 255),  # 拇指 - 紫色
                    (255, 255, 0),  # 食指 - 青色
                    (255, 0, 0),    # 中指 - 红色
                    (0, 255, 255),  # 无名指 - 黄色
                    (0, 0, 255),    # 小指 - 蓝色
                ]

                # 每个手指的4个关键点索引
                finger_indices = [
                    [1, 2, 3, 4],      # 拇指
                    [5, 6, 7, 8],      # 食指
                    [9, 10, 11, 12],  # 中指
                    [13, 14, 15, 16], # 无名指
                    [17, 18, 19, 20], # 小指
                ]

                for finger_idx, indices in enumerate(finger_indices):
                    color = finger_colors[finger_idx]
                    for idx in indices:
                        lm = hand_landmarks.landmark[idx]
                        pos = (int(lm.x * w), int(lm.y * h))

                        # 捏合时突出显示拇指和食指
                        if is_pinching and idx in [1, 2, 3, 4, 5, 6, 7, 8]:
                            cv2.circle(frame, pos, 7, (255, 165, 0), -1)
                            cv2.circle(frame, pos, 9, (255, 255, 255), 1)
                        else:
                            cv2.circle(frame, pos, 5, color, -1)
                            cv2.circle(frame, pos, 6, (255, 255, 255), 1)

                # 手腕点
                wrist_lm = hand_landmarks.landmark[0]
                wrist_pos = (int(wrist_lm.x * w), int(wrist_lm.y * h))
                cv2.circle(frame, wrist_pos, 8, (128, 0, 128), -1)
                cv2.circle(frame, wrist_pos, 10, (255, 255, 255), 2)

            # 绘制捏合指示线
            if pinch_distance is not None:
                thumb_tip = hand_landmarks.landmark[4]
                index_tip = hand_landmarks.landmark[8]
                thumb_pos = (int(thumb_tip.x * w), int(thumb_tip.y * h))
                index_pos = (int(index_tip.x * w), int(index_tip.y * h))

                # 绘制连接线
                if is_pinching:
                    line_color = (0, 165, 255)  # 橙色 - 捏合中
                    thickness = 3
                else:
                    line_color = (100, 100, 100)  # 灰色 - 未捏合
                    thickness = 1

                cv2.line(frame, thumb_pos, index_pos, line_color, thickness)

                # 显示捏合距离
                mid_x = (thumb_pos[0] + index_pos[0]) // 2
                mid_y = (thumb_pos[1] + index_pos[1]) // 2
                cv2.putText(frame, f"{pinch_distance:.2f}", (mid_x + 10, mid_y),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

            # 绘制状态文本
            if is_pinching:
                status_text = "PINCHING"
                status_color = (0, 165, 255)
            elif move_substate == "MOVE":
                status_text = "MOVE"
                status_color = (255, 0, 255)
            else:
                status_text = "IDLE"
                status_color = (200, 200, 200)

            cv2.putText(frame, status_text, (w - 100, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, status_color, 2)

    def get_info_string(self) -> str:
        """
        获取追踪信息字符串

        Returns:
            包含手部检测状态和关键点坐标的信息字符串
        """
        if not self.is_hand_detected():
            return "未检测到手部"

        key_points = self.get_key_points()
        if key_points is None:
            return "检测到手部但无关键点数据"

        info_lines = [
            "✅ 检测到手部",
            f"   手腕 (0):    ({key_points['WRIST'][0]:.3f}, {key_points['WRIST'][1]:.3f}, {key_points['WRIST'][2]:.3f})",
            f"   食指尖 (8):  ({key_points['INDEX_TIP'][0]:.3f}, {key_points['INDEX_TIP'][1]:.3f}, {key_points['INDEX_TIP'][2]:.3f})",
            f"   拇指尖 (4):  ({key_points['THUMB_TIP'][0]:.3f}, {key_points['THUMB_TIP'][1]:.3f}, {key_points['THUMB_TIP'][2]:.3f})"
        ]

        return "\n".join(info_lines)

    def close(self):
        """关闭追踪器"""
        if self.detector is not None and not self.use_new_api:
            self.detector.close()
            print("✅ MediaPipe Hands 已关闭")
