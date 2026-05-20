---
title: Sesión de Trabajo — 2026-05-14
tags: [sesion, registro, foto_logger]
fecha: 2026-05-14
proyecto: "[[foto_logger/00_overview|foto_logger]]"
version: v0.5
---

# Sesión de Trabajo — 2026-05-14

**Proyecto:** foto_logger  
**Versión resultante:** v0.5  
**Estado al terminar:** Funcional. Servidor corriendo en `http://127.0.0.1:5000` con PID nuevo (el viejo, PID 50293 del 2026-05-12, se mató porque seguía sirviendo HTML pre-cambios).

---

## Quejas que iniciaron la sesión

1. *"las coordenadas que pone en las fotos no concuerdan con `6°15'34" N 75°35'35" O`"*
2. *"no me extrae bien los metadatos de las fotos"*
3. *"lo que imprime en las fotos se ve mal"*
4. *"haz coherente el apartado móvil con el resto de la página web — no se vea una diferencia tan marcada"*
5. *"mejora el botón de descarga entre eliminar e información, arregla el botón de información, diseña un aviso de eliminar propio"*

---

## Diagnóstico (Phase 1 — Root Cause)

### 1. Render del sello pixelado

`_FONT_CANDIDATES` apuntaba a `liberation-sans/`, pero en Fedora 43 la ruta es `liberation-sans-fonts/` (plural). Ninguna de las 4 rutas existía. Cada llamada a `_get_font(size)` caía a `ImageFont.load_default(size)`, que devuelve una fuente bitmap horrible al tamaño que pedíamos.

```python
import os
for p in _FONT_CANDIDATES:
    print('OK' if os.path.exists(p) else 'NO', p)
# NO /usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf
# NO /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf
# NO /usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf
# NO /usr/share/fonts/google-noto/NotoSans-Bold.ttf
# OK /usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf  ← faltaba esta
```

### 2. Texto cortado y fondo desalineado

`_draw_label` asumía `textbbox((0,0), text) = (0, 0, w, h)`. En realidad PIL retorna `(0, 21, w, 92)` para Bold 100 px — hay 21 px de offset superior. Resultado:

- El rectángulo de fondo (`y - pad` a `y + th + pad`) no cubría los descenders del texto.
- En imágenes verticales, el texto se salía de la imagen por la parte inferior.

### 3. Doble espacio entre lat y lon

`decimal_to_dms` retornaba `6°15'34" N  75°35'35" O` (dos espacios). El usuario quería `6°15'34" N 75°35'35" O` (uno).

### 4. EXIF DateTimeOriginal frágil en iPhone

`_parse_datetime_exif` solo leía el top-level (`exif.get(36867)`). En el iPhone, `DateTimeOriginal` vive en el subIFD ExifIFD (`0x8769`). Funcionaba en algunos casos por hidratación implícita de Pillow, pero era frágil.

### 5. Móvil con look distinto al desktop

`mobile.html` cargaba `mobile.css` (1052 líneas, paleta y tipografía propias), no `styles.css`. Visualmente eran dos aplicaciones diferentes.

### 6. Tres bugs en la galería de la última iteración

- El `<a>` de descarga no tenía estilos (`.frame-actions` solo estilizaba `button`).
- El botón `ℹ` hacía fetch a `/metadata/<filename>` pero el servidor en `:5000` era una instancia vieja (PID 50293, del 2026-05-12) que no tenía el endpoint → devolvía HTML 404 → JS mostraba `Unexpected token '<', "<!doctype "... is not valid JSON`.
- La eliminación usaba el `confirm()` nativo del navegador (caja azul/negra horrenda) en lugar de un modal propio.

---

## Cambios aplicados

### `app/image_processor.py`

| Antes | Después |
|---|---|
| 4 rutas de fuente, todas inexistentes en Fedora 43 | 8 rutas: Fedora primero (`liberation-sans-fonts/`), luego Debian/Ubuntu, luego macOS. Warning si todas fallan. |
| `decimal_to_dms` con doble espacio | Un solo espacio: `6°15'34" N 75°35'35" O` |
| `_draw_label` con bbox de `(0,0)` (incorrecto) | `_draw_label` con `anchor` de PIL (`"rd"`, `"ld"`); bbox real cubre ascenders y descenders |
| `font_size = max(18, img.width // 30)` | `font_size = max(22, min(w,h) // 32)` (lado corto, no ancho) |
| `pad = 10` fijo | `pad_x = font_size // 4`, `pad_y = font_size // 5`, `margin = font_size // 2` |
| Timestamp y coords siempre en la misma línea inferior | Si no caben → coords se apilan sobre el timestamp |

### `app/routes.py`

- Nuevo helper `_open_exif(path) → (exif, subifd, gps)` para no repetir la apertura.
- `_parse_datetime_exif` ahora prueba el subIFD ExifIFD (`0x8769`) primero, luego el top-level. Resuelve el caso iPhone.
- Nueva función `_extract_metadata(path)` que retorna dict con cámara, lente, fecha, GPS (decimal + DMS + altitud), ajustes (f/, exposición, ISO, focal, 35mm eq.), tamaño y formato.
- Nueva ruta `GET /metadata/<filename>` que retorna JSON o `{"error": ...}` con 404.

### `templates/gallery.html` + `static/styles.css`

- Botón `ℹ` (nuevo SVG) para abrir modal de metadatos.
- Modal propio de confirmación de eliminar — reemplaza `confirm()` del navegador. Tipografía serif, icono de papelera en círculo rojo suave, chip mono con nombre del archivo, botones `Cancelar` (ghost) y `Eliminar` (rojo).
- Modales unificados con `.fl-modal`, `.fl-modal-card`, `.fl-modal-head`, `.fl-modal-icon--danger`, `.fl-modal-actions`, `.fl-meta-row`.
- Fetch de `/metadata/` ahora detecta respuestas no-JSON y muestra un error legible en lugar del críptico `Unexpected token '<'`.
- `.frame-actions` estiliza `button` Y `a` — los tres botones (info, descarga, eliminar) comparten chip circular oscuro con blur. La clase `.danger` pinta rojo al hover sobre eliminar.

### `templates/mobile.html` y `templates/mobile_confirm.html` (reescritos)

- Ahora cargan `styles.css` (no `mobile.css`).
- Misma `topbar` con marca, navegación (`Galería · Subir fotos · Móvil`) y toggle de tema.
- Mismo `stepper` numerado, título serif con palabra en cursiva terracota.
- Misma `dropzone` con icono, h2, párrafo y chips de formatos.
- CTA con `btn btn--accent btn--lg` (sticky, ancho completo).
- Bloques `<style>` inline mínimos: `.m-thumbs` (grid 4-col), `.m-sticky` (botón sticky con fade), media query `< 640px` (nav compacto, badge v0.4 oculto, title 32 px).
- `mobile_confirm.html`: `m-card`, `geo-pill` con estados `ok` / `error` / `loading`, botón "Guardar sin ubicación" como `btn--ghost`.

---

## Verificación

- 57/57 tests pytest pasan.
- Endpoints `/`, `/gallery`, `/mobile`, `/metadata/<filename>` respondiendo 200 (404 con JSON si el archivo no está en DB).
- Imagen real procesada: `6°15'19" N 75°35'27" O` con Liberation Sans Bold sobre fondo negro semitransparente, padding correcto.
- Las 5 imágenes existentes en `data/images_processed/` fueron regeneradas con el render arreglado.
- Servidor reiniciado (mato PID 50293 viejo, levanto nuevo en :5000 con disown).

---

## Lecciones / patrones reusables

1. **Fallbacks silenciosos son enemigos del usuario.** Cuando una fuente no se encuentra, mejor un warning que silenciosamente caer a bitmap.
2. **Antes de proponer un fix visual, reproducir el render y mirarlo.** El bug de la fuente era invisible al leer el código — solo se vio al procesar una imagen real.
3. **Cuando un endpoint nuevo "no responde como JSON", verificar primero que el servidor esté corriendo el código nuevo.** Flask sin `debug=True` no recarga; un proceso viejo puede seguir sirviendo HTML viejo durante días.
4. **Para coherencia visual, mejor compartir `styles.css` que mantener dos sistemas paralelos.** El `mobile.css` aislado de v0.3 fue una decisión correcta entonces (para iterar rápido) pero generó deuda.
5. **`textbbox` de PIL retorna offsets, no `(0,0,w,h)`.** Usar `anchor` siempre que se posicione texto en una esquina.
