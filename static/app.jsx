// Main app — router, theme, top-level state.

const TWEAK_DEFAULTS = /*EDITMODE-BEGIN*/{
  "typography": "mixed",
  "darkMode": false
}/*EDITMODE-END*/;

function App() {
  const [t, setTweak] = useTweaks(TWEAK_DEFAULTS);

  // Theme is driven by Tweaks AND a quick top-bar toggle. Both write to
  // the same source — the Tweak — so the toggle persists.
  const theme = t.darkMode ? 'dark' : 'light';
  React.useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  React.useEffect(() => {
    document.documentElement.dataset.typo = t.typography;
  }, [t.typography]);

  // Hash-based router so direct links work and back/forward feel native.
  const [route, setRoute] = React.useState(() =>
    (location.hash || '#/gallery').replace(/^#/, '') || '/gallery'
  );
  const go = React.useCallback((path) => {
    setRoute(path);
    history.pushState(null, '', `#${path}`);
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, []);
  React.useEffect(() => {
    window.__go = go;
    const onHash = () => setRoute((location.hash || '#/gallery').replace(/^#/, '') || '/gallery');
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, [go]);

  // Photos store
  const [photos, setPhotos] = React.useState(() => [...SAMPLE_PHOTOS].sort((a,b) => b.timestamp - a.timestamp));
  const [lightbox, setLightbox] = React.useState(null);
  const [pending, setPending] = React.useState([]); // for upload→confirm hand-off
  const [toast, setToast] = React.useState(null);

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(null), 2200);
  };

  // Lightbox navigation
  const openLightbox = (p) => setLightbox(p);
  const closeLightbox = () => setLightbox(null);
  const stepLightbox = (delta) => {
    if (!lightbox) return;
    const i = photos.findIndex((p) => p.id === lightbox.id);
    if (i < 0) return;
    setLightbox(photos[(i + delta + photos.length) % photos.length]);
  };

  const onDelete = (photo) => {
    setPhotos((arr) => arr.filter((p) => p.id !== photo.id));
    setLightbox(null);
    showToast(`${photo.id} eliminada`);
  };

  const onContinueUpload = (files) => {
    setPending(files);
    go('/upload/confirm');
  };

  const onSaveUpload = (rows) => {
    const newPhotos = rows.map((r, i) => ({
      id: `IMG_${String(2600 + photos.length + i).padStart(4, '0')}`,
      filename: r.name,
      src: r.thumb,
      thumb: r.thumb,
      timestamp: r.capturedAt || new Date(),
      place: r.place || 'sin nota',
      lat: parseFloat(r.lat) || 0,
      lng: parseFloat(r.lng) || 0,
      sizeKB: r.size / 1024,
      width: 4032, height: 3024,
      fmt: 'JPG',
      hasGps: r.useGps,
    }));
    setPhotos((arr) => [...newPhotos, ...arr].sort((a,b) => b.timestamp - a.timestamp));
    setPending([]);
    go('/gallery');
    showToast(`${rows.length} ${rows.length === 1 ? 'foto guardada' : 'fotos guardadas'}`);
  };

  // Mobile flow uses a single fake row through the same confirm shape
  const onMobileUpload = () => go('/mobile/confirm');
  const onMobileSave = (data) => {
    const id = `IMG_${String(2700 + photos.length).padStart(4, '0')}`;
    setPhotos((arr) => [{
      id, filename: `${id}.jpg`,
      src: `https://picsum.photos/seed/${id}/1200/900`,
      thumb: `https://picsum.photos/seed/${id}/600/450`,
      timestamp: new Date(),
      place: data.place,
      lat: parseFloat(data.lat), lng: parseFloat(data.lng),
      sizeKB: 2400, width: 4032, height: 3024,
      fmt: 'JPG', hasGps: data.useGps,
    }, ...arr], ...arr);
    go('/mobile');
    showToast('Guardada desde móvil');
  };

  // Render
  const isMobileRoute = route.startsWith('/mobile');

  return (
    <>
      {!isMobileRoute && <TopBar route={route} go={go} theme={theme}
                                 setTheme={(t) => setTweak('darkMode', t === 'dark')} />}

      <main className="page">
        {route === '/gallery' && (
          <Gallery photos={photos}
                   onOpen={openLightbox}
                   onDelete={onDelete}
                   onExport={(month) => showToast(month ? `PDF generado · ${MONTH_LABELS[month]?.es || month}` : 'PDF del mes actual generado')} />
        )}
        {route === '/upload' && (
          <Upload onContinue={onContinueUpload} />
        )}
        {route === '/upload/confirm' && (
          <UploadConfirm files={pending.length ? pending : DEMO_PENDING}
                         onSave={onSaveUpload}
                         onBack={() => go('/upload')} />
        )}
        {isMobileRoute && (
          <MobileStage>
            <Mobile recent={photos} onUpload={onMobileUpload}
                    route={route}
                    onContinue={onMobileSave}
                    onBack={() => go('/mobile')} />
          </MobileStage>
        )}

        {!isMobileRoute && <Footer />}
      </main>

      {lightbox && (
        <Lightbox photo={lightbox}
                  onClose={closeLightbox}
                  onPrev={() => stepLightbox(-1)}
                  onNext={() => stepLightbox(1)}
                  onDelete={onDelete} />
      )}

      {toast && <div className="toast"><Icons.Check size={14} /> {toast}</div>}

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
    </>
  );
}

// MobileStage — wraps the iOS device with a contextual page so the
// /mobile route is reviewable on desktop. On a real phone the page would
// be fullscreen; here it sits centered on a darker paper backdrop.
function MobileStage({ children }) {
  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex', flexDirection: 'column', alignItems: 'center',
      paddingTop: 32, paddingBottom: 80,
      background: 'var(--paper-deep)',
      position: 'relative',
    }}>
      <div style={{
        position: 'absolute', top: 24, left: 32, right: 32,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        fontFamily: 'var(--ff-mono)', fontSize: 11,
        color: 'var(--ink-mute)', letterSpacing: '0.06em',
      }}>
        <a href="#/gallery" onClick={(e) => { e.preventDefault(); window.__go('/gallery'); }}
           style={{ color: 'inherit', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <Icons.ChevL size={12} /> volver al escritorio
        </a>
        <span>vista /mobile · enmarcada para review</span>
      </div>
      <div style={{ marginTop: 28 }}>
        {children}
      </div>
      <div style={{ marginTop: 32, fontFamily: 'var(--ff-mono)', fontSize: 11, color: 'var(--ink-mute)', maxWidth: 360, textAlign: 'center' }}>
        En producción esta vista ocupa la pantalla completa del teléfono. Aquí va dentro de un frame para revisar la composición.
      </div>
    </div>
  );
}

// If the user lands on /upload/confirm without going through /upload first,
// give the demo a few sample files so the screen is reviewable.
const DEMO_PENDING = [
  { id: 'demo-1', name: 'IMG_2701.jpg', size: 3.2 * 1024 * 1024, type: 'image/jpeg', thumb: 'https://picsum.photos/seed/demo-1/600/450' },
  { id: 'demo-2', name: 'IMG_2702.jpg', size: 2.7 * 1024 * 1024, type: 'image/jpeg', thumb: 'https://picsum.photos/seed/demo-2/600/450' },
  { id: 'demo-3', name: 'IMG_2703.heic', size: 4.1 * 1024 * 1024, type: 'image/heic', thumb: 'https://picsum.photos/seed/demo-3/600/450' },
];

ReactDOM.createRoot(document.getElementById('root')).render(<App />);
