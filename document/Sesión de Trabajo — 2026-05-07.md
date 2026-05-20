---
title: Sesión de Trabajo — 2026-05-07
tags: [sesion, registro, foto_logger, ja-stats, sistema]
fecha: 2026-05-07
---

# Sesión de Trabajo — 2026-05-07

Registro consolidado de todo lo hecho en el terminal en las sesiones recientes de Claude Code (2026-05-05 al 2026-05-07).

---

## 1. foto_logger — Construcción de v0.1

**Proyecto:** [[foto_logger/00_overview|foto_logger]]  
**Estado al terminar:** Funcional. 21 tests pasando. Servidor corriendo en `http://127.0.0.1:5000`.

### Qué se construyó

App web local (Flask + SQLite + Pillow) para subir imágenes y estamparles la fecha y hora automáticamente en la esquina inferior derecha. Metodología TDD — primero el test, luego la implementación, luego revisión de calidad.

### Módulos desarrollados (en orden)

| Módulo | Descripción | Tests |
|---|---|---|
| `database.py` | CRUD SQLite — tabla `images` | 5 |
| `image_processor.py` | Inserción de timestamp con Pillow | 4 |
| `exporter.py` | Copia mensual de imágenes procesadas | 4 |
| `routes.py` + `main.py` | Servidor Flask, 5 rutas HTTP | 8 |

### Commits relevantes

- `094a6a2` — Scaffolding inicial
- `6baa8b2` — database.py (TDD)
- `74741cc` — image_processor.py (TDD)
- `d3a0be4` — exporter.py (TDD)
- `5314cba` — Flask app completa
- `ecfd649` — Fix final: limpieza de archivos huérfanos + límite 20 MB

**Detalle completo:** [[foto_logger/CHANGELOG|Changelog foto_logger]]

### Cómo arrancar

```bash
cd /home/jhonka17/proyectos/foto_logger
python app/main.py
```

---

## 2. JA Stats — Migración v1.4 (datos históricos de competencia)

**Proyecto:** [[vision general de Ja stass|JA Stats]]  
**Versión:** 1.4  
**Fecha:** 2026-05-06

### Qué se hizo

Carga de 49 registros históricos de resultados de competencia (2023–2025) desde una hoja de cálculo ODS. Se creó la tabla `competition_results` separada de `sessions` porque los datos competitivos tienen semántica distinta (sedes, DQ/NS, tiempo raw).

### Objetos de base de datos creados

- Tabla `competition_results` (migración v5)
- Vista `best_competition_times` — marcas personales y estadísticas por prueba
- 3 índices: `fecha`, `prueba`, `(fecha, prueba)`

### Datos cargados

| Métrica | Valor |
|---|---|
| Registros totales | 49 |
| Pruebas distintas | 12 |
| Rango temporal | 2023-12-03 → 2025-11-15 |
| Sedes | Armenia, Palmira, Ibague, Bucaramanga, Cali, Girardot |
| Finales válidas | 45 |
| Descalificaciones (DQ) | 2 |
| No salidas (NS) | 2 |

### Marcas personales al momento de la carga

| Prueba | Mejor marca | Sede | Fecha |
|---|---|---|---|
| 50 Libre | 32.21 s | Cali | 2025-08-18 |
| 100 Libre | 1:11.02 | Cali | 2025-08-18 |
| 100 Mariposa | 1:26.61 | Armenia | 2025-11-15 |
| 400 Libre | 5:26.34 | Ibague | 2025-06-22 |
| 800 Libre | 11:58.17 | Girardot | 2025-09-15 |
| 1500 Libre | 23:26.88 | Girardot | 2025-09-15 |

**Detalle completo:** [[JA Stats/Changelog v1.4 — 2026-05-06|Changelog JA Stats v1.4]]

---

## 3. Trabajo de sistema / terminal

Tareas de configuración y mantenimiento del sistema Fedora realizadas en el mismo período.

### LUKS — Keyfile para disco cifrado

```bash
sudo cryptsetup luksAddKey /dev/nvme0n1p3 /etc/luks-keyfile
```

Registro de keyfile LUKS en el slot del disco NVMe para permitir arranque automático sin contraseña manual.

### Instalación de Zoom

```bash
wget https://zoom.us/client/latest/zoom_x86_64.rpm
sudo dnf install ./zoom_x86_64.rpm
```

### Diagnóstico de red / DNS

Comandos ejecutados durante troubleshooting de conectividad:

```bash
nslookup google.com
dig google.com
sudo systemctl status systemd-resolved
sudo nmcli device show wlp1s0
nmcli device
```

### Sincronización de hora

```bash
sudo systemctl restart systemd-timesyncd
timedatectl status
```

### Script de creación de bóveda Obsidian

Se ejecutó un script Python (`~/crear_vault.py`) para generar automáticamente la estructura de directorios del vault actual en hermes.

---

## 4. Consultas / temas explorados

- **VPN para acceso remoto desde cualquier lugar del mundo:** Se exploró cómo configurar una VPN para acceder a la red local desde el exterior. Opciones evaluadas: WireGuard autoalojado, Tailscale, ZeroTier.

---

## Proyectos corriendo en este equipo

| Proyecto | Ruta | Comando |
|---|---|---|
| foto_logger | `/home/jhonka17/proyectos/foto_logger` | `python app/main.py` |
| ja-stats | `/home/jhonka17/Documentos/proyectos/ja-stats` | `npm start` |
