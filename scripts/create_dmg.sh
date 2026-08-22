#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
app_bundle="$root/dist/Foto Logger.app"
force=0
temporary=""
mounted=0

usage() {
  echo "Uso: $0 [--force] [ruta/Foto Logger.app]" >&2
}

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

cleanup() {
  if [[ "$mounted" -eq 1 && -n "$temporary" ]]; then
    hdiutil detach "$temporary/mount" -quiet 2>/dev/null || true
  fi
  if [[ -n "$temporary" && -d "$temporary" ]]; then
    rm -rf "$temporary"
  fi
}
trap cleanup EXIT INT TERM

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force) force=1; shift ;;
    -h|--help) usage; exit 0 ;;
    -*) usage; fail "Opción desconocida: $1" ;;
    *) app_bundle="$1"; shift; [[ $# -eq 0 ]] || fail "Solo se admite una ruta de aplicación." ;;
  esac
done

[[ "$(uname -s)" == "Darwin" ]] || fail "La creación de DMG requiere macOS."
for command_name in hdiutil ditto; do
  command -v "$command_name" >/dev/null 2>&1 || fail "Falta el comando requerido: $command_name"
done
[[ -d "$app_bundle" ]] || fail "No existe el app bundle: $app_bundle"

"$root/scripts/verify_macos.sh" --skip-quality "$app_bundle"

python_bin="${PYTHON_BIN:-$root/.venv/bin/python}"
[[ -x "$python_bin" ]] || fail "No existe el Python de build: $python_bin"
version="$(cd "$root" && "$python_bin" -c 'from app.version import __version__; print(__version__)')"
architecture="$(uname -m)"
[[ "$architecture" == "arm64" ]] || fail "Esta receta de DMG está fijada para arm64."
output="$root/dist/Foto-Logger-$version-$architecture.dmg"
if [[ -e "$output" && "$force" -ne 1 ]]; then
  fail "Ya existe $output (usa --force para reemplazarlo)."
fi

temporary="$(mktemp -d /tmp/foto-logger-dmg.XXXXXX)"
mkdir -p "$temporary/stage" "$temporary/mount"
ditto "$app_bundle" "$temporary/stage/Foto Logger.app"
ln -s /Applications "$temporary/stage/Applications"

hdiutil create -quiet -ov -fs HFS+ -format UDZO \
  -volname "Foto Logger" -srcfolder "$temporary/stage" "$temporary/Foto-Logger.dmg"
hdiutil verify "$temporary/Foto-Logger.dmg" >/dev/null
hdiutil attach -quiet -readonly -nobrowse -mountpoint "$temporary/mount" \
  "$temporary/Foto-Logger.dmg"
mounted=1
[[ -d "$temporary/mount/Foto Logger.app" ]] || fail "El DMG no contiene Foto Logger.app"
[[ -L "$temporary/mount/Applications" ]] || fail "El DMG no contiene el enlace a Applications"
hdiutil detach "$temporary/mount" -quiet
mounted=0

if [[ -e "$output" ]]; then
  rm -f "$output"
fi
mv "$temporary/Foto-Logger.dmg" "$output"
echo "DMG verificado: $output"
