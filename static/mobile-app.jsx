// Mobile-only foto_logger prototype.
// Five screens, navigable via bottom tab bar + flow transitions:
//   - gallery   : daily timeline
//   - camera    : viewfinder mock with live HUD
//   - review    : just-captured photo, place editable
//   - detail    : fullscreen photo with bottom sheet
//   - month     : PDF export hub with calendar

const TWEAK_DEFAULTS_M = /*EDITMODE-BEGIN*/{
  "typography": "mixed",
  "darkMode": false
}/*EDITMODE-END*/;

function MobileApp() {
  const [t, setTweak] = useTweaks(TWEAK_DEFAULTS_M);
  const theme = t.darkMode ? 'dark' : 'light';
  React.useEffect(() => { document.documentElement.dataset.theme = theme; }, [theme]);
  React.useEffect(() => { document.documentElement.dataset.typo = t.typography; }, [t.typography]);

  const [route, setRoute] = React.useState('gallery');
  const [photos, setPhotos] = React.useState(() =>
    [...SAMPLE_PHOTOS].sort((a,b) => b.timestamp - a.timestamp));
  const [activePhoto, setActivePhoto] = React.useState(null);
  const [captured, setCaptured] = React.useState(null);
  const [flash, setFlash] = React.useState(false);
  const [now, setNow] = React.useState(new Date());

  React.useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  const go = (r) => { setRoute(r); setMenuOpen(false); };
  const [menuOpen, setMenuOpen] = React.useState(false);

  const onShoot = () => {
    setFlash(true);
    setTimeout(() => setFlash(false), 420);
    const seed = `cam-${Date.now()}`;
    setCaptured({
      id: `IMG_${String(2700 + photos.length).padStart(4, '0')}`,
      filename: `IMG_${String(2700 + photos.length).padStart(4, '0')}.jpg`,
      src: `https://picsum.photos/seed/${seed}/900/1200`,
      thumb: `https://picsum.photos/seed/${seed}/600/600`,
      timestamp: new Date(),
      lat: 19.41452 + (Math.random() - 0.5) * 0.001,
      lng: -99.16504 + (Math.random() - 0.5) * 0.001,
      place: 'Roma Norte, CDMX',
      sizeKB: 2400, width: 4032, height: 3024, fmt: 'JPG', hasGps: true,
    });
    setTimeout(() => go('review'), 380);
  };

  const onSaveCaptured = (place) => {
    const newPhoto = { ...captured, place };
    setPhotos((arr) => [newPhoto, ...arr]);
    setCaptured(null);
    go('gallery');
  };

  const openDetail = (photo) => {
    setActivePhoto(photo);
    go('detail');
  };
  const stepDetail = (delta) => {
    if (!activePhoto) return;
    const i = photos.findIndex((p) => p.id === activePhoto.id);
    setActivePhoto(photos[(i + delta + photos.length) % photos.length]);
  };

  return (
    <div className="m-stage" data-screen-label={`Móvil · ${route}`}>
      <div className="m-stage-head">
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
          <span className="brand-mark" aria-hidden="true"
                style={{ width: 10, height: 10, borderRadius: 2,
                         background: 'var(--accent)',
                         boxShadow: 'inset 0 0 0 2px var(--paper-deep), 0 0 0 1px var(--accent)' }} />
          foto_logger · móvil
        </span>
        <span>vista /mobile · {now.toLocaleString('es-MX', { hour12: false })}</span>
      </div>

      <div className="m-viewport" data-dark={theme === 'dark'}>
        <div className="m-browser-bar">
          <span className="m-browser-dot" />
          <span className="m-browser-url">foto-logger.local/mobile</span>
          <span className="m-browser-dot" />
        </div>
        <div className="mob">
          {flash && <div className="mob-flash" />}
          {route === 'gallery' &&
            <GalleryScreen photos={photos} onOpen={openDetail} go={go} />}
          {route === 'camera' &&
            <CameraScreen now={now} onShoot={onShoot} go={go} />}
          {route === 'review' &&
            <ReviewScreen photo={captured} onSave={onSaveCaptured} onDiscard={() => { setCaptured(null); go('camera'); }} />}
          {route === 'detail' &&
            <DetailScreen photo={activePhoto} go={go}
                          onPrev={() => stepDetail(-1)} onNext={() => stepDetail(1)} />}
          {route === 'month' &&
            <MonthScreen photos={photos} go={go} />}

          {/* Hamburger trigger + drawer — hidden during full-bleed flows */}
          {!['camera', 'review', 'detail'].includes(route) && (
            <>
              <button className="mob-burger"
                      aria-label="Menú"
                      aria-expanded={menuOpen}
                      onClick={() => setMenuOpen((v) => !v)}>
                <span className={`mob-burger-icon ${menuOpen ? 'is-open' : ''}`}>
                  <i></i><i></i><i></i>
                </span>
              </button>
              {menuOpen && (
                <div className="mob-drawer-backdrop" onClick={() => setMenuOpen(false)} />
              )}
              <aside className={`mob-drawer ${menuOpen ? 'is-open' : ''}`}
                     aria-hidden={!menuOpen}>
                <div className="mob-drawer-head">
                  <div>
                    <div className="mob-drawer-eyebrow">foto_logger</div>
                    <div className="mob-drawer-title">Menú</div>
                  </div>
                  <button className="mob-top-icon" aria-label="Cerrar"
                          onClick={() => setMenuOpen(false)}>
                    <Icons.Close size={16} />
                  </button>
                </div>

                <nav className="mob-drawer-nav">
                  <button className="mob-drawer-item"
                          aria-current={route === 'gallery'}
                          onClick={() => go('gallery')}>
                    <span className="mob-drawer-icon"><Icons.Grid size={18} /></span>
                    <span className="mob-drawer-label">
                      <span className="ttl">Galería</span>
                      <span className="sub">{photos.length} fotos registradas</span>
                    </span>
                    <Icons.ChevR size={16} />
                  </button>

                  <button className="mob-drawer-item primary"
                          onClick={() => go('camera')}>
                    <span className="mob-drawer-icon primary"><Icons.Camera size={18} /></span>
                    <span className="mob-drawer-label">
                      <span className="ttl">Capturar foto</span>
                      <span className="sub">timestamp + GPS automático</span>
                    </span>
                    <Icons.ChevR size={16} />
                  </button>

                  <button className="mob-drawer-item"
                          aria-current={route === 'month'}
                          onClick={() => go('month')}>
                    <span className="mob-drawer-icon"><Icons.Calendar size={18} /></span>
                    <span className="mob-drawer-label">
                      <span className="ttl">Exportar PDF</span>
                      <span className="sub">por mes · 6 fotos por hoja</span>
                    </span>
                    <Icons.ChevR size={16} />
                  </button>
                </nav>

                <div className="mob-drawer-foot">
                  <button className="mob-drawer-mini"
                          onClick={() => setTweak('darkMode', !t.darkMode)}>
                    {t.darkMode ? <Icons.Sun size={14} /> : <Icons.Moon size={14} />}
                    {t.darkMode ? 'Modo claro' : 'Modo oscuro'}
                  </button>
                  <span className="mob-drawer-build">v2.4 · local</span>
                </div>
              </aside>
            </>
          )}
        </div>
      </div>

      <div className="m-stage-foot">
        Vista web móvil de foto_logger · página servida por Flask en /mobile.
        Diseño responsive — aquí mostrado a 420px de ancho.
      </div>

      <TweaksPanel title="Tweaks">
        <TweakSection label="Tipografía">
          <TweakRadio label="Familia" value={t.typography}
                      options={[
                        { value: 'mixed', label: 'Mezcla' },
                        { value: 'serif', label: 'Serif' },
                        { value: 'sans',  label: 'Sans' },
                        { value: 'mono',  label: 'Mono' },
                      ]}
                      onChange={(v) => setTweak('typography', v)} />
        </TweakSection>
        <TweakSection label="Tema">
          <TweakToggle label="Modo oscuro" value={t.darkMode}
                       onChange={(v) => setTweak('darkMode', v)} />
        </TweakSection>
      </TweaksPanel>
    </div>
  );
}

// ────────────────────────────────────────────────────────────────
// GALLERY: timeline by day
// ────────────────────────────────────────────────────────────────
function GalleryScreen({ photos, onOpen, go }) {
  const byDay = React.useMemo(() => {
    const map = {};
    photos.forEach((p) => {
      const k = `${p.timestamp.getFullYear()}-${pad(p.timestamp.getMonth()+1)}-${pad(p.timestamp.getDate())}`;
      (map[k] = map[k] || []).push(p);
    });
    return map;
  }, [photos]);
  const days = Object.keys(byDay).sort().reverse();

  return (
    <>
      <div className="mob-pad-top" />
      <header className="mob-top">
        <div style={{ flex: 1 }}>
          <div className="mob-top-sub">galería</div>
          <div className="mob-top-title">Tus registros</div>
        </div>
        <button className="mob-top-icon" aria-label="Buscar"><Icons.Search size={16} /></button>
        <button className="mob-top-icon" aria-label="Filtrar"><Icons.Filter size={16} /></button>
      </header>

      <div className="mob-body">
        <div className="mob-ptr">desliza para refrescar ↓</div>

        {days.map((day, di) => {
          const list = byDay[day];
          const d = list[0].timestamp;
          const num = d.getDate();
          const monthLbl = MESES[d.getMonth()];
          const dow = ['lun','mar','mié','jue','vie','sáb','dom'][(d.getDay()+6)%7];
          return (
            <section key={day}>
              <div className="mob-day">
                <div>
                  <span className="mob-day-num">{num}<em>{monthLbl}</em></span>
                </div>
                <span className="mob-day-meta">{dow} · {list.length} fotos</span>
              </div>
              <div className="mob-grid">
                {list.map((p, i) => (
                  <div key={p.id}
                       className={`frame ${list.length === 1 || (i === 0 && list.length % 2 === 1) ? 'wide' : ''}`}
                       role="button" tabIndex={0}
                       onClick={() => onOpen(p)}>
                    <img src={p.thumb} alt="" loading="lazy" />
                    <div className="frame-overlay" />
                    <div className="stamp">
                      <div className="stamp-meta">
                        <span>{pad(p.timestamp.getHours())}:{pad(p.timestamp.getMinutes())}</span>
                        <span>{p.place}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          );
        })}
      </div>
    </>
  );
}

// ────────────────────────────────────────────────────────────────
// CAMERA: viewfinder with HUD (the stamp, but live)
// ────────────────────────────────────────────────────────────────
function CameraScreen({ now, onShoot, go }) {
  const [flashOn, setFlashOn] = React.useState(false);
  const ts = `${now.getFullYear()}-${pad(now.getMonth()+1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
  return (
    <div className="mob-cam">
      <div className="mob-cam-feed" />
      <div className="mob-cam-grid" />

      <span className="mob-cam-corner tl" />
      <span className="mob-cam-corner tr" />
      <span className="mob-cam-corner bl" />
      <span className="mob-cam-corner br" />

      <div className="mob-cam-pill">
        <span className="live"></span>
        GPS ACTIVO · ±8 m
      </div>

      <div className="mob-cam-counter">EV 0.0 · ƒ1.8</div>

      <div className="mob-cam-hud">
        <div className="l">
          <span>{ts}</span>
          <span className="accent">Roma Norte, CDMX</span>
        </div>
        <div className="r">
          <span>19.4145°N  99.1650°W</span>
          <span style={{ opacity: 0.7 }}>±8 m</span>
        </div>
      </div>

      <div className="mob-cam-bar">
        <div className="mob-cam-side">
          <button className="mob-cam-iconbtn" aria-label="Cerrar" onClick={() => go('gallery')}>
            <Icons.Close size={18} />
          </button>
          <button className="mob-cam-iconbtn" aria-label="Flash" onClick={() => setFlashOn(!flashOn)}
                  style={flashOn ? { background: 'oklch(0.85 0.13 80)', color: '#1a1207' } : null}>
            <Icons.Flash size={18} />
          </button>
        </div>
        <button className="mob-cam-shutter" onClick={onShoot} aria-label="Disparar" />
        <div className="mob-cam-side" style={{ justifyContent: 'flex-end' }}>
          <button className="mob-cam-iconbtn" aria-label="Galería" onClick={() => go('gallery')}>
            <Icons.ImageStack size={18} />
          </button>
          <button className="mob-cam-iconbtn" aria-label="Refrescar GPS">
            <Icons.Refresh size={18} />
          </button>
        </div>
      </div>
    </div>
  );
}

// ────────────────────────────────────────────────────────────────
// REVIEW: confirm captured photo
// ────────────────────────────────────────────────────────────────
function ReviewScreen({ photo, onSave, onDiscard }) {
  const [place, setPlace] = React.useState(photo?.place || '');
  if (!photo) return null;
  return (
    <div className="mob-review">
      <div className="mob-pad-top" />
      <header className="mob-top" style={{ position: 'static' }}>
        <button className="mob-top-icon" aria-label="Volver" onClick={onDiscard}>
          <Icons.ChevL size={16} />
        </button>
        <div style={{ flex: 1 }}>
          <div className="mob-top-sub">recién capturada</div>
          <div className="mob-top-title">Revisar</div>
        </div>
        <span className="mob-top-sub" style={{ paddingRight: 8 }}>{photo.id}</span>
      </header>

      <form action="/mobile/confirm" method="post"
            onSubmit={(e) => { e.preventDefault(); onSave(place); }}
            style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
        <input type="hidden" name="lat" value={photo.lat} />
        <input type="hidden" name="lng" value={photo.lng} />
        <input type="hidden" name="place" value={place} />
        <input type="hidden" name="useGps" value="on" />

        <div className="mob-body" style={{ paddingBottom: 16 }}>
          <div className="mob-review-photo">
            <img src={photo.src} alt="" />
            <div className="frame-overlay" style={{ opacity: 1 }} />
            <div className="stamp">
              <div className="stamp-meta">
                <span>{fmtTimestamp(photo.timestamp)}</span>
                <span className="accent">{place || 'sin nota'}</span>
              </div>
              <div className="stamp-r">
                <span>{photo.lat.toFixed(4)}°N</span>
                <span>{Math.abs(photo.lng).toFixed(4)}°W</span>
              </div>
            </div>
          </div>

          <div className="mob-section">
            <h3>Marca quemada</h3>
            <div className="mob-row">
              <div className="mob-card">
                <span className="lbl">Captura</span>
                <span className="val">{pad(photo.timestamp.getHours())}:{pad(photo.timestamp.getMinutes())}</span>
                <span className="lbl" style={{ marginTop: -4 }}>
                  {photo.timestamp.toLocaleDateString('es-MX', { day: 'numeric', month: 'short', year: 'numeric' }).toLowerCase()}
                </span>
              </div>
              <div className="mob-card live">
                <span className="lbl">GPS · ±8 m</span>
                <span className="val">{photo.lat.toFixed(4)}°N</span>
                <span className="val">{Math.abs(photo.lng).toFixed(4)}°W</span>
              </div>
            </div>
          </div>

          <div className="mob-section">
            <h3>Lugar</h3>
            <input className="input" value={place}
                   onChange={(e) => setPlace(e.target.value)}
                   placeholder="Ej: Roma Norte, CDMX" />
          </div>
        </div>

        <div className="mob-actions">
          <button type="button" className="mob-btn mob-btn--ghost" onClick={onDiscard}>
            <Icons.Trash size={16} /> Descartar
          </button>
          <button type="submit" className="mob-btn mob-btn--primary">
            <Icons.Check size={16} /> Guardar
          </button>
        </div>
      </form>
    </div>
  );
}

// ────────────────────────────────────────────────────────────────
// DETAIL: fullscreen photo + bottom sheet
// ────────────────────────────────────────────────────────────────
function DetailScreen({ photo, go, onPrev, onNext }) {
  const [pos, setPos] = React.useState({ x: 0 });
  if (!photo) return null;
  return (
    <div className="mob-detail">
      <div className="mob-detail-toolbar">
        <button onClick={() => go('gallery')} aria-label="Cerrar">
          <Icons.Close size={18} />
        </button>
        <span className="mob-detail-pager">
          {photo.id}
        </span>
        <button onClick={() => alert('Compartir')}>
          <Icons.Download size={18} />
        </button>
      </div>

      <div className="mob-detail-img">
        <img src={photo.src} alt="" />
      </div>

      <div className="mob-detail-sheet">
        <div className="mob-detail-id" style={{ marginTop: 8 }}>
          {fmtTimestamp(photo.timestamp)}
        </div>
        <div className="mob-detail-title">{photo.place}</div>

        <div className="mob-detail-meta">
          <div className="mob-card">
            <span className="lbl">Coordenadas</span>
            <span className="val">{photo.lat.toFixed(4)}°N</span>
            <span className="val">{Math.abs(photo.lng).toFixed(4)}°W</span>
          </div>
          <div className="mob-card">
            <span className="lbl">Archivo</span>
            <span className="val">{photo.fmt} · {fmtSize(photo.sizeKB)}</span>
            <span className="lbl" style={{ marginTop: -4 }}>
              {photo.width}×{photo.height}
            </span>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 8, marginTop: 14 }}>
          <button className="mob-btn mob-btn--ghost" onClick={onPrev}>
            <Icons.ChevL size={14} /> Anterior
          </button>
          <button className="mob-btn mob-btn--ghost" onClick={onNext}>
            Siguiente <Icons.ChevR size={14} />
          </button>
        </div>

        <form action={`/delete/${photo.id}`} method="post" style={{ marginTop: 8 }}
              onSubmit={(e) => { if (!confirm(`¿Eliminar ${photo.id}?`)) e.preventDefault(); }}>
          <button type="submit" className="mob-btn"
                  style={{ width: '100%', background: 'transparent',
                           color: 'oklch(0.55 0.16 25)', border: '1px solid var(--line)' }}>
            <Icons.Trash size={14} /> Eliminar foto
          </button>
        </form>
      </div>
    </div>
  );
}

// ────────────────────────────────────────────────────────────────
// MONTH: pdf export hub
// ────────────────────────────────────────────────────────────────
function MonthScreen({ photos, go }) {
  const monthIndex = React.useMemo(() => {
    const map = {};
    photos.forEach((p) => {
      const k = `${p.timestamp.getFullYear()}-${pad(p.timestamp.getMonth()+1)}`;
      (map[k] = map[k] || []).push(p);
    });
    return map;
  }, [photos]);
  const months = Object.keys(monthIndex).sort().reverse();
  const [selected, setSelected] = React.useState(months[0]);
  const list = monthIndex[selected] || [];
  const totalSize = list.reduce((s, p) => s + p.sizeKB, 0);
  const withGps = list.filter((p) => p.hasGps).length;

  return (
    <>
      <div className="mob-pad-top" />
      <header className="mob-top">
        <div style={{ flex: 1 }}>
          <div className="mob-top-sub">exportar</div>
          <div className="mob-top-title">PDF mensual</div>
        </div>
      </header>

      <div className="mob-body">
        <div className="mob-month-head">
          <span className="lead">selecciona el mes</span>
          <h1>{MESES[parseInt(selected.split('-')[1])-1]} <em>{selected.split('-')[0]}</em></h1>
        </div>

        <div className="mob-month-strip">
          {months.map((k) => (
            <button key={k} className="mob-month-chip"
                    aria-pressed={selected === k}
                    onClick={() => setSelected(k)}>
              {MONTH_LABELS[k]?.es || k} · {monthIndex[k].length}
            </button>
          ))}
        </div>

        <div className="mob-cal-card">
          <Calendar monthKey={selected} setMonthKey={setSelected} monthIndex={monthIndex} />
        </div>

        <div className="mob-stat-row">
          <div className="mob-stat">
            <div className="n">{list.length}</div>
            <div className="l">fotos</div>
          </div>
          <div className="mob-stat">
            <div className="n">{withGps}</div>
            <div className="l">con GPS</div>
          </div>
          <div className="mob-stat">
            <div className="n">{Math.ceil(list.length / 6)}</div>
            <div className="l">páginas</div>
          </div>
        </div>

        <form action={`/export/pdf?month=${selected}`} method="get"
              onSubmit={(e) => { e.preventDefault(); alert(`PDF generado · ${MONTH_LABELS[selected]?.es || selected}`); }}>
          <div className="mob-export-cta">
            <div className="icon"><Icons.Pdf size={20} /></div>
            <div className="copy">
              <h4>Generar carta tamaño PDF</h4>
              <p>6 fotos por hoja · {fmtSize(totalSize)} totales</p>
            </div>
            <button type="submit" className="mob-top-icon" aria-label="Exportar"
                    style={{ background: 'var(--ink)', color: 'var(--paper)', borderColor: 'var(--ink)' }}>
              <Icons.ChevR size={16} />
            </button>
          </div>
        </form>
      </div>
    </>
  );
}

ReactDOM.createRoot(document.getElementById('root')).render(<MobileApp />);
