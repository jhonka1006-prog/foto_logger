// Stroke icon set — single-weight, 1.6px, currentColor.
// Reused across desktop + mobile screens; small surface, sharable.

const I = ({ size = 18, children, style }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none"
       stroke="currentColor" strokeWidth="1.6"
       strokeLinecap="round" strokeLinejoin="round"
       style={{ flexShrink: 0, ...style }}>
    {children}
  </svg>
);

const Icons = {
  Camera:    (p) => <I {...p}><path d="M3 8h3l2-2h8l2 2h3v11H3z"/><circle cx="12" cy="13" r="4"/></I>,
  Upload:    (p) => <I {...p}><path d="M12 4v12"/><path d="M7 9l5-5 5 5"/><path d="M4 19h16"/></I>,
  Grid:      (p) => <I {...p}><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></I>,
  Phone:     (p) => <I {...p}><rect x="7" y="2" width="10" height="20" rx="2"/><line x1="11" y1="18" x2="13" y2="18"/></I>,
  Pdf:       (p) => <I {...p}><path d="M14 3H6v18h12V8z"/><path d="M14 3v5h4"/><path d="M9 13h.5a1.5 1.5 0 010 3H9zM13 13h2M13 16h2M13 13v3"/></I>,
  Download:  (p) => <I {...p}><path d="M12 4v12"/><path d="M7 11l5 5 5-5"/><path d="M4 20h16"/></I>,
  Trash:     (p) => <I {...p}><path d="M4 6h16"/><path d="M9 6V4h6v2"/><path d="M6 6l1 14h10l1-14"/><path d="M10 11v6M14 11v6"/></I>,
  Close:     (p) => <I {...p}><path d="M6 6l12 12M18 6L6 18"/></I>,
  Sun:       (p) => <I {...p}><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></I>,
  Moon:      (p) => <I {...p}><path d="M20 14.5A8 8 0 019.5 4 8 8 0 1020 14.5z"/></I>,
  Check:     (p) => <I {...p}><path d="M5 12l5 5 9-11"/></I>,
  Pin:       (p) => <I {...p}><path d="M12 21s7-7.5 7-12a7 7 0 10-14 0c0 4.5 7 12 7 12z"/><circle cx="12" cy="9" r="2.5"/></I>,
  ChevL:     (p) => <I {...p}><path d="M14 6l-6 6 6 6"/></I>,
  ChevR:     (p) => <I {...p}><path d="M10 6l6 6-6 6"/></I>,
  Plus:      (p) => <I {...p}><path d="M12 5v14M5 12h14"/></I>,
  Search:    (p) => <I {...p}><circle cx="11" cy="11" r="6"/><path d="M20 20l-4-4"/></I>,
  Filter:    (p) => <I {...p}><path d="M3 5h18M6 12h12M10 19h4"/></I>,
  ImageStack:(p) => <I {...p}><rect x="6" y="6" width="14" height="14" rx="2"/><path d="M3 17V5a2 2 0 012-2h12"/><circle cx="11" cy="11" r="1.5"/><path d="M9 18l4-4 7 7"/></I>,
  Calendar:  (p) => <I {...p}><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></I>,
  GPS:       (p) => <I {...p}><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></I>,
  Flash:     (p) => <I {...p}><path d="M13 2L4 14h7l-1 8 9-12h-7l1-8z"/></I>,
  Refresh:   (p) => <I {...p}><path d="M4 4v6h6"/><path d="M20 20v-6h-6"/><path d="M5 14a8 8 0 0014.5 3M19 10A8 8 0 004.5 7"/></I>,
};

window.Icons = Icons;
