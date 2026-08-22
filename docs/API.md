# API local v1

Foto Logger expone una API HTTP versionada en `/api/v1`. Está pensada para
automatizaciones locales e integraciones como el adaptador de Telegram incluido.

## Inicio y seguridad

En la aplicación de escritorio, activa **Compartir → API y acceso desde red
local**. Foto Logger genera un token fuerte, muestra la URL y permite copiar una
prueba `curl`. El token también se puede consultar o regenerar en
**Configuración → Integraciones**.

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

Sin esa variable, el servidor de desarrollo no exige autenticación. La app
empaquetada siempre genera un token antes de compartir. El servidor local no
ofrece TLS: no debe exponerse a Internet.

## Endpoints

| Método | Ruta | Uso |
|---|---|---|
| `GET` | `/health` | Estado y versión del servicio. |
| `GET` | `/menu` | Menú declarativo con Galería y Subir fotos. |
| `GET` | `/capabilities` | Capacidades y límites para integraciones. |
| `GET` | `/media` | Lista la biblioteca. |
| `POST` | `/media` | Importa una o varias fotos o vídeos. |
| `GET` | `/media/{code}` | Devuelve un elemento y su metadata. |
| `PATCH` | `/media/{code}` | Corrige fecha, hora, dirección o coordenadas. |
| `GET` | `/media/{code}/file` | Entrega el archivo procesado. |
| `GET` | `/reports/monthly` | Genera y descarga un reporte mensual PDF. |

`GET /media` acepta `type=image|video`, `month=YYYY-MM`, `search`,
`favorite=true`, `limit` (1–100) y `offset`.

`GET /media/{code}/file` acepta `variant=processed|original|thumbnail` y
`download=1`.

`GET /reports/monthly` acepta `month=YYYY-MM` (el mes vigente por defecto) y
`per_page=1|2|4|6|9|12|16|20|25|30`. Responde `404` cuando no hay fotos
válidas para ese mes.

`PATCH /media/{code}` recibe JSON. Se puede enviar `captured_at` con formato
`YYYY-MM-DD HH:MM:SS`, `address`, `city`, `country`, `latitude` y `longitude`. Si cambia
la dirección, la ciudad o el país, Foto Logger geocodifica con Colombia como país
predeterminado y solo reemplaza las coordenadas si el resultado coincide con la región.
Enviar latitud y longitud como `null` elimina la ubicación. El original nunca se modifica.

## Subir archivos

La petición usa `multipart/form-data`. Se admite `file` repetido o `files`
repetido, con un máximo de 50 archivos por solicitud. Los campos opcionales
`captured_at`, `address`, `city`, `country`, `latitude` y `longitude` se aplican a todo el lote. La fecha debe
usar `YYYY-MM-DD HH:MM:SS`; latitud y longitud deben enviarse juntas. Una dirección
se geocodifica y tiene prioridad sobre las coordenadas enviadas.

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
  "address": null,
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

## Telegram

El ejemplo [`examples/telegram_bot.py`](../examples/telegram_bot.py) implementa
un bot por *long polling*, por lo que no hay que publicar Foto Logger en
Internet. El bot y Foto Logger deben ejecutarse en el mismo Mac. Consulta
[`TELEGRAM.md`](TELEGRAM.md) para configurarlo.
