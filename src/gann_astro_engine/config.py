"""YAML configuration loader."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = _REPO_ROOT / "config" / "default_config.yaml"


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load engine configuration from YAML, falling back to package defaults."""
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not config_path.exists():
        # Installed package fallback: look next to CWD
        cwd_candidate = Path.cwd() / "config" / "default_config.yaml"
        config_path = cwd_candidate if cwd_candidate.exists() else config_path
    if not config_path.exists():
        return {}
    with config_path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config at {config_path} must be a mapping")
    return data
