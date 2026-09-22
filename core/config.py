"""Load the central config.toml once and expose it as a read-only mapping.

Set TRADING_AI_CONFIG to use a different file (for experiments or tests).
"""
import os
import tomllib
from pathlib import Path
from types import MappingProxyType

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.toml"


def _freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def read_config(path=None):
    """Read a TOML config file: (frozen config, path, the exact bytes parsed).

    The bytes are kept so the trading record can store the config a run really
    used, even if the file on disk changes while the process is running.
    """
    config_path = Path(path or os.getenv("TRADING_AI_CONFIG") or DEFAULT_CONFIG_PATH)
    raw = config_path.read_bytes()
    return _freeze(tomllib.loads(raw.decode("utf-8"))), config_path, raw


def load_config(path=None):
    """Read and freeze a TOML config file."""
    return read_config(path)[0]


def project_path(relative):
    """Resolve a config path relative to the project root."""
    path = Path(relative)
    return path if path.is_absolute() else PROJECT_ROOT / path


CONFIG, CONFIG_PATH, CONFIG_BYTES = read_config()
