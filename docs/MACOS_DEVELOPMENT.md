# Desarrollo y distribución en macOS

## Plataforma soportada por la receta

- macOS 13 o posterior.
- Apple Silicon (`arm64`).
- Python 3.11 para desarrollo y build.
- Xcode Command Line Tools para `codesign`, `xcrun`, `iconutil` y utilidades de
  empaquetado.

La configuración de Ruff y mypy acepta sintaxis compatible con Python 3.10,
pero el entorno de referencia de esta migración es Python 3.11. La receta de
PyInstaller está fijada a arm64; no produce una aplicación universal ni x86_64.

## Preparar el entorno

```bash
cd /ruta/a/foto_logger
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

`requirements-dev.txt` incluye los requisitos de runtime, PyInstaller, pytest,
Ruff, mypy y pypdf. Comprueba el intérprete antes de continuar:

```bash
python --version
python -c 'import platform; print(platform.machine())'
```

La salida debe corresponder a Python 3.11 y `arm64`.

## FFmpeg y ffprobe

Ejecuta:

```bash
./scripts/fetch_ffmpeg_macos.sh
```

El script descarga los ZIP arm64 de Martin Riedl desde la versión fijada 9.0.1:

```text
https://ffmpeg.martin-riedl.de/download/macos/arm64/1787073674_9.0.1/
```

Checksums esperados:

```text
ffmpeg.zip  8287a1b2229e05eb41859f073e18e6c52c60a778f2f5e6881070fe51b79407fe
ffprobe.zip 102a26b8940a053298d9929bfaae71e4b6ef65ba5f19a99a88c433108560741a
```

Además del SHA-256, valida que ambos ejecutables sean Mach-O arm64, que informen
la versión exacta y que FFmpeg ofrezca `drawtext` y `libx264`. Una instalación ya
presente también pasa por esas validaciones antes de reutilizarse.

Los binarios terminan en:

```text
resources/bin/ffmpeg
resources/bin/ffprobe
```

Están ignorados por Git. No sustituyas los hashes sin auditar la nueva fuente,
arquitectura, versión, capacidades y licencia.

## Ejecutar la aplicación

```bash
python run_desktop.py
```

Opciones:

```bash
python run_desktop.py --diagnose
python run_desktop.py --smoke-test
python run_desktop.py /ruta/foto.jpg /ruta/video.mov
```

Para aislar datos durante el desarrollo:

```bash
temporary_root="$(mktemp -d /tmp/foto-logger-dev.XXXXXX)"
FOTO_LOGGER_DATA_DIR="$temporary_root/data" \
FOTO_LOGGER_LOG_DIR="$temporary_root/logs" \
FOTO_LOGGER_SKIP_MIGRATION=1 \
python run_desktop.py
```

En una sesión normal, los datos y logs se escriben en:

```text
~/Library/Application Support/Foto Logger/
~/Library/Logs/Foto Logger/
```

## Pruebas y controles estáticos

Ejecuta todos los controles desde la raíz:

```bash
source .venv/bin/activate
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy app run_desktop.py
```

La suite cubre lógica web heredada y escritorio: SQLite, rutas, imágenes, vídeo,
exportación, PDF, backups, migración, resolución de FFmpeg, rutas del bundle y
smoke tests de PySide6. Las pruebas de vídeo reales requieren los binarios de
`resources/bin/` o un par compatible accesible mediante las variables
`FOTO_LOGGER_FFMPEG` y `FOTO_LOGGER_FFPROBE`.

Para comprobar el arranque de UI sin contaminar la biblioteca real:

```bash
temporary_root="$(mktemp -d /tmp/foto-logger-smoke.XXXXXX)"
QT_QPA_PLATFORM=offscreen \
FOTO_LOGGER_DATA_DIR="$temporary_root/data" \
FOTO_LOGGER_LOG_DIR="$temporary_root/logs" \
FOTO_LOGGER_SKIP_MIGRATION=1 \
python run_desktop.py --smoke-test
```

Que estos comandos estén documentados no certifica por sí solo una entrega. La
salida completa de cada ejecución debe guardarse junto al artefacto que se vaya a
distribuir.

## Construir `Foto Logger.app`

La ruta recomendada es:

```bash
./scripts/build_macos.sh
```

El script:

1. crea `.venv` si no existe y instala `requirements-dev.txt`;
2. descarga o valida FFmpeg y ffprobe;
3. genera `resources/app-icon-1024.png` y `resources/FotoLoggerRounded.icns`;
4. ejecuta pytest, Ruff (lint y formato) y mypy;
5. limpia `build/` y `dist/`;
6. ejecuta PyInstaller con `MACOSX_DEPLOYMENT_TARGET=13.0`;
7. llama a la verificación del bundle.

El resultado esperado es:

```text
dist/Foto Logger.app
```

La limpieza de `build/` y `dist/` es deliberada y destructiva para salidas de
build anteriores. Copia cualquier artefacto que necesites conservar antes de
ejecutar el script.

`FotoLogger.spec` incluye:

- ejecutable GUI sin consola;
- target arm64 y macOS mínimo 13.0;
- ID `com.jhonkarly.fotologger` y versión obtenida de `app/version.py`;
- icono ICNS;
- plantillas, estáticos y avisos de terceros;
- FFmpeg y ffprobe en `Contents/Resources/bin/`.

## Verificar el bundle

```bash
./scripts/verify_macos.sh "dist/Foto Logger.app"
```

La verificación ejecuta pruebas y Ruff y después comprueba:

- existencia del bundle e integridad de `Info.plist`;
- bundle ID, versión declarada y macOS mínimo;
- ejecutable, icono, plantillas, estáticos y avisos;
- arquitectura arm64-only de todos los binarios Mach-O, incluidos frameworks;
- validez de la firma ad-hoc o Developer ID presente;
- FFmpeg/ffprobe 9.0.1, `drawtext` y `libx264`;
- inicialización SQLite en una raíz temporal;
- ausencia de escrituras dentro del bundle;
- resolución de FFmpeg desde `Contents/Resources/bin/`;
- arranque, ventana, componentes básicos y cierre limpio.

`--skip-quality` omite pytest y Ruff; `build_macos.sh` lo usa después de haberlos
ejecutado en la misma receta:

```bash
./scripts/verify_macos.sh --skip-quality "dist/Foto Logger.app"
```

Esta opción no debe usarse para declarar una build aprobada si no existe una
ejecución reciente y satisfactoria de los controles omitidos.

## Crear y comprobar el DMG

```bash
./scripts/create_dmg.sh "dist/Foto Logger.app"
```

Antes de crear la imagen vuelve a verificar el bundle. Después crea un volumen
comprimido HFS+ con `Foto Logger.app` y un enlace a `/Applications`, ejecuta
`hdiutil verify`, monta la imagen en modo lectura y valida ambos elementos.

Salida:

```text
dist/Foto-Logger-1.0.0-arm64.dmg
```

Para reemplazar una imagen existente:

```bash
./scripts/create_dmg.sh --force "dist/Foto Logger.app"
```

## Firma Developer ID

La firma de distribución requiere un certificado `Developer ID Application`
instalado en el llavero:

```bash
security find-identity -v -p codesigning
export MACOS_SIGN_IDENTITY="Developer ID Application: Nombre (TEAMID)"
./scripts/sign_macos.sh "dist/Foto Logger.app"
```

El script verifica que la identidad exista, firma primero cada Mach-O y framework
anidado, firma después el bundle exterior con hardened runtime y timestamp, y
ejecuta `codesign --verify --deep --strict`.

Si son necesarios entitlements específicos:

```bash
export MACOS_ENTITLEMENTS=/ruta/FotoLogger.entitlements
./scripts/sign_macos.sh "dist/Foto Logger.app"
```

El script rechaza expresamente `-`: una firma ad hoc puede ser útil durante el
desarrollo, pero no es una firma de distribución y no debe reportarse como tal.

Conviene firmar la aplicación antes de crear el DMG. Según el flujo de entrega,
firma también el DMG con la misma identidad y verifica el resultado antes de
enviarlo a Apple.

## Notarización

Crea una vez un perfil de credenciales en el llavero:

```bash
xcrun notarytool store-credentials foto-logger-notary
```

Luego envía el DMG firmado:

```bash
export MACOS_NOTARY_PROFILE="foto-logger-notary"
./scripts/notarize_macos.sh "dist/Foto-Logger-1.0.0-arm64.dmg"
```

El script valida el perfil, comprueba el DMG, usa `notarytool submit --wait`,
grapa el ticket con `stapler` y lo valida.

Sin certificado, Apple ID/equipo y perfil de `notarytool`, las etapas de firma y
notarización quedan pendientes. Una build local verificada no equivale a un
artefacto autorizado por Gatekeeper para distribución pública.

## Compatibilidad web y LAN

La interfaz Flask heredada puede arrancarse con:

```bash
python -m app.main
```

También se inicia desde **Compartir → Acceso desde red local**. Ambas rutas
escuchan en `0.0.0.0:5000`. El modo de escritorio exige una confirmación y apaga
el servidor al cerrar.

No existe TLS para esta función y la interfaz web heredada no exige
autenticación. La API v1 admite un token Bearer mediante
`FOTO_LOGGER_API_TOKEN`; consulta [`API.md`](API.md). No uses el servidor en
redes públicas, no abras el puerto en el router y no lo presentes como un
servicio accesible por Internet.

## Diagnóstico de problemas

- **FFmpeg no disponible:** ejecuta `scripts/fetch_ffmpeg_macos.sh` y revisa la
  pestaña Vídeo de Configuración.
- **Vídeo sin procesar:** confirma `drawtext` y `libx264` con
  `resources/bin/ffmpeg -filters` y `resources/bin/ffmpeg -encoders`.
- **Base inválida:** ejecuta `python run_desktop.py --diagnose`; no reemplaces la
  base sin conservar una copia.
- **Bundle abre pero no muestra recursos:** ejecuta `scripts/verify_macos.sh` y
  comprueba `Contents/Resources/`.
- **Migración no aparece:** se omite si la base nueva ya existe o si está definida
  `FOTO_LOGGER_SKIP_MIGRATION=1`.
- **Gatekeeper bloquea la app:** comprueba firma, notarización y stapling. No
  desactives Gatekeeper como solución de distribución.
