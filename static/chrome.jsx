// Top bar shared across desktop screens.
function TopBar({ route, go, theme, setTheme }) {
  const now = new Date();
  const ts = `${now.getFullYear()}-${pad(now.getMonth()+1)}-${pad(now.getDate())} · ${MESES_SHORT[now.getMonth()]}`;
  return (
    <header className="topbar">
      <div className="shell topbar-inner">
        <a className="brand" href="#/gallery" onClick={(e) => { e.preventDefault(); go('/gallery'); }}>
          <span className="brand-mark" aria-hidden="true"></span>
          <span>foto_logger</span>
          <span className="brand-tag">v0.4 · local</span>
        </a>
        <nav className="nav">
          <a className={`nav-link ${route === '/gallery' ? 'active' : ''}`}
             onClick={(e) => { e.preventDefault(); go('/gallery'); }} href="#/gallery">
            <Icons.Grid size={15} />
            Galería
          </a>
          <a className={`nav-link ${route.startsWith('/upload') ? 'active' : ''}`}
             onClick={(e) => { e.preventDefault(); go('/upload'); }} href="#/upload">
            <Icons.Upload size={15} />
            Subir
          </a>
          <a className={`nav-link ${route.startsWith('/mobile') ? 'active' : ''}`}
             onClick={(e) => { e.preventDefault(); go('/mobile'); }} href="#/mobile">
            <Icons.Phone size={15} />
            Móvil
          </a>
        </nav>
        <div className="topbar-right">
          <span className="timestamp">{ts}</span>
          <button className="iconbtn" aria-label="Cambiar tema"
                  onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
            {theme === 'dark' ? <Icons.Sun size={16} /> : <Icons.Moon size={16} />}
          </button>
        </div>
      </div>
    </header>
  );
}

function Footer() {
  return (
    <footer className="shell foot">
      <span>foto_logger · servidor local · Flask 3.x · SQLite</span>
      <span>{new Date().toLocaleString('es-MX', { hour12: false })}</span>
    </footer>
  );
}

function Stamp({ photo, accentEvery = false }) {
  return (
    <>
      <div className="frame-id">{photo.id}</div>
      <div className="stamp">
        <div className="stamp-meta">
          <span>{fmtTimestamp(photo.timestamp)}</span>
          <span className={accentEvery ? 'accent' : ''}>{photo.place}</span>
        </div>
        <div className="stamp-r">
          <span>{fmtCoords(photo.lat, photo.lng)}</span>
        </div>
      </div>
    </>
  );
}

window.TopBar = TopBar;
window.Footer = Footer;
window.Stamp = Stamp;
