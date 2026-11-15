"""Where AeroSim finds the repository's configs and where it writes outputs and caches.

In a source checkout (editable install) the repository root is the folder holding both
``aerosim/`` and ``configs/``; ``outputs/`` there is the default for results and caches.
In a plain install there is no repository, so the caches fall back to a per-user folder.
``AEROSIM_CACHE`` overrides the cache location in either case.
"""

from __future__ import annotations

import os
from pathlib import Path

_PKG = Path(__file__).resolve().parents[1]


def repo_root() -> Path | None:
    """The source checkout this package was imported from, or None for a plain install."""
    root = _PKG.parent
    return root if (root / "configs").is_dir() and (root / "pyproject.toml").is_file() else None


def config_path(*parts: str) -> Path:
    """A file under the repository's ``configs/`` folder."""
    root = repo_root()
    if root is None:
        raise FileNotFoundError("configs/ is only available in an AeroSim source checkout")
    return root.joinpath("configs", *parts)


def outputs_dir(*parts: str) -> Path:
    """A folder under the repository's ``outputs/`` (or the current directory's, outside a
    checkout). Not created."""
    return (repo_root() or Path.cwd()).joinpath("outputs", *parts)


def cache_dir(*parts: str) -> Path:
    """A cache folder: ``$AEROSIM_CACHE`` if set, else ``outputs/`` in a checkout, else the
    per-user cache (``%LOCALAPPDATA%/aerosim`` or ``~/.cache/aerosim``). Not created."""
    env = os.environ.get("AEROSIM_CACHE")
    if env:
        base = Path(env)
    elif repo_root() is not None:
        base = outputs_dir()
    else:
        base = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME")
                    or Path.home() / ".cache") / "aerosim"
    return base.joinpath(*parts)
