"""
带调试信息的手势测试
"""
import sys
from pathlib import Path
import numpy as np
import cv2
import time

sys.path.insert(0, str(Path(__file__).parent))

from src.camera import Camera
from src.tracking import HandTracker
from src.gestures import GestureRecognizer
from src.config import config


def draw_finger_status(frame, landmarks, recognizer):
    """在屏幕上绘制手指状态"""
    h, w = frame.shape[:2]

    # 分析手指
    finger_tips = [8, 12, 16, 20]
    finger_pips = [6, 10, 14, 18]
    finger_mcps = [5, 9, 13, 17]
    finger_names = ['Index', 'Middle', 'Ring', 'Pinky']

    y_offset = 80

    # 标题
    cv2.putText(frame, "Finger Analysis:", (10, y_offset),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

    extended_count = 0

    for i, name in enumerate(finger_names):
        tip = landmarks[finger_tips[i]]
        pip = landmarks[finger_pips[i]]
        mcp = landmarks[finger_mcps[i]]

        tip_pip_distance = np.linalg.norm(np.array(tip[:2]) - np.array(pip[:2]))
        pip_mcp_distance = np.linalg.norm(np.array(pip[:2]) - np.array(mcp[:2]))
        ratio = tip_pip_distance / (pip_mcp_distance + 1e-6)

        is_extended = ratio >= 0.95
        if is_extended:
            extended_count += 1
            color = (0, 255, 0)  # 绿色 = 伸直
            status = "EXT"
        else:
            color = (0, 0, 255)  # 红色 = 弯曲
            status = "BNT"

        y_offset += 30
        text = f"{name}: {status} (ratio={ratio:.2f})"
        cv2.putText(frame, text, (20, y_offset),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

    y_offset += 40
    gesture = recognizer.recognize(landmarks)

    # 显示结果
    if gesture == 'open_palm':
        result_text = "OPEN PALM -> SCROLL"
        result_color = (0, 255, 0)
    elif gesture == 'fist':
        result_text = "FIST -> OFF"
        result_color = (0, 0, 255)
    else:
        result_text = f"NONE ({extended_count}/4 extended)"
        result_color = (255, 255, 0)

    cv2.rectangle(frame, (10, y_offset - 25), (500, y_offset + 10), (0, 0, 0), -1)
    cv2.putText(frame, result_text, (20, y_offset),
               cv2.FONT_HERSHEY_SIMPLEX, 1, result_color, 3)


def main():
    print("=" * 70)
    print("🔍 手势识别测试（带调试信息）")
    print("=" * 70)
    print("\n请在摄像头前做手势：")
    print("  - 张开手掌: 应显示 OPEN PALM -> SCROLL (绿色)")
    print("  - 握拳: 应显示 FIST -> OFF (红色)")
    print("  - 按 'q' 退出\n")

    camera = Camera()
    tracker = HandTracker()
    recognizer = GestureRecognizer()

    if not camera.open():
        print("❌ 摄像头打开失败")
        return

    last_print_time = 0
    print_interval = 1.0

    try:
        while True:
            ret, frame = camera.read()
            if not ret:
                break

            tracker.process(frame)
            landmarks_list = tracker.get_landmarks()

            tracker.draw(frame)

            if config.get('display', 'mirror_display'):
                frame = cv2.flip(frame, 1)

            fps = camera.get_fps()
            cv2.putText(frame, f"FPS: {fps:.1f}", (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

            # 如果检测到手部，显示详细手指分析
            if landmarks_list and len(landmarks_list) > 0:
                draw_finger_status(frame, landmarks_list[0], recognizer)

                # 每秒打印一次到终端
                current_time = time.time()
                if current_time - last_print_time >= print_interval:
                    gesture = recognizer.recognize(landmarks_list[0])
                    print(f"手势: {gesture if gesture else 'None'}")
                    last_print_time = current_time
            else:
                cv2.putText(frame, "No hand detected", (10, 80),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

            cv2.imshow('Gesture Debug', frame)

            if cv2.waitKey(1) & 0xFF == ord('q'):
                print("\n用户退出")
                break

    except KeyboardInterrupt:
        print("\n收到中断信号")

    finally:
        camera.close()
        tracker.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
