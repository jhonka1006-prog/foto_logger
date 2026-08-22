"""Domain errors that can be translated into friendly UI messages."""


class FotoLoggerError(RuntimeError):
    """Base class for expected application failures."""


class UnsupportedFormatError(FotoLoggerError):
    pass


class RawDecoderUnavailableError(UnsupportedFormatError):
    """Raised when a supported RAW file cannot be opened without the optional decoder."""


class CorruptMediaError(FotoLoggerError):
    pass


class StorageError(FotoLoggerError):
    pass


class DatabaseError(FotoLoggerError):
    pass


class MigrationError(FotoLoggerError):
    pass


class BackupError(FotoLoggerError):
    pass


class ExportError(FotoLoggerError):
    pass


class PermissionError(FotoLoggerError):
    pass
