// /mobile and /mobile/confirm — rendered inside an IOSDevice frame.

function Mobile({ recent, onUpload, route, onContinue, onBack }) {
  const stage = route.startsWith('/mobile/confirm') ? 'confirm' : 'home';
  return (
    <IOSDevice width={390} height={812} dark={document.documentElement.dataset.theme === 'dark'}>
      <div className="m-shell">
        {stage === 'home'
          ? <MobileHome recent={recent} onUpload={onUpload} />
          : <MobileConfirm onSave={onContinue} onBack={onBack} />}
      </div>
    </IOSDevice>
  );
}

function MobileHome({ recent, onUpload }) {
  const [tab, setTab] = React.useState('upload');
  return (
    <>
      <div className="m-head">
        <h1>foto<br/>logger</h1>
        <span className="m-tag">v0.4 · móvil</span>
      </div>

      <div className="m-tabs">
        <button className="m-tab" aria-pressed={tab === 'upload'} onClick={() => setTab('upload')}>
          <Icons.Upload size={14} /> Subir
        </button>
        <button className="m-tab" aria-pressed={tab === 'recent'} onClick={() => setTab('recent')}>
          <Icons.Grid size={14} /> Recientes
        </button>
      </div>

      <div className="m-body">
        {tab === 'upload' ? (
          <>
            <button type="button" className="m-bigbtn m-bigbtn--accent" onClick={onUpload}>
              <span className="icon">
                <Icons.Camera size={28} />
              </span>
              <span className="title">Tomar foto</span>
              <span className="sub">se sellará con la hora exacta</span>
            </button>
            <button type="button" className="m-bigbtn" onClick={onUpload}>
              <span className="icon">
                <Icons.ImageStack size={24} />
              </span>
              <span className="title">Subir desde galería</span>
              <span className="sub">una o varias a la vez</span>
            </button>

            <div className="gps-card">
              <div className="gps-pulse"><div className="gps-dot"></div></div>
              <div>
                <div className="gps-coords">19.4145°N · 99.1650°W</div>
                <div className="gps-place">Roma Norte, CDMX · ±8 m</div>
              </div>
            </div>

            <div className="m-recent-head">
              <h4>Esta semana</h4>
              <a href="#/gallery" onClick={(e) => { e.preventDefault(); window.__go('/gallery'); }}>
                ver todas →
              </a>
            </div>
            <div className="m-recent">
              {recent.slice(0, 4).map((p) => (
                <div className="frame" key={p.id} style={{ aspectRatio: '1 / 1' }}>
                  <img src={p.thumb} alt="" />
                  <div className="frame-id">{p.id}</div>
                </div>
              ))}
            </div>
          </>
        ) : (
          <>
            <div className="m-recent-head">
              <h4>Recientes</h4>
              <span className="t-meta">{recent.length} fotos</span>
            </div>
            <div className="m-recent">
              {recent.slice(0, 8).map((p) => (
                <div className="frame" key={p.id} style={{ aspectRatio: '1 / 1' }}>
                  <img src={p.thumb} alt="" />
                  <div className="frame-id">{p.id}</div>
                  <div className="frame-overlay" />
                  <div className="stamp">
                    <div className="stamp-meta">
                      <span style={{ fontSize: 9 }}>{fmtTimestamp(p.timestamp).split(' ')[1]}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </>
  );
}

function MobileConfirm({ onSave, onBack }) {
  const [lat, setLat] = React.useState('19.41452');
  const [lng, setLng] = React.useState('-99.16504');
  const [place, setPlace] = React.useState('Roma Norte, CDMX');
  const [useGps, setUseGps] = React.useState(true);

  return (
    <>
      <div className="m-head" style={{ paddingBottom: 8 }}>
        <h1 style={{ fontSize: 28 }}>Confirma<br/>la ubicación</h1>
      </div>

      <div className="m-body">
        <div style={{
          aspectRatio: '4 / 3', borderRadius: 14, overflow: 'hidden',
          position: 'relative', border: '1px solid var(--line)'
        }}>
          <img src="https://picsum.photos/seed/m-confirm/600/450" alt=""
               style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
          <div className="frame-overlay" style={{ opacity: 1 }} />
          <div className="stamp">
            <div className="stamp-meta">
              <span>{fmtTimestamp(new Date())}</span>
              <span>{place}</span>
            </div>
            <div className="stamp-r"><span>{lat.slice(0,7)}°N · {lng.slice(0,7)}°W</span></div>
          </div>
        </div>

        <form action="/mobile/confirm" method="post"
              onSubmit={(e) => { e.preventDefault(); onSave({ lat, lng, place, useGps }); }}
              style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="gps-card" style={{ padding: '14px 14px' }}>
            <div className="gps-pulse"><div className="gps-dot"></div></div>
            <div style={{ flex: 1 }}>
              <div className="gps-coords">GPS activo · ±8 m</div>
              <div className="gps-place">leído desde el dispositivo</div>
            </div>
            <button type="button" className="iconbtn" aria-label="Refrescar GPS"
                    onClick={() => {}}>
              <Icons.Refresh size={15} />
            </button>
          </div>

          <div className="row2" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <div className="field">
              <label className="field-label">Lat</label>
              <input className="input input--mono" name="lat" value={lat}
                     onChange={(e) => setLat(e.target.value)} disabled={!useGps} />
            </div>
            <div className="field">
              <label className="field-label">Lng</label>
              <input className="input input--mono" name="lng" value={lng}
                     onChange={(e) => setLng(e.target.value)} disabled={!useGps} />
            </div>
          </div>

          <div className="field">
            <label className="field-label">Lugar (nota)</label>
            <input className="input" name="place" value={place}
                   onChange={(e) => setPlace(e.target.value)} />
          </div>

          <label className="row" style={{ gap: 8, fontSize: 13, color: 'var(--ink-soft)' }}>
            <input type="checkbox" name="useGps" checked={useGps}
                   onChange={(e) => setUseGps(e.target.checked)} />
            <span>Quemar coordenadas en la foto</span>
          </label>

          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <button type="button" className="btn btn--ghost" onClick={onBack}
                    style={{ flex: 1, justifyContent: 'center' }}>
              <Icons.ChevL size={14} /> Volver
            </button>
            <button type="submit" className="btn btn--accent"
                    style={{ flex: 2, justifyContent: 'center' }}>
              <Icons.Check size={14} /> Guardar
            </button>
          </div>
        </form>
      </div>
    </>
  );
}

window.Mobile = Mobile;
window.MobileHome = MobileHome;
window.MobileConfirm = MobileConfirm;
