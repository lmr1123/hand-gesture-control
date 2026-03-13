"""
实时手势调试 - 专门分析握拳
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


def analyze_finger_detailed(landmarks, finger_idx):
    """详细分析手指"""
    finger_tips = [8, 12, 16, 20]
    finger_pips = [6, 10, 14, 18]
    finger_mcps = [5, 9, 13, 17]

    tip = landmarks[finger_tips[finger_idx]]
    pip = landmarks[finger_pips[finger_idx]]
    mcp = landmarks[finger_mcps[finger_idx]]

    tip_pip_distance = np.linalg.norm(np.array(tip[:2]) - np.array(pip[:2]))
    pip_mcp_distance = np.linalg.norm(np.array(pip[:2]) - np.array(mcp[:2]))

    ratio = tip_pip_distance / (pip_mcp_distance + 1e-6)

    # 使用当前算法判断
    is_extended = ratio >= 0.95

    return {
        'ratio': ratio,
        'is_extended': is_extended,
        'tip': (tip[0], tip[1]),
        'pip': (pip[0], pip[1])
    }


def main():
    print("=" * 70)
    print("🔍 握拳识别调试")
    print("=" * 70)
    print("\n请做握拳手势，观察实时数据")
    print("按 'q' 退出\n")

    camera = Camera()
    tracker = HandTracker()
    recognizer = GestureRecognizer()

    if not camera.open():
        print("❌ 摄像头打开失败")
        return

    last_print_time = 0
    print_interval = 0.3  # 每0.3秒打印一次

    try:
        while True:
            ret, frame = camera.read()
            if not ret:
                break

            tracker.process(frame)
            landmarks = tracker.get_landmarks()

            tracker.draw(frame)

            if config.get('display', 'mirror_display'):
                frame = cv2.flip(frame, 1)

            fps = camera.get_fps()
            cv2.putText(frame, f"FPS: {fps:.1f}", (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
            cv2.putText(frame, "Make a FIST gesture", (10, frame.shape[0] - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

            cv2.imshow('Fist Debug', frame)

            current_time = time.time()

            if current_time - last_print_time >= print_interval:
                last_print_time = current_time

                if landmarks and len(landmarks) > 0:
                    lm = landmarks[0]
                    gesture = recognizer.recognize(lm)

                    finger_names = ['食指', '中指', '无名指', '小指']
                    extended_count = 0

                    print(f"\n{'='*60}")
                    print(f"手势识别结果: {gesture if gesture else 'None'}")

                    for i, name in enumerate(finger_names):
                        info = analyze_finger_detailed(lm, i)
                        status = "✅伸直" if info['is_extended'] else "❌弯曲"
                        if info['is_extended']:
                            extended_count += 1

                        print(f"{name}: ratio={info['ratio']:.3f} {status}")

                    print(f"伸直总数: {extended_count}/4")
                    print(f"判定: {'fist' if extended_count <= 1 else 'open_palm' if extended_count >= 3 else 'None'}")
                    print(f"{'='*60}")

            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    except KeyboardInterrupt:
        pass

    finally:
        camera.close()
        tracker.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
