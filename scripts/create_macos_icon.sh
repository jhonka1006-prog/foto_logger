#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "iconutil solo está disponible en macOS." >&2
  exit 1
fi
root="$(cd "$(dirname "$0")/.." && pwd)"
source_png="$root/resources/app-icon-1024.png"
python_bin="${PYTHON_BIN:-$root/.venv/bin/python}"
temporary="$(mktemp -d /tmp/foto-logger-icon.XXXXXX)"
iconset="$temporary/FotoLogger.iconset"
trap 'rm -rf "$temporary"' EXIT

for command_name in sips iconutil file; do
  if ! command -v "$command_name" >/dev/null 2>&1; then
    echo "Falta el comando requerido: $command_name" >&2
    exit 1
  fi
done
if [[ ! -x "$python_bin" ]]; then
  echo "No existe el intérprete de build: $python_bin" >&2
  echo "Crea .venv o define PYTHON_BIN con una ruta válida." >&2
  exit 1
fi

mkdir -p "$root/resources" "$iconset"
"$python_bin" "$root/scripts/generate_icons.py" --macos-source "$source_png"
if [[ ! -s "$source_png" ]]; then
  echo "No se generó el PNG fuente de 1024 px: $source_png" >&2
  exit 1
fi

for size in 16 32 128 256 512; do
  sips -z "$size" "$size" "$source_png" --out "$iconset/icon_${size}x${size}.png" >/dev/null
  double=$((size * 2))
  sips -z "$double" "$double" "$source_png" --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o "$root/resources/FotoLoggerRounded.icns"
if [[ ! -s "$root/resources/FotoLoggerRounded.icns" ]]; then
  echo "iconutil no produjo resources/FotoLoggerRounded.icns" >&2
  exit 1
fi
file "$root/resources/FotoLoggerRounded.icns"
