#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
venv="${VENV_DIR:-$root/.venv}"
python_bin="$venv/bin/python"

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

[[ "$(uname -s)" == "Darwin" ]] || fail "La build de macOS solo puede ejecutarse en macOS."
[[ "$(uname -m)" == "arm64" ]] || fail "Esta receta fijada produce únicamente la build arm64."
command -v python3 >/dev/null 2>&1 || fail "No se encontró python3 para preparar el entorno."

if [[ ! -x "$python_bin" ]]; then
  echo "Creando entorno de build en $venv"
  python3 -m venv "$venv"
fi

"$python_bin" -m pip install --upgrade pip
"$python_bin" -m pip install -r "$root/requirements-dev.txt"

PYTHON_BIN="$python_bin" "$root/scripts/fetch_ffmpeg_macos.sh"
PYTHON_BIN="$python_bin" "$root/scripts/create_macos_icon.sh"

echo "Ejecutando tests, lint y type checking..."
(
  cd "$root"
  export PATH="$root/resources/bin:$PATH"
  "$python_bin" -m pytest
  "$python_bin" -m ruff check .
  "$python_bin" -m ruff format --check .
  "$python_bin" -m mypy app run_desktop.py
)

echo "Limpiando salidas anteriores de PyInstaller..."
rm -rf "$root/build" "$root/dist"

echo "Construyendo Foto Logger.app para arm64..."
(
  cd "$root"
  MACOSX_DEPLOYMENT_TARGET=13.0 \
    PYINSTALLER_STRICT_BUNDLE_CODESIGN_ERROR=1 \
    PYINSTALLER_VERIFY_BUNDLE_SIGNATURE=1 \
    "$python_bin" -m PyInstaller \
    --clean --noconfirm "$root/FotoLogger.spec"
)

"$root/scripts/verify_macos.sh" --skip-quality "$root/dist/Foto Logger.app"
echo "Build verificada: $root/dist/Foto Logger.app"
