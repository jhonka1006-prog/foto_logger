// /upload — step 1: drop / pick files.
function Upload({ onContinue }) {
  const [files, setFiles] = React.useState([]);
  const [dragOver, setDragOver] = React.useState(false);
  const inputRef = React.useRef(null);

  const onPick = (chosen) => {
    const next = Array.from(chosen).map((f, i) => ({
      id: `up-${Date.now()}-${i}`,
      name: f.name || `IMG_${String(2400 + files.length + i).padStart(4, '0')}.jpg`,
      size: f.size || (1500 + Math.random() * 4500) * 1024,
      type: f.type || 'image/jpeg',
      thumb: f.thumb || `https://picsum.photos/seed/up-${Date.now()}-${i}/200/150`,
    }));
    setFiles((arr) => [...arr, ...next]);
  };

  // Demo helpers — clicking the dropzone or "Elegir" simulates picking files
  const simulatePick = () => {
    const n = 2 + Math.floor(Math.random() * 3);
    const fakes = Array.from({ length: n }).map((_, i) => ({
      name: `IMG_${String(2500 + files.length + i).padStart(4, '0')}.jpg`,
      size: (2000 + Math.random() * 4000) * 1024,
      type: 'image/jpeg',
      thumb: `https://picsum.photos/seed/pick-${Date.now()}-${i}/200/150`,
    }));
    onPick(fakes);
  };

  const onDrop = (e) => {
    e.preventDefault(); setDragOver(false);
    if (e.dataTransfer.files?.length) onPick(e.dataTransfer.files);
    else simulatePick();
  };
  const onDragOver = (e) => { e.preventDefault(); setDragOver(true); };
  const onDragLeave = () => setDragOver(false);

  const total = files.reduce((s, f) => s + f.size, 0);

  return (
    <div className="shell">
      <div className="page-head">
        <div>
          <Stepper step={1} />
          <h1 className="page-title" style={{ marginTop: 16 }}>
            Sube tus fotos.
          </h1>
          <p className="page-sub">
            Arrastra o selecciona hasta cuántas quieras. La fecha se lee del archivo y la ubicación
            se confirma en el siguiente paso.
          </p>
        </div>
      </div>

      <form action="/upload" method="post" encType="multipart/form-data"
            onSubmit={(e) => { e.preventDefault(); if (files.length) onContinue(files); }}>
        <input ref={inputRef} type="file" name="photos" multiple
               accept=".jpg,.jpeg,.png,.webp,.heic,.heif,.tiff,.tif,.bmp,.dng,.cr2,.cr3,.nef,.arw,.raf,.orf,.rw2,.pef,.srw,.mp4,.mov,.m4v,.webm"
               style={{ display: 'none' }}
               onChange={(e) => onPick(e.target.files)} />

        <div className={`dropzone ${dragOver ? 'dragover' : ''}`}
             onClick={() => simulatePick()}
             onDrop={onDrop} onDragOver={onDragOver} onDragLeave={onDragLeave}
             role="button" tabIndex={0}>
          <div className="dropzone-icon">
            <Icons.ImageStack size={28} />
          </div>
          <h2>Arrastra fotos aquí o <em style={{ color: 'var(--accent-ink)', fontStyle: 'italic' }}>elige</em> del disco</h2>
          <p>Soportamos formatos comunes y los pesados — heic y tiff entre ellos.</p>
          <div className="formats">
            <span>JPG</span><span>PNG</span><span>WEBP</span><span>HEIC</span><span>TIFF</span><span>BMP</span><span>RAW</span><span>VIDEO</span>
          </div>
        </div>

        {files.length > 0 && (
          <div style={{ marginTop: 24 }}>
            <div className="row" style={{ marginBottom: 12 }}>
              <span className="t-eyebrow">Cola · {files.length} {files.length === 1 ? 'archivo' : 'archivos'} · {fmtSize(total / 1024)}</span>
              <span className="spacer"></span>
              <button type="button" className="btn btn--quiet btn--sm"
                      onClick={() => setFiles([])}>
                <Icons.Close size={13} /> Vaciar
              </button>
            </div>
            <div className="upload-list">
              {files.map((f) => (
                <div key={f.id} className="upload-row">
                  <img src={f.thumb} className="upload-thumb" alt="" />
                  <div>
                    <div className="upload-name">{f.name}</div>
                    <div className="upload-meta">
                      {(f.type || 'image/jpeg').replace('image/', '').toUpperCase()} · listo para subir
                    </div>
                  </div>
                  <div className="upload-size">{fmtSize(f.size / 1024)}</div>
                  <button type="button" className="x" aria-label="Quitar"
                          onClick={() => setFiles((arr) => arr.filter((x) => x.id !== f.id))}>
                    <Icons.Close size={14} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="row" style={{ justifyContent: 'flex-end', marginTop: 24, paddingBottom: 80 }}>
          <span className="muted t-meta">
            {files.length === 0 ? 'Selecciona al menos una foto.' :
              `Continuarás a confirmar ${files.length === 1 ? 'la ubicación' : `${files.length} ubicaciones`}.`}
          </span>
          <span className="spacer"></span>
          <a className="btn btn--ghost" href="#/gallery"
             onClick={(e) => { e.preventDefault(); window.__go('/gallery'); }}>
            Cancelar
          </a>
          <button type="submit" className="btn btn--accent"
                  aria-disabled={files.length === 0}
                  disabled={files.length === 0}>
            Continuar <Icons.ChevR size={14} />
          </button>
        </div>
      </form>
    </div>
  );
}

function Stepper({ step }) {
  return (
    <div className="stepper">
      <span className={`pill ${step === 1 ? 'active' : ''}`}>
        <span className="n">1</span> Seleccionar
      </span>
      <span className="bar"></span>
      <span className={`pill ${step === 2 ? 'active' : ''}`}>
        <span className="n">2</span> Confirmar coordenadas
      </span>
      <span className="bar"></span>
      <span className="pill">
        <span className="n">3</span> Guardar
      </span>
    </div>
  );
}

window.Upload = Upload;
window.Stepper = Stepper;
