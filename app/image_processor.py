import logging
import os
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

logger = logging.getLogger(__name__)

_FONT_CANDIDATES = [
    # Fedora 38+
    "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf",
    "/usr/share/fonts/google-noto-sans-fonts/NotoSans-Bold.ttf",
    "/usr/share/fonts/google-noto-vf/NotoSans-VF.ttf",
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
    # Debian / Ubuntu
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    # macOS
    "/System/Library/Fonts/Helvetica.ttc",
]


def decimal_to_dms(lat: float, lon: float) -> str:
    """Convierte decimales a DMS legible sin componentes negativos."""

    def _split(value: float) -> tuple[int, int, float]:
        d = int(abs(value))
        m_f = (abs(value) - d) * 60
        m = int(m_f)
        s = round((m_f - m) * 60, 1)
        if s >= 60:
            s = 0.0
            m += 1
        if m == 60:
            m = 0
            d += 1
        return d, m, s

    lat_d, lat_m, lat_s = _split(lat)
    lon_d, lon_m, lon_s = _split(lon)
    lat_dir = "N" if lat >= 0 else "S"
    lon_dir = "E" if lon >= 0 else "O"
    return (
        f"{lat_d}° {lat_m:02d}' {lat_s:04.1f}\" {lat_dir}, "
        f"{lon_d}° {lon_m:02d}' {lon_s:04.1f}\" {lon_dir}"
    )


def _get_font(size):
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    logger.warning(
        "No se encontró ninguna fuente TrueType en el sistema; "
        "se usa la fuente bitmap por defecto (saldrá pixelada)."
    )
    return ImageFont.load_default(size=size)


def _draw_label(draw, text, anchor_xy, font, *, anchor, pad_x, pad_y):
    """Dibuja un texto blanco sobre fondo negro semitransparente.

    anchor_xy es la esquina del texto indicada por `anchor` (anchor de PIL,
    p.ej. "ld" = left-descender = esquina inferior izquierda del texto).
    El fondo se calcula con el bbox real para incluir ascenders y descenders.
    """
    x, y = anchor_xy
    bbox = draw.textbbox((x, y), text, font=font, anchor=anchor)
    draw.rectangle(
        [bbox[0] - pad_x, bbox[1] - pad_y, bbox[2] + pad_x, bbox[3] + pad_y],
        fill=(0, 0, 0, 180),
    )
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 255), anchor=anchor)


def add_timestamp(
    input_path: str | Path,
    output_path: str | Path,
    timestamp: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    *,
    quality: int = 92,
    position: str = "bottom",
    scale: float = 1.0,
    photo_code: str | None = None,
) -> str:
    if timestamp is None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    img = ImageOps.exif_transpose(Image.open(input_path)).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Fuente proporcional al menor lado (≈3 % del lado corto, mínimo 22 px)
    short_side = min(img.width, img.height)
    font_size = max(22, round((short_side // 32) * max(0.5, min(float(scale), 2.0))))
    font = _get_font(font_size)

    # Padding interior y márgenes proporcionales a la fuente
    pad_x = max(8, font_size // 4)
    pad_y = max(6, font_size // 5)
    margin = max(12, font_size // 2)

    coords_text = None
    if latitude is not None and longitude is not None:
        coords_text = decimal_to_dms(latitude, longitude)

    # Código estable: siempre arriba a la izquierda.
    if photo_code:
        _draw_label(
            draw,
            photo_code,
            (margin, margin + font_size + pad_y),
            font,
            anchor="ld",
            pad_x=pad_x,
            pad_y=pad_y,
        )

    # Comprobar si timestamp y coordenadas caben en una sola línea inferior.
    one_line = True
    if coords_text:
        bb_c = draw.textbbox((0, 0), coords_text, font=font)
        bb_t = draw.textbbox((0, 0), timestamp, font=font)
        coords_w = bb_c[2] - bb_c[0] + 2 * pad_x
        ts_w = bb_t[2] - bb_t[0] + 2 * pad_x
        if coords_w + ts_w + margin > img.width:
            one_line = False

    ts_y = margin + font_size + pad_y if position == "top" else img.height - margin
    timestamp_x = img.width - margin if position == "top" or not coords_text else margin
    timestamp_anchor = "rd" if position == "top" or not coords_text else "ld"
    if coords_text and not one_line and position != "top":
        line_h = (font.getbbox("Hg")[3] - font.getbbox("Hg")[1]) + 2 * pad_y
        ts_y -= line_h + max(6, pad_y // 2)
    _draw_label(
        draw,
        timestamp,
        (timestamp_x, ts_y),
        font,
        anchor=timestamp_anchor,
        pad_x=pad_x,
        pad_y=pad_y,
    )

    if coords_text:
        coords_y = img.height - margin
        _draw_label(
            draw,
            coords_text,
            (img.width - margin, coords_y),
            font,
            anchor="rd",
            pad_x=pad_x,
            pad_y=pad_y,
        )

    result = Image.alpha_composite(img, overlay).convert("RGB")
    result.save(str(output_path), format="JPEG", quality=max(70, min(int(quality), 100)))
    logger.info("Processed: %s → %s", input_path, output_path)
    return timestamp
