"""
快速测试 - 记录5秒数据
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


def main():
    print("=" * 60)
    print("快速测试 - 请保持握拳姿势5秒")
    print("=" * 60)

    camera = Camera()
    tracker = HandTracker()
    recognizer = GestureRecognizer()

    if not camera.open():
        print("❌ 摄像头打开失败")
        return

    # 给用户2秒时间准备
    print("\n请准备握拳...")
    for i in range(2, 0, -1):
        print(f"{i}...")
        time.sleep(1)

    print("\n开始记录5秒数据...")
    print("-" * 60)

    start_time = time.time()
    records = []

    try:
        while time.time() - start_time < 5:
            ret, frame = camera.read()
            if not ret:
                break

            tracker.process(frame)
            landmarks_list = tracker.get_landmarks()

            if landmarks_list and len(landmarks_list) > 0:
                lm = landmarks_list[0]

                # 分析每个手指
                finger_tips = [8, 12, 16, 20]
                finger_pips = [6, 10, 14, 18]
                finger_mcps = [5, 9, 13, 17]

                ratios = []
                for i in range(4):
                    tip = lm[finger_tips[i]]
                    pip = lm[finger_pips[i]]
                    mcp = lm[finger_mcps[i]]

                    tip_pip = np.linalg.norm(np.array(tip[:2]) - np.array(pip[:2]))
                    pip_mcp = np.linalg.norm(np.array(pip[:2]) - np.array(mcp[:2]))
                    ratio = tip_pip / (pip_mcp + 1e-6)
                    ratios.append(ratio)

                gesture = recognizer.recognize(lm)
                records.append({'gesture': gesture, 'ratios': ratios})

            time.sleep(0.1)

    finally:
        camera.close()
        tracker.close()
        cv2.destroyAllWindows()

    # 分析结果
    print("\n" + "=" * 60)
    print("测试结果分析")
    print("=" * 60)

    if records:
        fist_count = sum(1 for r in records if r['gesture'] == 'fist')
        palm_count = sum(1 for r in records if r['gesture'] == 'open_palm')
        none_count = sum(1 for r in records if r['gesture'] is None)

        print(f"\n识别结果统计 (共 {len(records)} 帧):")
        print(f"  fist:     {fist_count} ({fist_count*100//len(records)}%)")
        print(f"  open_palm: {palm_count} ({palm_count*100//len(records)}%)")
        print(f"  None:     {none_count} ({none_count*100//len(records)}%)")

        # 计算平均 ratio
        avg_ratios = [sum(r['ratios'][i] for r in records) / len(records)
                     for i in range(4)]
        print(f"\n平均 ratio 值:")
        print(f"  食指: {avg_ratios[0]:.3f}")
        print(f"  中指: {avg_ratios[1]:.3f}")
        print(f"  无名指: {avg_ratios[2]:.3f}")
        print(f"  小指: {avg_ratios[3]:.3f}")

        # 判定
        if fist_count > len(records) * 0.7:
            print("\n✅ 握拳识别正常！")
        elif palm_count > len(records) * 0.7:
            print("\n❌ 误判为手掌张开")
            print("   建议: 您的握拳方式让手指比值偏大")
            print(f"   当前阈值: 1.0")
            print(f"   您的比值: {['{:.2f}'.format(x) for x in avg_ratios]}")
        else:
            print("\n⚠️  识别不稳定，建议调整握拳方式")
    else:
        print("\n⚠️  未检测到手部")

    print("=" * 60)


if __name__ == "__main__":
    main()
