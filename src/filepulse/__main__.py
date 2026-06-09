#!/usr/bin/env python3
"""
FilePulse-CLI Entry Point
轻量级终端智能文件搜索引擎 — 启动入口
"""

import sys
import os

# Ensure src directory is in path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from filepulse.cli import main

if __name__ == "__main__":
    main()
