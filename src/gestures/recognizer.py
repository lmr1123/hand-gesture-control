"""
手势识别模块
检测手掌张开 (Open Palm)、握拳 (Fist)、胜利手势 (Victory/V字) 和 捏合 (Pinch)
"""
import numpy as np
from typing import Optional, List, Dict, Tuple


class GestureRecognizer:
    """手势识别器"""

    def __init__(self):
        # 配置参数
        self.finger_threshold_extended = 0.7    # 手指伸直判定阈值
        self.finger_threshold_curled = 0.3      # 手指弯曲判定阈值
        self.thumb_threshold = 0.5              # 拇指判定阈值
        self.pinch_threshold = 0.08             # 捏合判定阈值（食指尖与拇指尖距离）

    def recognize_mode_gesture(self, landmarks: List[List[float]]) -> Optional[str]:
        """
        识别模式切换手势（用于状态机）
        - Open Palm → SCROLL
        - Fist → OFF

        Args:
            landmarks: 21 个手部关键点的 [x, y, z] 坐标

        Returns:
            'open_palm': 手掌张开
            'fist': 握拳
            None: 无法识别
        """
        if not landmarks or len(landmarks) < 21:
            return None

        # 分析每个手指的状态
        fingers = self._analyze_fingers(landmarks)

        # 只考虑 4 个手指（不包括拇指）
        non_thumb_fingers = ['index', 'middle', 'ring', 'pinky']
        extended_count = sum([fingers[f] for f in non_thumb_fingers])

        # 判定手势
        if extended_count >= 3:
            return 'open_palm'
        elif extended_count <= 1:
            return 'fist'
        else:
            return None

    def recognize_action_gesture(self, landmarks: List[List[float]]) -> Optional[str]:
        """
        识别动作手势（不参与模式切换）
        - Victory → 关闭窗口

        Args:
            landmarks: 21 个手部关键点的 [x, y, z] 坐标

        Returns:
            'victory': 胜利手势
            None: 无动作手势
        """
        if not landmarks or len(landmarks) < 21:
            return None

        # 胜利手势（V字）优先级最高
        if self._is_victory_gesture(landmarks):
            return 'victory'

        return None

    def is_pinch(self, landmarks: List[List[float]]) -> bool:
        """
        检测是否捏合（食指尖与拇指尖靠近）

        Args:
            landmarks: 21 个手部关键点的 [x, y, z] 坐标

        Returns:
            是否是捏合手势
        """
        if not landmarks or len(landmarks) < 21:
            return False

        # 计算食指尖(8)与拇指尖(4)的欧氏距离
        thumb_tip = np.array(landmarks[4][:2])
        index_tip = np.array(landmarks[8][:2])

        distance = np.linalg.norm(thumb_tip - index_tip)

        return distance < self.pinch_threshold

    def get_pinch_distance(self, landmarks: List[List[float]]) -> float:
        """
        获取食指尖与拇指尖的距离

        Args:
            landmarks: 21 个手部关键点的 [x, y, z] 坐标

        Returns:
            距离值
        """
        if not landmarks or len(landmarks) < 21:
            return 1.0

        thumb_tip = np.array(landmarks[4][:2])
        index_tip = np.array(landmarks[8][:2])

        return float(np.linalg.norm(thumb_tip - index_tip))

    def _is_victory_gesture(self, landmarks: List[List[float]]) -> bool:
        """
        检测胜利手势 (V字)
        - 食指和中指伸直 (straightness > 0.85)
        - 无名指和小指明显弯曲 (straightness < 0.6)
        - 拇指可以任意

        Returns:
            是否是胜利手势
        """
        # 分别获取每个手指的伸直度
        index_straightness = self._get_finger_straightness(landmarks, 0)
        middle_straightness = self._get_finger_straightness(landmarks, 1)
        ring_straightness = self._get_finger_straightness(landmarks, 2)
        pinky_straightness = self._get_finger_straightness(landmarks, 3)

        # 食指和中指必须伸直 (> 0.85)
        if index_straightness < 0.85 or middle_straightness < 0.85:
            return False

        # 无名指和小指必须明显弯曲 (< 0.6)
        if ring_straightness > 0.6 or pinky_straightness > 0.6:
            return False

        return True

    def _get_finger_straightness(self, landmarks: List[List[float]], finger_idx: int) -> float:
        """
        获取手指的伸直度

        Args:
            landmarks: 手部关键点
            finger_idx: 手指索引 (0=食指, 1=中指, 2=无名指, 3=小指)

        Returns:
            伸直度 (0.0-1.0)，越接近 1.0 表示越伸直
        """
        # 手指关键点索引
        finger_tips = [8, 12, 16, 20]        # 指尖
        finger_pips = [6, 10, 14, 18]         # 第二关节 (PIP)
        finger_dips = [5, 9, 13, 17]         # 第一关节 (DIP/MCP)

        tip = np.array(landmarks[finger_tips[finger_idx]][:2])
        pip = np.array(landmarks[finger_pips[finger_idx]][:2])
        dip = np.array(landmarks[finger_dips[finger_idx]][:2])

        # 计算各段距离
        tip_pip_dist = np.linalg.norm(tip - pip)
        pip_dip_dist = np.linalg.norm(pip - dip)

        # 计算总长度（各段之和）
        total_length = tip_pip_dist + pip_dip_dist

        # 计算指尖到指根的直线距离
        direct_dist = np.linalg.norm(tip - dip)

        # 伸直度 = 直线距离 / 总长度
        straightness = direct_dist / (total_length + 1e-6)

        return straightness

    def _analyze_fingers(self, landmarks: List[List[float]]) -> Dict[str, bool]:
        """
        分析每个手指是否伸直

        Returns:
            字典，键为手指名称，值为是否伸直
        """
        fingers = {
            'thumb': self._is_thumb_extended(landmarks),
            'index': self._is_finger_extended(landmarks, finger_idx=0),
            'middle': self._is_finger_extended(landmarks, finger_idx=1),
            'ring': self._is_finger_extended(landmarks, finger_idx=2),
            'pinky': self._is_finger_extended(landmarks, finger_idx=3),
        }

        return fingers

    def _is_finger_extended(self, landmarks: List[List[float]], finger_idx: int) -> bool:
        """
        判断手指是否伸直（不包括拇指）

        使用改进的算法：
        1. 计算指尖到指根（MCP）的总距离
        2. 计算指根到指尖的直线距离
        3. 如果两者接近，说明手指伸直；如果差异大，说明弯曲

        Args:
            landmarks: 手部关键点
            finger_idx: 手指索引 (0=食指, 1=中指, 2=无名指, 3=小指)

        Returns:
            是否伸直
        """
        # 手指关键点索引
        finger_tips = [8, 12, 16, 20]        # 指尖
        finger_pips = [6, 10, 14, 18]         # 第二关节 (PIP)
        finger_dips = [5, 9, 13, 17]         # 第一关节 (DIP/MCP)

        tip = np.array(landmarks[finger_tips[finger_idx]][:2])
        pip = np.array(landmarks[finger_pips[finger_idx]][:2])
        dip = np.array(landmarks[finger_dips[finger_idx]][:2])

        # 计算各段距离
        tip_pip_dist = np.linalg.norm(tip - pip)
        pip_dip_dist = np.linalg.norm(pip - dip)

        # 计算总长度（各段之和）
        total_length = tip_pip_dist + pip_dip_dist

        # 计算指尖到指根的直线距离
        direct_dist = np.linalg.norm(tip - dip)

        # 伸直度 = 直线距离 / 总长度
        # - 完全伸直: 接近 1.0
        # - 完全弯曲: 接近 0.5 或更小
        straightness = direct_dist / (total_length + 1e-6)

        # 阈值：伸直度 > 0.85 认为是伸直
        if straightness > 0.85:
            return True   # 伸直
        else:
            return False  # 弯曲

    def _is_thumb_extended(self, landmarks: List[List[float]]) -> bool:
        """
        判断拇指是否伸直

        Args:
            landmarks: 手部关键点

        Returns:
            是否伸直
        """
        # 拇指关键点
        thumb_tip = landmarks[4]
        thumb_ip = landmarks[3]          # 指间关节
        thumb_mcp = landmarks[2]         # 掌指关节
        index_mcp = landmarks[5]         # 食指掌指关节（用于参考）

        # 计算拇指尖到食指掌指关节的距离
        distance = np.linalg.norm(
            np.array(thumb_tip[:2]) - np.array(index_mcp[:2])
        )

        # 如果距离较大，拇指伸直
        reference_distance = np.linalg.norm(
            np.array(thumb_mcp[:2]) - np.array(index_mcp[:2])
        )

        return distance > reference_distance * self.thumb_threshold

    def get_debug_info(self, landmarks: List[List[float]]) -> dict:
        """
        获取手势识别调试信息

        Args:
            landmarks: 手部关键点

        Returns:
            调试信息字典
        """
        if not landmarks or len(landmarks) < 21:
            return {'error': 'No landmarks'}

        fingers = self._analyze_fingers(landmarks)
        mode_gesture = self.recognize_mode_gesture(landmarks)
        action_gesture = self.recognize_action_gesture(landmarks)
        is_pinch = self.is_pinch(landmarks)
        pinch_distance = self.get_pinch_distance(landmarks)

        return {
            'mode_gesture': mode_gesture,
            'action_gesture': action_gesture,
            'is_pinch': is_pinch,
            'pinch_distance': pinch_distance,
            'fingers': fingers,
            'extended_count': sum(fingers.values()),
        }
