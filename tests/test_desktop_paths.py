from pathlib import Path

from app.paths import DATA_ENV, LOG_ENV, AppPaths, legacy_data_candidates


def test_default_macos_paths_live_in_user_library(monkeypatch, tmp_path):
    monkeypatch.delenv(DATA_ENV, raising=False)
    monkeypatch.delenv(LOG_ENV, raising=False)
    monkeypatch.setattr("app.paths.platform.system", lambda: "Darwin")
    monkeypatch.setattr("app.paths.Path.home", classmethod(lambda cls: tmp_path))

    paths = AppPaths.default()

    assert paths.root == tmp_path / "Library" / "Application Support" / "Foto Logger"
    assert paths.logs == tmp_path / "Library" / "Logs" / "Foto Logger"
    paths.ensure()
    assert all(
        directory.is_dir()
        for directory in (
            paths.database_dir,
            paths.originals,
            paths.processed,
            paths.thumbnails,
            paths.exports,
            paths.backups,
            paths.config,
            paths.logs,
        )
    )


def test_environment_overrides_are_expanded_and_resolved(monkeypatch, tmp_path):
    data = tmp_path / "Data Root" / ".." / "Data Root"
    logs = tmp_path / "Separate Logs"
    monkeypatch.setenv(DATA_ENV, str(data))
    monkeypatch.setenv(LOG_ENV, str(logs))

    paths = AppPaths.default()

    assert paths.root == (tmp_path / "Data Root").resolve()
    assert paths.logs == logs.resolve()


def test_data_location_is_detected_inside_and_outside_app_bundle(tmp_path):
    executable = tmp_path / "Foto Logger.app" / "Contents" / "MacOS" / "Foto Logger"
    inside = AppPaths.under(tmp_path / "Foto Logger.app" / "Contents" / "Resources" / "data")
    outside = AppPaths.under(tmp_path / "Library" / "Application Support" / "Foto Logger")

    assert not inside.is_outside_bundle(executable)
    assert outside.is_outside_bundle(executable)


def test_legacy_candidates_are_unique_resolved_paths(monkeypatch, tmp_path):
    project = tmp_path / "checkout"
    project.mkdir()
    monkeypatch.chdir(project)
    monkeypatch.setattr("app.paths.Path.home", classmethod(lambda cls: tmp_path))

    candidates = legacy_data_candidates(project)

    assert candidates[0] == (project / "data").resolve()
    assert len(candidates) == len(set(candidates))
    assert all(path.is_absolute() for path in candidates)
