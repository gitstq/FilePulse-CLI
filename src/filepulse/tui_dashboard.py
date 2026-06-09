#!/usr/bin/env python3
"""
FilePulse TUI Dashboard
终端交互式仪表盘 — 实时展示搜索统计、文件分布、热门文件

Features:
- Real-time file system statistics
- File type distribution chart
- Top accessed files (frecency)
- Git status overview
- Interactive search mode
- ASCII art charts
"""

import os
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional

from filepulse.frecency import FrecencyStore
from filepulse.git_aware import GitAwareness
from filepulse.config import Config


class TUIDashboard:
    """
    Terminal UI Dashboard for FilePulse.

    Displays real-time statistics, file distribution,
    and interactive search capabilities.
    """

    def __init__(self, root_path: str = ".", refresh_interval: int = 3, config: Optional[Config] = None):
        self.root_path = Path(root_path).resolve()
        self.refresh_interval = refresh_interval
        self.config = config or Config()
        self.frecency_store = FrecencyStore(self.config.data_dir)
        self.git_aware = GitAwareness()
        self.git_aware.detect_repo(str(self.root_path))
        self._running = False

    def run(self) -> None:
        """Start the TUI dashboard."""
        self._running = True
        self._clear_screen()

        try:
            while self._running:
                self._render()
                self._wait_for_input()
        except KeyboardInterrupt:
            self._running = False
            self._clear_screen()
            print("\033[1;36m🦞 FilePulse Dashboard closed.\033[0m\n")

    def _render(self) -> None:
        """Render the full dashboard."""
        self._clear_screen()

        # Header
        print(self._header())

        # File system stats
        print(self._file_stats())

        # File type distribution
        print(self._type_distribution())

        # Frecency top files
        print(self._frecency_top())

        # Git status
        if self.git_aware.is_git_repo():
            print(self._git_status())

        # Footer
        print(self._footer())

    def _header(self) -> str:
        """Render dashboard header."""
        branch = self.git_aware.get_branch() or "N/A"
        lines = [
            f"\033[1;36m╔══════════════════════════════════════════════════════════════╗\033[0m",
            f"\033[1;36m║\033[0m  \033[1;33m🦞 FilePulse Dashboard\033[0m  \033[90mv1.0.0\033[0m                          \033[1;36m║\033[0m",
            f"\033[1;36m║\033[0m  \033[90mPath: {self._truncate(str(self.root_path), 52):<52}\033[0m  \033[1;36m║\033[0m",
            f"\033[1;36m║\033[0m  \033[90mBranch: {branch:<50}\033[0m  \033[1;36m║\033[0m",
            f"\033[1;36m╚══════════════════════════════════════════════════════════════╝\033[0m",
        ]
        return "\n".join(lines)

    def _file_stats(self) -> str:
        """Render file system statistics."""
        total_files = 0
        total_dirs = 0
        total_size = 0
        type_counter = Counter()

        try:
            for entry in self.root_path.rglob("*"):
                if entry.is_file():
                    try:
                        stat = entry.stat()
                        total_files += 1
                        total_size += stat.st_size
                        ext = entry.suffix.lstrip(".").lower() or "other"
                        type_counter[ext] += 1
                    except (OSError, PermissionError):
                        pass
                elif entry.is_dir():
                    total_dirs += 1
        except (PermissionError, OSError):
            pass

        lines = [
            f"\033[1;33m📂 File System Statistics\033[0m",
            f"\033[90m{'─' * 60}\033[0m",
            f"  📁 Directories:  \033[1;37m{total_dirs:,}\033[0m",
            f"  📄 Files:        \033[1;37m{total_files:,}\033[0m",
            f"  💾 Total Size:   \033[1;37m{self._format_size(total_size)}\033[0m",
            f"  📊 File Types:   \033[1;37m{len(type_counter):,}\033[0m",
        ]
        return "\n".join(lines)

    def _type_distribution(self) -> str:
        """Render file type distribution chart."""
        type_counter = Counter()

        try:
            for entry in self.root_path.rglob("*"):
                if entry.is_file():
                    ext = entry.suffix.lstrip(".").lower() or "other"
                    type_counter[ext] += 1
        except (PermissionError, OSError):
            pass

        top_types = type_counter.most_common(10)
        if not top_types:
            return "\n\033[1;33m📊 File Type Distribution\033[0m\n  \033[90mNo files found\033[0m"

        max_count = top_types[0][1]
        bar_width = 30

        lines = [
            f"\n\033[1;33m📊 File Type Distribution (Top 10)\033[0m",
            f"\033[90m{'─' * 60}\033[0m",
        ]

        for ext, count in top_types:
            filled = int((count / max_count) * bar_width) if max_count > 0 else 0
            bar = "█" * filled + "░" * (bar_width - filled)
            pct = (count / sum(type_counter.values()) * 100) if type_counter else 0
            lines.append(f"  \033[36m.{ext:<8}\033[0m \033[32m{bar}\033[0m \033[37m{count:>5}\033[0m \033[90m({pct:.1f}%)\033[0m")

        return "\n".join(lines)

    def _frecency_top(self) -> str:
        """Render top accessed files from frecency store."""
        stats = self.frecency_store.get_stats(top_n=8)
        top_files = stats.get("top_files", [])

        if not top_files:
            return "\n\033[1;33m🔥 Top Accessed Files\033[0m\n  \033[90mNo frecency data yet. Start searching!\033[0m"

        lines = [
            f"\n\033[1;33m🔥 Top Accessed Files (Frecency)\033[0m",
            f"\033[90m{'─' * 60}\033[0m",
        ]

        for i, entry in enumerate(top_files, 1):
            path = entry.get("path", "unknown")
            score = entry.get("score", 0)
            count = entry.get("count", 0)

            # Truncate long paths
            display_path = self._truncate(os.path.basename(path), 40)
            dir_path = os.path.dirname(path)
            if dir_path:
                display_path = f"{self._truncate(os.path.basename(dir_path), 15)}/{display_path}"

            bar_len = 15
            filled = int(score * bar_len)
            bar = "█" * filled + "░" * (bar_len - filled)

            lines.append(f"  \033[33m{i:>2}.\033[0m \033[32m{bar}\033[0m \033[37m{display_path:<45}\033[0m \033[90m×{count}\033[0m")

        return "\n".join(lines)

    def _git_status(self) -> str:
        """Render git status overview."""
        modified_files = self.git_aware.get_modified_files()
        staged_files = self.git_aware.get_staged_files()
        branch = self.git_aware.get_branch() or "unknown"

        lines = [
            f"\n\033[1;33m🔀 Git Status\033[0m",
            f"\033[90m{'─' * 60}\033[0m",
            f"  🌿 Branch:       \033[1;37m{branch}\033[0m",
            f"  ✎ Modified:     \033[33m{len(modified_files)}\033[0m",
            f"  📋 Staged:       \033[32m{len(staged_files)}\033[0m",
        ]

        # Show a few modified files
        if modified_files:
            lines.append(f"\n  \033[90mRecent changes:\033[0m")
            for fp in list(modified_files)[:5]:
                name = os.path.basename(fp)
                status = self.git_aware.get_status(fp) or "?"
                status_icon = {"modified": "✎", "added": "+", "deleted": "-", "untracked": "?"}.get(status, "?")
                color = {"modified": "33", "added": "32", "deleted": "31", "untracked": "90"}.get(status, "90")
                lines.append(f"    \033[{color}m{status_icon} {self._truncate(name, 50)}\033[0m")

        return "\n".join(lines)

    def _footer(self) -> str:
        """Render dashboard footer."""
        lines = [
            f"\n\033[90m{'─' * 60}\033[0m",
            f"  \033[90mAuto-refresh: {self.refresh_interval}s | Press Ctrl+C to exit\033[0m",
            f"  \033[90m{'─' * 60}\033[0m",
        ]
        return "\n".join(lines)

    def _wait_for_input(self) -> None:
        """Wait for refresh interval or user input."""
        try:
            time.sleep(self.refresh_interval)
        except KeyboardInterrupt:
            self._running = False

    @staticmethod
    def _clear_screen() -> None:
        """Clear terminal screen."""
        print("\033[2J\033[H", end="", flush=True)

    @staticmethod
    def _truncate(text: str, max_len: int) -> str:
        """Truncate text to max length with ellipsis."""
        if len(text) <= max_len:
            return text
        return text[:max_len - 3] + "..."

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        """Format bytes to human-readable string."""
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} PB"
