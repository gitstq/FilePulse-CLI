#!/usr/bin/env python3
"""
FilePulse Fuzzy Matcher
模糊匹配模块 — 支持拼写容错、子串匹配、智能排序

Implements a lightweight fuzzy matching algorithm combining:
- Subsequence matching (characters appear in order)
- Consecutive character bonus
- Case-insensitive comparison
- CJK character support
- Levenshtein distance fallback
"""

import math
import re
import unicodedata
from typing import List, Optional, Tuple


class FuzzyMatcher:
    """
    Lightweight fuzzy string matching engine.

    Combines subsequence matching with character-level scoring
    for intelligent file name and content matching.
    """

    def __init__(self, threshold: float = 0.5):
        """
        Initialize fuzzy matcher.

        Args:
            threshold: Minimum match score (0.0-1.0) to consider a match
        """
        self.threshold = threshold

    def match(self, query: str, target: str) -> float:
        """
        Calculate fuzzy match score between query and target.

        Args:
            query: Search query string
            target: Target string to match against

        Returns:
            Match score from 0.0 (no match) to 1.0 (perfect match)
        """
        if not query or not target:
            return 0.0

        # Exact match
        if query.lower() == target.lower():
            return 1.0

        # Target contains query
        if query.lower() in target.lower():
            # Score based on relative length
            return 0.7 + 0.3 * (len(query) / len(target))

        # Subsequence match
        subseq_score = self._subsequence_score(query, target)
        if subseq_score > self.threshold:
            return subseq_score

        # Levenshtein-based match
        lev_score = self._levenshtein_score(query, target)
        return max(subseq_score, lev_score)

    def match_list(self, query: str, targets: List[str], top_n: int = 20) -> List[Tuple[str, float]]:
        """
        Match query against a list of targets and return top results.

        Args:
            query: Search query string
            targets: List of target strings
            top_n: Maximum number of results

        Returns:
            List of (target, score) tuples sorted by score descending
        """
        scored = []
        for target in targets:
            score = self.match(query, target)
            if score >= self.threshold:
                scored.append((target, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_n]

    def _subsequence_score(self, query: str, target: str) -> float:
        """
        Calculate subsequence match score.

        Rewards consecutive character matches and penalizes gaps.
        """
        query_lower = query.lower()
        target_lower = target.lower()

        q_len = len(query_lower)
        t_len = len(target_lower)

        if q_len == 0 or t_len == 0:
            return 0.0

        # Find subsequence match positions
        positions = []
        t_idx = 0
        for q_char in query_lower:
            found = False
            while t_idx < t_len:
                if target_lower[t_idx] == q_char:
                    positions.append(t_idx)
                    t_idx += 1
                    found = True
                    break
                t_idx += 1
            if not found:
                return 0.0  # Not a subsequence

        if len(positions) != q_len:
            return 0.0

        # Calculate score components
        # 1. Base score: ratio of matched characters
        base_score = q_len / t_len

        # 2. Consecutive bonus: reward consecutive matches
        consecutive_bonus = 0.0
        for i in range(1, len(positions)):
            if positions[i] == positions[i - 1] + 1:
                consecutive_bonus += 0.1

        # 3. Compactness bonus: prefer matches that are close together
        span = positions[-1] - positions[0] + 1
        compactness = q_len / span if span > 0 else 1.0

        # 4. Start bonus: prefer matches near the beginning
        start_bonus = 1.0 - (positions[0] / t_len) * 0.3

        # 5. Word boundary bonus: prefer matches at word boundaries
        word_boundary_bonus = 0.0
        separators = set("_-. /\\")
        for pos in positions:
            if pos == 0 or target_lower[pos - 1] in separators:
                word_boundary_bonus += 0.05

        # Combine scores
        raw_score = (base_score * 0.4 +
                     consecutive_bonus * 0.2 +
                     compactness * 0.2 +
                     start_bonus * 0.1 +
                     min(word_boundary_bonus, 0.1))

        return min(1.0, max(0.0, raw_score))

    def _levenshtein_score(self, query: str, target: str) -> float:
        """
        Calculate Levenshtein distance-based match score.
        """
        query_lower = query.lower()
        target_lower = target.lower()

        distance = self._levenshtein_distance(query_lower, target_lower)
        max_len = max(len(query_lower), len(target_lower))

        if max_len == 0:
            return 1.0

        # Convert distance to similarity score
        similarity = 1.0 - (distance / max_len)
        return max(0.0, similarity * 0.8)  # Cap at 0.8 for Levenshtein

    @staticmethod
    def _levenshtein_distance(s1: str, s2: str) -> int:
        """
        Calculate Levenshtein edit distance between two strings.
        Uses optimized dynamic programming approach.
        """
        if len(s1) < len(s2):
            return FuzzyMatcher._levenshtein_distance(s2, s1)

        if len(s2) == 0:
            return len(s1)

        prev_row = list(range(len(s2) + 1))
        curr_row = [0] * (len(s2) + 1)

        for i, c1 in enumerate(s1):
            curr_row[0] = i + 1
            for j, c2 in enumerate(s2):
                # Cost is 0 if characters match, 1 otherwise
                cost = 0 if c1 == c2 else 1
                curr_row[j + 1] = min(
                    curr_row[j] + 1,       # Insertion
                    prev_row[j + 1] + 1,   # Deletion
                    prev_row[j] + cost,     # Substitution
                )
            prev_row, curr_row = curr_row, prev_row

        return prev_row[len(s2)]

    def highlight_matches(self, query: str, target: str) -> str:
        """
        Highlight matched characters in target string.

        Args:
            query: Search query
            target: Target string

        Returns:
            Target string with matched characters wrapped in markers
        """
        query_lower = query.lower()
        target_lower = target.lower()

        if query_lower in target_lower:
            # Simple substring highlight
            idx = target_lower.index(query_lower)
            return (target[:idx] +
                    "\033[1;32m" + target[idx:idx + len(query)] + "\033[0m" +
                    target[idx + len(query):])

        # Subsequence highlight
        positions = []
        t_idx = 0
        for q_char in query_lower:
            while t_idx < len(target_lower):
                if target_lower[t_idx] == q_char:
                    positions.append(t_idx)
                    t_idx += 1
                    break
                t_idx += 1

        if not positions:
            return target

        # Build highlighted string
        result = []
        pos_set = set(positions)
        for i, char in enumerate(target):
            if i in pos_set:
                result.append(f"\033[1;32m{char}\033[0m")
            else:
                result.append(char)

        return "".join(result)
