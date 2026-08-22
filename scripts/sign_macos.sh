#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
app_bundle="${1:-$root/dist/Foto Logger.app}"
identity="${2:-${MACOS_SIGN_IDENTITY:-}}"
entitlements="${MACOS_ENTITLEMENTS:-}"

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

[[ "$(uname -s)" == "Darwin" ]] || fail "La firma requiere macOS."
command -v codesign >/dev/null 2>&1 || fail "No se encontró codesign."
command -v security >/dev/null 2>&1 || fail "No se encontró security."
[[ -d "$app_bundle" ]] || fail "No existe el app bundle: $app_bundle"
[[ -n "$identity" ]] || fail \
  "Define MACOS_SIGN_IDENTITY con un certificado 'Developer ID Application'."
[[ "$identity" != "-" ]] || fail \
  "La firma ad-hoc no se considera una firma de distribución. Usa un certificado real."
[[ "$identity" == "Developer ID Application:"* ]] || fail \
  "La identidad debe ser un certificado 'Developer ID Application', no de desarrollo."
if [[ -n "$entitlements" && ! -f "$entitlements" ]]; then
  fail "No existe el archivo de entitlements: $entitlements"
fi
available_identities="$(security find-identity -v -p codesigning)"
if ! grep -Fq "\"$identity\"" <<<"$available_identities"; then
  fail "La identidad de firma no está disponible en el llavero: $identity"
fi

sign_target() {
  local target="$1"
  local args=(--force --options runtime --timestamp --sign "$identity")
  codesign "${args[@]}" "$target"
}

# Firma primero cada Mach-O anidado; el bundle exterior se firma al final.
while IFS= read -r -d '' candidate; do
  if file "$candidate" | grep -Eq 'Mach-O|shared library'; then
    sign_target "$candidate"
  fi
done < <(find "$app_bundle/Contents" -type f -print0)

while IFS= read -r framework; do
  [[ -n "$framework" ]] && sign_target "$framework"
done < <(find "$app_bundle/Contents" -type d -name '*.framework' -print | awk '{ print length, $0 }' | sort -rn | cut -d' ' -f2-)

app_sign_args=(--force --options runtime --timestamp --sign "$identity")
if [[ -n "$entitlements" ]]; then
  app_sign_args+=(--entitlements "$entitlements")
fi
codesign "${app_sign_args[@]}" "$app_bundle"
codesign --verify --deep --strict --verbose=2 "$app_bundle"
codesign -d --verbose=2 "$app_bundle"
echo "Bundle firmado con hardened runtime: $app_bundle"
echo "La firma todavía debe pasar notarización antes de distribuirse."
