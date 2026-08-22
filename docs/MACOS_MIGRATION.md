# Migración desde Foto Logger web a la app de macOS

## Qué cambia

La versión web histórica almacenaba normalmente los datos junto al repositorio:

```text
data/
├── database.db
├── images_original/
├── images_processed/
├── exports/
└── backups/
```

La app de macOS usa ubicaciones propias del usuario:

```text
~/Library/Application Support/Foto Logger/
├── database/foto_logger.db
├── originals/
├── processed/
├── thumbnails/
├── exports/
├── backups/
└── config/settings.json

~/Library/Logs/Foto Logger/
```

La migración no convierte ni borra los medios originales. Copia datos, verifica
la copia y ajusta en la base copiada las rutas antiguas.

## Antes de empezar

1. Cierra cualquier proceso Flask anterior y no importes archivos mientras se
   realiza la migración.
2. Comprueba que la biblioteca antigua abre y que su `data/database.db` existe.
3. Haz una copia externa del directorio `data/` si el contenido es importante.
4. Comprueba que el volumen de inicio tiene espacio para conservar tanto el
   origen como la copia nueva.
5. No muevas ni elimines `data/` hasta haber verificado la nueva biblioteca.

El requisito de espacio es deliberado: la migración es *copy-only* y conserva la
instalación anterior como vía de recuperación.

## Migración asistida en el primer arranque

Al arrancar, Foto Logger solo ofrece migrar cuando la base nueva todavía no
existe. Busca el layout antiguo en estos candidatos:

- `data/` en la raíz del proyecto desde el que se ejecuta;
- `data/` en el directorio de trabajo;
- `~/foto_logger/data/`.

Si detecta `database.db`, `images_original/` o `images_processed/`, presenta la
ruta encontrada y pide confirmación. Al aceptar:

1. crea las carpetas de Application Support;
2. copia a un área temporal bajo la raíz nueva;
3. compara SHA-256 de cada archivo temporal con su origen;
4. copia originales, procesados, exportaciones y backups;
5. valida `database.db` mediante `PRAGMA integrity_check`;
6. copia la base como `database/foto_logger.db`;
7. reescribe `original_path`, `processed_path` y, cuando existe,
   `thumbnail_path` para que no apunten al árbol antiguo;
8. elimina únicamente el área temporal.

El directorio de origen no se modifica.

## Colisiones e idempotencia

Si un archivo ya existe en el destino:

- con el mismo SHA-256 se reutiliza sin volver a copiarlo;
- con contenido diferente se conserva con sufijo `-migrated`;
- las colisiones adicionales usan `-migrated-2`, `-migrated-3`, etc.

Si ya existe la base de destino, el migrador no la sustituye. Esta protección
evita que una segunda ejecución sobrescriba una biblioteca que ya esté en uso.

La reescritura de rutas ocurre únicamente al copiar una base nueva. Cuando una
ruta antigua no pertenece a las carpetas conocidas, se conserva el nombre del
archivo y se dirige a la carpeta de destino correspondiente; revisa esos casos
manualmente después de migrar.

## Migración manual y diagnóstico

El flujo soportado es el diálogo del primer arranque. Para comprobar la nueva
instalación sin abrir la UI:

```bash
source .venv/bin/activate
python run_desktop.py --diagnose
```

La salida JSON debe mostrar:

- `database_ok: true`;
- `write_paths_outside_bundle: true`;
- `data_root` apuntando a `~/Library/Application Support/Foto Logger`;
- FFmpeg y ffprobe disponibles para una distribución con vídeo.

Las variables siguientes están destinadas a entornos aislados de prueba, no a
mover una biblioteca en producción sin planificación:

```bash
FOTO_LOGGER_DATA_DIR=/ruta/alternativa \
FOTO_LOGGER_LOG_DIR=/ruta/alternativa/logs \
python run_desktop.py --diagnose
```

`FOTO_LOGGER_SKIP_MIGRATION=1` deshabilita el diálogo automático. Úsala en tests,
verificación del bundle o si ya gestionaste la copia por otra vía.

## Verificación después de migrar

Antes de retirar el layout anterior:

1. Abre Foto Logger y compara el número de registros visible con la biblioteca
   antigua.
2. Previsualiza una muestra de fotos y vídeos, incluidos archivos antiguos y
   recientes.
3. Confirma que fecha, coordenadas y metadata se muestran correctamente.
4. Exporta una foto, un vídeo y un PDF mensual de prueba.
5. En **Configuración → Datos**, confirma la ruta y el espacio ocupado.
6. Crea un backup manual y comprueba que aparece en **Backups**.
7. Ejecuta `python run_desktop.py --diagnose` y confirma la integridad SQLite.
8. Revisa `~/Library/Logs/Foto Logger/` en busca de errores de migración o E/S.

Conserva la carpeta antigua durante el periodo que consideres necesario. No es
necesaria para que la app nueva funcione una vez que todas las rutas de la base
han sido actualizadas.

## Backups y restauración

Los snapshots nuevos viven en `Application Support/Foto Logger/backups`. El
servicio de escritorio incluye la base, originales, procesados y miniaturas. La
retención predeterminada es de siete snapshots y puede cambiarse en
Configuración.

La restauración desde la interfaz:

1. rechaza rutas fuera de la carpeta de backups;
2. valida la base del snapshot con `PRAGMA integrity_check`;
3. crea primero un backup de seguridad del estado actual;
4. repone la base y las carpetas presentes en el snapshot.

Cada carpeta presente en el snapshot sustituye el árbol actual completo mediante
un renombrado local; una categoría ausente en snapshots antiguos se conserva.
Si necesitas volver completamente a `data/`, cierra la app y restaura la copia
externa que preparaste antes de migrar; no borres la biblioteca nueva hasta
comprobar que el rollback abre correctamente.

## Compatibilidad con la interfaz web

Las rutas Flask no se eliminaron. Con el entorno de desarrollo activo puedes
ejecutar:

```bash
python -m app.main
```

El servidor usa por defecto las mismas rutas nuevas de `AppPaths`, por lo que la
interfaz web y la de escritorio pueden ver la misma biblioteca. Evita realizar
operaciones simultáneas desde ambas interfaces durante una migración o una
restauración.

La opción **Compartir → Acceso desde red local** inicia esa compatibilidad de
forma temporal en `0.0.0.0:5000`. No tiene autenticación ni TLS: úsala solo en una
red privada y detén el acceso al terminar.

## Límites conocidos

- El detector automático solo considera los candidatos indicados arriba.
- La migración asistida no se ofrece si `database/foto_logger.db` ya existe.
- Los archivos corruptos o una base que no pase `integrity_check` detienen la
  migración; el origen sigue intacto.
- Una base antigua debe contener una tabla `images` compatible para poder
  reescribir sus rutas.
- La firma y notarización del ejecutable no cambian ni migran datos; dependen de
  credenciales Apple externas y deben validarse como una etapa independiente.
