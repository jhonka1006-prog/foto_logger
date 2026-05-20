// /gallery — main screen.
// Filter by month (chips), select a month for PDF via calendar picker.
// Click frame opens lightbox.

function Gallery({ photos, onOpen, onDelete, onExport }) {
  // Build month index
  const monthIndex = React.useMemo(() => {
    const map = {};
    photos.forEach((p) => {
      const k = monthKey(p.timestamp);
      (map[k] = map[k] || []).push(p);
    });
    // sort photos descending within each month
    Object.values(map).forEach((arr) => arr.sort((a, b) => b.timestamp - a.timestamp));
    return map;
  }, [photos]);
  const allMonths = Object.keys(monthIndex).sort().reverse();

  const [filter, setFilter] = React.useState('all');
  const [calMonth, setCalMonth] = React.useState(allMonths[0] || '2026-05');

  const visibleMonths = filter === 'all' ? allMonths : [filter];

  const total = photos.length;
  const totalSize = photos.reduce((s, p) => s + p.sizeKB, 0);
  const withGps = photos.filter((p) => p.hasGps).length;

  return (
    <div className="shell">
      <div className="page-head">
        <div>
          <div className="t-eyebrow" style={{ marginBottom: 12 }}>Galería</div>
          <h1 className="page-title">
            Cada foto, <em>fechada</em><br/>y ubicada.
          </h1>
          <p className="page-sub">
            {total} registros · {withGps} con coordenadas GPS · {fmtSize(totalSize)} en disco.
            Filtra por mes o exporta una hoja PDF mensual con seis fotos por carta.
          </p>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <button className="btn btn--ghost" onClick={() => onExport(null)}>
            <Icons.Pdf size={15} /> Exportar mes actual
          </button>
          <a className="btn btn--accent" href="#/upload"
             onClick={(e) => { e.preventDefault(); window.__go('/upload'); }}>
            <Icons.Plus size={15} /> Subir fotos
          </a>
        </div>
      </div>

      <div className="gallery-layout">
        <div>
          <div className="filterbar" role="tablist" aria-label="Filtrar por mes">
            <span className="t-eyebrow" style={{ paddingLeft: 6, paddingRight: 4 }}>mes</span>
            <button role="tab" aria-selected={filter === 'all'}
                    className="chip" onClick={() => setFilter('all')}>
              Todos <span className="count">{photos.length}</span>
            </button>
            {allMonths.map((k) => {
              const lbl = MONTH_LABELS[k]?.es || k;
              return (
                <button key={k} role="tab" aria-selected={filter === k}
                        className="chip" onClick={() => setFilter(k)}>
                  {lbl} <span className="count">{monthIndex[k].length}</span>
                </button>
              );
            })}
            <span className="spacer"></span>
            <span className="t-meta" style={{ paddingRight: 6 }}>
              <Icons.Filter size={12} style={{ verticalAlign: -2, marginRight: 4 }} />
              ordenado por fecha desc
            </span>
          </div>

          <div className="gallery">
            {visibleMonths.map((k) => (
              <React.Fragment key={k}>
                <div className="month-group">
                  <h3>
                    {(MONTH_LABELS[k]?.es || k).split(' · ')[0]}
                    <em>{(MONTH_LABELS[k]?.es || k).split(' · ')[1]}</em>
                  </h3>
                  <span className="t-meta">{monthIndex[k].length} fotos</span>
                </div>
                {monthIndex[k].map((photo) => (
                  <div key={photo.id} className="frame"
                       role="button" tabIndex={0}
                       onClick={() => onOpen(photo)}
                       onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(photo); } }}
                       aria-label={`Abrir ${photo.id}`}>
                    <img src={photo.thumb} alt="" loading="lazy" />
                    <div className="frame-overlay" />
                    <Stamp photo={photo} />
                    <div className="frame-actions" onClick={(e) => e.stopPropagation()}>
                      <button title="Descargar"
                              onClick={() => alert(`Descargando ${photo.filename}`)}>
                        <Icons.Download size={14} />
                      </button>
                      <button title="Eliminar"
                              onClick={() => onDelete(photo)}>
                        <Icons.Trash size={14} />
                      </button>
                    </div>
                  </div>
                ))}
              </React.Fragment>
            ))}
            {visibleMonths.every((k) => !monthIndex[k] || monthIndex[k].length === 0) && (
              <div className="empty">
                <p className="empty-title">Aún no hay fotos en este mes</p>
                <p className="empty-sub">Sube algunas desde la pestaña Subir o desde el móvil.</p>
              </div>
            )}
          </div>
        </div>

        <aside className="side">
          <div className="side-card">
            <h4>Exportar PDF</h4>
            <p>6 fotos por hoja · tamaño carta · marca timestamp + GPS.</p>
            <Calendar
              monthKey={calMonth}
              setMonthKey={setCalMonth}
              monthIndex={monthIndex}
            />
            <form action={`/export/pdf?month=${calMonth}`} method="get"
                  onSubmit={(e) => { e.preventDefault(); onExport(calMonth); }}>
              <button type="submit" className="btn btn--accent" style={{ width: '100%', marginTop: 12 }}>
                <Icons.Pdf size={15} />
                Generar {MONTH_LABELS[calMonth]?.es || calMonth}
              </button>
            </form>
          </div>

          <div className="side-card">
            <h4>Resumen</h4>
            <div className="kv"><span>fotos totales</span><span>{total}</span></div>
            <div className="kv"><span>con coordenadas</span><span>{withGps}</span></div>
            <div className="kv"><span>en disco</span><span>{fmtSize(totalSize)}</span></div>
            <div className="kv"><span>último registro</span>
              <span>{photos[0] ? fmtTimestamp(photos[0].timestamp) : '—'}</span>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

// Picker for the month-PDF flow. Days with photos get an accent dot.
function Calendar({ monthKey: mk, setMonthKey, monthIndex }) {
  const [yr, mo] = mk.split('-').map(Number);
  const first = new Date(yr, mo - 1, 1);
  const dow = (first.getDay() + 6) % 7; // mon=0
  const daysInMonth = new Date(yr, mo, 0).getDate();
  const prevDays = new Date(yr, mo - 1, 0).getDate();

  const photoDays = new Set(
    (monthIndex[mk] || []).map((p) => p.timestamp.getDate())
  );

  const cells = [];
  for (let i = dow - 1; i >= 0; i--) cells.push({ d: prevDays - i, dim: true });
  for (let d = 1; d <= daysInMonth; d++) cells.push({ d, dim: false, has: photoDays.has(d) });
  while (cells.length % 7) cells.push({ d: cells.length - daysInMonth - dow + 1, dim: true });

  const stepMonth = (delta) => {
    const dt = new Date(yr, mo - 1 + delta, 1);
    setMonthKey(`${dt.getFullYear()}-${pad(dt.getMonth() + 1)}`);
  };

  return (
    <div>
      <div className="cal-head">
        <span className="cal-title">{MESES[mo - 1]} <em style={{ fontStyle: 'italic', color: 'var(--ink-mute)' }}>{yr}</em></span>
        <div className="cal-nav">
          <button className="iconbtn" style={{ width: 28, height: 28 }}
                  onClick={() => stepMonth(-1)} aria-label="Mes anterior">
            <Icons.ChevL size={14} />
          </button>
          <button className="iconbtn" style={{ width: 28, height: 28 }}
                  onClick={() => stepMonth(1)} aria-label="Mes siguiente">
            <Icons.ChevR size={14} />
          </button>
        </div>
      </div>
      <div className="cal">
        {['L','M','M','J','V','S','D'].map((c, i) => (
          <div key={i} className="cal-dow">{c}</div>
        ))}
        {cells.map((c, i) => (
          <button key={i} className={`cal-day ${c.dim ? 'dim' : ''} ${c.has ? 'has' : ''}`}
                  disabled={c.dim} aria-pressed="false">
            {c.d}
          </button>
        ))}
      </div>
    </div>
  );
}

Object.assign(window, { Gallery, Calendar });
