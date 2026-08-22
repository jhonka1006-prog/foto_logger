"""Transactional media import and library operations shared by all UIs."""

from __future__ import annotations

import json
import logging
import os
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Event
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

from app.backup import backup_data
from app.database import delete_image_by_id, get_image_by_id, init_db, insert_image
from app.errors import CorruptMediaError, StorageError, UnsupportedFormatError
from app.image_processor import add_timestamp
from app.metadata import extract_metadata
from app.migration import sha256_file
from app.paths import AppPaths
from app.photo_codes import generate_photo_code
from app.settings import Settings
from app.video_processor import generate_thumbnail, process_video

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "heic", "heif", "tiff", "tif", "bmp"}
VIDEO_EXTENSIONS = {"mp4", "mov", "m4v", "webm"}
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS


@dataclass
class ImportCandidate:
    source: Path
    media_type: str
    captured_at: str
    latitude: float | None
    longitude: float | None
    metadata: dict[str, Any]
    photo_code: str


@dataclass
class ImportResult:
    source: Path
    record_id: int | None = None
    error: str | None = None
    cancelled: bool = False

    @property
    def success(self) -> bool:
        return self.record_id is not None and not self.error


def make_candidate(source: str | Path) -> ImportCandidate:
    supplied = Path(source).expanduser()
    if supplied.is_symlink():
        raise UnsupportedFormatError(f"No se importan enlaces simbólicos: {supplied.name}")
    path = supplied.resolve(strict=True)
    if not path.is_file():
        raise UnsupportedFormatError(f"No es un archivo regular: {path.name}")
    extension = path.suffix.lower().lstrip(".")
    if extension not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFormatError(f"Formato no admitido: .{extension or '?'}")
    media_type = "video" if extension in VIDEO_EXTENSIONS else "image"
    metadata = extract_metadata(path)
    if metadata.get("error"):
        raise CorruptMediaError(str(metadata["error"]))
    if media_type == "image":
        try:
            with Image.open(path) as image:
                image.verify()
        except (OSError, UnidentifiedImageError) as exc:
            raise CorruptMediaError(f"Imagen corrupta: {path.name}") from exc
    captured = metadata.get("datetime") or datetime.fromtimestamp(path.stat().st_mtime).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    gps = metadata.get("gps") or {}
    return ImportCandidate(
        source=path,
        media_type=media_type,
        captured_at=captured,
        latitude=gps.get("lat"),
        longitude=gps.get("lon"),
        metadata=metadata,
        photo_code=generate_photo_code(captured),
    )


class MediaService:
    def __init__(self, paths: AppPaths, settings: Settings | None = None):
        self.paths = paths.ensure()
        self.settings = settings or Settings.load(paths.settings)
        init_db(self.paths.database)

    def import_candidate(self, candidate: ImportCandidate) -> ImportResult:
        source = candidate.source
        extension = source.suffix.lower()
        internal_id = uuid.uuid4().hex
        original = self.paths.originals / f"{internal_id}{extension}"
        processed_extension = ".mp4" if candidate.media_type == "video" else ".jpg"
        processed = self.paths.processed / f"{internal_id}{processed_extension}"
        thumbnail = self.paths.thumbnails / f"{internal_id}.jpg"
        staged_original = original.with_suffix(f"{original.suffix}.importing")
        staged_processed = processed.with_name(f"{processed.stem}.processing{processed.suffix}")
        staged_thumbnail = thumbnail.with_name(f"{thumbnail.stem}.processing{thumbnail.suffix}")

        try:
            source_hash = sha256_file(source)
            shutil.copy2(source, staged_original)
            if sha256_file(staged_original) != source_hash:
                raise StorageError("La copia del original no supera SHA-256")
            os.replace(staged_original, original)

            if candidate.media_type == "video":
                process_video(
                    original,
                    staged_processed,
                    timestamp=candidate.captured_at,
                    latitude=candidate.latitude,
                    longitude=candidate.longitude,
                    position=self.settings.overlay_position,
                    scale=self.settings.overlay_scale,
                    photo_code=candidate.photo_code,
                )
                os.replace(staged_processed, processed)
                generate_thumbnail(processed, staged_thumbnail, max_side=800)
                os.replace(staged_thumbnail, thumbnail)
            else:
                add_timestamp(
                    original,
                    staged_processed,
                    timestamp=candidate.captured_at,
                    latitude=candidate.latitude,
                    longitude=candidate.longitude,
                    quality=self.settings.jpeg_quality,
                    position=self.settings.overlay_position,
                    scale=self.settings.overlay_scale,
                    photo_code=candidate.photo_code,
                )
                os.replace(staged_processed, processed)
                self._image_thumbnail(original, staged_thumbnail)
                os.replace(staged_thumbnail, thumbnail)

            if sha256_file(original) != source_hash:
                raise StorageError("El original fue modificado durante el procesamiento")
            gps = candidate.metadata.get("gps") or {}
            record_id = insert_image(
                filename=processed.name,
                original_path=str(original),
                processed_path=str(processed),
                created_at=candidate.captured_at,
                processed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                latitude=candidate.latitude,
                longitude=candidate.longitude,
                media_type=candidate.media_type,
                thumbnail_path=str(thumbnail),
                db_path=self.paths.database,
                original_name=source.name,
                sha256_original=source_hash,
                altitude=gps.get("altitude_m"),
                camera=candidate.metadata.get("camera"),
                lens=candidate.metadata.get("lens"),
                metadata_json=json.dumps(candidate.metadata, ensure_ascii=False),
                photo_code=candidate.photo_code,
            )
            if self.settings.backups_enabled:
                self.create_backup()
            return ImportResult(source=source, record_id=record_id)
        except Exception as exc:
            logger.exception("Import failed for %s", source)
            for artifact in (
                staged_original,
                staged_processed,
                staged_thumbnail,
                original,
                processed,
                thumbnail,
            ):
                artifact.unlink(missing_ok=True)
            return ImportResult(source=source, error=str(exc))

    def import_batch(
        self,
        candidates: list[ImportCandidate],
        *,
        cancel: Event | None = None,
        progress: Callable[[int, int, ImportResult], None] | None = None,
    ) -> list[ImportResult]:
        results: list[ImportResult] = []
        total = len(candidates)
        for index, candidate in enumerate(candidates, start=1):
            if cancel and cancel.is_set():
                result = ImportResult(source=candidate.source, cancelled=True)
            else:
                result = self.import_candidate(candidate)
            results.append(result)
            if progress:
                progress(index, total, result)
            if result.cancelled:
                break
        return results

    def _image_thumbnail(self, source: Path, destination: Path) -> None:
        with Image.open(source) as opened:
            image = ImageOps.exif_transpose(opened)
            image.thumbnail((800, 800), Image.Resampling.LANCZOS)
            image.convert("RGB").save(destination, "JPEG", quality=85)

    def create_backup(self) -> Path | None:
        return backup_data(
            self.paths.database,
            self.paths.processed,
            self.paths.backups,
            self.settings.backup_retention,
            originals_dir=self.paths.originals,
            thumbnails_dir=self.paths.thumbnails,
        )

    def verify_original(self, record_id: int) -> bool:
        record = get_image_by_id(record_id, self.paths.database)
        return bool(
            record
            and record.get("sha256_original")
            and Path(record["original_path"]).is_file()
            and sha256_file(record["original_path"]) == record["sha256_original"]
        )

    def delete_record(self, record_id: int, *, trash: bool = True) -> None:
        record = get_image_by_id(record_id, self.paths.database)
        if not record:
            return
        if self.settings.backups_enabled:
            self.create_backup()
        paths = [record.get(key) for key in ("original_path", "processed_path", "thumbnail_path")]
        if trash:
            try:
                from send2trash import send2trash

                for value in paths:
                    if value and Path(value).exists():
                        send2trash(value)
            except ImportError:
                trash = False
        if not trash:
            for value in paths:
                if value:
                    Path(value).unlink(missing_ok=True)
        delete_image_by_id(record_id, self.paths.database)
