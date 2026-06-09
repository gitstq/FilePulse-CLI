#!/usr/bin/env python3
"""
FilePulse File Searcher
核心文件搜索引擎 — 支持文件名搜索、内容搜索、多维度过滤、智能排序

Features:
- Filename and content search modes
- File type filtering
- Size filtering
- Depth limiting
- Hidden file handling
- Ignore patterns (gitignore-like)
- Frecency-aware ranking
- Git-aware ranking
"""

import fnmatch
import os
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Any

from filepulse.frecency import FrecencyStore
from filepulse.fuzzy import FuzzyMatcher
from filepulse.git_aware import GitAwareness


# Default ignore patterns (similar to .gitignore)
DEFAULT_IGNORE_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", "env",
    ".idea", ".vscode", ".settings", "dist", "build", ".next", ".nuxt",
    "target", "coverage", ".tox", ".mypy_cache", ".pytest_cache",
    ".ruff_cache", ".eggs", "*.egg-info", ".cache", ".parcel-cache",
    ".turbo", "vendor", "Pods", ".terraform", ".serverless",
}

DEFAULT_IGNORE_FILES = {
    ".DS_Store", "Thumbs.db", "desktop.ini", ".gitkeep", ".gitignore",
    "*.pyc", "*.pyo", "*.class", "*.o", "*.so", "*.dylib", "*.dll",
    "*.exe", "*.bin", "*.lock", "*.log",
}


class FileSearcher:
    """
    Intelligent file search engine with frecency ranking,
    fuzzy matching, and git-aware filtering.
    """

    def __init__(
        self,
        root_path: str = ".",
        file_types: Optional[List[str]] = None,
        max_depth: Optional[int] = None,
        include_hidden: bool = False,
        ignore_patterns: Optional[List[str]] = None,
        min_size: Optional[int] = None,
        max_size: Optional[int] = None,
    ):
        """
        Initialize file searcher.

        Args:
            root_path: Root directory to search in
            file_types: List of file extensions to include (e.g., ["py", "js"])
            max_depth: Maximum directory traversal depth
            include_hidden: Whether to include hidden files/directories
            ignore_patterns: Additional glob patterns to ignore
            min_size: Minimum file size in bytes
            max_size: Maximum file size in bytes
        """
        self.root_path = Path(root_path).resolve()
        self.file_types = set(t.lstrip(".").lower() for t in file_types) if file_types else None
        self.max_depth = max_depth
        self.include_hidden = include_hidden
        self.min_size = min_size
        self.max_size = max_size

        # Compile ignore patterns
        self._ignore_dirs = DEFAULT_IGNORE_DIRS.copy()
        self._ignore_files = DEFAULT_IGNORE_FILES.copy()
        if ignore_patterns:
            for pattern in ignore_patterns:
                if pattern.startswith("*"):
                    self._ignore_files.add(pattern)
                else:
                    self._ignore_dirs.add(pattern)

    def search(
        self,
        query: str,
        content_mode: bool = False,
        fuzzy: bool = True,
        fuzzy_matcher: Optional[FuzzyMatcher] = None,
        max_results: int = 20,
        sort_by: str = "frecency",
        frecency_store: Optional[FrecencyStore] = None,
        git_aware: Optional[GitAwareness] = None,
    ) -> List[Dict[str, Any]]:
        """
        Execute file search.

        Args:
            query: Search query string
            content_mode: If True, search file contents instead of names
            fuzzy: Enable fuzzy matching
            fuzzy_matcher: FuzzyMatcher instance
            max_results: Maximum number of results to return
            sort_by: Sort method (frecency, name, size, modified, relevance)
            frecency_store: FrecencyStore for frecency scoring
            git_aware: GitAwareness for git status info

        Returns:
            List of result dictionaries sorted by score
        """
        if not self.root_path.exists():
            return []

        matcher = fuzzy_matcher or FuzzyMatcher()
        results = []

        # Walk directory tree
        for file_path in self._walk_files():
            try:
                stat = file_path.stat()
            except (OSError, PermissionError):
                continue

            # Size filter
            if self.min_size is not None and stat.st_size < self.min_size:
                continue
            if self.max_size is not None and stat.st_size > self.max_size:
                continue

            rel_path = str(file_path.relative_to(self.root_path))
            name = file_path.name
            ext = file_path.suffix.lstrip(".").lower()

            # Calculate match score
            if content_mode:
                score = self._content_search(file_path, query, matcher, fuzzy)
                if score <= 0:
                    continue
            else:
                # Filename matching
                if fuzzy:
                    # Try full path first, then just filename
                    path_score = matcher.match(query, rel_path)
                    name_score = matcher.match(query, name)
                    score = max(path_score, name_score)
                else:
                    # Exact substring match
                    if query.lower() in name.lower() or query.lower() in rel_path.lower():
                        score = 0.8
                    else:
                        score = 0.0

                if score <= 0:
                    continue

            # Build result entry
            result = {
                "path": rel_path,
                "absolute_path": str(file_path),
                "name": name,
                "type": ext,
                "size": stat.st_size,
                "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
                "score": score,
            }

            # Add frecency score
            if frecency_store:
                frecency_score = frecency_store.get_score(str(file_path))
                result["frecency"] = round(frecency_score, 4)
                if sort_by == "frecency":
                    result["score"] = score * 0.6 + frecency_score * 0.4

            # Add git status
            if git_aware:
                git_status = git_aware.get_status(str(file_path))
                if git_status:
                    result["git_status"] = git_status
                    # Boost score for modified files
                    if git_status in ("modified", "added"):
                        result["score"] = min(1.0, result["score"] + 0.1)

            results.append(result)

        # Sort results
        results = self._sort_results(results, sort_by)

        return results[:max_results]

    def _walk_files(self) -> List[Path]:
        """
        Walk the directory tree, yielding file paths.
        Respects ignore patterns, depth limits, and hidden file settings.
        """
        files = []
        try:
            self._walk_recursive(self.root_path, 0, files)
        except (PermissionError, OSError):
            pass
        return files

    def _walk_recursive(self, current: Path, depth: int, files: List[Path]) -> None:
        """Recursively walk directory tree."""
        if self.max_depth is not None and depth > self.max_depth:
            return

        try:
            entries = list(current.iterdir())
        except (PermissionError, OSError):
            return

        for entry in entries:
            # Skip hidden files/directories
            if not self.include_hidden and entry.name.startswith("."):
                continue

            if entry.is_dir():
                # Check ignore patterns
                if entry.name in self._ignore_dirs:
                    continue
                self._walk_recursive(entry, depth + 1, files)
            elif entry.is_file():
                # Check ignore patterns
                if self._should_ignore_file(entry.name):
                    continue
                # Check file type filter
                if self.file_types:
                    ext = entry.suffix.lstrip(".").lower()
                    if ext not in self.file_types:
                        continue
                files.append(entry)

    def _should_ignore_file(self, filename: str) -> bool:
        """Check if a file should be ignored based on patterns."""
        for pattern in self._ignore_files:
            if fnmatch.fnmatch(filename, pattern):
                return True
        return False

    def _content_search(
        self,
        file_path: Path,
        query: str,
        matcher: FuzzyMatcher,
        fuzzy: bool,
    ) -> float:
        """
        Search file content for the query.

        Returns:
            Match score (0.0 if no match)
        """
        # Skip binary files and large files
        try:
            size = file_path.stat().st_size
            if size > 10 * 1024 * 1024:  # 10MB limit
                return 0.0
            if self._is_binary(file_path):
                return 0.0
        except (OSError, PermissionError):
            return 0.0

        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except (IOError, PermissionError):
            return 0.0

        if not content:
            return 0.0

        if fuzzy:
            # Search line by line for best match
            best_score = 0.0
            for line in content.splitlines():
                line_score = matcher.match(query, line.strip())
                if line_score > best_score:
                    best_score = line_score
            return best_score
        else:
            # Exact substring search
            if query.lower() in content.lower():
                # Score based on number of occurrences
                count = content.lower().count(query.lower())
                return min(1.0, 0.5 + count * 0.1)
            return 0.0

    @staticmethod
    def _is_binary(file_path: Path) -> bool:
        """Check if a file is likely binary."""
        binary_extensions = {
            "png", "jpg", "jpeg", "gif", "bmp", "ico", "webp", "svg",
            "mp3", "mp4", "avi", "mov", "mkv", "flac", "wav",
            "zip", "tar", "gz", "bz2", "xz", "7z", "rar",
            "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
            "exe", "dll", "so", "dylib", "bin", "dat",
            "pyc", "pyo", "class", "o", "obj",
            "woff", "woff2", "ttf", "otf", "eot",
            "sqlite", "db", "sqlite3",
        }
        ext = file_path.suffix.lstrip(".").lower()
        if ext in binary_extensions:
            return True

        # Check file content for null bytes
        try:
            with open(file_path, "rb") as f:
                chunk = f.read(8192)
                return b"\x00" in chunk
        except (IOError, PermissionError):
            return True

    @staticmethod
    def _sort_results(results: List[Dict], sort_by: str) -> List[Dict]:
        """Sort results by the specified method."""
        if sort_by == "frecency":
            results.sort(key=lambda x: x.get("score", 0), reverse=True)
        elif sort_by == "name":
            results.sort(key=lambda x: x["name"].lower())
        elif sort_by == "size":
            results.sort(key=lambda x: x.get("size", 0), reverse=True)
        elif sort_by == "modified":
            results.sort(key=lambda x: x.get("modified", ""), reverse=True)
        elif sort_by == "relevance":
            results.sort(key=lambda x: x.get("score", 0), reverse=True)
        return results
