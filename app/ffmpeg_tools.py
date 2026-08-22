"""Resolve packaged or development FFmpeg binaries from one place."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class FFmpegInstallation:
    ffmpeg: Path | None
    ffprobe: Path | None
    source: str

    @property
    def available(self) -> bool:
        return bool(self.ffmpeg and self.ffprobe)

    def version(self) -> str | None:
        if not self.ffmpeg:
            return None
        try:
            result = subprocess.run(
                [str(self.ffmpeg), "-version"],
                capture_output=True,
                text=True,
                check=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return result.stdout.splitlines()[0] if result.stdout else None


def _is_executable_file(path: Path | None) -> bool:
    """Return whether *path* is a regular executable file.

    Merely finding a bundled file is not enough on macOS: a lost executable
    bit would otherwise be reported as a valid installation and fail much
    later, when the user imports a video.
    """
    return bool(path and path.is_file() and os.access(path, os.X_OK))


def _bundle_candidates() -> list[Path]:
    candidates: list[Path] = []
    executable = Path(sys.executable).resolve()
    # dist/Foto Logger.app/Contents/MacOS/Foto Logger -> Contents/Resources/bin
    if executable.parent.name == "MacOS":
        candidates.append(executable.parent.parent / "Resources" / "bin")
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        root = Path(frozen_root)
        candidates.extend([root / "bin", root / "Resources" / "bin"])
    candidates.append(Path(__file__).resolve().parent.parent / "resources" / "bin")
    return candidates


def resolve_ffmpeg() -> FFmpegInstallation:
    for directory in _bundle_candidates():
        ffmpeg = directory / "ffmpeg"
        ffprobe = directory / "ffprobe"
        if _is_executable_file(ffmpeg) and _is_executable_file(ffprobe):
            return FFmpegInstallation(ffmpeg.resolve(), ffprobe.resolve(), "bundle")

    ffmpeg_env = os.environ.get("FOTO_LOGGER_FFMPEG")
    ffprobe_env = os.environ.get("FOTO_LOGGER_FFPROBE")
    if ffmpeg_env or ffprobe_env:
        env_ffmpeg = Path(ffmpeg_env).expanduser() if ffmpeg_env else None
        env_ffprobe = Path(ffprobe_env).expanduser() if ffprobe_env else None
        if _is_executable_file(env_ffmpeg) and _is_executable_file(env_ffprobe):
            assert env_ffmpeg is not None and env_ffprobe is not None
            return FFmpegInstallation(env_ffmpeg.resolve(), env_ffprobe.resolve(), "environment")

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    return FFmpegInstallation(
        Path(ffmpeg_path).resolve() if ffmpeg_path else None,
        Path(ffprobe_path).resolve() if ffprobe_path else None,
        "PATH" if ffmpeg_path and ffprobe_path else "unavailable",
    )


def binary(name: Literal["ffmpeg", "ffprobe"]) -> str:
    if name not in {"ffmpeg", "ffprobe"}:
        raise ValueError(f"Binario FFmpeg desconocido: {name}")
    installation = resolve_ffmpeg()
    path = installation.ffmpeg if name == "ffmpeg" else installation.ffprobe
    return str(path) if path else name
