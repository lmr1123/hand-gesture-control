"""
握拳训练工具 - 帮助找到正确的握拳方式
"""
import sys
from pathlib import Path
import numpy as np
import cv2
import time

sys.path.insert(0, str(Path(__file__).parent))

from src.camera import Camera
from src.tracking import HandTracker
from src.config import config


def draw_finger_analysis(frame, landmarks):
    """绘制手指分析 - 使用新的伸直度算法"""
    h, w = frame.shape[:2]

    finger_tips = [8, 12, 16, 20]
    finger_pips = [6, 10, 14, 18]
    finger_dips = [5, 9, 13, 17]
    finger_names = ['Index', 'Middle', 'Ring', 'Pinky']

    y_start = 60

    # 标题
    cv2.putText(frame, "=== FIST TRAINING (New Algorithm) ===", (10, y_start),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)

    y_start += 40
    cv2.putText(frame, "Target: Straightness < 0.85 for ALL fingers", (10, y_start),
               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    straightness_values = []

    for i, name in enumerate(finger_names):
        tip = np.array(landmarks[finger_tips[i]][:2])
        pip = np.array(landmarks[finger_pips[i]][:2])
        dip = np.array(landmarks[finger_dips[i]][:2])

        # 新算法：伸直度
        tip_pip_dist = np.linalg.norm(tip - pip)
        pip_dip_dist = np.linalg.norm(pip - dip)
        total_length = tip_pip_dist + pip_dip_dist
        direct_dist = np.linalg.norm(tip - dip)
        straightness = direct_dist / (total_length + 1e-6)

        straightness_values.append(straightness)

        y_start += 35

        if straightness < 0.75:
            # 好！弯曲
            status = "CURLED"
            color = (0, 255, 0)  # 绿色
        elif straightness < 0.85:
            # 接近阈值
            status = "ALMOST"
            color = (0, 255, 255)  # 黄色
        else:
            # 太直了
            status = "STRAIGHT"
            color = (0, 0, 255)  # 红色

        text = f"{name}: {straightness:.2f} [{status}]"
        cv2.putText(frame, text, (20, y_start),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

    y_start += 50
    avg_straightness = sum(straightness_values) / len(straightness_values)

    if avg_straightness < 0.75:
        result = "GOOD FIST! (Will trigger OFF)"
        color = (0, 255, 0)
    elif avg_straightness < 0.90:
        result = "Almost... Try curling more"
        color = (0, 255, 255)
    else:
        result = "PALM (Will trigger SCROLL)"
        color = (0, 0, 255)

    cv2.rectangle(frame, (10, y_start - 25), (550, y_start + 15), (0, 0, 0), -1)
    cv2.putText(frame, f"{result}", (20, y_start),
               cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 3)

    # 绘制手指关键点
    for i in range(4):
        tip = landmarks[finger_tips[i]]
        pip = landmarks[finger_pips[i]]
        dip = landmarks[finger_dips[i]]

        tip_pt = (int(tip[0] * w), int(tip[1] * h))
        pip_pt = (int(pip[0] * w), int(pip[1] * h))
        dip_pt = (int(dip[0] * w), int(dip[1] * h))

        cv2.line(frame, dip_pt, pip_pt, (255, 0, 0), 3)
        cv2.line(frame, pip_pt, tip_pt, (0, 255, 0), 3)
        cv2.circle(frame, dip_pt, 5, (255, 0, 0), -1)
        cv2.circle(frame, pip_pt, 5, (0, 255, 0), -1)
        cv2.circle(frame, tip_pt, 5, (255, 0, 255), -1)


def main():
    print("=" * 70)
    print("🥊 握拳训练工具")
    print("=" * 70)
    print("\n说明:")
    print("  - 握拳时，手指应该完全弯曲")
    print("  - 目标：所有手指的 ratio < 0.9")
    print("  - 绿色 = 好的握拳")
    print("  - 红色 = 手指太直")
    print("  - 如果所有手指都是绿色，将触发 OFF 状态")
    print("\n按 'q' 退出\n")

    camera = Camera()
    tracker = HandTracker()

    if not camera.open():
        print("❌ 摄像头打开失败")
        return

    print("✅ 摄像头已打开")
    print("请尝试不同的握拳方式...\n")

    try:
        while True:
            ret, frame = camera.read()
            if not ret:
                break

            tracker.process(frame)
            landmarks_list = tracker.get_landmarks()

            # 先画标准的关键点
            tracker.draw(frame)

            if config.get('display', 'mirror_display'):
                frame = cv2.flip(frame, 1)

            if landmarks_list and len(landmarks_list) > 0:
                draw_finger_analysis(frame, landmarks_list[0])
            else:
                cv2.putText(frame, "No hand detected", (10, 100),
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)

            cv2.imshow('Fist Training', frame)

            if cv2.waitKey(1) & 0xFF == ord('q'):
                print("\n退出训练")
                break

    except KeyboardInterrupt:
        print("\n收到中断信号")

    finally:
        camera.close()
        tracker.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
