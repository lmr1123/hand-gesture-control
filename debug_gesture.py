"""
手势识别调试脚本
用于分析握拳和手掌张开时的关键数据
"""
import sys
from pathlib import Path
import numpy as np
import cv2
import time

# 添加项目根目录到路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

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

    # 计算距离
    tip_pip_distance = np.linalg.norm(np.array(tip[:2]) - np.array(pip[:2]))
    pip_mcp_distance = np.linalg.norm(np.array(pip[:2]) - np.array(mcp[:2]))
    tip_mcp_distance = np.linalg.norm(np.array(tip[:2]) - np.array(mcp[:2]))

    # 计算比值
    ratio = tip_pip_distance / (pip_mcp_distance + 1e-6)
    ratio_total = tip_mcp_distance / (pip_mcp_distance + 1e-6)

    # y坐标差
    y_diff = pip[1] - tip[1]

    # 当前算法判定
    if ratio < 0.4:
        is_extended = False
        reason = "ratio < 0.4"
    elif ratio > 0.8:
        is_extended = True
        reason = "ratio > 0.8"
    else:
        if tip[1] < pip[1] and (pip[1] - tip[1]) > 0.05:
            is_extended = True
            reason = "y-coordinate"
        else:
            is_extended = False
            reason = "y-coordinate"

    return {
        'ratio': ratio,
        'ratio_total': ratio_total,
        'tip_pip': tip_pip_distance,
        'pip_mcp': pip_mcp_distance,
        'y_diff': y_diff,
        'is_extended': is_extended,
        'reason': reason,
        'tip_pos': (tip[0], tip[1], tip[2]),
        'pip_pos': (pip[0], pip[1], pip[2]),
        'mcp_pos': (mcp[0], mcp[1], mcp[2])
    }


def main():
    print("=" * 70)
    print("🔍 手势识别调试工具")
    print("=" * 70)
    print("\n说明:")
    print("  - 显示手掌: 伸直所有手指")
    print("  - 握拳: 弯曲所有手指")
    print("  - 按 's' 键捕捉当前帧并分析")
    print("  - 按 'q' 键退出")
    print("=" * 70)

    # 初始化
    camera = Camera()
    tracker = HandTracker()
    recognizer = GestureRecognizer()

    if not camera.open():
        print("❌ 摄像头打开失败")
        return

    print("\n✅ 摄像头已打开")

    frame_count = 0

    try:
        while True:
            ret, frame = camera.read()
            if not ret:
                break

            tracker.process(frame)
            landmarks = tracker.get_landmarks()

            # 绘制关键点
            tracker.draw(frame)

            # 镜像
            if config.get('display', 'mirror_display'):
                frame = cv2.flip(frame, 1)

            # 显示FPS
            fps = camera.get_fps()
            cv2.putText(frame, f"FPS: {fps:.1f}", (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

            # 显示提示
            cv2.putText(frame, "Press 's' to analyze, 'q' to quit",
                       (10, frame.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX,
                       0.6, (255, 255, 255), 1)

            cv2.imshow('Gesture Debug', frame)

            key = cv2.waitKey(1) & 0xFF

            if key == ord('q'):
                break
            elif key == ord('s'):
                frame_count += 1
                print("\n" + "=" * 70)
                print(f"📸 帧 #{frame_count} - 时间: {time.strftime('%H:%M:%S')}")
                print("=" * 70)

                if landmarks and len(landmarks) > 0:
                    lm = landmarks[0]

                    # 识别手势
                    gesture = recognizer.recognize(lm)
                    print(f"\n🎯 识别结果: {gesture if gesture else 'None'}")

                    # 分析每个手指
                    finger_names = ['食指', '中指', '无名指', '小指']
                    extended_count = 0

                    print("\n📏 手指分析:")
                    print("-" * 70)

                    for i, name in enumerate(finger_names):
                        info = analyze_finger_detailed(lm, i)
                        status = "✅ 伸直" if info['is_extended'] else "❌ 弯曲"
                        if info['is_extended']:
                            extended_count += 1

                        print(f"\n{name}:")
                        print(f"  状态: {status} ({info['reason']})")
                        print(f"  比值 (tip-pip)/(pip-mcp): {info['ratio']:.3f}")
                        print(f"  总比值 (tip-mcp)/(pip-mcp): {info['ratio_total']:.3f}")
                        print(f"  tip-pip距离: {info['tip_pip']:.4f}")
                        print(f"  pip-mcp距离: {info['pip_mcp']:.4f}")
                        print(f"  y坐标差 (pip-tip): {info['y_diff']:.4f}")
                        print(f"  指尖位置: ({info['tip_pos'][0]:.3f}, {info['tip_pos'][1]:.3f}, {info['tip_pos'][2]:.3f})")

                    print("\n" + "-" * 70)
                    print(f"📊 伸直手指数: {extended_count}/4")
                    print(f"   判定: {gesture if gesture else 'None (2个手指伸直)'}")
                    print("=" * 70)
                else:
                    print("\n⚠️  未检测到手部")

    except KeyboardInterrupt:
        pass

    finally:
        camera.close()
        tracker.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
