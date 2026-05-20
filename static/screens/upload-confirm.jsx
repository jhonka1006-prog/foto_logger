// /upload/confirm — step 2: confirm coordinates per photo.
function UploadConfirm({ files, onSave, onBack }) {
  const [rows, setRows] = React.useState(() =>
    files.map((f, i) => {
      const sample = PLACES[i % PLACES.length];
      return {
        ...f,
        useGps: true,
        lat: (sample.lat + (Math.random() - 0.5) * 0.01).toFixed(5),
        lng: (sample.lng + (Math.random() - 0.5) * 0.01).toFixed(5),
        place: sample.name,
        capturedAt: new Date(Date.now() - i * 1000 * 60 * 7),
      };
    })
  );

  const updateRow = (id, patch) => {
    setRows((arr) => arr.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  };

  const fillFromBrowser = (id) => {
    // Simulate a quick GPS read; in a real flow this calls navigator.geolocation
    const noise = () => (Math.random() - 0.5) * 0.001;
    updateRow(id, {
      useGps: true,
      lat: (19.4145 + noise()).toFixed(5),
      lng: (-99.1650 + noise()).toFixed(5),
      place: 'Roma Norte, CDMX',
    });
  };

  const allFilled = rows.every((r) => !r.useGps || (r.lat && r.lng));

  return (
    <div className="shell">
      <div className="page-head">
        <div>
          <Stepper step={2} />
          <h1 className="page-title" style={{ marginTop: 16 }}>
            Confirma <em>dónde</em> fueron tomadas.
          </h1>
          <p className="page-sub">
            Para cada foto puedes mantener las coordenadas leídas del EXIF, ajustarlas a mano,
            o desactivar el GPS. La marca se quema sobre la imagen al guardar.
          </p>
        </div>
      </div>

      <form action="/upload/confirm" method="post"
            onSubmit={(e) => { e.preventDefault(); onSave(rows); }}>
        <div className="confirm-list" style={{ paddingBottom: 24 }}>
          {rows.map((r, idx) => (
            <div className="confirm-card" key={r.id}>
              <div className="preview">
                <img src={r.thumb || `https://picsum.photos/seed/${r.id}/600/450`} alt="" />
                <span className="badge">{String(idx + 1).padStart(2, '0')}/{rows.length}</span>
              </div>
              <div className="body">
                <div>
                  <div className="filename">{r.name}</div>
                  <div className="meta-line">
                    {fmtTimestamp(r.capturedAt)} · {fmtSize(r.size / 1024)}
                  </div>
                </div>

                <input type="hidden" name={`photo[${r.id}][filename]`} value={r.name} />

                <div className="row2">
                  <div className="field">
                    <label className="field-label">Latitud</label>
                    <input className="input input--mono" type="text"
                           name={`photo[${r.id}][lat]`}
                           value={r.useGps ? r.lat : ''}
                           disabled={!r.useGps}
                           placeholder="—"
                           onChange={(e) => updateRow(r.id, { lat: e.target.value })} />
                  </div>
                  <div className="field">
                    <label className="field-label">Longitud</label>
                    <input className="input input--mono" type="text"
                           name={`photo[${r.id}][lng]`}
                           value={r.useGps ? r.lng : ''}
                           disabled={!r.useGps}
                           placeholder="—"
                           onChange={(e) => updateRow(r.id, { lng: e.target.value })} />
                  </div>
                </div>

                <div className="field">
                  <label className="field-label">Lugar (nota)</label>
                  <input className="input" type="text" name={`photo[${r.id}][place]`}
                         value={r.place || ''}
                         onChange={(e) => updateRow(r.id, { place: e.target.value })} />
                </div>

                <div className="actions">
                  <label className="row" style={{ gap: 6, fontSize: 12.5, color: 'var(--ink-soft)' }}>
                    <input type="checkbox" name={`photo[${r.id}][useGps]`}
                           checked={r.useGps}
                           onChange={(e) => updateRow(r.id, { useGps: e.target.checked })} />
                    <span>Quemar coordenadas</span>
                  </label>
                  <span className="spacer"></span>
                  <button type="button" className="btn btn--quiet btn--sm"
                          onClick={() => fillFromBrowser(r.id)}>
                    <Icons.GPS size={13} /> Usar GPS del navegador
                  </button>
                  <span className={`gps-status ${r.useGps && r.lat ? 'has' : ''}`}>
                    {r.useGps && r.lat
                      ? <><Icons.Check size={11} style={{ verticalAlign: -1 }} /> listo</>
                      : 'sin GPS'}
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>

        <div className="row" style={{ marginTop: 8, paddingBottom: 80 }}>
          <button type="button" className="btn btn--ghost" onClick={onBack}>
            <Icons.ChevL size={14} /> Volver
          </button>
          <span className="spacer"></span>
          <span className="muted t-meta">
            {rows.length} {rows.length === 1 ? 'foto lista' : 'fotos listas'} para guardar
          </span>
          <button type="submit" className="btn btn--accent" disabled={!allFilled}>
            <Icons.Check size={14} /> Guardar todo
          </button>
        </div>
      </form>
    </div>
  );
}

window.UploadConfirm = UploadConfirm;
