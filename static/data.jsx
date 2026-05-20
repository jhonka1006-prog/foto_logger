// Sample photos for the prototype.
// Real app would render this from Flask/Jinja with rows from SQLite.
// Each photo carries the metadata that the backend burns onto the JPG.

const PLACES = [
  { name: 'Roma Norte, CDMX',      lat: 19.4145, lng: -99.1650 },
  { name: 'Coyoacán, CDMX',        lat: 19.3467, lng: -99.1617 },
  { name: 'Polanco, CDMX',         lat: 19.4338, lng: -99.1929 },
  { name: 'Oaxaca Centro',         lat: 17.0732, lng: -96.7266 },
  { name: 'Hierve el Agua',        lat: 16.8650, lng: -96.2761 },
  { name: 'San Cristóbal, Chis.',  lat: 16.7370, lng: -92.6376 },
  { name: 'Sayulita, Nay.',        lat: 20.8722, lng: -105.4419 },
  { name: 'Guanajuato Capital',    lat: 21.0190, lng: -101.2574 },
  { name: 'Puerto Escondido',      lat: 15.8720, lng: -97.0767 },
  { name: 'Valle de Guadalupe',    lat: 32.0900, lng: -116.6056 },
  { name: 'Mérida Centro',         lat: 20.9674, lng: -89.5926 },
  { name: 'Holbox',                lat: 21.5260, lng: -87.3787 },
];

// Picsum is reliable and gives us realistic photographic variety.
// Seed locks the image so reloads stay consistent.
const seedImg = (seed, w = 1200, h = 900) =>
  `https://picsum.photos/seed/${seed}/${w}/${h}`;

function pad(n) { return String(n).padStart(2, '0'); }

function makePhoto(i, year, month, day, hour, min, placeIdx, seed) {
  const place = PLACES[placeIdx % PLACES.length];
  const ts = new Date(year, month - 1, day, hour, min);
  return {
    id: `IMG_${String(2400 + i).padStart(4, '0')}`,
    filename: `IMG_${String(2400 + i).padStart(4, '0')}.jpg`,
    src: seedImg(seed),
    thumb: seedImg(seed, 600, 450),
    timestamp: ts,
    place: place.name,
    lat: place.lat + (Math.random() - 0.5) * 0.01,
    lng: place.lng + (Math.random() - 0.5) * 0.01,
    sizeKB: 1800 + Math.floor(Math.random() * 4200),
    width: 4032, height: 3024,
    fmt: 'JPG',
    hasGps: Math.random() > 0.12,
  };
}

// 18 photos spanning May 2026 backwards
const SAMPLE_PHOTOS = [
  makePhoto(1,  2026, 5, 4,  18, 12, 0,  'fl-001'),
  makePhoto(2,  2026, 5, 4,  18, 24, 0,  'fl-002'),
  makePhoto(3,  2026, 5, 3,  10, 47, 1,  'fl-003'),
  makePhoto(4,  2026, 5, 3,  11, 2,  1,  'fl-004'),
  makePhoto(5,  2026, 5, 1,  17, 39, 2,  'fl-005'),
  makePhoto(6,  2026, 4, 28, 14, 18, 3,  'fl-006'),
  makePhoto(7,  2026, 4, 27, 16, 52, 4,  'fl-007'),
  makePhoto(8,  2026, 4, 27, 17, 8,  4,  'fl-008'),
  makePhoto(9,  2026, 4, 26, 9,  14, 5,  'fl-009'),
  makePhoto(10, 2026, 4, 22, 19, 31, 6,  'fl-010'),
  makePhoto(11, 2026, 4, 22, 20, 3,  6,  'fl-011'),
  makePhoto(12, 2026, 4, 18, 13, 47, 7,  'fl-012'),
  makePhoto(13, 2026, 4, 18, 14, 22, 7,  'fl-013'),
  makePhoto(14, 2026, 4, 12, 8,  30, 8,  'fl-014'),
  makePhoto(15, 2026, 3, 29, 17, 11, 9,  'fl-015'),
  makePhoto(16, 2026, 3, 22, 11, 4,  10, 'fl-016'),
  makePhoto(17, 2026, 3, 21, 15, 56, 10, 'fl-017'),
  makePhoto(18, 2026, 3, 14, 18, 47, 11, 'fl-018'),
];

// Group by YYYY-MM
function monthKey(d) { return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`; }
const MONTH_LABELS = {
  '2026-05': { es: 'mayo · 2026',    short: 'may'  },
  '2026-04': { es: 'abril · 2026',   short: 'abr'  },
  '2026-03': { es: 'marzo · 2026',   short: 'mar'  },
  '2026-02': { es: 'febrero · 2026', short: 'feb'  },
};
const MESES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
const MESES_SHORT = ['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];

function fmtTimestamp(d) {
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
function fmtCoords(lat, lng) {
  const ns = lat >= 0 ? 'N' : 'S';
  const ew = lng >= 0 ? 'E' : 'W';
  return `${Math.abs(lat).toFixed(4)}°${ns}  ${Math.abs(lng).toFixed(4)}°${ew}`;
}
function fmtSize(kb) {
  return kb >= 1024 ? `${(kb/1024).toFixed(1)} MB` : `${kb} KB`;
}

Object.assign(window, {
  SAMPLE_PHOTOS, PLACES, MONTH_LABELS, MESES, MESES_SHORT,
  monthKey, fmtTimestamp, fmtCoords, fmtSize, pad, seedImg,
});
