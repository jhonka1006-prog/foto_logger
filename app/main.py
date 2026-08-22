import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BASE_DIR))

from flask import Flask  # noqa: E402

from app.paths import AppPaths  # noqa: E402


def create_app(config=None):
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.secret_key = "foto_logger_local_session"
    # 200 MB para acomodar videos cortos (mp4/mov de iPhone llegan a ~80 MB
    # por minuto en HD). El upload de imágenes individuales sigue siendo barato.
    app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024

    paths = (config or {}).get("APP_PATHS") or AppPaths.default()
    app.config.update(paths.as_flask_config())
    app.config["BACKUP_KEEP"] = 7  # número de snapshots a mantener
    app.config["STARTUP_BACKUP"] = True

    if config:
        app.config.update(config)
        if "THUMBNAIL_DIR" not in config:
            app.config["THUMBNAIL_DIR"] = str(Path(app.config["PROCESSED_DIR"]) / "thumbnails")

    for key in (
        "ORIGINAL_DIR",
        "ORIGINAL_IMAGE_DIR",
        "ORIGINAL_VIDEO_DIR",
        "PROCESSED_DIR",
        "THUMBNAIL_DIR",
        "EXPORT_DIR",
        "BACKUP_DIR",
        "PDF_DIR",
        "DESKTOP_EXPORT_DIR",
    ):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)

    try:
        from pillow_heif import register_heif_opener

        register_heif_opener()
    except ImportError:
        pass  # pillow-heif no instalado, HEIC no disponible

    from app.database import init_db

    init_db(db_path=app.config["DB_PATH"])

    from app.image_processor import decimal_to_dms

    @app.template_global()
    def coords_dms(lat, lon):
        if lat is None or lon is None:
            return ""
        return decimal_to_dms(lat, lon)

    from app.routes import bp

    app.register_blueprint(bp)
    from app.api import api
    from app.media_service import MediaService
    from app.settings import Settings

    app.config.setdefault("API_TOKEN", os.environ.get("FOTO_LOGGER_API_TOKEN", ""))
    app.extensions["foto_logger_media_service"] = MediaService(
        paths,
        Settings.load(paths.settings),
    )
    app.register_blueprint(api)

    # Backup al arrancar: best-effort, no bloqueante.
    from app.backup import backup_data_async

    if app.config["STARTUP_BACKUP"]:
        backup_data_async(
            db_path=app.config["DB_PATH"],
            processed_dir=app.config["PROCESSED_DIR"],
            backup_dir=app.config["BACKUP_DIR"],
            keep=app.config["BACKUP_KEEP"],
            originals_dir=app.config["ORIGINAL_DIR"],
            thumbnails_dir=app.config["THUMBNAIL_DIR"],
        )

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=False, host="0.0.0.0", port=5000)
