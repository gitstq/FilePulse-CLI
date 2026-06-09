#!/usr/bin/env python3
"""
FilePulse Result Exporter
结果导出模块 — 支持JSON、CSV、Markdown格式导出
"""

import csv
import io
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


class ResultExporter:
    """
    Export search results to various formats.

    Supported formats: JSON, CSV, Markdown
    """

    def export(self, results: List[Dict], output_path: str, query: str = "") -> str:
        """
        Export results to a file.

        Args:
            results: List of search result dictionaries
            output_path: Output file path (extension determines format)
            query: Original search query

        Returns:
            Path to the exported file
        """
        path = Path(output_path)
        ext = path.suffix.lstrip(".").lower()

        if not ext:
            ext = "json"
            path = path.with_suffix(".json")

        # Ensure parent directory exists
        path.parent.mkdir(parents=True, exist_ok=True)

        if ext == "json":
            self._export_json(results, path, query)
        elif ext == "csv":
            self._export_csv(results, path, query)
        elif ext in ("md", "markdown"):
            self._export_markdown(results, path, query)
        else:
            # Default to JSON
            self._export_json(results, path.with_suffix(".json"), query)
            path = path.with_suffix(".json")

        return str(path)

    def _export_json(self, results: List[Dict], path: Path, query: str) -> None:
        """Export results as JSON."""
        data = {
            "query": query,
            "exported_at": datetime.now().isoformat(),
            "total_results": len(results),
            "results": results,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _export_csv(self, results: List[Dict], path: Path, query: str) -> None:
        """Export results as CSV."""
        if not results:
            with open(path, "w", encoding="utf-8") as f:
                f.write("No results found\n")
            return

        fieldnames = ["path", "name", "type", "size", "modified", "score", "git_status", "frecency"]
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for result in results:
                writer.writerow(result)

    def _export_markdown(self, results: List[Dict], path: Path, query: str) -> None:
        """Export results as Markdown."""
        lines = [
            f"# FilePulse Search Results",
            f"",
            f"**Query:** `{query}`",
            f"**Results:** {len(results)}",
            f"**Exported:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"",
        ]

        if not results:
            lines.append("> No results found.")
        else:
            lines.append("| # | Score | Path | Type | Size | Modified | Git |")
            lines.append("|---|-------|------|------|------|----------|-----|")
            for i, r in enumerate(results, 1):
                score = r.get("score", 0)
                path_str = r.get("path", "")
                ftype = r.get("type", "")
                size = self._format_size(r.get("size", 0))
                modified = r.get("modified", "")
                git = r.get("git_status", "")
                lines.append(f"| {i} | {score:.2f} | `{path_str}` | {ftype} | {size} | {modified} | {git} |")

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        """Format bytes to human-readable string."""
        for unit in ["B", "KB", "MB", "GB"]:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} TB"
