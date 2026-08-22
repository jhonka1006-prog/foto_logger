# Changelog

## v1.7.0 — 2026-08-22

- Edición masiva de fecha y hora antes de importar un lote.
- Verificación y aplicación de una misma dirección, ciudad y país a todo el lote.
- La tabla de confirmación oculta latitud/longitud y calcula las coordenadas internamente.
- Edición individual de fecha y dirección conservada para cada archivo.
- Opción para quitar la ubicación y las coordenadas de todos los elementos del lote.
- Código, nombre de archivo y tipo permanecen protegidos para preservar los originales.

## v1.6.1 — 2026-08-22

- Colombia es la región predeterminada al buscar una dirección.
- Selector de ciudad y país con filtro duro y validación del resultado geográfico.
- Una coincidencia de otra ciudad/país o sin el número exacto no cambia las coordenadas.
- Coordenadas encima de la dirección; dirección alineada abajo a la derecha con igual tipografía.
- Mayor separación entre “Editar fecha y ubicación” y “Ver metadatos técnicos”.

## v1.6.0 — 2026-08-22

- Soporte RAW para DNG, CR2, CR3, NEF, ARW, RAF, ORF, RW2, PEF y SRW mediante LibRaw.
- Preservación SHA-256 del RAW original, revelado JPEG sRGB y metadata EXIF ampliada.
- Pipeline de vídeo atómico con rotación, clips sin audio, streams extraños y errores acotados.
- Telegram admite fotos, documentos RAW y vídeos con límites, backoff y cierre limpio.
- Dirección editable y geocodificada en fotos y vídeos.
- Originales separados en `backups/originales`, PDFs archivados y copiados al Escritorio.
- Migración y restauración compatibles con layouts anteriores; un snapshot por lote importado.

## v1.4.0 — 2026-08-22

- Menú persistente de Telegram para cargar fotos, consultar registros y pedir ayuda.
- Reporte general PDF del mes vigente o de uno de los ocho meses más recientes.
- Nuevo endpoint autenticado `GET /api/v1/reports/monthly` para integraciones.
- Comandos del bot registrados en Telegram y filtrado de errores para proteger el token.

## v1.3.1 — 2026-08-22

- Telegram se ejecuta solo mientras Foto Logger está abierto.
- Interruptor de Telegram en Configuración → Integraciones.
- Eliminado el LaunchAgent permanente y su consumo continuo.

## v1.3.0 — 2026-08-22

- Servicio persistente de Telegram con secretos en el Llavero de macOS.
- Chat autorizado, comandos `/start`, `/help`, `/recent` e importación de fotos.
- API auxiliar enlazada únicamente a localhost para el adaptador.

## v1.2.2 — 2026-08-22

- Evita que Qt sustituya el icono redondeado del Dock por el PNG web cuadrado.

## v1.2.1 — 2026-08-22

- Invalida la caché antigua del Dock usando un recurso de icono redondeado nuevo.

## v1.2.0 — 2026-08-22

- API local autenticada configurable desde la aplicación.
- Credenciales copiables para bots y automatizaciones.
- Consulta, subida, descarga y corrección remota de fecha/coordenadas.
- Adaptador de ejemplo para Telegram mediante long polling.

## v1.1.1 — 2026-08-22

- Icono de macOS con silueta exterior redondeada y esquinas transparentes.

## v1.1.0 — 2026-08-22

- Edición validada de fecha, hora, latitud y longitud desde la vista previa.
- Actualización inmediata de la galería, filtros mensuales y contadores GPS.
- Corrección de coordenadas con punto o coma decimal y opción para quitar la ubicación.
- Los originales y el código estable del elemento permanecen intactos.

## v0.2 — 2026-05-06

Funcionalidades de ubicación GPS y eliminación de imágenes.

### Funcionalidades añadidas

- **Coordenadas GPS en imagen**: las coordenadas se inscriben en la esquina inferior izquierda con texto blanco sobre fondo negro semitransparente
- **Detección EXIF automática**: si la imagen tiene metadatos GPS, se detectan y pre-rellenan en el formulario
- **Flujo de confirmación de dos pasos**: POST /upload guarda el original y redirige a /upload/confirm donde el usuario puede editar o ingresar coordenadas antes de procesar
- **Coordenadas en base de datos**: columnas `latitude` y `longitude` (REAL) añadidas a la tabla `images` con migración automática para DBs existentes
- **Botón Eliminar en galería**: cada imagen tiene un botón "Eliminar" que borra el original, el procesado y el registro en DB
- **Coordenadas en galería**: si una imagen tiene coordenadas, se muestran bajo la fecha

### Tests añadidos (34 total, +14 desde v0.1)

- 5 tests en test_database.py: coordenadas, delete_image, get_image_by_filename
- 2 tests en test_image_processor.py: inscripción de coords, sin coords no falla
- 7 tests en test_routes.py: /upload/confirm GET/POST, /delete, sesión vacía

---

## v0.1 — 2026-05-05

- Versión inicial
- Subida de imágenes con timestamp automático
- Galería básica ordenada por fecha
- Exportación mensual
- Registro en SQLite
