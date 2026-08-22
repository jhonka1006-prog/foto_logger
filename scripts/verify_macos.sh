#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
python_bin="${PYTHON_BIN:-$root/.venv/bin/python}"
app_bundle="$root/dist/Foto Logger.app"
skip_quality=0
smoke_pid=""
temporary=""

usage() {
  echo "Uso: $0 [--skip-quality] [ruta/Foto Logger.app]" >&2
}

fail() {
  echo "[FAIL] $*" >&2
  exit 1
}

pass() {
  echo "[OK] $*"
}

cleanup() {
  if [[ -n "$smoke_pid" ]] && kill -0 "$smoke_pid" 2>/dev/null; then
    kill "$smoke_pid" 2>/dev/null || true
    wait "$smoke_pid" 2>/dev/null || true
  fi
  if [[ -n "$temporary" && -d "$temporary" ]]; then
    rm -rf "$temporary"
  fi
}
trap cleanup EXIT INT TERM

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-quality)
      skip_quality=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    -* )
      usage
      fail "Opción desconocida: $1"
      ;;
    *)
      app_bundle="$1"
      shift
      [[ $# -eq 0 ]] || fail "Solo se admite una ruta de aplicación."
      ;;
  esac
done

[[ "$(uname -s)" == "Darwin" ]] || fail "La verificación del bundle requiere macOS."
for command_name in plutil file grep find codesign lipo; do
  command -v "$command_name" >/dev/null 2>&1 || fail "Falta el comando requerido: $command_name"
done

if [[ "$skip_quality" -eq 0 ]]; then
  [[ -x "$python_bin" ]] || fail "No existe el Python de build: $python_bin"
  (
    cd "$root"
    "$python_bin" -m pytest
    "$python_bin" -m ruff check .
    "$python_bin" -m ruff format --check .
    "$python_bin" -m mypy app run_desktop.py
  )
  pass "tests, lint, formato y type checking"
fi

[[ -d "$app_bundle" ]] || fail "No existe el app bundle: $app_bundle"
[[ "$app_bundle" == *.app ]] || fail "El artefacto no tiene extensión .app: $app_bundle"
info_plist="$app_bundle/Contents/Info.plist"
[[ -f "$info_plist" ]] || fail "Falta Contents/Info.plist"
plutil -lint "$info_plist" >/dev/null || fail "Info.plist no es válido"
pass "app bundle e Info.plist"

plist_value() {
  plutil -extract "$1" raw -o - "$info_plist"
}

bundle_id="$(plist_value CFBundleIdentifier)"
bundle_version="$(plist_value CFBundleShortVersionString)"
minimum_macos="$(plist_value LSMinimumSystemVersion)"
executable_name="$(plist_value CFBundleExecutable)"
icon_name="$(plist_value CFBundleIconFile)"
[[ "$bundle_id" == "com.jhonkarly.fotologger" ]] || fail "CFBundleIdentifier inesperado: $bundle_id"
[[ -n "$bundle_version" ]] || fail "CFBundleShortVersionString está vacío"
[[ "$minimum_macos" == "13.0" ]] || fail "LSMinimumSystemVersion inesperado: $minimum_macos"
pass "identidad, versión y macOS mínimo del bundle"

executable="$app_bundle/Contents/MacOS/$executable_name"
[[ -x "$executable" ]] || fail "Falta el ejecutable principal: $executable"
icon_path="$app_bundle/Contents/Resources/$icon_name"
[[ -f "$icon_path" ]] || fail "Falta el icono declarado en Info.plist: $icon_path"

for resource in templates static THIRD_PARTY_NOTICES.md; do
  [[ -e "$app_bundle/Contents/Resources/$resource" ]] || fail "Falta el recurso: $resource"
done
ffmpeg="$app_bundle/Contents/Resources/bin/ffmpeg"
ffprobe="$app_bundle/Contents/Resources/bin/ffprobe"
[[ -x "$ffmpeg" ]] || fail "Falta FFmpeg ejecutable en Contents/Resources/bin"
[[ -x "$ffprobe" ]] || fail "Falta ffprobe ejecutable en Contents/Resources/bin"
pass "ejecutable, icono y recursos empaquetados"

verify_arm64() {
  local binary_path="$1"
  local description
  description="$(file "$binary_path")"
  if [[ "$description" != *"arm64"* ]]; then
    fail "Arquitectura no arm64: $description"
  fi
}

verify_arm64 "$executable"
verify_arm64 "$ffmpeg"
verify_arm64 "$ffprobe"
while IFS= read -r -d '' native_file; do
  native_description="$(file "$native_file")"
  if [[ "$native_description" == *"Mach-O"* ]]; then
    native_architectures="$(lipo -archs "$native_file")"
    [[ "$native_architectures" == "arm64" ]] || \
      fail "El bundle no es arm64-only: $native_file ($native_architectures)"
  fi
done < <(find "$app_bundle/Contents" -type f -print0)
pass "arquitectura arm64-only de todos los binarios Mach-O"

codesign --verify --deep --strict "$app_bundle" || \
  fail "La firma ad-hoc o Developer ID del bundle es inválida"
pass "firma de código del bundle"

ffmpeg_version="$("$ffmpeg" -version 2>&1)"
[[ "$ffmpeg_version" == ffmpeg\ version\ 9.0.1-https://www.martin-riedl.de* ]] || \
  fail "El FFmpeg empaquetado no es el build fijado 9.0.1"
ffmpeg_filters="$("$ffmpeg" -hide_banner -filters 2>/dev/null)"
grep -Eq '(^|[[:space:]])drawtext[[:space:]]' <<<"$ffmpeg_filters" || \
  fail "El FFmpeg empaquetado no incluye drawtext"
ffmpeg_encoders="$("$ffmpeg" -hide_banner -encoders 2>/dev/null)"
grep -Eq '(^|[[:space:]])libx264[[:space:]]' <<<"$ffmpeg_encoders" || \
  fail "El FFmpeg empaquetado no incluye libx264"
ffprobe_version="$("$ffprobe" -version 2>&1)"
[[ "$ffprobe_version" == ffprobe\ version\ 9.0.1-https://www.martin-riedl.de* ]] || \
  fail "El ffprobe empaquetado no es el build fijado 9.0.1"
pass "FFmpeg/ffprobe fijados y capacidades de vídeo"

temporary="$(mktemp -d /tmp/foto-logger-verify.XXXXXX)"
data_root="$temporary/Application Support/Foto Logger"
log_root="$temporary/Logs/Foto Logger"
diagnostic="$temporary/diagnostic.json"
smoke_output="$temporary/smoke-output.log"
json_python="$python_bin"
if [[ ! -x "$json_python" ]]; then
  json_python="$(command -v python3 || true)"
fi
[[ -x "$json_python" ]] || fail "Se necesita Python 3 para validar los diagnósticos JSON"

json_value() {
  "$json_python" -c \
    'import json, sys; value=json.load(open(sys.argv[1], encoding="utf-8"))[sys.argv[2]]; print(str(value).lower() if isinstance(value, bool) else value)' \
    "$1" "$2"
}

env \
  FOTO_LOGGER_DATA_DIR="$data_root" \
  FOTO_LOGGER_LOG_DIR="$log_root" \
  FOTO_LOGGER_SKIP_MIGRATION=1 \
  "$executable" --diagnose >"$diagnostic" 2>"$temporary/diagnostic.err" || \
  fail "El diagnóstico del bundle falló"
"$json_python" -c 'import json, sys; json.load(open(sys.argv[1], encoding="utf-8"))' \
  "$diagnostic" || fail "El diagnóstico no produjo JSON válido"
[[ "$(json_value "$diagnostic" database_ok)" == "true" ]] || \
  fail "SQLite no se inicializó correctamente"
[[ "$(json_value "$diagnostic" write_paths_outside_bundle)" == "true" ]] || \
  fail "La aplicación intentaría escribir dentro del bundle"
[[ "$(json_value "$diagnostic" ffmpeg_source)" == "bundle" ]] || \
  fail "La aplicación no resolvió FFmpeg desde el bundle"
resolved_data_root="$("$json_python" -c \
  'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "$data_root")"
[[ "$(json_value "$diagnostic" data_root)" == "$resolved_data_root" ]] || \
  fail "La aplicación ignoró FOTO_LOGGER_DATA_DIR"
pass "SQLite, resolución de FFmpeg y rutas fuera del bundle"

env \
  FOTO_LOGGER_DATA_DIR="$data_root" \
  FOTO_LOGGER_LOG_DIR="$log_root" \
  FOTO_LOGGER_SKIP_MIGRATION=1 \
  "$executable" --smoke-test >"$smoke_output" 2>&1 &
smoke_pid=$!

deadline=$((SECONDS + 45))
while kill -0 "$smoke_pid" 2>/dev/null; do
  if (( SECONDS >= deadline )); then
    fail "El smoke test no terminó dentro de 45 segundos"
  fi
  sleep 1
done
smoke_status=0
wait "$smoke_pid" || smoke_status=$?
smoke_pid=""
[[ "$smoke_status" -eq 0 ]] || {
  sed -n '1,200p' "$smoke_output" >&2
  fail "El smoke test terminó con código $smoke_status"
}

smoke_marker="$log_root/smoke-ok.json"
[[ -f "$smoke_marker" ]] || fail "La aplicación no escribió el marcador de smoke test"
"$json_python" -c 'import json, sys; json.load(open(sys.argv[1], encoding="utf-8"))' \
  "$smoke_marker" || fail "El marcador de smoke test no es JSON válido"
for smoke_check in window_visible topbar primary_nav filters gallery import_button upload_page upload_drop_zone settings_action database_ok write_paths_outside_bundle; do
  [[ "$(json_value "$smoke_marker" "$smoke_check")" == "true" ]] || \
    fail "Falló el smoke check: $smoke_check"
done
for writable_path in database processed thumbnails exports backups logs config; do
  if [[ "$writable_path" == "logs" ]]; then
    [[ -d "$log_root" ]] || fail "No se creó la ruta de logs"
  else
    [[ -d "$data_root/$writable_path" ]] || fail "No se creó la ruta escribible: $writable_path"
  fi
done
for writable_path in backups/originales/imagenes backups/originales/videos backups/pdfs backups/snapshots; do
  [[ -d "$data_root/$writable_path" ]] || fail "No se creó la ruta escribible: $writable_path"
done
[[ -f "$data_root/database/foto_logger.db" ]] || fail "No se creó la base SQLite"
if grep -ERq 'Traceback|CRITICAL|Fatal Python error' "$smoke_output" "$log_root" 2>/dev/null; then
  fail "El smoke test dejó un traceback o error fatal en los logs"
fi
pass "launch, ventana, cierre limpio y smoke test"

echo "Verificación macOS completa para: $app_bundle"
