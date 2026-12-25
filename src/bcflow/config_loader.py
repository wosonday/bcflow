"""config_loader.py -- read a YAML or JSON config from disk, resolve relative paths.

Split from config_schema.py: schema.py only answers "is this dict shaped
like a valid PipelineConfig" (pure, no I/O); this module answers "find the
file, read it, fix up its paths, then hand off to the caller".
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

_PATH_KEYS = {"path", "metadata", "data_dir", "hist", "sim"}


def _resolve_paths(node: Any, base: Path) -> Any:
    """Walk a nested dict/list structure, turning every path-valued field
    into an absolute path, resolved against `base` (not the cwd).
    """
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for key, value in node.items():
            if isinstance(key, bytes):  # YAML's !!binary; it would pass for the same text
                raise ValueError(f"key {key!r} must be text")
            if key in _PATH_KEYS and isinstance(value, str):
                out[key] = str((base / value).resolve())
            else:
                out[key] = _resolve_paths(value, base)
        return out
    if isinstance(node, list):
        return [_resolve_paths(item, base) for item in node]
    return node


def load_config_file(path: str | Path) -> dict:
    """Read a YAML or JSON config and resolve every relative path against the file's
    own directory (not the cwd).

    Returns the raw dict; validating it is config_schema.load_config()'s job.
    Path-valued keys (_PATH_KEYS) are made absolute; a '{var}' placeholder
    in model.hist / model.sim is kept as-is.
    """
    cfg_path = Path(path)
    if not cfg_path.is_file():
        raise ValueError(f"Config file not found: {cfg_path}")

    suffix: str = cfg_path.suffix.lower()

    if suffix not in {".yaml", ".yml", ".json"}:
        raise ValueError(
            f"Unsupported config format {suffix!r}; use .yaml, .yml, or .json."
        )

    kind = "JSON" if suffix == ".json" else "YAML"
    try:  # boundary: parse
        text = cfg_path.read_text(encoding="utf-8-sig")
        raw = json.loads(text) if kind == "JSON" else yaml.safe_load(text)
        config = _resolve_paths(raw, cfg_path.parent.resolve())
    except OSError as exc:
        raise ValueError(f"Cannot read {cfg_path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"{cfg_path} must be saved as UTF-8 text: {exc}") from exc
    except (ValueError, yaml.YAMLError) as exc:
        raise ValueError(f"{cfg_path} is not valid {kind}: {exc}") from exc
    except RecursionError as exc:
        raise ValueError(
            f"{cfg_path} is nested too deeply, or a part of it contains itself."
        ) from exc

    if not isinstance(config, dict):
        raise ValueError(f"{cfg_path} must be a mapping (key: value) at the top level.")

    return config
