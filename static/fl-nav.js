/* foto_logger — toggle de navegacion movil
   Compartido por gallery.html / upload.html / confirm.html.
   No depende de jQuery ni de ningun framework.
   Comportamiento:
     - tap en .nav-burger abre el panel y lo cierra
     - tap en .nav-scrim, en un .nav-link o tecla Esc cierra el panel
     - body.is-nav-open dispara los estilos en styles.css
     - aria-expanded refleja el estado del boton
     - al cruzar de mobile (<=640px) a desktop el panel se cierra solo
*/
(function () {
  var burger = document.querySelector('.nav-burger');
  var scrim  = document.querySelector('.nav-scrim');
  var nav    = document.querySelector('.nav');
  if (!burger || !nav) return;

  var body = document.body;
  var mql  = window.matchMedia('(max-width: 640px)');

  function setOpen(open) {
    body.classList.toggle('is-nav-open', open);
    burger.setAttribute('aria-expanded', open ? 'true' : 'false');
  }
  function close() { setOpen(false); }
  function toggle() { setOpen(!body.classList.contains('is-nav-open')); }

  burger.addEventListener('click', function (e) {
    e.preventDefault();
    toggle();
  });
  if (scrim) scrim.addEventListener('click', close);
  nav.addEventListener('click', function (e) {
    if (e.target.closest('a.nav-link')) close();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && body.classList.contains('is-nav-open')) close();
  });
  // cierra al salir de mobile para no dejar el body bloqueado
  if (mql.addEventListener) {
    mql.addEventListener('change', function (e) { if (!e.matches) close(); });
  } else if (mql.addListener) {
    mql.addListener(function (e) { if (!e.matches) close(); });
  }
})();
