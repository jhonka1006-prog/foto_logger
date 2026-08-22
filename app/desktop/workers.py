from __future__ import annotations

import logging
from collections.abc import Callable
from threading import Event
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from app.media_service import ImportCandidate, ImportResult, MediaService, make_candidate

logger = logging.getLogger(__name__)


class FunctionSignals(QObject):
    result = Signal(object)
    error = Signal(str)
    finished = Signal()


class FunctionWorker(QRunnable):
    """Run an arbitrary non-UI operation and marshal its result to Qt."""

    def __init__(self, operation: Callable[[], Any]):
        super().__init__()
        self.operation = operation
        self.signals = FunctionSignals()

    @Slot()
    def run(self) -> None:
        try:
            self.signals.result.emit(self.operation())
        except Exception as exc:
            logger.exception("Background operation failed")
            self.signals.error.emit(str(exc))
        finally:
            self.signals.finished.emit()


class CandidateSignals(QObject):
    finished = Signal(list, list)


class CandidateWorker(QRunnable):
    def __init__(self, paths: list[str]):
        super().__init__()
        self.paths = paths
        self.signals = CandidateSignals()

    @Slot()
    def run(self) -> None:
        candidates: list[ImportCandidate] = []
        errors: list[tuple[str, str]] = []
        for path in self.paths:
            try:
                candidates.append(make_candidate(path))
            except Exception as exc:  # expected per-file isolation
                errors.append((path, str(exc)))
        self.signals.finished.emit(candidates, errors)


class ImportSignals(QObject):
    progress = Signal(int, int, object)
    finished = Signal(list)


class ImportWorker(QRunnable):
    def __init__(self, service: MediaService, candidates: list[ImportCandidate]):
        super().__init__()
        self.service = service
        self.candidates = candidates
        self.cancel_event = Event()
        self.signals = ImportSignals()

    def cancel(self) -> None:
        self.cancel_event.set()

    @Slot()
    def run(self) -> None:
        def notify(index: int, total: int, result: ImportResult) -> None:
            self.signals.progress.emit(index, total, result)

        results = self.service.import_batch(
            self.candidates,
            cancel=self.cancel_event,
            progress=notify,
        )
        self.signals.finished.emit(results)
