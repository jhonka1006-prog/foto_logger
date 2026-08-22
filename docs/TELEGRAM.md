# Telegram en Foto Logger

Foto Logger incluye un bot integrado que usa *long polling*. Solo establece
conexiones salientes hacia Telegram y levanta una API efímera en
`127.0.0.1`; no publica la fototeca ni abre puertos en el router.

## Configuración segura

1. Crea el bot con BotFather y conserva el token fuera de archivos, mensajes y
   capturas de pantalla.
2. Abre **Acceso a Llaveros** en macOS y crea dos elementos de contraseña con
   la cuenta `@maxuu87bot`:

   - servicio `Foto Logger Telegram Bot Token`: el token de BotFather como
     contraseña;
   - servicio `Foto Logger Telegram Allowed Chats`: uno o varios `chat_id`
     separados por comas como contraseña, por ejemplo `123456789,987654321`.

3. En Foto Logger abre **Preferencias → Integraciones**, activa **Telegram** y
   guarda. El bot se ejecuta solamente mientras Foto Logger está abierto.

La lista de chats es obligatoria y se aplica antes de procesar comandos o
archivos. El servicio no escribe tokens, URL autenticadas ni identificadores de
chat en el log. Si un token queda expuesto, revócalo en BotFather y reemplázalo
en el Llavero.

## Uso

El menú persistente ofrece:

- **Cargar fotos**: importa fotos, archivos RAW y vídeos admitidos;
- **Reporte del mes**: genera y envía el PDF del mes vigente;
- **Elegir otro mes**: muestra los ocho meses más recientes;
- **Últimos registros** y **Reglas y ayuda**.

Comandos: `/menu`, `/report`, `/report YYYY-MM`, `/recent` y `/rules`.

Para conservar el nombre, la extensión y los bytes originales de un RAW o de
una foto sin compresión adicional, envíalo como **archivo/documento**. También
se aceptan mensajes de tipo foto y vídeo. Foto Logger valida el formato y la
integridad antes de incorporarlo a la fototeca.

## Límites y recuperación

- Entrada: 20 MB por archivo desde el Bot API alojado de Telegram. Los tamaños
  declarados se comprueban antes de descargar y el flujo también corta una
  descarga que exceda el límite aunque falte `Content-Length`.
- Salida: los reportes de hasta 49 MB pueden enviarse por el bot. Si un reporte
  excede el límite, su copia permanece en Foto Logger y en el Escritorio.
- Los `HTTP 429` respetan `retry_after` con una espera máxima de 30 segundos.
  Las consultas e instrucciones idempotentes reintentan errores transitorios
  con *backoff* acotado.
- `sendMessage` y `sendDocument` no se reenvían después de un fallo de red
  ambiguo, porque Telegram podría haberlos procesado y el reintento crearía
  duplicados. Un `429` sí se puede reintentar porque Telegram rechazó la
  solicitud expresamente.
- Al cerrar Foto Logger, `SIGTERM` interrumpe el *polling*, apaga la API local y
  cierra su socket. Cada actualización avanza antes de ejecutar acciones para
  no repetir mensajes o importaciones si falla una operación posterior.

Ante un error, comprueba que el Mac tenga conexión, que ambos elementos existan
en el Llavero, que el `chat_id` esté autorizado y que Foto Logger siga abierto.
Los diagnósticos están en **Preferencias → Avanzado → Abrir logs** y omiten
secretos deliberadamente.

## Adaptador externo de referencia

[`examples/telegram_bot.py`](../examples/telegram_bot.py) es un ejemplo mínimo
para una API local iniciada manualmente. Requiere `requests` y estas variables:

```bash
TELEGRAM_BOT_TOKEN='token-de-botfather' \
TELEGRAM_ALLOWED_CHAT_IDS='123456789' \
FOTO_LOGGER_API_URL='http://127.0.0.1:5000/api/v1' \
FOTO_LOGGER_API_TOKEN='token-copiado-desde-la-app' \
python3 examples/telegram_bot.py
```

No expongas el puerto 5000 a Internet. Para alojar un bot en otro servidor se
necesitan HTTPS, autenticación adicional y una pasarela segura; la API local no
debe publicarse directamente.
