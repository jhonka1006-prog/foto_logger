# Foto Logger

Foto Logger es una biblioteca local de fotos y vídeos para macOS. Conserva el
archivo original, crea una copia procesada con fecha y coordenadas, genera una
miniatura y registra la metadata en SQLite. La interfaz principal es una
aplicación de escritorio PySide6; la interfaz Flask anterior se mantiene por
compatibilidad y para el acceso opcional desde un teléfono en la red local.
La aplicación nativa comparte la misma identidad visual cálida y editorial del
frontend web: papel marfil, acento terracota, tipografía serif, filtros en
cápsulas, cuadrícula fotográfica y panel mensual de exportación.

La versión actual del bundle es **1.6.0**, con identificador
`com.jhonkarly.fotologger`, destino mínimo **macOS 13** y empaquetado **arm64**.

## Funciones principales

- Importación por selector, arrastrar y soltar o archivos pasados al ejecutable.
- Fotos JPG/JPEG, PNG, WebP, HEIC/HEIF, TIFF, BMP y RAW
  (DNG, CR2, CR3, NEF, ARW, RAF, ORF, RW2, PEF y SRW).
- Vídeos MP4, MOV, M4V y WebM mediante FFmpeg y ffprobe incluidos en el bundle.
- Lectura de fecha, GPS, altitud, cámara y lente cuando el archivo los contiene.
- Confirmación individual o masiva de fecha y dirección antes de importar; las coordenadas
  se resuelven automáticamente según la ciudad y el país seleccionados.
- Preservación verificable del original mediante SHA-256.
- Derivados JPEG/MP4 con fecha, dirección y coordenadas impresas y miniaturas separadas.
- Galería con búsqueda, orden, vistas por fecha y tipo, previsualización y metadata.
- Exportación de archivos y PDF mensual con 1, 2, 4, 6, 9, 12, 16, 20, 25 o
  30 fotos por página.
- Originales primarios bajo `backups/originales`, snapshots rotativos y restauración
  protegida por un snapshot previo.
- Eliminación a la Papelera de macOS.
- Acceso Flask desde la red local, desactivado por defecto y habilitado únicamente
  tras una confirmación explícita.

## Desarrollo local

Se recomienda Python **3.11**. En macOS arm64:

```bash
git clone https://github.com/jhonka1006-prog/foto_logger.git
cd foto_logger
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
./scripts/fetch_ffmpeg_macos.sh
python run_desktop.py
```

Si `python3.11` no está disponible, instálalo antes de crear el entorno. No uses
el Python del sistema de macOS para construir el bundle.

Comandos útiles:

```bash
# Diagnóstico no interactivo
python run_desktop.py --diagnose

# Smoke test de la UI con cierre automático
python run_desktop.py --smoke-test

# Ejecutar calidad y pruebas
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy app run_desktop.py
```

El diagnóstico informa las rutas efectivas, la integridad de SQLite y el origen
de FFmpeg. En CI o pruebas se pueden aislar los datos con:

```bash
FOTO_LOGGER_DATA_DIR=/ruta/temporal/datos \
FOTO_LOGGER_LOG_DIR=/ruta/temporal/logs \
FOTO_LOGGER_SKIP_MIGRATION=1 \
python run_desktop.py --diagnose
```

## Datos locales

La app no escribe dentro de `Foto Logger.app`. En macOS utiliza:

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

Los originales se copian antes de procesar, se validan con SHA-256 y nunca se
sustituyen por el derivado. SQLite usa migraciones de esquema explícitas y crea
una copia `.bak` antes de modificar una base antigua.

En el primer arranque, si todavía no existe la base nueva y se detecta un
directorio `data/` de la versión web, Foto Logger ofrece copiarlo. La migración
es *copy-only*: valida los archivos y SQLite, actualiza en la copia las rutas a
Application Support y deja el origen intacto. Consulta
[`docs/MACOS_MIGRATION.md`](docs/MACOS_MIGRATION.md) antes de migrar una biblioteca
importante.

## Build de macOS

La receta reproducible prepara FFmpeg, genera el icono, ejecuta pruebas y
controles estáticos, construye con PyInstaller y verifica el bundle:

```bash
./scripts/build_macos.sh
```

Salida esperada:

```text
dist/Foto Logger.app
```

La verificación puede repetirse con:

```bash
./scripts/verify_macos.sh "dist/Foto Logger.app"
```

Ese script comprueba estructura e `Info.plist`, todos los binarios Mach-O arm64,
firma presente, recursos, FFmpeg/ffprobe, rutas de escritura, SQLite y un
arranque/cierre de humo. Que el script exista no implica que una compilación
concreta haya sido aprobada: para distribuir, conserva la salida completa de una
ejecución satisfactoria.

Para crear una imagen instalable:

```bash
./scripts/create_dmg.sh "dist/Foto Logger.app"
```

El resultado usa el nombre `dist/Foto-Logger-1.6.0-arm64.dmg`. Si ya existe,
añade `--force` para reemplazarlo.

### Firma y notarización

La distribución fuera de una máquina de desarrollo requiere un certificado
`Developer ID Application` y credenciales de Apple:

```bash
export MACOS_SIGN_IDENTITY="Developer ID Application: Nombre (TEAMID)"
./scripts/sign_macos.sh "dist/Foto Logger.app"

xcrun notarytool store-credentials foto-logger-notary
export MACOS_NOTARY_PROFILE="foto-logger-notary"
./scripts/notarize_macos.sh "dist/Foto-Logger-1.6.0-arm64.dmg"
```

Sin esas credenciales solo puede validarse una build local; no se debe presentar
como firmada o notarizada para distribución. Más detalles en
[`docs/MACOS_DEVELOPMENT.md`](docs/MACOS_DEVELOPMENT.md).

## FFmpeg empaquetado

`scripts/fetch_ffmpeg_macos.sh` descarga los ejecutables estáticos arm64 de
Martin Riedl, versión fijada **9.0.1**, y rechaza cualquier archivo cuyo SHA-256
no coincida:

| Archivo | SHA-256 del ZIP |
|---|---|
| `ffmpeg.zip` | `8287a1b2229e05eb41859f073e18e6c52c60a778f2f5e6881070fe51b79407fe` |
| `ffprobe.zip` | `102a26b8940a053298d9929bfaae71e4b6ef65ba5f19a99a88c433108560741a` |

La descarga también exige binarios Mach-O arm64, versión exacta, filtro
`drawtext` y encoder `libx264`. Los binarios se guardan en `resources/bin/`, no
se versionan, y PyInstaller los copia a `Contents/Resources/bin/`.

## Compatibilidad web y API local

La aplicación web heredada sigue disponible para desarrollo:

```bash
python -m app.main
```

Esto escucha en `0.0.0.0:5000`. La app de escritorio solo inicia ese servidor
cuando se activa **Compartir → API y acceso desde red local** y se confirma la
advertencia; al cerrar la app, lo detiene. La API v1 vive en `/api/v1` e incluye
galería, subida múltiple, consulta por código, descarga y corrección remota de
fecha/coordenadas. La ventana de conexión muestra la URL y el token Bearer.

El servidor LAN no implementa TLS. La API puede protegerse definiendo
`FOTO_LOGGER_API_TOKEN`, que exige un token Bearer en todas sus rutas. Úsalo
exclusivamente en una red privada de confianza, desactívalo al terminar y no
expongas el puerto 5000 a Internet. Consulta [`docs/API.md`](docs/API.md) para el
contrato y ejemplos de integración.

## Documentación

- [`docs/MACOS_ARCHITECTURE.md`](docs/MACOS_ARCHITECTURE.md): componentes,
  procesos y modelo de datos.
- [`docs/MACOS_MIGRATION.md`](docs/MACOS_MIGRATION.md): transición segura desde
  el layout web anterior.
- [`docs/MACOS_DEVELOPMENT.md`](docs/MACOS_DEVELOPMENT.md): entorno, pruebas,
  build, DMG, firma y notarización.
- [`docs/API.md`](docs/API.md): API local v1, autenticación y ejemplos de uso.
- [`docs/TELEGRAM.md`](docs/TELEGRAM.md): conexión de un bot por long polling.
- [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md): avisos de terceros.

## Estado de verificación

La fuente incluye pruebas unitarias y de integración para base de datos,
procesamiento, rutas Flask, servicios de escritorio, migración, rutas de datos,
PDF, FFmpeg y smoke tests de PySide6. Para una entrega concreta deben ejecutarse,
como mínimo, `pytest`, Ruff, mypy y `scripts/verify_macos.sh` sobre el artefacto
generado. La firma Developer ID y la notarización no son posibles sin las
credenciales externas correspondientes.
