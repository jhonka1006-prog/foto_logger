#!/usr/bin/env bash
set -euo pipefail

artifact="${1:-}"
profile="${2:-${MACOS_NOTARY_PROFILE:-}}"

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

[[ "$(uname -s)" == "Darwin" ]] || fail "La notarización requiere macOS."
[[ -n "$artifact" ]] || fail "Uso: $0 <archivo.dmg|archivo.pkg> [perfil-keychain]"
[[ -f "$artifact" ]] || fail "No existe el artefacto: $artifact"
[[ -n "$profile" ]] || fail \
  "Define MACOS_NOTARY_PROFILE con un perfil creado por 'xcrun notarytool store-credentials'."
case "$artifact" in
  *.dmg|*.pkg) ;;
  *) fail "Este flujo notariza y grapa únicamente .dmg o .pkg" ;;
esac
command -v xcrun >/dev/null 2>&1 || fail "No se encontró xcrun."
xcrun notarytool history --keychain-profile "$profile" >/dev/null || \
  fail "El perfil de notarytool no es válido: $profile"

if [[ "$artifact" == *.dmg ]]; then
  hdiutil verify "$artifact" >/dev/null || fail "El DMG no supera hdiutil verify."
fi

xcrun notarytool submit "$artifact" --keychain-profile "$profile" --wait
xcrun stapler staple "$artifact"
xcrun stapler validate "$artifact"
echo "Artefacto notarizado y grapado: $artifact"
