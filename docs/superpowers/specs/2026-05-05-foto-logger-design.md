# foto_logger v0.1 — Design Spec

**Fecha:** 2026-05-05  
**Versión:** v0.1  
**Estado:** Aprobado para implementación

---

## 1. Objetivo

Aplicación web local (localhost:5000) para subir imágenes, insertar timestamp automático en la esquina inferior derecha, guardar la versión procesada, registrar metadatos en SQLite y exportar por mes.

---

## 2. Stack tecnológico

| Componente         | Tecnología          | Notas                        |
|--------------------|---------------------|------------------------------|
| Backend            | Python 3.14         | Ya instalado                 |
| Framework web      | Flask               | Requiere instalación         |
| Base de datos      | SQLite              | stdlib de Python, sin extra  |
| Procesamiento img  | Pillow 11.3.0       | Ya instalado                 |
| Frontend           | HTML + CSS mínimo   | Sin frameworks JS            |

---

## 3. Estructura de directorios

```
/home/jhonka17/Documentos/Proyectos/foto_logger/
│
├── app/
│   ├── main.py              # punto de entrada, config Flask
│   ├── routes.py            # rutas HTTP
│   ├── image_processor.py   # lógica Pillow
│   ├── database.py          # CRUD SQLite
│   └── exporter.py          # agrupación y copia mensual
│
├── templates/
│   ├── index.html
│   ├── upload.html
│   └── gallery.html
│
├── static/
│   └── styles.css
│
├── data/
│   ├── images_original/
│   ├── images_processed/
│   ├── exports/
│   └── database.db
│
├── docs/
│   ├── obsidian/
│   └── superpowers/specs/
│
├── requirements.txt
├── README.md
└── CHANGELOG.md
```

---

## 4. Rutas HTTP

| Método | Ruta               | Descripción                              |
|--------|--------------------|------------------------------------------|
| GET    | `/`                | Página principal con botón de subida     |
| GET    | `/upload`          | Formulario de subida                     |
| POST   | `/upload`          | Procesa la imagen subida                 |
| GET    | `/gallery`         | Galería de imágenes procesadas           |
| GET    | `/export/<YYYY-MM>`| Exporta imágenes del mes especificado    |

---

## 5. Flujo de procesamiento de imagen

```
POST /upload
  1. Recibir archivo (form-data)
  2. Validar extensión: jpg, jpeg, png, webp
  3. Generar nombre único: timestamp_uuid4[:8].ext
  4. Guardar original en data/images_original/
  5. Abrir con Pillow
  6. Calcular posición: esquina inferior derecha (padding 10px)
  7. Dibujar rectángulo semitransparente de fondo (RGBA overlay)
  8. Dibujar texto: "YYYY-MM-DD HH:MM:SS" en blanco
  9. Guardar procesada en data/images_processed/
  10. Registrar en SQLite
  11. Redirigir a /gallery
```

---

## 6. Esquema de base de datos

```sql
CREATE TABLE IF NOT EXISTS images (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    filename      TEXT NOT NULL,
    original_path TEXT NOT NULL,
    processed_path TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    processed_at  TEXT NOT NULL
);
```

- `created_at`: timestamp del momento de subida (ISO 8601)
- `processed_at`: timestamp que se inscribe en la imagen (mismo valor)
- `filename`: nombre base del archivo (sin ruta)

---

## 7. Galería

- Consulta `SELECT * FROM images ORDER BY created_at DESC`
- Muestra imagen procesada con su nombre y fecha
- Flask sirve las imágenes vía ruta dedicada: `GET /images/<filename>` usando `send_from_directory` (ya que `data/` está fuera de `static/`)

---

## 8. Exportación mensual

- Ruta: `/export/YYYY-MM`
- Valida formato del parámetro
- Consulta imágenes cuyo `created_at` empiece con `YYYY-MM`
- Crea directorio `data/exports/YYYY-MM/`
- Copia las imágenes procesadas a ese directorio
- Responde con JSON: `{"exported": N, "path": "data/exports/YYYY-MM/"}`

---

## 9. Manejo de errores

| Caso                          | Comportamiento                                     |
|-------------------------------|----------------------------------------------------|
| Formato de archivo inválido   | Flash message + redirigir a /upload                |
| Archivo vacío                 | Flash message + redirigir a /upload                |
| Error de Pillow al procesar   | Log en consola + flash message de error            |
| Error de base de datos        | Log en consola + flash message de error            |
| Mes sin imágenes en export    | JSON `{"exported": 0, "message": "No hay imágenes"}` |

---

## 10. Restricciones confirmadas

- Sin React, Vue, Angular
- Sin servicios en la nube
- Sin Docker
- Sin JavaScript complejo (solo HTML forms)
- Ejecutar con: `python app/main.py` desde la raíz del proyecto
- Todo corre en `http://127.0.0.1:5000`

---

## 11. Dependencias (requirements.txt)

```
flask>=3.0.0
pillow>=11.0.0
```

---

## 12. Documentación Obsidian

Archivos a crear en `docs/obsidian/`:

| Archivo          | Contenido                        |
|------------------|----------------------------------|
| 00_overview.md   | Descripción general del proyecto |
| 01_setup.md      | Instalación y arranque           |
| 02_usage.md      | Cómo usar la aplicación          |
| 03_architecture.md | Arquitectura y módulos          |
| CHANGELOG.md     | Historial de versiones           |
