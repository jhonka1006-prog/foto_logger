---
title: foto_logger — Visión General
tags: [proyecto, foto_logger]
version: v0.6
fecha_inicio: 2026-05-05
ultima_actualizacion: 2026-05-15
---

# foto_logger — Visión General

Aplicación web local para registrar fotos y videos con timestamp y coordenadas GPS quemadas en la imagen. Funciona en navegador desktop y desde el móvil en la red WiFi local.

---

## Estado

- **Versión actual:** v0.6 — 2026-05-15
- **Estado:** Funcional. Servidor en `http://127.0.0.1:5000` (y `/gallery` accesible desde la red local).
- **Tests:** 72/72 pytest
- **Listo para:** publicar en GitHub (README completo, .gitignore, docs)

---

## Flujo de uso (v0.6)

```mermaid
flowchart LR
    A[Capturar foto o video] --> B{Tipo de archivo}
    B -->|imagen JPG/PNG/<br/>WEBP/HEIC/<br/>TIFF/BMP| C[Pillow extrae<br/>EXIF + GPS]
    B -->|video MP4/MOV/<br/>M4V/WEBM| D[ffprobe extrae<br/>creation_time + ISO 6709]
    C --> E[Confirmar coordenadas]
    D --> E
    E --> F{Procesar}
    F -->|imagen| G[Pillow: rotación EXIF +<br/>quema timestamp + DMS<br/>guardar JPEG q92]
    F -->|video| H[ffmpeg drawtext en<br/>primer/último 1.5 s<br/>re-encode H.264 + faststart]
    G --> I[Galería local con<br/>filtros, lightbox,<br/>EXIF modal]
    H --> I
    I --> J[Exportar PDF mensual<br/>1·2·4·6·9·12·16·20·25·30<br/>fotos por página]
    I --> K[(Backup automático<br/>tras cada cambio)]
```

---

## Features clave por categoría

```mermaid
mindmap
  root((foto_logger v0.6))
    Captura
      Imagen JPG·PNG·WEBP·HEIC·TIFF·BMP
      Video MP4·MOV·M4V·WEBM
      Hasta 200 MB por archivo
      Cámara directa en móvil
    Procesamiento
      EXIF / metadata
      Timestamp + DMS quemados
      Rotación EXIF corregida
      Output normalizado: JPEG · MP4
    Visualización
      Galería responsive
      Lightbox con video player
      Modal EXIF completo
      Filtro por mes
      PWA-ready iconos manifest
    Exportación
      PDF mensual hoja carta
      10 layouts de densidad
      Export bruto por mes
    Persistencia
      SQLite con migración soft
      Backup automático
      Rotación 7 días
```

---

## Documentación

- [[01_setup]] — Instalación y arranque
- [[02_usage]] — Guía de uso completa
- [[03_architecture]] — Arquitectura técnica
- [[CHANGELOG]] — Historial de versiones

## Sesiones de trabajo

- [[Sesión de Trabajo — 2026-05-07]]
- [[Sesión de Trabajo — 2026-05-08]]
- [[Sesión de Trabajo — 2026-05-14]]
- [[Sesión de Trabajo — 2026-05-15]] — optimización móvil + video + backup + PDF dinámico

---

## Tech stack

```mermaid
graph LR
    classDef py fill:#3776ab,stroke:#000,color:#fff
    classDef ext fill:#c2552a,stroke:#000,color:#fff
    classDef front fill:#f4f1ea,stroke:#666,color:#222

    Flask["Flask 3+"]:::py
    Pillow["Pillow 11+"]:::py
    PillowHEIF["pillow-heif"]:::py
    Pytest["pytest 8+"]:::py
    SQLite["SQLite stdlib"]:::py
    FFmpeg["ffmpeg + ffprobe 7+"]:::ext
    Nominatim["Nominatim<br/>OpenStreetMap"]:::ext
    CSS["styles.css ~46 KB"]:::front
    JS["fl-nav.js ~1.7 KB"]:::front
    Fonts["IBM Plex + Source Serif"]:::front

    Flask --> Pillow & PillowHEIF & SQLite
    Flask --> FFmpeg
    Flask -.->|"opcional"| Nominatim
    Flask --> CSS & JS & Fonts
```

**Sin Node, sin bundler.** El frontend es CSS y JS plano servido por Flask.
