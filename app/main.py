import sys
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BASE_DIR))

from flask import Flask


def create_app(config=None):
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.secret_key = "foto_logger_v01_secret"
    # 200 MB para acomodar videos cortos (mp4/mov de iPhone llegan a ~80 MB
    # por minuto en HD). El upload de imágenes individuales sigue siendo barato.
    app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024

    app.config["DB_PATH"] = str(BASE_DIR / "data" / "database.db")
    app.config["ORIGINAL_DIR"] = str(BASE_DIR / "data" / "images_original")
    app.config["PROCESSED_DIR"] = str(BASE_DIR / "data" / "images_processed")
    app.config["EXPORT_DIR"] = str(BASE_DIR / "data" / "exports")
    app.config["BACKUP_DIR"] = str(BASE_DIR / "data" / "backups")
    app.config["BACKUP_KEEP"] = 7   # número de snapshots a mantener

    if config:
        app.config.update(config)

    for key in ("ORIGINAL_DIR", "PROCESSED_DIR", "EXPORT_DIR", "BACKUP_DIR"):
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

    # Backup al arrancar: best-effort, no bloqueante.
    from app.backup import backup_data_async
    backup_data_async(
        db_path=app.config["DB_PATH"],
        processed_dir=app.config["PROCESSED_DIR"],
        backup_dir=app.config["BACKUP_DIR"],
        keep=app.config["BACKUP_KEEP"],
    )

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=False, host="0.0.0.0", port=5000)
