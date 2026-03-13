#!/usr/bin/env python3
"""
手势滚动器 - 主入口文件
使用摄像头和 MediaPipe 进行手势追踪
"""
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from src.app.gesture_scroller import main


if __name__ == "__main__":
    main()
