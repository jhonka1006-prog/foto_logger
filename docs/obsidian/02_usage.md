# Uso — Guía Completa de la Aplicación

## Iniciar la aplicación

```bash
cd /home/jhonka17/proyectos/foto_logger
python app/main.py
```

- **Escritorio:** http://127.0.0.1:5000  
- **Móvil / red local:** http://192.168.1.53:5000/mobile

---

## Flujo principal de subida — `/upload`

El proceso tiene 3 pasos:

```
1. Seleccionar fotos
       ↓
2. Confirmar coordenadas (por imagen)
       ↓
3. Guardar → Galería
```

### Paso 1 — Seleccionar

- Se pueden subir **múltiples fotos a la vez**
- Formatos aceptados: JPG, JPEG, PNG, WEBP, **HEIC, HEIF** (iPhone), TIFF, BMP
- Límite: 20 MB por archivo

### Paso 2 — Confirmar coordenadas (`/upload/confirm`)

Para cada imagen se muestra:

- **Preview** de la foto (thumbnail JPEG, orientación corregida automáticamente)
- **Nombre original** del archivo
- **Fecha y hora** extraída del EXIF de la foto (no la hora del servidor)
- **Latitud y Longitud** en decimal, pre-rellenadas si el EXIF tiene GPS
- Indicador `✓ GPS del archivo` si se detectaron coordenadas
- Botón **GPS del navegador** para capturar la ubicación actual

El usuario puede:
- Dejar las coordenadas del EXIF
- Editarlas manualmente
- Dejarlas vacías (se guarda sin ubicación)

### Paso 3 — Guardar

Al confirmar, para cada imagen:
1. Se aplica la orientación EXIF (fotos de iPhone no aparecen rotadas)
2. Se quema el timestamp en la esquina inferior derecha
3. Si hay GPS, se queman las coordenadas en DMS en la esquina inferior izquierda
4. Se guarda como **JPEG** en `data/images_processed/` (independientemente del formato original)
5. Se registra en la base de datos

---

## Formato de coordenadas — DMS

Las coordenadas se muestran y queman en formato **Grados, Minutos, Segundos**:

```
6°15'34" N  75°35'35" O
```

- `N/S` = Norte/Sur (latitud)
- `E/O` = Este/Oeste (longitud)
- Conversión a decimal: `decimal = grados + (minutos/60) + (segundos/3600)`
- Oeste y Sur llevan signo negativo en decimal

La conversión a decimal (para almacenamiento en DB) se hace automáticamente.

---

## Galería — `/gallery`

Muestra todas las imágenes procesadas ordenadas de más reciente a más antigua.

**Filtros:** chips por mes en la parte superior  
**Cada tarjeta muestra:**
- Thumbnail de la imagen
- Fecha y hora (`YYYY-MM-DD HH:MM`)
- Coordenadas GPS en DMS (si existen)
- Botón de descarga
- Botón de eliminar

**Lightbox:** clic en la imagen para ver a pantalla completa. Navegación con flechas o teclado (←/→, Escape).

---

## Exportar PDF — sidebar de galería

El sidebar derecho permite generar un PDF mensual:

1. Navegar al mes deseado con las flechas del calendario
2. Los días con fotos aparecen resaltados
3. Clic en **"Generar [mes] · [año]"**
4. Se descarga un PDF con:
   - 6 fotos por hoja (2 columnas × 3 filas)
   - Tamaño carta (8.5" × 11")
   - Las marcas de timestamp y GPS ya están quemadas en las imágenes

---

## Versión móvil — `/mobile`

Acceder desde el teléfono en la red WiFi local:

```
http://192.168.1.53:5000/mobile
```

- Interfaz optimizada para pantalla táctil
- Subida de fotos directamente desde la cámara del teléfono
- Coordenadas tomadas del EXIF o del GPS del navegador
- Un solo campo de ubicación (no por imagen individual)

---

## Nomenclatura de archivos

```
YYYY-MM-DD_HH-MM-SS_XXXXXXXX.ext
```

- La fecha/hora es la del **momento de subida al servidor** (no la del EXIF)
- Los 8 caracteres hex son UUID4 truncado para evitar colisiones
- `.ext` es la extensión original del archivo

El **nombre visible** del procesado es siempre `.jpg` independientemente del original.

**Ejemplo:** una foto `IMG_4499.HEIC` se guarda como:
- Original: `2026-05-08_07-51-03_77f1dc93.heic`
- Procesado: `2026-05-08_07-51-03_77f1dc93.jpg`

---

## Rutas disponibles

| Ruta | Descripción |
|---|---|
| `GET /` | Página principal |
| `GET /upload` | Formulario de subida |
| `POST /upload` | Procesa subida |
| `GET /upload/confirm` | Confirmación de coordenadas |
| `POST /upload/confirm` | Guarda imágenes confirmadas |
| `GET /gallery` | Galería principal |
| `GET /images/<filename>` | Sirve imagen procesada (JPEG) |
| `GET /thumb/<filename>` | Sirve thumbnail JPEG del original (con EXIF orientation) |
| `GET /download/<filename>` | Descarga imagen procesada |
| `DELETE POST /delete/<filename>` | Elimina imagen |
| `GET /pdf/<YYYY-MM>` | Genera y descarga PDF mensual |
| `GET /export/<YYYY-MM>` | Exporta imágenes del mes a `data/exports/` |
| `GET /geocode?q=...` | Geocodifica dirección o parsea coordenadas |
| `GET /mobile` | Página móvil |
| `POST /mobile/upload` | Subida desde móvil |
| `GET /mobile/confirm` | Confirmación desde móvil |
| `POST /mobile/confirm` | Guarda desde móvil |

---

## Eliminar una imagen

En la galería, cada tarjeta tiene un botón de papelera. Al confirmar:
- Se elimina el archivo original de `data/images_original/`
- Se elimina el procesado de `data/images_processed/`
- Se elimina el registro de la base de datos
- La galería se recarga sin la imagen

---

## Geocodificación manual — `/geocode`

El endpoint acepta:

**Coordenadas decimales:**
```
/geocode?q=6.259444,-75.593056
```

**Formato DMS:**
```
/geocode?q=6°15'34" N 75°35'35" O
```

**Dirección de texto** (requiere internet, usa Nominatim/OpenStreetMap):
```
/geocode?q=Medellín, Colombia
```

Respuesta JSON con `lat`, `lon`, `source` y `display`.
