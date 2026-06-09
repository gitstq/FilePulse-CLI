#!/usr/bin/env python3
"""
FilePulse MCP Server
MCP (Model Context Protocol) Server模块 — 支持AI Agent集成

Provides an HTTP server that implements the MCP protocol,
allowing AI coding agents (Claude Code, Cursor, Windsurf, etc.)
to use FilePulse as a file search tool.

Protocol: JSON-RPC 2.0 over HTTP
"""

import json
import os
import sys
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse, parse_qs

from filepulse.searcher import FileSearcher
from filepulse.frecency import FrecencyStore
from filepulse.fuzzy import FuzzyMatcher
from filepulse.git_aware import GitAwareness
from filepulse.config import Config


class MCPRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for MCP protocol."""

    # Shared state (set by MCPServer)
    searcher: Optional[FileSearcher] = None
    frecency_store: Optional[FrecencyStore] = None
    fuzzy_matcher: Optional[FuzzyMatcher] = None
    git_aware: Optional[GitAwareness] = None
    config: Optional[Config] = None

    def log_message(self, format, *args):
        """Suppress default HTTP logging."""
        if self.config and self.config.get("debug"):
            sys.stderr.write(f"[MCP] {args[0]}\n")

    def do_GET(self):
        """Handle GET requests (health check and info)."""
        parsed = urlparse(self.path)

        if parsed.path == "/health":
            self._send_json({"status": "ok", "service": "filepulse-mcp", "version": "1.0.0"})
        elif parsed.path == "/":
            self._send_json({
                "name": "FilePulse MCP Server",
                "version": "1.0.0",
                "description": "Intelligent file search with frecency ranking for AI agents",
                "tools": list_tools(),
            })
        else:
            self._send_error(404, "Not found")

    def do_POST(self):
        """Handle POST requests (MCP JSON-RPC)."""
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")

            if not body:
                self._send_error(400, "Empty request body")
                return

            request = json.loads(body)
            response = self._handle_request(request)
            self._send_json(response)

        except json.JSONDecodeError:
            self._send_error(400, "Invalid JSON")
        except Exception as e:
            self._send_error(500, str(e))

    def _handle_request(self, request: Dict) -> Dict:
        """Handle MCP JSON-RPC request."""
        method = request.get("method", "")
        params = request.get("params", {})
        request_id = request.get("id")

        # MCP protocol methods
        if method == "initialize":
            return self._make_response(request_id, {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": "filepulse",
                    "version": "1.0.0",
                },
            })

        elif method == "tools/list":
            return self._make_response(request_id, {"tools": list_tools()})

        elif method == "tools/call":
            return self._handle_tool_call(request_id, params)

        elif method == "notifications/initialized":
            return self._make_response(request_id, {})

        else:
            return self._make_error(request_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(self, request_id: Any, params: Dict) -> Dict:
        """Handle tool call requests."""
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})

        if tool_name == "search_files":
            result = self._tool_search_files(arguments)
        elif tool_name == "search_content":
            result = self._tool_search_content(arguments)
        elif tool_name == "get_file_info":
            result = self._tool_get_file_info(arguments)
        elif tool_name == "list_directory":
            result = self._tool_list_directory(arguments)
        elif tool_name == "get_frecency_stats":
            result = self._tool_frecency_stats(arguments)
        else:
            return self._make_error(request_id, -32601, f"Unknown tool: {tool_name}")

        return self._make_response(request_id, result)

    def _tool_search_files(self, args: Dict) -> Dict:
        """Search files by name with fuzzy matching."""
        query = args.get("query", "")
        path = args.get("path", ".")
        max_results = args.get("max_results", 20)
        file_types = args.get("file_types", None)
        use_git = args.get("git_aware", True)

        if not query:
            return {"content": [{"type": "text", "text": "Error: query is required"}]}

        searcher = FileSearcher(
            root_path=path,
            file_types=file_types,
        )

        git = self.git_aware if use_git else None
        if git:
            git.detect_repo(path)

        results = searcher.search(
            query=query,
            fuzzy=True,
            fuzzy_matcher=self.fuzzy_matcher,
            max_results=max_results,
            frecency_store=self.frecency_store,
            git_aware=git,
        )

        # Format results for MCP
        text_parts = [f"Found {len(results)} files matching '{query}':\n"]
        for r in results:
            text_parts.append(f"  [{r.get('score', 0):.2f}] {r['path']}")
            if r.get("git_status"):
                text_parts.append(f"    git: {r['git_status']}")

        return {"content": [{"type": "text", "text": "\n".join(text_parts)}]}

    def _tool_search_content(self, args: Dict) -> Dict:
        """Search file contents."""
        query = args.get("query", "")
        path = args.get("path", ".")
        max_results = args.get("max_results", 10)
        file_types = args.get("file_types", None)

        if not query:
            return {"content": [{"type": "text", "text": "Error: query is required"}]}

        searcher = FileSearcher(
            root_path=path,
            file_types=file_types,
        )

        results = searcher.search(
            query=query,
            content_mode=True,
            fuzzy=True,
            fuzzy_matcher=self.fuzzy_matcher,
            max_results=max_results,
            frecency_store=self.frecency_store,
        )

        text_parts = [f"Found {len(results)} files with content matching '{query}':\n"]
        for r in results:
            text_parts.append(f"  [{r.get('score', 0):.2f}] {r['path']}")

        return {"content": [{"type": "text", "text": "\n".join(text_parts)}]}

    def _tool_get_file_info(self, args: Dict) -> Dict:
        """Get detailed information about a file."""
        file_path = args.get("path", "")
        if not file_path:
            return {"content": [{"type": "text", "text": "Error: path is required"}]}

        from pathlib import Path
        p = Path(file_path)
        if not p.exists():
            return {"content": [{"type": "text", "text": f"File not found: {file_path}"}]}

        stat = p.stat()
        info = {
            "path": str(p),
            "name": p.name,
            "extension": p.suffix,
            "size": stat.st_size,
            "is_file": p.is_file(),
            "is_dir": p.is_dir(),
            "modified": stat.st_mtime,
        }

        return {"content": [{"type": "text", "text": json.dumps(info, indent=2, default=str)}]}

    def _tool_list_directory(self, args: Dict) -> Dict:
        """List directory contents."""
        dir_path = args.get("path", ".")
        max_depth = args.get("max_depth", 1)

        from pathlib import Path
        p = Path(dir_path)
        if not p.exists() or not p.is_dir():
            return {"content": [{"type": "text", "text": f"Directory not found: {dir_path}"}]}

        entries = []
        for item in sorted(p.iterdir()):
            entries.append(f"  {'📁' if item.is_dir() else '📄'} {item.name}")

        return {"content": [{"type": "text", "text": f"Contents of {dir_path}:\n" + "\n".join(entries)}]}

    def _tool_frecency_stats(self, args: Dict) -> Dict:
        """Get frecency statistics."""
        top_n = args.get("top_n", 10)
        stats = self.frecency_store.get_stats(top_n=top_n)

        text_parts = [
            f"Total indexed files: {stats['total_files']}",
            f"Total accesses: {stats['total_searches']}",
            f"\nTop {top_n} files:",
        ]
        for entry in stats.get("top_files", []):
            text_parts.append(f"  [{entry['score']:.2f}] {entry['path']} ({entry['count']} accesses)")

        return {"content": [{"type": "text", "text": "\n".join(text_parts)}]}

    def _send_json(self, data: Dict) -> None:
        """Send JSON response."""
        response_bytes = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.end_headers()
        self.wfile.write(response_bytes)

    def _send_error(self, code: int, message: str) -> None:
        """Send error response."""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"error": message}).encode("utf-8"))

    @staticmethod
    def _make_response(request_id: Any, result: Any) -> Dict:
        """Create JSON-RPC response."""
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _make_error(request_id: Any, code: int, message: str) -> Dict:
        """Create JSON-RPC error response."""
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def list_tools() -> List[Dict]:
    """Return list of available MCP tools."""
    return [
        {
            "name": "search_files",
            "description": "Search files by name with fuzzy matching and frecency ranking. Returns ranked results with scores.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query for filename"},
                    "path": {"type": "string", "description": "Root search path (default: current directory)"},
                    "max_results": {"type": "integer", "description": "Maximum results (default: 20)"},
                    "file_types": {"type": "array", "items": {"type": "string"}, "description": "File extensions to filter"},
                    "git_aware": {"type": "boolean", "description": "Enable git-aware ranking (default: true)"},
                },
                "required": ["query"],
            },
        },
        {
            "name": "search_content",
            "description": "Search file contents with fuzzy matching. Useful for finding code patterns, function definitions, etc.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Content search query"},
                    "path": {"type": "string", "description": "Root search path"},
                    "max_results": {"type": "integer", "description": "Maximum results (default: 10)"},
                    "file_types": {"type": "array", "items": {"type": "string"}, "description": "File extensions to filter"},
                },
                "required": ["query"],
            },
        },
        {
            "name": "get_file_info",
            "description": "Get detailed information about a specific file (size, type, modification time, etc.)",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path to inspect"},
                },
                "required": ["path"],
            },
        },
        {
            "name": "list_directory",
            "description": "List contents of a directory",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path"},
                    "max_depth": {"type": "integer", "description": "Maximum depth (default: 1)"},
                },
            },
        },
        {
            "name": "get_frecency_stats",
            "description": "Get frecency statistics showing most accessed files",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "top_n": {"type": "integer", "description": "Number of top files to show (default: 10)"},
                },
            },
        },
    ]


class MCPServer:
    """
    FilePulse MCP Server.

    Provides an HTTP server implementing the MCP protocol
    for AI agent integration.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 8734, config: Optional[Config] = None):
        self.host = host
        self.port = port
        self.config = config or Config()
        self._server: Optional[HTTPServer] = None

        # Initialize shared components
        MCPRequestHandler.searcher = None
        MCPRequestHandler.frecency_store = FrecencyStore(self.config.data_dir)
        MCPRequestHandler.fuzzy_matcher = FuzzyMatcher(self.config.fuzzy_threshold)
        MCPRequestHandler.git_aware = GitAwareness()
        MCPRequestHandler.config = self.config

    def run_http(self) -> None:
        """Start the MCP HTTP server."""
        self._server = HTTPServer((self.host, self.port), MCPRequestHandler)
        print(f"\033[1;36m🦞 FilePulse MCP Server\033[0m")
        print(f"\033[90mListening on http://{self.host}:{self.port}\033[0m")
        print(f"\033[90mPress Ctrl+C to stop\033[0m\n")

        try:
            self._server.serve_forever()
        except KeyboardInterrupt:
            print("\n\033[90mShutting down MCP server...\033[0m")
            self._server.shutdown()

    def run_stdio(self) -> None:
        """Run MCP server in stdio mode (for direct agent integration)."""
        print(f"\033[1;36m🦞 FilePulse MCP Server (stdio mode)\033[0m", file=sys.stderr)
        print(f"\033[90mWaiting for JSON-RPC requests on stdin...\033[0m", file=sys.stderr)

        frecency_store = FrecencyStore(self.config.data_dir)
        fuzzy_matcher = FuzzyMatcher(self.config.fuzzy_threshold)
        git_aware = GitAwareness()

        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue

            try:
                request = json.loads(line)
                handler = MCPRequestHandler
                handler.frecency_store = frecency_store
                handler.fuzzy_matcher = fuzzy_matcher
                handler.git_aware = git_aware
                handler.config = self.config

                response = handler(None)._handle_request(request)
                print(json.dumps(response, ensure_ascii=False), flush=True)
            except json.JSONDecodeError:
                error = {"jsonrpc": "2.0", "error": {"code": -32700, "message": "Parse error"}, "id": None}
                print(json.dumps(error), flush=True)
