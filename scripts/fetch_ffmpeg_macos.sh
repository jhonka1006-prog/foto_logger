#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Este script solo descarga binarios para macOS." >&2
  exit 1
fi

case "$(uname -m)" in
  arm64) ;;
  x86_64) echo "La build x86_64 requiere fijar y auditar su checksum." >&2; exit 1 ;;
  *) echo "Arquitectura no soportada: $(uname -m)" >&2; exit 1 ;;
esac

root="$(cd "$(dirname "$0")/.." && pwd)"
destination="$root/resources/bin"
base_url="https://ffmpeg.martin-riedl.de/download/macos/arm64/1787073674_9.0.1"
ffmpeg_sha256="8287a1b2229e05eb41859f073e18e6c52c60a778f2f5e6881070fe51b79407fe"
ffprobe_sha256="102a26b8940a053298d9929bfaae71e4b6ef65ba5f19a99a88c433108560741a"

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Falta el comando requerido: $1" >&2
    exit 1
  fi
}

verify_binary_architecture() {
  local binary_path="$1"
  local description
  description="$(file "$binary_path")"
  if [[ "$description" != *"Mach-O 64-bit executable arm64"* ]]; then
    echo "El binario no es Mach-O arm64: $binary_path" >&2
    echo "$description" >&2
    return 1
  fi
}

verify_ffmpeg_features() {
  local ffmpeg_path="$1"
  local encoders
  local filters
  local version_output
  version_output="$("$ffmpeg_path" -version 2>&1)"
  if [[ "$version_output" != ffmpeg\ version\ 9.0.1-https://www.martin-riedl.de* ]]; then
    echo "La versión de FFmpeg no coincide con el build fijado 9.0.1." >&2
    return 1
  fi
  filters="$("$ffmpeg_path" -hide_banner -filters 2>/dev/null)"
  if ! grep -Eq '(^|[[:space:]])drawtext[[:space:]]' <<<"$filters"; then
    echo "El FFmpeg descargado no incluye el filtro drawtext." >&2
    return 1
  fi
  encoders="$("$ffmpeg_path" -hide_banner -encoders 2>/dev/null)"
  if ! grep -Eq '(^|[[:space:]])libx264[[:space:]]' <<<"$encoders"; then
    echo "El FFmpeg descargado no incluye el encoder H.264 libx264." >&2
    return 1
  fi
}

verify_installation() {
  local ffmpeg_path="$1"
  local ffprobe_path="$2"
  [[ -x "$ffmpeg_path" ]] || return 1
  [[ -x "$ffprobe_path" ]] || return 1
  verify_binary_architecture "$ffmpeg_path" || return 1
  verify_binary_architecture "$ffprobe_path" || return 1
  verify_ffmpeg_features "$ffmpeg_path" || return 1
  local version_output
  version_output="$("$ffprobe_path" -version 2>&1)"
  [[ "$version_output" == ffprobe\ version\ 9.0.1-https://www.martin-riedl.de* ]]
}

for command_name in curl shasum unzip install file grep sed find; do
  require_command "$command_name"
done

if verify_installation "$destination/ffmpeg" "$destination/ffprobe" 2>/dev/null; then
  echo "FFmpeg 9.0.1 arm64 ya está validado en resources/bin."
  exit 0
fi

mkdir -p "$destination"
temporary="$(mktemp -d /tmp/foto-logger-ffmpeg.XXXXXX)"
trap 'rm -rf "$temporary"' EXIT

download_and_extract() {
  local name="$1"
  local expected_sha256="$2"
  local archive="$temporary/$name.zip"
  local extract_dir="$temporary/$name-extracted"
  local actual_sha256

  curl --fail --location --retry 3 --proto '=https' --tlsv1.2 \
    "$base_url/$name.zip" --output "$archive"
  actual_sha256="$(shasum -a 256 "$archive" | awk '{print $1}')"
  if [[ "$actual_sha256" != "$expected_sha256" ]]; then
    echo "Checksum inválido para $name.zip: $actual_sha256" >&2
    return 1
  fi
  mkdir -p "$extract_dir"
  unzip -q "$archive" -d "$extract_dir"
  candidate="$(find "$extract_dir" -type f -name "$name" -print -quit)"
  if [[ -z "$candidate" ]]; then
    echo "$name.zip no contiene el binario esperado $name." >&2
    return 1
  fi
  chmod 0755 "$candidate"
  printf '%s\n' "$candidate"
}

ffmpeg_candidate="$(download_and_extract ffmpeg "$ffmpeg_sha256")"
ffprobe_candidate="$(download_and_extract ffprobe "$ffprobe_sha256")"
verify_binary_architecture "$ffmpeg_candidate"
verify_binary_architecture "$ffprobe_candidate"
verify_ffmpeg_features "$ffmpeg_candidate"
ffprobe_version="$("$ffprobe_candidate" -version 2>&1)"
if [[ "$ffprobe_version" != ffprobe\ version\ 9.0.1-https://www.martin-riedl.de* ]]; then
  echo "La versión de ffprobe no coincide con el build fijado 9.0.1." >&2
  exit 1
fi

install -m 0755 "$ffmpeg_candidate" "$destination/ffmpeg"
install -m 0755 "$ffprobe_candidate" "$destination/ffprobe"
xattr -d com.apple.quarantine "$destination/ffmpeg" "$destination/ffprobe" 2>/dev/null || true
verify_installation "$destination/ffmpeg" "$destination/ffprobe"
ffmpeg_version="$("$destination/ffmpeg" -version 2>&1)"
printf '%s\n' "${ffmpeg_version%%$'\n'*}"
