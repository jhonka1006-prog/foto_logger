# Arquitectura de Foto Logger para macOS

## Objetivo

La aplicación de escritorio mantiene la lógica probada del proyecto Flask, pero
separa la presentación, los servicios de dominio y la persistencia. El bundle es
autocontenido para procesamiento multimedia y todos los datos mutables viven
fuera de la aplicación.

```text
QApplication / MainWindow (PySide6)
              │
              ├── workers.py ─────────── QThreadPool, progreso y cancelación
              │
              ├── MediaService ───────── importación, derivados y eliminación
              │       ├── metadata.py
              │       ├── image_processor.py (Pillow)
              │       ├── video_processor.py ── ffmpeg / ffprobe
              │       ├── database.py (SQLite)
              │       └── backup.py
              │
              ├── GalleryModel ───────── carga diferida de miniaturas
              ├── pdf_service.py ─────── PDF compartido con Flask
              ├── settings.py ────────── JSON atómico
              └── LanServer ──────────── Flask opcional en una red local
```

## Arranque

`run_desktop.py` llama a `app.desktop.application.main()`:

1. Resuelve y crea `AppPaths`.
2. En modo `--diagnose`, inicializa el servicio, comprueba SQLite y FFmpeg y
   devuelve JSON sin crear UI.
3. En modo normal, crea `QApplication`, configura logs rotativos y registra HEIF.
4. Si no hay base de destino, busca datos web heredados y ofrece una migración.
5. Carga `config/settings.json`, aplica el tema y crea `MediaService` y
   `MainWindow`.
6. Al cerrar, cancela de forma controlada una importación pendiente, detiene el
   servidor LAN y guarda la configuración.

`--smoke-test` abre la ventana, valida componentes básicos, SQLite y rutas, deja
un marcador JSON en el directorio de logs y termina automáticamente.

## Interfaz de escritorio

`MainWindow` reúne:

- barra superior, cabecera editorial, filtros en cápsulas y tarjetas laterales
  que reproducen el lenguaje visual cálido de la interfaz Flask;
- galería basada en `QAbstractListModel` y un delegado nativo que pinta marcos
  4:3, timestamp, coordenadas, selección, favoritos y distintivo de vídeo;
- búsqueda, orden y tamaño de miniatura;
- selección múltiple, previsualización de imagen/vídeo, metadata y Finder;
- importación por diálogo o drag-and-drop;
- exportación individual, múltiple y PDF mensual;
- progreso y cancelación cooperativa de lotes;
- gestión de backups y activación explícita del acceso LAN.

Los tokens de color y la hoja de estilos Qt viven en `app/desktop/theme.py`.
El diseño conserva widgets y menús nativos; no incrusta un navegador ni depende
del servidor Flask para dibujar la ventana de escritorio.

La extracción de candidatos y la importación se ejecutan como `QRunnable` en un
`QThreadPool`, de modo que el hilo de UI permanece disponible. La cancelación se
comprueba entre archivos: el elemento que ya está procesándose termina antes de
detener el lote.

## Importación transaccional de medios

`MediaService` implementa el flujo compartido por la UI:

1. Rechaza extensiones no admitidas, enlaces simbólicos, archivos no regulares y
   medios que no puedan leerse.
2. Extrae metadata; si no hay fecha, utiliza el `mtime` del archivo.
3. Copia el original a un nombre UUID temporal y valida la copia con SHA-256.
4. Mueve atómicamente el original a `backups/originales/imagenes` o `videos`.
5. Genera el derivado y la miniatura con nombres temporales.
6. Mueve los derivados a sus destinos finales.
7. Verifica otra vez el hash del original.
8. Inserta el registro SQLite solo cuando todos los artefactos existen.
9. Si está habilitado, crea un backup.

Ante un error de E/S o procesamiento, elimina los temporales y derivados de esa
operación y no inserta un registro incompleto. El original copiado también se
retira si la importación no puede completarse.

Las fotos convencionales se normalizan con Pillow; los RAW se revelan con
rawpy/LibRaw y se conservan byte a byte. Los vídeos se
normalizan a MP4 H.264 y generan una miniatura JPEG mediante FFmpeg. La fecha y
la dirección/coordenadas quedan impresas en el derivado; el archivo original permanece
sin modificar.

## Persistencia

`AppPaths.default()` centraliza las rutas. En macOS:

```text
~/Library/Application Support/Foto Logger/
├── database/foto_logger.db
├── processed/
├── thumbnails/
├── exports/
├── backups/
│   ├── originales/imagenes/
│   ├── originales/videos/
│   ├── pdfs/
│   └── snapshots/
└── config/settings.json

~/Library/Logs/Foto Logger/
```

`FOTO_LOGGER_DATA_DIR` y `FOTO_LOGGER_LOG_DIR` permiten sustituir ambas raíces
en pruebas o diagnósticos. `AppPaths.is_outside_bundle()` forma parte de la
verificación para impedir que la app dependa de escribir dentro de `.app`.

SQLite mantiene `PRAGMA user_version = 5`, claves foráneas, `busy_timeout`, WAL,
transacciones explícitas e índices por nombre, fecha, tipo y SHA-256. Antes de
ampliar un esquema existente se crea una copia
`foto_logger.db.v<versión>-<timestamp>.bak` junto a la base.

Cada registro conserva, entre otros campos:

- ID interno y nombres original/procesado;
- rutas al original, derivado y miniatura;
- fecha de captura e importación;
- tipo de medio;
- dirección, latitud, longitud y altitud;
- cámara, lente y metadata JSON;
- SHA-256 del original y estado de favorito.

La configuración usa escritura temporal, `fsync` y `os.replace`, por lo que una
interrupción no debería dejar un JSON parcialmente escrito.

## Backups y restauración

El servicio de escritorio crea snapshots con nombres de fecha y conserva una
cantidad configurable. Un snapshot puede incluir:

```text
backups/snapshots/AAAA-MM-DD_HH-MM-SS[-N]/
├── database.db
├── images_processed/
├── originals/
└── thumbnails/
```

SQLite se copia con su API de backup para obtener una vista consistente aun con
WAL activo. Antes de restaurar se comprueba `PRAGMA integrity_check` y se crea un
snapshot de seguridad del estado vigente. Solo se permiten snapshots situados
dentro del directorio autorizado de backups.

La restauración prepara primero una copia temporal y sustituye de forma atómica
la base y cada árbol presente en el snapshot. Los árboles restaurados vuelven al
estado exacto del backup; si un snapshot antiguo no contiene una categoría, esa
categoría actual se conserva. Un fallo durante el renombrado recupera el árbol
anterior y el snapshot de seguridad permite una recuperación adicional.

## FFmpeg

`app.ffmpeg_tools` resuelve `ffmpeg` y `ffprobe` en este orden:

1. `Contents/Resources/bin/` del bundle o el directorio congelado de PyInstaller.
2. `resources/bin/` del checkout de desarrollo.
3. Las rutas completas `FOTO_LOGGER_FFMPEG` y `FOTO_LOGGER_FFPROBE`.
4. `PATH`.

El build macOS usa binarios separados de Martin Riedl 9.0.1 para arm64. El script
de descarga verifica checksum, arquitectura, versión, `drawtext` y `libx264`.
La app los invoca como procesos externos; sus avisos de licencia se conservan en
`THIRD_PARTY_NOTICES.md`.

## Compatibilidad Flask y privacidad LAN

`app.main.create_app()` y `app.routes` permanecen disponibles. El servidor se
puede arrancar manualmente con `python -m app.main` o desde la acción de compartir
de la app de escritorio. `LanServer` usa Werkzeug en `0.0.0.0:5000`, en un hilo
daemon, y se detiene al desactivar la acción o cerrar la aplicación.

El acceso LAN es **opt-in**, muestra una confirmación y no se activa por la sola
existencia de una preferencia guardada. No hay TLS y la interfaz Flask heredada
no está autenticada. La API v1 puede exigir un token Bearer configurando
`FOTO_LOGGER_API_TOKEN`; aun así, el modelo de seguridad presupone una red
privada de confianza y nunca una publicación a Internet.

## Bundle macOS

`FotoLogger.spec` empaqueta PySide6, Pillow/HEIF, plantillas Flask, estáticos,
avisos de terceros, icono, FFmpeg y ffprobe. Sus valores de identidad proceden de
`app/version.py`:

- nombre: `Foto Logger`;
- bundle ID: `com.jhonkarly.fotologger`;
- versión: `1.0.0`;
- macOS mínimo: `13.0`;
- arquitectura de la receta: `arm64`.

El bundle es autocontenido para ejecución; la biblioteca, configuración y logs
continúan siendo externos y sobreviven al reemplazo de la aplicación.

## Actualizaciones futuras

Una actualización debe incrementar únicamente `app/version.py`, regenerar el
bundle y pasar el flujo completo `test → build → verify → DMG → launch`. Reemplazar
`Foto Logger.app` no toca Application Support. Cualquier cambio de esquema debe
elevar `SCHEMA_VERSION`, mantener la migración incremental y crear el backup
previo antes de modificar tablas. Los cambios de FFmpeg exigen actualizar URL,
checksums, avisos de licencia y pruebas de capacidades en una misma revisión.
