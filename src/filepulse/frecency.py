#!/usr/bin/env python3
"""
FilePulse Frecency Store
Frecency记忆排序存储模块 — 基于频率和最近性的加权排序

Frecency = frequency * recency_weight
recency_weight uses exponential decay based on half-life.
"""

import json
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class FrecencyStore:
    """
    Frecency-based file access tracking store.

    Tracks how often and how recently files are accessed,
    providing a relevance score that combines both signals.
    Uses exponential time decay for recency weighting.
    """

    def __init__(self, data_dir: Path, half_life_days: float = 7.0,
                 max_entries: int = 50000, disabled: bool = False):
        self._data_dir = Path(data_dir)
        self._store_path = self._data_dir / "frecency.json"
        self._half_life = half_life_days * 86400  # Convert to seconds
        self._max_entries = max_entries
        self._disabled = disabled
        self._store: Dict[str, Dict] = {}
        self._load()

    def _load(self) -> None:
        """Load frecency store from disk."""
        if self._disabled:
            return
        if self._store_path.exists():
            try:
                with open(self._store_path, "r", encoding="utf-8") as f:
                    self._store = json.load(f)
            except (json.JSONDecodeError, IOError):
                self._store = {}

    def _save(self) -> None:
        """Save frecency store to disk."""
        if self._disabled:
            return
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(self._store_path, "w", encoding="utf-8") as f:
                json.dump(self._store, f, ensure_ascii=False)
        except IOError:
            pass

    def record_access(self, file_path: str) -> None:
        """
        Record a file access event.

        Args:
            file_path: Absolute or normalized file path
        """
        if self._disabled:
            return

        # Normalize path
        normalized = os.path.normpath(file_path)
        now = time.time()

        if normalized not in self._store:
            self._store[normalized] = {
                "count": 0,
                "last_access": 0,
                "first_access": now,
                "scores": [],
            }

        entry = self._store[normalized]
        entry["count"] += 1
        entry["last_access"] = now

        # Trim if exceeding max entries
        if len(self._store) > self._max_entries:
            self._evict_old_entries()

        # Periodic save (every 10 accesses)
        if entry["count"] % 10 == 0:
            self._save()

    def get_score(self, file_path: str) -> float:
        """
        Calculate the frecency score for a file.

        Score = sum of decayed weights for each access.
        Recent accesses contribute more than older ones.

        Args:
            file_path: File path to score

        Returns:
            Frecency score (0.0 to 1.0 normalized)
        """
        normalized = os.path.normpath(file_path)
        if normalized not in self._store:
            return 0.0

        entry = self._store[normalized]
        now = time.time()
        count = entry["count"]
        last_access = entry["last_access"]

        # Calculate time decay factor
        if self._half_life <= 0:
            recency = 1.0
        else:
            time_since_access = now - last_access
            recency = 0.5 ** (time_since_access / self._half_life)

        # Combine frequency and recency
        # Use logarithmic scaling for frequency to prevent dominance
        import math
        freq_factor = math.log1p(count) / math.log1p(100)  # Normalize to 0-1 range
        raw_score = freq_factor * recency

        return min(1.0, max(0.0, raw_score))

    def get_scores_batch(self, file_paths: List[str]) -> Dict[str, float]:
        """
        Calculate frecency scores for multiple files.

        Args:
            file_paths: List of file paths

        Returns:
            Dictionary mapping file paths to scores
        """
        return {fp: self.get_score(fp) for fp in file_paths}

    def index_directory(self, path: str, force: bool = False, max_depth: Optional[int] = None) -> int:
        """
        Index all files in a directory, recording initial access.

        Args:
            path: Directory path to index
            force: Force re-index even if already indexed
            max_depth: Maximum directory depth

        Returns:
            Number of files indexed
        """
        count = 0
        root = Path(path)
        if not root.exists():
            return 0

        for item in root.rglob("*"):
            if not item.is_file():
                continue

            # Check depth
            if max_depth is not None:
                try:
                    rel_depth = len(item.relative_to(root).parts)
                    if rel_depth > max_depth:
                        continue
                except ValueError:
                    continue

            normalized = os.path.normpath(str(item))
            if force or normalized not in self._store:
                self._store[normalized] = {
                    "count": 1,
                    "last_access": time.time(),
                    "first_access": time.time(),
                }
                count += 1

        self._save()
        return count

    def get_stats(self, top_n: int = 10) -> Dict:
        """
        Get frecency statistics.

        Args:
            top_n: Number of top files to return

        Returns:
            Statistics dictionary
        """
        # Calculate scores for all entries
        scored = []
        for path, entry in self._store.items():
            score = self.get_score(path)
            scored.append({
                "path": path,
                "count": entry["count"],
                "last_access": entry["last_access"],
                "score": round(score, 4),
            })

        # Sort by score descending
        scored.sort(key=lambda x: x["score"], reverse=True)

        # Get cache file size
        cache_size = 0
        if self._store_path.exists():
            cache_size = self._store_path.stat().st_size

        return {
            "total_files": len(self._store),
            "total_searches": sum(e["count"] for e in self._store.values()),
            "cache_size": cache_size,
            "top_files": scored[:top_n],
        }

    def clear(self) -> None:
        """Clear all frecency data."""
        self._store = {}
        if self._store_path.exists():
            self._store_path.unlink()

    def _evict_old_entries(self) -> None:
        """Evict entries with lowest scores to stay within max_entries."""
        if len(self._store) <= self._max_entries:
            return

        # Calculate scores and sort
        scored = [(path, self.get_score(path)) for path in self._store]
        scored.sort(key=lambda x: x[1])

        # Remove bottom 10%
        to_remove = int(len(scored) * 0.1)
        for path, _ in scored[:to_remove]:
            del self._store[path]

        self._save()
