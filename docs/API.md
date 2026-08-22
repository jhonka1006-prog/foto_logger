# API local v1

Foto Logger expone una API HTTP versionada en `/api/v1`. Está pensada para
automatizaciones locales y para conectar más adelante un adaptador de Telegram;
el bot no forma parte de esta versión.

## Inicio y seguridad

En desarrollo, el servidor se inicia con:

```bash
FOTO_LOGGER_API_TOKEN='cambia-este-secreto' python -m app.main
```

La URL base predeterminada es `http://127.0.0.1:5000/api/v1`. Desde la acción
de compartir de la app de escritorio también queda disponible en
`http://IP-LOCAL:5000/api/v1` mientras el servidor LAN esté activo.

Si `FOTO_LOGGER_API_TOKEN` tiene un valor, todas las rutas v1 exigen:

```text
Authorization: Bearer cambia-este-secreto
```

Sin esa variable, la API no exige autenticación. El servidor local no ofrece
TLS: no debe exponerse a Internet y, al compartirlo por Wi-Fi, conviene definir
siempre un token fuerte.

## Endpoints

| Método | Ruta | Uso |
|---|---|---|
| `GET` | `/health` | Estado y versión del servicio. |
| `GET` | `/menu` | Menú declarativo con Galería y Subir fotos. |
| `GET` | `/media` | Lista la biblioteca. |
| `POST` | `/media` | Importa una o varias fotos o vídeos. |
| `GET` | `/media/{code}` | Devuelve un elemento y su metadata. |
| `GET` | `/media/{code}/file` | Entrega el archivo procesado. |

`GET /media` acepta `type=image|video`, `month=YYYY-MM`, `search`,
`favorite=true`, `limit` (1–100) y `offset`.

`GET /media/{code}/file` acepta `variant=processed|original|thumbnail` y
`download=1`.

## Subir archivos

La petición usa `multipart/form-data`. Se admite `file` repetido o `files`
repetido, con un máximo de 50 archivos por solicitud. Los campos opcionales
`captured_at`, `latitude` y `longitude` se aplican a todo el lote. La fecha debe
usar `YYYY-MM-DD HH:MM:SS`; latitud y longitud deben enviarse juntas.

```bash
curl -X POST 'http://127.0.0.1:5000/api/v1/media' \
  -H 'Authorization: Bearer cambia-este-secreto' \
  -F 'file=@/ruta/foto-1.jpg' \
  -F 'file=@/ruta/foto-2.jpg' \
  -F 'captured_at=2026-08-22 14:05:06' \
  -F 'latitude=41.4033889' \
  -F 'longitude=2.1740278'
```

Una importación completa responde `201`; una parcialmente válida, `207`; y un
lote sin importaciones válidas, `400`. Cada elemento correcto incluye un código
estable como `FL-20260822-A1B2C3`, coordenadas decimales y DMS, y enlaces para
consultar o descargar sus variantes:

```json
{
  "code": "FL-20260822-A1B2C3",
  "name": "foto-1.jpg",
  "captured_at": "2026-08-22 14:05:06",
  "coordinates": {
    "latitude": 41.4033889,
    "longitude": 2.1740278,
    "dms": "41° 24' 12.2\" N, 2° 10' 26.5\" E"
  }
}
```

El endpoint `/menu` evita que un futuro cliente duplique la navegación de Foto
Logger: hoy declara únicamente `Galería` y `Subir fotos` junto con el método y
la ruta de cada acción.

