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

from PIL import Image, UnidentifiedImageError

from app.backup import backup_data
from app.database import (
    delete_image_by_id,
    get_image_by_id,
    init_db,
    insert_image,
    update_image_capture,
)
from app.errors import CorruptMediaError, StorageError, UnsupportedFormatError
from app.image_processor import RAW_EXTENSIONS, add_timestamp, is_raw_image, open_image
from app.metadata import extract_metadata
from app.migration import sha256_file
from app.paths import AppPaths
from app.photo_codes import generate_photo_code
from app.settings import Settings
from app.storage_migration import migrate_primary_storage
from app.video_processor import generate_thumbnail, process_video

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {
    "jpg",
    "jpeg",
    "png",
    "webp",
    "heic",
    "heif",
    "tiff",
    "tif",
    "bmp",
} | set(RAW_EXTENSIONS)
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
    address: str = ""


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
    if media_type == "image" and not is_raw_image(path):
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
        address=str(metadata.get("address") or ""),
    )


class MediaService:
    def __init__(self, paths: AppPaths, settings: Settings | None = None):
        self.paths = paths.ensure()
        self.settings = settings or Settings.load(paths.settings)
        init_db(self.paths.database)
        migrate_primary_storage(self.paths)

    def import_candidate(
        self, candidate: ImportCandidate, *, create_backup: bool = True
    ) -> ImportResult:
        source = candidate.source
        extension = source.suffix.lower()
        internal_id = uuid.uuid4().hex
        originals = (
            self.paths.original_videos
            if candidate.media_type == "video"
            else self.paths.original_images
        )
        original = originals / f"{internal_id}{extension}"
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
                    address=candidate.address,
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
                    address=candidate.address,
                )
                os.replace(staged_processed, processed)
                thumbnail_source = processed if is_raw_image(original) else original
                self._image_thumbnail(thumbnail_source, staged_thumbnail)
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
                address=candidate.address,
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

        if create_backup and self.settings.backups_enabled:
            try:
                self.create_backup()
            except Exception:
                # The import is already committed and verified. A backup failure must not
                # turn it into an orphan database row with deleted media.
                logger.exception("Post-import backup failed for %s", source)
        return ImportResult(source=source, record_id=record_id)

    def update_capture(
        self,
        record_id: int,
        captured_at: str,
        latitude: float | None,
        longitude: float | None,
        address: str | None,
        *,
        city: str | None = None,
        country: str | None = None,
    ) -> dict[str, Any]:
        """Regenerate the derivative first, then atomically commit editable metadata."""
        record = get_image_by_id(record_id, self.paths.database)
        if record is None:
            raise LookupError("El registro ya no existe")
        original = Path(str(record.get("original_path") or ""))
        processed = Path(str(record.get("processed_path") or ""))
        if not original.is_file() or not processed.parent.is_dir():
            raise StorageError("No se encontró el original para actualizar la fotografía")
        staged = processed.with_name(f".{processed.stem}.updating{processed.suffix}")
        try:
            if record.get("media_type") == "video":
                process_video(
                    original,
                    staged,
                    timestamp=captured_at,
                    latitude=latitude,
                    longitude=longitude,
                    position=self.settings.overlay_position,
                    scale=self.settings.overlay_scale,
                    photo_code=record.get("photo_code"),
                    address=address,
                )
            else:
                add_timestamp(
                    original,
                    staged,
                    timestamp=captured_at,
                    latitude=latitude,
                    longitude=longitude,
                    quality=self.settings.jpeg_quality,
                    position=self.settings.overlay_position,
                    scale=self.settings.overlay_scale,
                    photo_code=record.get("photo_code"),
                    address=address,
                )
            os.replace(staged, processed)
            updated = update_image_capture(
                record_id,
                captured_at,
                latitude,
                longitude,
                self.paths.database,
                address=address,
                city=city,
                country=country,
            )
            if record.get("media_type") == "video" and record.get("thumbnail_path"):
                thumbnail = Path(str(record["thumbnail_path"]))
                temporary_thumbnail = thumbnail.with_name(f".{thumbnail.name}.updating.jpg")
                generate_thumbnail(processed, temporary_thumbnail, max_side=800)
                os.replace(temporary_thumbnail, thumbnail)
            return updated
        finally:
            staged.unlink(missing_ok=True)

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
                result = self.import_candidate(candidate, create_backup=False)
            results.append(result)
            if progress:
                progress(index, total, result)
            if result.cancelled:
                break
        if self.settings.backups_enabled and any(result.success for result in results):
            try:
                self.create_backup()
            except Exception:
                logger.exception("Post-batch backup failed")
        return results

    def _image_thumbnail(self, source: Path, destination: Path) -> None:
        image = open_image(source)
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
