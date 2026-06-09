#!/usr/bin/env python3
"""
FilePulse Git Awareness
Git状态感知模块 — 优先展示已修改/已添加的文件

Detects git repository status and provides file-level git information
to boost search ranking for files that are currently being worked on.
"""

import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Set


class GitAwareness:
    """
    Git-aware file status detection.

    Provides git status information for files to boost search ranking
    for files that are modified, added, or involved in the current work.
    """

    def __init__(self):
        self._repo_root: Optional[str] = None
        self._cached_status: Dict[str, str] = {}
        self._cached_branch: Optional[str] = None
        self._is_git_repo: Optional[bool] = None

    def detect_repo(self, path: str) -> Optional[str]:
        """
        Detect if the given path is inside a git repository.

        Args:
            path: Directory or file path

        Returns:
            Repository root path, or None if not in a git repo
        """
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=path if os.path.isdir(path) else os.path.dirname(path),
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                self._repo_root = result.stdout.strip()
                self._is_git_repo = True
                return self._repo_root
        except (subprocess.SubprocessError, FileNotFoundError, OSError):
            pass

        self._is_git_repo = False
        return None

    def get_status(self, file_path: str) -> Optional[str]:
        """
        Get git status for a specific file.

        Args:
            file_path: Absolute file path

        Returns:
            Status string (modified, added, deleted, untracked, staged) or None
        """
        if file_path in self._cached_status:
            return self._cached_status[file_path]

        # Ensure we have repo root
        if not self._repo_root:
            self.detect_repo(file_path)

        if not self._repo_root:
            return None

        try:
            result = subprocess.run(
                ["git", "status", "--porcelain", "--", file_path],
                cwd=self._repo_root,
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0 and result.stdout.strip():
                status_line = result.stdout.strip().split("\n")[0]
                status_code = status_line[:2].strip()

                status_map = {
                    "M": "modified",
                    "A": "added",
                    "D": "deleted",
                    "R": "renamed",
                    "C": "copied",
                    "?": "untracked",
                    "MM": "modified",
                    "AM": "added",
                    "!!": "ignored",
                }

                status = status_map.get(status_code, status_code.lower())
                self._cached_status[file_path] = status
                return status

        except (subprocess.SubprocessError, FileNotFoundError, OSError):
            pass

        return None

    def get_branch(self) -> Optional[str]:
        """Get current git branch name."""
        if self._cached_branch:
            return self._cached_branch

        if not self._repo_root:
            return None

        try:
            result = subprocess.run(
                ["git", "branch", "--show-current"],
                cwd=self._repo_root,
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                self._cached_branch = result.stdout.strip()
                return self._cached_branch
        except (subprocess.SubprocessError, FileNotFoundError, OSError):
            pass

        return None

    def get_modified_files(self) -> Set[str]:
        """
        Get set of all modified/added/untracked files in the repo.

        Returns:
            Set of absolute file paths
        """
        if not self._repo_root:
            return set()

        try:
            result = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=self._repo_root,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                files = set()
                for line in result.stdout.strip().split("\n"):
                    if line:
                        # Extract file path from status line
                        parts = line[3:].split(" -> ")
                        file_name = parts[-1].strip()
                        abs_path = os.path.join(self._repo_root, file_name)
                        files.add(abs_path)
                        self._cached_status[abs_path] = self._parse_status_code(line[:2])
                return files
        except (subprocess.SubprocessError, FileNotFoundError, OSError):
            pass

        return set()

    def get_staged_files(self) -> Set[str]:
        """Get set of staged files."""
        if not self._repo_root:
            return set()

        try:
            result = subprocess.run(
                ["git", "diff", "--name-only", "--cached"],
                cwd=self._repo_root,
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                return {
                    os.path.join(self._repo_root, f.strip())
                    for f in result.stdout.strip().split("\n")
                    if f.strip()
                }
        except (subprocess.SubprocessError, FileNotFoundError, OSError):
            pass

        return set()

    def is_git_repo(self) -> bool:
        """Check if current directory is a git repository."""
        if self._is_git_repo is not None:
            return self._is_git_repo
        return self.detect_repo(".") is not None

    @staticmethod
    def _parse_status_code(code: str) -> str:
        """Parse git status code to human-readable status."""
        code = code.strip()
        status_map = {
            "M": "modified",
            "A": "added",
            "D": "deleted",
            "R": "renamed",
            "C": "copied",
            "?": "untracked",
            "!": "ignored",
        }
        # Handle two-column status (index, worktree)
        if len(code) == 2:
            return status_map.get(code[1], status_map.get(code[0], code.lower()))
        return status_map.get(code, code.lower())

    def refresh(self) -> None:
        """Clear cached status and refresh from git."""
        self._cached_status.clear()
        self._cached_branch = None
