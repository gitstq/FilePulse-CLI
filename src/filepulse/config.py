#!/usr/bin/env python3
"""
FilePulse Configuration Manager
配置管理模块
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional


DEFAULT_CONFIG = {
    "frecency_enabled": True,
    "frecency_decay_half_life": 7.0,  # days
    "frecency_max_entries": 50000,
    "fuzzy_threshold": 0.5,
    "max_search_depth": None,
    "ignore_patterns": [
        ".git", "__pycache__", "node_modules", ".venv", "venv",
        ".DS_Store", "Thumbs.db", ".idea", ".vscode",
        "*.pyc", "*.pyo", "*.class", "*.o", "*.so",
        ".env", ".env.local", "*.log",
        "dist", "build", ".next", ".nuxt", "target",
        "coverage", ".coverage", ".tox", ".mypy_cache",
        ".pytest_cache", ".ruff_cache", ".mypy_cache",
    ],
    "content_search_max_file_size": 10485760,  # 10MB
    "content_search_max_results_per_file": 3,
    "git_aware_enabled": True,
    "tui_refresh_interval": 3,
    "mcp_host": "127.0.0.1",
    "mcp_port": 8734,
    "export_format": "json",
    "color_enabled": True,
    "debug": False,
}


class Config:
    """FilePulse configuration manager."""

    def __init__(self, config_path: Optional[str] = None):
        self._data_dir = self._get_data_dir()
        self._config_path = Path(config_path) if config_path else self._data_dir / "config.json"
        self._config = self._load_config()

    @staticmethod
    def _get_data_dir() -> Path:
        """Get the data directory for FilePulse."""
        xdg = os.environ.get("XDG_DATA_HOME", "")
        if xdg:
            base = Path(xdg)
        elif os.name == "nt":
            base = Path(os.environ.get("APPDATA", "~")).expanduser()
        else:
            base = Path("~/.local/share").expanduser()
        data_dir = base / "filepulse"
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir

    @property
    def data_dir(self) -> Path:
        return self._data_dir

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from file, merging with defaults."""
        config = DEFAULT_CONFIG.copy()
        if self._config_path.exists():
            try:
                with open(self._config_path, "r", encoding="utf-8") as f:
                    user_config = json.load(f)
                config.update(user_config)
            except (json.JSONDecodeError, IOError):
                pass
        return config

    def save(self) -> None:
        """Save current configuration to file."""
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._config_path, "w", encoding="utf-8") as f:
            json.dump(self._config, f, indent=2, ensure_ascii=False)

    def get(self, key: str, default: Any = None) -> Any:
        """Get a configuration value."""
        return self._config.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a configuration value."""
        self._config[key] = value
        self.save()

    def reset(self) -> None:
        """Reset configuration to defaults."""
        self._config = DEFAULT_CONFIG.copy()
        self.save()

    def to_dict(self) -> Dict[str, Any]:
        """Return configuration as dictionary."""
        return self._config.copy()

    # Convenience properties
    @property
    def frecency_enabled(self) -> bool:
        return self._config["frecency_enabled"]

    @property
    def frecency_decay_half_life(self) -> float:
        return self._config["frecency_decay_half_life"]

    @property
    def frecency_max_entries(self) -> int:
        return self._config["frecency_max_entries"]

    @property
    def fuzzy_threshold(self) -> float:
        return self._config["fuzzy_threshold"]

    @property
    def ignore_patterns(self) -> list:
        return self._config["ignore_patterns"]

    @property
    def content_search_max_file_size(self) -> int:
        return self._config["content_search_max_file_size"]

    @property
    def git_aware_enabled(self) -> bool:
        return self._config["git_aware_enabled"]

    @property
    def tui_refresh_interval(self) -> int:
        return self._config["tui_refresh_interval"]

    @property
    def mcp_host(self) -> str:
        return self._config["mcp_host"]

    @property
    def mcp_port(self) -> int:
        return self._config["mcp_port"]

    @property
    def color_enabled(self) -> bool:
        return self._config["color_enabled"]
