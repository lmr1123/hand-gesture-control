"""
手势测试脚本 - 自动记录连续数据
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
    """详细分析单个手指的状态"""
    finger_tips = [8, 12, 16, 20]
    finger_pips = [6, 10, 14, 18]
    finger_mcps = [5, 9, 13, 17]

    tip = landmarks[finger_tips[finger_idx]]
    pip = landmarks[finger_pips[finger_idx]]
    mcp = landmarks[finger_mcps[finger_idx]]

    tip_pip_distance = np.linalg.norm(np.array(tip[:2]) - np.array(pip[:2]))
    pip_mcp_distance = np.linalg.norm(np.array(pip[:2]) - np.array(mcp[:2]))
    tip_mcp_distance = np.linalg.norm(np.array(tip[:2]) - np.array(mcp[:2]))

    ratio = tip_pip_distance / (pip_mcp_distance + 1e-6)
    ratio_total = tip_mcp_distance / (pip_mcp_distance + 1e-6)

    # 当前算法
    if ratio < 0.4:
        is_extended = False
    elif ratio > 0.8:
        is_extended = True
    else:
        is_extended = (tip[1] < pip[1] and (pip[1] - tip[1]) > 0.05)

    return {
        'ratio': ratio,
        'ratio_total': ratio_total,
        'is_extended': is_extended
    }


def main():
    print("=" * 70)
    print("🔍 连续手势测试")
    print("=" * 70)
    print("\n说明: 每0.5秒自动记录一次当前状态")
    print("  1. 做手掌张开，观察数据")
    print("  2. 做握拳（掌心朝向摄像头），观察数据")
    print("  3. 做握拳（掌背朝向摄像头），观察数据")
    print("  按 'q' 退出")
    print("=" * 70 + "\n")

    camera = Camera()
    tracker = HandTracker()
    recognizer = GestureRecognizer()

    if not camera.open():
        print("❌ 摄像头打开失败")
        return

    last_record_time = 0
    record_interval = 0.5  # 每0.5秒记录一次
    frame_count = 0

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
            cv2.putText(frame, "Press 'q' to quit", (10, frame.shape[0] - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

            cv2.imshow('Gesture Test', frame)

            current_time = time.time()

            # 自动记录
            if current_time - last_record_time >= record_interval:
                frame_count += 1
                last_record_time = current_time

                print(f"帧 #{frame_count} [{time.strftime('%H:%M:%S')}]", end=" | ")

                if landmarks and len(landmarks) > 0:
                    lm = landmarks[0]

                    # 分析每个手指
                    finger_names = ['食指', '中指', '无名指', '小指']
                    extended_count = 0

                    ratios = []
                    for i in range(4):
                        info = analyze_finger_detailed(lm, i)
                        ratios.append(info['ratio'])
                        if info['is_extended']:
                            extended_count += 1

                    avg_ratio = sum(ratios) / len(ratios)

                    gesture = recognizer.recognize(lm)

                    status_symbol = "✅" if gesture == 'open_palm' else "❌" if gesture == 'fist' else "➖"

                    print(f"{status_symbol} 手势: {gesture if gesture else 'None':8} | "
                          f"伸直: {extended_count}/4 | "
                          f"平均比值: {avg_ratio:.3f} | "
                          f"各指比值: {[f'{r:.2f}' for r in ratios]}")
                else:
                    print("⚠️  未检测到手部")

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
