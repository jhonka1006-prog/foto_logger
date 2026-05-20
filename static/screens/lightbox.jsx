// Lightbox / photo detail.
function Lightbox({ photo, onClose, onPrev, onNext, onDelete }) {
  React.useEffect(() => {
    const handler = (e) => {
      if (e.key === 'Escape') onClose();
      else if (e.key === 'ArrowLeft') onPrev();
      else if (e.key === 'ArrowRight') onNext();
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [onClose, onPrev, onNext]);

  if (!photo) return null;

  return (
    <div className="lightbox" role="dialog" aria-modal="true">
      <div className="lightbox-stage">
        <button className="lightbox-close" onClick={onClose} aria-label="Cerrar">
          <Icons.Close size={18} />
        </button>
        <button className="lightbox-nav prev" onClick={onPrev} aria-label="Anterior">
          <Icons.ChevL size={20} />
        </button>
        <button className="lightbox-nav next" onClick={onNext} aria-label="Siguiente">
          <Icons.ChevR size={20} />
        </button>
        <img src={photo.src} alt={photo.id} />
      </div>
      <aside className="lightbox-info">
        <div className="t-eyebrow" style={{ marginBottom: 6 }}>{photo.id}</div>
        <h3>{photo.place}</h3>
        <div className="filename">{photo.filename}</div>

        <div className="section">
          <div className="t-eyebrow" style={{ marginBottom: 8 }}>Captura</div>
          <div className="kv"><span>fecha</span><span>{fmtTimestamp(photo.timestamp)}</span></div>
          <div className="kv"><span>latitud</span><span>{photo.lat.toFixed(5)}</span></div>
          <div className="kv"><span>longitud</span><span>{photo.lng.toFixed(5)}</span></div>
          <div className="kv"><span>gps</span>
            <span>{photo.hasGps ? 'EXIF + manual' : 'manual'}</span>
          </div>
        </div>

        <div className="section">
          <div className="t-eyebrow" style={{ marginBottom: 8 }}>Archivo</div>
          <div className="kv"><span>formato</span><span>{photo.fmt}</span></div>
          <div className="kv"><span>resolución</span>
            <span>{photo.width}×{photo.height}</span>
          </div>
          <div className="kv"><span>tamaño</span><span>{fmtSize(photo.sizeKB)}</span></div>
        </div>

        <div className="section row" style={{ gap: 8, paddingTop: 16 }}>
          <a className="btn btn--quiet btn--sm" href={`/download/${photo.id}`}
             onClick={(e) => { e.preventDefault(); alert(`Descargando ${photo.filename}`); }}>
            <Icons.Download size={13} /> Descargar
          </a>
          <span className="spacer"></span>
          <form action={`/delete/${photo.id}`} method="post"
                onSubmit={(e) => { e.preventDefault(); if (confirm(`¿Eliminar ${photo.id}?`)) onDelete(photo); }}>
            <button type="submit" className="btn btn--danger btn--sm">
              <Icons.Trash size={13} /> Eliminar
            </button>
          </form>
        </div>

        <div style={{ marginTop: 'auto', paddingTop: 32 }}>
          <span className="t-meta">
            ← / → para navegar · Esc para cerrar
          </span>
        </div>
      </aside>
    </div>
  );
}

window.Lightbox = Lightbox;
