from pathlib import Path

from app import ffmpeg_tools


def _fake_pair(directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True)
    ffmpeg = directory / "ffmpeg"
    ffprobe = directory / "ffprobe"
    ffmpeg.write_bytes(b"binary")
    ffprobe.write_bytes(b"binary")
    ffmpeg.chmod(0o755)
    ffprobe.chmod(0o755)
    return ffmpeg, ffprobe


def test_bundle_pair_has_priority_over_environment_and_path(monkeypatch, tmp_path):
    bundled = _fake_pair(tmp_path / "Resources" / "bin")
    environment = _fake_pair(tmp_path / "environment")
    monkeypatch.setattr(ffmpeg_tools, "_bundle_candidates", lambda: [bundled[0].parent])
    monkeypatch.setenv("FOTO_LOGGER_FFMPEG", str(environment[0]))
    monkeypatch.setenv("FOTO_LOGGER_FFPROBE", str(environment[1]))
    monkeypatch.setattr(ffmpeg_tools.shutil, "which", lambda name: f"/path/{name}")

    installation = ffmpeg_tools.resolve_ffmpeg()

    assert installation.source == "bundle"
    assert (installation.ffmpeg, installation.ffprobe) == bundled


def test_environment_pair_is_used_when_bundle_is_absent(monkeypatch, tmp_path):
    pair = _fake_pair(tmp_path / "tools with spaces")
    monkeypatch.setattr(ffmpeg_tools, "_bundle_candidates", lambda: [tmp_path / "missing"])
    monkeypatch.setenv("FOTO_LOGGER_FFMPEG", str(pair[0]))
    monkeypatch.setenv("FOTO_LOGGER_FFPROBE", str(pair[1]))
    monkeypatch.setattr(ffmpeg_tools.shutil, "which", lambda name: None)

    installation = ffmpeg_tools.resolve_ffmpeg()

    assert installation.available
    assert installation.source == "environment"
    assert installation.ffmpeg == pair[0].resolve()
    assert installation.ffprobe == pair[1].resolve()


def test_incomplete_environment_falls_back_to_path(monkeypatch, tmp_path):
    path_pair = _fake_pair(tmp_path / "path-bin")
    monkeypatch.setattr(ffmpeg_tools, "_bundle_candidates", lambda: [])
    monkeypatch.setenv("FOTO_LOGGER_FFMPEG", str(tmp_path / "only-ffmpeg"))
    monkeypatch.delenv("FOTO_LOGGER_FFPROBE", raising=False)
    monkeypatch.setattr(
        ffmpeg_tools.shutil,
        "which",
        lambda name: str(path_pair[0] if name == "ffmpeg" else path_pair[1]),
    )

    installation = ffmpeg_tools.resolve_ffmpeg()

    assert installation.source == "PATH"
    assert installation.available


def test_macos_app_bundle_candidate_uses_contents_resources(monkeypatch, tmp_path):
    executable = tmp_path / "Foto Logger.app" / "Contents" / "MacOS" / "Foto Logger"
    monkeypatch.setattr(ffmpeg_tools.sys, "executable", str(executable))
    monkeypatch.delattr(ffmpeg_tools.sys, "_MEIPASS", raising=False)

    candidates = ffmpeg_tools._bundle_candidates()

    assert candidates[0] == executable.parent.parent / "Resources" / "bin"


def test_non_executable_bundle_is_ignored(monkeypatch, tmp_path):
    bundled = _fake_pair(tmp_path / "bundle")
    bundled[0].chmod(0o644)
    path_pair = _fake_pair(tmp_path / "path")
    monkeypatch.setattr(ffmpeg_tools, "_bundle_candidates", lambda: [bundled[0].parent])
    monkeypatch.delenv("FOTO_LOGGER_FFMPEG", raising=False)
    monkeypatch.delenv("FOTO_LOGGER_FFPROBE", raising=False)
    monkeypatch.setattr(
        ffmpeg_tools.shutil,
        "which",
        lambda name: str(path_pair[0] if name == "ffmpeg" else path_pair[1]),
    )

    installation = ffmpeg_tools.resolve_ffmpeg()

    assert installation.source == "PATH"
    assert installation.ffmpeg == path_pair[0].resolve()
