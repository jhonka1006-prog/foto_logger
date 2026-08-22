"""Locate read-only resources both in source checkouts and frozen bundles."""

from __future__ import annotations

import sys
from pathlib import Path


def resource_path(*parts: str) -> Path:
    frozen = getattr(sys, "_MEIPASS", None)
    roots = []
    if frozen:
        roots.append(Path(frozen))
    executable = Path(sys.executable).resolve()
    if executable.parent.name == "MacOS":
        roots.append(executable.parent.parent / "Resources")
    roots.append(Path(__file__).resolve().parent.parent)
    for root in roots:
        candidate = root.joinpath(*parts)
        if candidate.exists():
            return candidate
    return roots[0].joinpath(*parts)
