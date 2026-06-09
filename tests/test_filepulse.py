#!/usr/bin/env python3
"""
FilePulse-CLI Test Suite
测试套件 — 覆盖核心模块功能
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from filepulse.fuzzy import FuzzyMatcher
from filepulse.frecency import FrecencyStore
from filepulse.searcher import FileSearcher
from filepulse.exporter import ResultExporter
from filepulse.config import Config


class TestFuzzyMatcher(unittest.TestCase):
    """Test fuzzy matching functionality."""

    def setUp(self):
        self.matcher = FuzzyMatcher(threshold=0.3)

    def test_exact_match(self):
        """Test exact string match returns 1.0."""
        score = self.matcher.match("hello", "hello")
        self.assertEqual(score, 1.0)

    def test_case_insensitive(self):
        """Test case-insensitive matching."""
        score = self.matcher.match("Hello", "hello")
        self.assertEqual(score, 1.0)

    def test_substring_match(self):
        """Test substring matching."""
        score = self.matcher.match("main", "main.py")
        self.assertGreater(score, 0.7)

    def test_subsequence_match(self):
        """Test subsequence matching."""
        score = self.matcher.match("mp", "main.py")
        self.assertGreater(score, 0.0)

    def test_no_match(self):
        """Test no match returns 0."""
        score = self.matcher.match("xyz", "abc")
        self.assertLess(score, 0.1)

    def test_empty_query(self):
        """Test empty query returns 0."""
        score = self.matcher.match("", "hello")
        self.assertEqual(score, 0.0)

    def test_empty_target(self):
        """Test empty target returns 0."""
        score = self.matcher.match("hello", "")
        self.assertEqual(score, 0.0)

    def test_match_list(self):
        """Test matching against list of targets."""
        results = self.matcher.match_list("main", ["main.py", "utils.py", "test_main.js", "README.md"])
        self.assertTrue(len(results) > 0)
        self.assertEqual(results[0][0], "main.py")

    def test_chinese_characters(self):
        """Test CJK character matching."""
        score = self.matcher.match("配置", "配置文件.py")
        self.assertGreater(score, 0.5)

    def test_levenshtein_distance(self):
        """Test Levenshtein distance calculation."""
        dist = FuzzyMatcher._levenshtein_distance("kitten", "sitting")
        self.assertEqual(dist, 3)

    def test_levenshtein_same(self):
        """Test Levenshtein distance for identical strings."""
        dist = FuzzyMatcher._levenshtein_distance("hello", "hello")
        self.assertEqual(dist, 0)

    def test_levenshtein_empty(self):
        """Test Levenshtein distance with empty string."""
        dist = FuzzyMatcher._levenshtein_distance("", "hello")
        self.assertEqual(dist, 5)


class TestFrecencyStore(unittest.TestCase):
    """Test frecency store functionality."""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.store = FrecencyStore(
            data_dir=self.tmp_dir,
            half_life_days=7.0,
            max_entries=100,
        )

    def tearDown(self):
        # Clean up
        store_path = Path(self.tmp_dir) / "frecency.json"
        if store_path.exists():
            store_path.unlink()

    def test_record_access(self):
        """Test recording file access."""
        self.store.record_access("/tmp/test.py")
        score = self.store.get_score("/tmp/test.py")
        self.assertGreater(score, 0.0)

    def test_multiple_accesses(self):
        """Test multiple accesses increase score."""
        path = "/tmp/test.py"
        self.store.record_access(path)
        score1 = self.store.get_score(path)

        for _ in range(10):
            self.store.record_access(path)
        score2 = self.store.get_score(path)

        self.assertGreater(score2, score1)

    def test_unknown_file_score(self):
        """Test unknown file returns 0 score."""
        score = self.store.get_score("/tmp/nonexistent.py")
        self.assertEqual(score, 0.0)

    def test_disabled_store(self):
        """Test disabled store doesn't record."""
        disabled_store = FrecencyStore(self.tmp_dir, disabled=True)
        disabled_store.record_access("/tmp/test.py")
        score = disabled_store.get_score("/tmp/test.py")
        self.assertEqual(score, 0.0)

    def test_batch_scores(self):
        """Test batch score calculation."""
        paths = ["/tmp/a.py", "/tmp/b.py", "/tmp/c.py"]
        for p in paths:
            self.store.record_access(p)

        scores = self.store.get_scores_batch(paths)
        self.assertEqual(len(scores), 3)
        for score in scores.values():
            self.assertGreater(score, 0.0)

    def test_clear(self):
        """Test clearing store."""
        self.store.record_access("/tmp/test.py")
        self.store.clear()
        score = self.store.get_score("/tmp/test.py")
        self.assertEqual(score, 0.0)

    def test_stats(self):
        """Test statistics generation."""
        for i in range(5):
            self.store.record_access(f"/tmp/file_{i}.py")
            # Access first file more times
            if i == 0:
                for _ in range(5):
                    self.store.record_access("/tmp/file_0.py")

        stats = self.store.get_stats(top_n=3)
        self.assertEqual(stats["total_files"], 5)
        self.assertTrue(len(stats["top_files"]) <= 3)
        # First file should be top
        self.assertEqual(stats["top_files"][0]["path"], os.path.normpath("/tmp/file_0.py"))


class TestFileSearcher(unittest.TestCase):
    """Test file searcher functionality."""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        # Create test files
        (Path(self.tmp_dir) / "main.py").write_text("def main(): pass", encoding="utf-8")
        (Path(self.tmp_dir) / "utils.py").write_text("def helper(): pass", encoding="utf-8")
        (Path(self.tmp_dir) / "config.json").write_text('{"key": "value"}', encoding="utf-8")
        subdir = Path(self.tmp_dir) / "subdir"
        subdir.mkdir()
        (subdir / "test_main.js").write_text("console.log('test');", encoding="utf-8")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_basic_search(self):
        """Test basic filename search."""
        searcher = FileSearcher(root_path=self.tmp_dir)
        results = searcher.search("main", fuzzy=False)
        self.assertTrue(len(results) >= 2)  # main.py and test_main.js

    def test_fuzzy_search(self):
        """Test fuzzy filename search."""
        searcher = FileSearcher(root_path=self.tmp_dir)
        results = searcher.search("mn", fuzzy=True)
        self.assertTrue(len(results) >= 1)

    def test_type_filter(self):
        """Test file type filtering."""
        searcher = FileSearcher(root_path=self.tmp_dir, file_types=["py"])
        results = searcher.search("", fuzzy=False)
        for r in results:
            self.assertEqual(r["type"], "py")

    def test_content_search(self):
        """Test content search."""
        searcher = FileSearcher(root_path=self.tmp_dir)
        results = searcher.search("def main", content_mode=True, fuzzy=False)
        self.assertTrue(len(results) >= 1)

    def test_depth_limit(self):
        """Test depth limiting."""
        searcher = FileSearcher(root_path=self.tmp_dir, max_depth=0)
        results = searcher.search("", fuzzy=False)
        # Should only find files in root, not subdir
        for r in results:
            self.assertNotIn("subdir", r["path"])

    def test_ignore_patterns(self):
        """Test ignore patterns."""
        searcher = FileSearcher(
            root_path=self.tmp_dir,
            ignore_patterns=["*.json"],
        )
        results = searcher.search("", fuzzy=False)
        for r in results:
            self.assertNotEqual(r["type"], "json")

    def test_empty_results(self):
        """Test search with no matches."""
        searcher = FileSearcher(root_path=self.tmp_dir)
        results = searcher.search("zzzzz_nonexistent", fuzzy=False)
        self.assertEqual(len(results), 0)

    def test_binary_detection(self):
        """Test binary file detection."""
        # Create a binary file
        bin_path = Path(self.tmp_dir) / "test.bin"
        bin_path.write_bytes(b"\x00\x01\x02\x03")
        self.assertTrue(FileSearcher._is_binary(bin_path))

        # Text file should not be binary
        txt_path = Path(self.tmp_dir) / "test.txt"
        txt_path.write_text("hello world", encoding="utf-8")
        self.assertFalse(FileSearcher._is_binary(txt_path))


class TestExporter(unittest.TestCase):
    """Test result export functionality."""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.exporter = ResultExporter()
        self.results = [
            {
                "path": "src/main.py",
                "name": "main.py",
                "type": "py",
                "size": 1024,
                "modified": "2025-01-01 12:00:00",
                "score": 0.95,
            },
            {
                "path": "src/utils.py",
                "name": "utils.py",
                "type": "py",
                "size": 2048,
                "modified": "2025-01-02 14:00:00",
                "score": 0.85,
            },
        ]

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_json_export(self):
        """Test JSON export."""
        output = os.path.join(self.tmp_dir, "results.json")
        path = self.exporter.export(self.results, output, query="main")
        self.assertTrue(os.path.exists(path))

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["total_results"], 2)
        self.assertEqual(data["query"], "main")

    def test_csv_export(self):
        """Test CSV export."""
        output = os.path.join(self.tmp_dir, "results.csv")
        path = self.exporter.export(self.results, output, query="main")
        self.assertTrue(os.path.exists(path))

        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("path", content)
        self.assertIn("main.py", content)

    def test_markdown_export(self):
        """Test Markdown export."""
        output = os.path.join(self.tmp_dir, "results.md")
        path = self.exporter.export(self.results, output, query="main")
        self.assertTrue(os.path.exists(path))

        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("# FilePulse Search Results", content)
        self.assertIn("main.py", content)

    def test_auto_extension(self):
        """Test auto-adding extension when missing."""
        output = os.path.join(self.tmp_dir, "results")
        path = self.exporter.export(self.results, output)
        self.assertTrue(path.endswith(".json"))


class TestConfig(unittest.TestCase):
    """Test configuration management."""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.config_path = os.path.join(self.tmp_dir, "config.json")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_default_config(self):
        """Test default configuration values."""
        config = Config(self.config_path)
        self.assertTrue(config.frecency_enabled)
        self.assertEqual(config.fuzzy_threshold, 0.5)

    def test_set_and_get(self):
        """Test setting and getting config values."""
        config = Config(self.config_path)
        config.set("fuzzy_threshold", 0.7)
        self.assertEqual(config.get("fuzzy_threshold"), 0.7)

    def test_reset(self):
        """Test resetting configuration."""
        config = Config(self.config_path)
        config.set("fuzzy_threshold", 0.9)
        config.reset()
        self.assertEqual(config.get("fuzzy_threshold"), 0.5)

    def test_to_dict(self):
        """Test converting config to dictionary."""
        config = Config(self.config_path)
        d = config.to_dict()
        self.assertIsInstance(d, dict)
        self.assertIn("frecency_enabled", d)


if __name__ == "__main__":
    unittest.main()
