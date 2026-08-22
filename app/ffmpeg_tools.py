"""Resolve packaged or development FFmpeg binaries from one place."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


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
        if ffmpeg.is_file() and ffprobe.is_file():
            return FFmpegInstallation(ffmpeg, ffprobe, "bundle")

    ffmpeg_env = os.environ.get("FOTO_LOGGER_FFMPEG")
    ffprobe_env = os.environ.get("FOTO_LOGGER_FFPROBE")
    if ffmpeg_env or ffprobe_env:
        env_ffmpeg = Path(ffmpeg_env).expanduser() if ffmpeg_env else None
        env_ffprobe = Path(ffprobe_env).expanduser() if ffprobe_env else None
        if env_ffmpeg and env_ffprobe and env_ffmpeg.is_file() and env_ffprobe.is_file():
            return FFmpegInstallation(env_ffmpeg.resolve(), env_ffprobe.resolve(), "environment")

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    return FFmpegInstallation(
        Path(ffmpeg_path).resolve() if ffmpeg_path else None,
        Path(ffprobe_path).resolve() if ffprobe_path else None,
        "PATH" if ffmpeg_path and ffprobe_path else "unavailable",
    )


def binary(name: str) -> str:
    installation = resolve_ffmpeg()
    path = installation.ffmpeg if name == "ffmpeg" else installation.ffprobe
    return str(path) if path else name
