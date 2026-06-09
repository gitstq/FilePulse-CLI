#!/usr/bin/env python3
"""
FilePulse-CLI — Lightweight Terminal Intelligent File Search Engine
轻量级终端智能文件搜索引擎

Zero Dependencies | Frecency Ranking | Fuzzy Match | Git-Aware | MCP Server | TUI Dashboard
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from filepulse import __version__
from filepulse.searcher import FileSearcher
from filepulse.frecency import FrecencyStore
from filepulse.fuzzy import FuzzyMatcher
from filepulse.git_aware import GitAwareness
from filepulse.tui_dashboard import TUIDashboard
from filepulse.mcp_server import MCPServer
from filepulse.exporter import ResultExporter
from filepulse.config import Config


def create_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="filepulse",
        description="🦞 FilePulse-CLI — Lightweight Terminal Intelligent File Search Engine\n"
                    "轻量级终端智能文件搜索引擎 — Zero Dependencies, Frecency, Fuzzy, Git-Aware, MCP, TUI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  filepulse search \"main.py\"              # Search by filename\n"
            "  filepulse search \"def hello\" --content   # Search by content\n"
            "  filepulse search \"readme\" --fuzzy       # Fuzzy search\n"
            "  filepulse search \"config\" --type py      # Filter by type\n"
            "  filepulse search \"utils\" --git          # Git-aware search\n"
            "  filepulse dashboard                       # Open TUI dashboard\n"
            "  filepulse mcp                             # Start MCP server\n"
            "  filepulse stats                           # Show search statistics\n"
            "  filepulse index .                         # Index current directory\n"
        ),
    )

    parser.add_argument("-v", "--version", action="version", version=f"FilePulse-CLI v{__version__}")
    parser.add_argument("--config", type=str, default=None, help="Path to custom config file")
    parser.add_argument("--no-color", action="store_true", help="Disable colored output")
    parser.add_argument("--debug", action="store_true", help="Enable debug mode")

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # search command
    search_parser = subparsers.add_parser("search", help="Search files with intelligent ranking")
    search_parser.add_argument("query", type=str, help="Search query (filename or content pattern)")
    search_parser.add_argument("-p", "--path", type=str, default=".", help="Root search path (default: current directory)")
    search_parser.add_argument("-c", "--content", action="store_true", help="Search file content instead of filenames")
    search_parser.add_argument("-f", "--fuzzy", action="store_true", default=True, help="Enable fuzzy matching (default: True)")
    search_parser.add_argument("--no-fuzzy", action="store_true", help="Disable fuzzy matching")
    search_parser.add_argument("-t", "--type", type=str, default=None, help="Filter by file extension (e.g., py, js, ts)")
    search_parser.add_argument("--type-list", type=str, default=None, help="Filter by multiple extensions (comma-separated, e.g., py,js,ts)")
    search_parser.add_argument("-g", "--git", action="store_true", help="Enable git-aware ranking (prioritize modified files)")
    search_parser.add_argument("-n", "--max-results", type=int, default=20, help="Maximum number of results (default: 20)")
    search_parser.add_argument("--depth", type=int, default=None, help="Maximum search depth (default: unlimited)")
    search_parser.add_argument("--hidden", action="store_true", help="Include hidden files")
    search_parser.add_argument("--ignore", type=str, default=None, help="Additional ignore patterns (comma-separated)")
    search_parser.add_argument("--min-size", type=str, default=None, help="Minimum file size (e.g., 1KB, 1MB)")
    search_parser.add_argument("--max-size", type=str, default=None, help="Maximum file size (e.g., 10MB)")
    search_parser.add_argument("--sort", type=str, default="frecency", choices=["frecency", "name", "size", "modified", "relevance"],
                                help="Sort results by (default: frecency)")
    search_parser.add_argument("--json", action="store_true", help="Output results as JSON")
    search_parser.add_argument("--export", type=str, default=None, help="Export results to file (csv, json, markdown)")
    search_parser.add_argument("--no-cache", action="store_true", help="Skip frecency cache")

    # index command
    index_parser = subparsers.add_parser("index", help="Index a directory for faster future searches")
    index_parser.add_argument("path", type=str, default=".", nargs="?", help="Directory to index (default: current directory)")
    index_parser.add_argument("--force", action="store_true", help="Force full re-index")
    index_parser.add_argument("--depth", type=int, default=None, help="Maximum indexing depth")

    # dashboard command
    dash_parser = subparsers.add_parser("dashboard", help="Open interactive TUI dashboard")
    dash_parser.add_argument("-p", "--path", type=str, default=".", help="Root directory for dashboard")
    dash_parser.add_argument("--refresh", type=int, default=3, help="Auto-refresh interval in seconds (default: 3)")

    # mcp command
    mcp_parser = subparsers.add_parser("mcp", help="Start MCP (Model Context Protocol) server for AI Agent integration")
    mcp_parser.add_argument("--host", type=str, default="127.0.0.1", help="MCP server host (default: 127.0.0.1)")
    mcp_parser.add_argument("--port", type=int, default=8734, help="MCP server port (default: 8734)")
    mcp_parser.add_argument("--stdio", action="store_true", help="Use stdio transport instead of HTTP")

    # stats command
    stats_parser = subparsers.add_parser("stats", help="Show search statistics and frecency data")
    stats_parser.add_argument("--top", type=int, default=10, help="Show top N files (default: 10)")
    stats_parser.add_argument("--json", action="store_true", help="Output as JSON")
    stats_parser.add_argument("--clear", action="store_true", help="Clear all frecency data")

    # config command
    config_parser = subparsers.add_parser("config", help="Manage configuration")
    config_parser.add_argument("--show", action="store_true", help="Show current configuration")
    config_parser.add_argument("--reset", action="store_true", help="Reset to default configuration")
    config_parser.add_argument("--set", type=str, nargs=2, metavar=("KEY", "VALUE"), help="Set a configuration value")

    return parser


def cmd_search(args, config: Config) -> int:
    """Execute search command."""
    start_time = time.time()

    # Initialize components
    frecency_store = FrecencyStore(config.data_dir, disabled=args.no_cache)
    fuzzy_matcher = FuzzyMatcher(threshold=config.fuzzy_threshold)
    git_aware = GitAwareness() if args.git else None

    # Parse file types
    file_types = None
    if args.type:
        file_types = [args.type.lstrip(".")]
    elif args.type_list:
        file_types = [t.lstrip(".") for t in args.type_list.split(",")]

    # Parse size filters
    min_size = parse_size(args.min_size) if args.min_size else None
    max_size = parse_size(args.max_size) if args.max_size else None

    # Parse ignore patterns
    ignore_patterns = config.ignore_patterns.copy()
    if args.ignore:
        ignore_patterns.extend(args.ignore.split(","))

    # Determine fuzzy mode
    use_fuzzy = args.fuzzy and not args.no_fuzzy

    # Create searcher and execute
    searcher = FileSearcher(
        root_path=args.path,
        file_types=file_types,
        max_depth=args.depth,
        include_hidden=args.hidden,
        ignore_patterns=ignore_patterns,
        min_size=min_size,
        max_size=max_size,
    )

    results = searcher.search(
        query=args.query,
        content_mode=args.content,
        fuzzy=use_fuzzy,
        fuzzy_matcher=fuzzy_matcher,
        max_results=args.max_results,
        sort_by=args.sort,
        frecency_store=frecency_store,
        git_aware=git_aware,
    )

    # Update frecency for accessed files
    if not args.no_cache:
        for result in results:
            frecency_store.record_access(result["path"])

    elapsed = time.time() - start_time

    # Output results
    if args.json:
        output = {
            "query": args.query,
            "total_results": len(results),
            "elapsed_seconds": round(elapsed, 4),
            "results": results,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print_results(results, args.query, elapsed, args.max_results, args.no_color)

    # Export if requested
    if args.export:
        exporter = ResultExporter()
        exporter.export(results, args.export, query=args.query)

    return 0


def cmd_index(args, config: Config) -> int:
    """Execute index command."""
    frecency_store = FrecencyStore(config.data_dir)
    count = frecency_store.index_directory(args.path, force=args.force, max_depth=args.depth)
    print(f"✅ Indexed {count} files from {args.path}")
    return 0


def cmd_dashboard(args, config: Config) -> int:
    """Execute dashboard command."""
    dashboard = TUIDashboard(
        root_path=args.path,
        refresh_interval=args.refresh,
        config=config,
    )
    dashboard.run()
    return 0


def cmd_mcp(args, config: Config) -> int:
    """Execute MCP server command."""
    server = MCPServer(
        host=args.host,
        port=args.port,
        config=config,
    )
    if args.stdio:
        server.run_stdio()
    else:
        server.run_http()
    return 0


def cmd_stats(args, config: Config) -> int:
    """Execute stats command."""
    frecency_store = FrecencyStore(config.data_dir)

    if args.clear:
        frecency_store.clear()
        print("✅ Frecency data cleared")
        return 0

    stats = frecency_store.get_stats(top_n=args.top)

    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    else:
        print_stats(stats, args.top)
    return 0


def cmd_config(args, config: Config) -> int:
    """Execute config command."""
    if args.show:
        print_config(config)
    elif args.reset:
        config.reset()
        print("✅ Configuration reset to defaults")
    elif args.set:
        key, value = args.set
        config.set(key, value)
        print(f"✅ Set {key} = {value}")
    else:
        print_config(config)
    return 0


def parse_size(size_str: str) -> int:
    """Parse human-readable size string to bytes."""
    if not size_str:
        return 0
    size_str = size_str.strip().upper()
    multipliers = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}
    for suffix, mult in sorted(multipliers.items(), key=lambda x: -len(x[0])):
        if size_str.endswith(suffix):
            try:
                return int(float(size_str[:-len(suffix)]) * mult)
            except ValueError:
                return 0
    try:
        return int(size_str)
    except ValueError:
        return 0


def print_results(results: list, query: str, elapsed: float, max_results: int, no_color: bool = False) -> None:
    """Print search results to terminal with colors."""
    use_color = not no_color and sys.stdout.isatty()

    if not results:
        if use_color:
            print(f"\033[90mNo results found for: {query}\033[0m")
        else:
            print(f"No results found for: {query}")
        return

    if use_color:
        print(f"\033[1;36m🦞 FilePulse Search Results\033[0m")
        print(f"\033[90mQuery: {query} | {len(results)} results | {elapsed:.4f}s\033[0m")
        print(f"\033[90m{'─' * 60}\033[0m")

    for i, result in enumerate(results, 1):
        path = result["path"]
        score = result.get("score", 0)
        size = result.get("size", 0)
        modified = result.get("modified", "")
        file_type = result.get("type", "")
        git_status = result.get("git_status", "")

        # Format score bar
        bar_len = 20
        filled = int(score * bar_len)
        bar = "█" * filled + "░" * (bar_len - filled)

        if use_color:
            # Color based on score
            if score >= 0.8:
                color = "\033[32m"  # green
            elif score >= 0.5:
                color = "\033[33m"  # yellow
            else:
                color = "\033[90m"  # gray

            git_marker = ""
            if git_status == "modified":
                git_marker = " \033[33m✎ modified\033[0m"
            elif git_status == "added":
                git_marker = " \033[32m+ added\033[0m"
            elif git_status == "deleted":
                git_marker = " \033[31m- deleted\033[0m"

            type_marker = f"\033[36m[{file_type}]\033[0m" if file_type else ""

            print(f"  {color}{i:>2}.\033[0m {color}{bar}\033[0m {score:.2f}  {path} {type_marker}{git_marker}")
            if modified:
                print(f"      \033[90mSize: {format_size_human(size)} | Modified: {modified}\033[0m")
        else:
            git_marker = f" [{git_status}]" if git_status else ""
            type_marker = f"[{file_type}]" if file_type else ""
            print(f"  {i:>2}. {bar} {score:.2f}  {path} {type_marker}{git_marker}")
            if modified:
                print(f"      Size: {format_size_human(size)} | Modified: {modified}")

    if use_color:
        print(f"\033[90m{'─' * 60}\033[0m")
        print(f"\033[90mShowing {len(results)} of max {max_results} results | {elapsed:.4f}s\033[0m")


def format_size_human(size_bytes: int) -> str:
    """Format bytes to human-readable string."""
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def print_stats(stats: dict, top_n: int) -> None:
    """Print search statistics."""
    print(f"\033[1;36m🦞 FilePulse Statistics\033[0m")
    print(f"\033[90m{'─' * 50}\033[0m")
    print(f"  Total indexed files: {stats.get('total_files', 0)}")
    print(f"  Total searches:      {stats.get('total_searches', 0)}")
    print(f"  Cache size:          {format_size_human(stats.get('cache_size', 0))}")
    print(f"\n  \033[1mTop {top_n} Most Accessed Files:\033[0m")

    for i, entry in enumerate(stats.get("top_files", []), 1):
        path = entry.get("path", "unknown")
        count = entry.get("count", 0)
        score = entry.get("score", 0)
        print(f"  {i:>2}. [{score:.2f}] {path} ({count} accesses)")


def print_config(config: Config) -> None:
    """Print current configuration."""
    print(f"\033[1;36m🦞 FilePulse Configuration\033[0m")
    print(f"\033[90m{'─' * 50}\033[0m")
    for key, value in config.to_dict().items():
        print(f"  {key}: {value}")


def main() -> int:
    """Main entry point."""
    parser = create_parser()
    args = parser.parse_args()

    # Load configuration
    config = Config(args.config)

    # Handle debug mode
    if args.debug:
        os.environ["FILEPULSE_DEBUG"] = "1"

    # Route to command handler
    if args.command == "search":
        return cmd_search(args, config)
    elif args.command == "index":
        return cmd_index(args, config)
    elif args.command == "dashboard":
        return cmd_dashboard(args, config)
    elif args.command == "mcp":
        return cmd_mcp(args, config)
    elif args.command == "stats":
        return cmd_stats(args, config)
    elif args.command == "config":
        return cmd_config(args, config)
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
