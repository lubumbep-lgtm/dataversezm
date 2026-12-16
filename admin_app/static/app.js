// Small progressive enhancements. Every page still works without this file.
(function () {
  // --- Menu sheet on narrow screens: opens from its button, closes back into it ---
  var body = document.body;
  var btn = document.querySelector('.menu-btn');
  var scrim = document.querySelector('.scrim');
  function setMenu(open) {
    body.classList.toggle('menu-open', open);
    if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }
  if (btn) {
    btn.addEventListener('click', function () { setMenu(!body.classList.contains('menu-open')); });
    if (scrim) scrim.addEventListener('pointerdown', function () { setMenu(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setMenu(false); });
    document.querySelectorAll('.side a').forEach(function (a) { a.addEventListener('click', function () { setMenu(false); }); });
  }

  // --- Task check: respond instantly, save in the background ---
  document.addEventListener('submit', function (e) {
    var form = e.target;
    var tick = form.querySelector('button.tick');
    if (!tick || !window.fetch) return;
    e.preventDefault();
    var row = form.closest('tr');
    var status = form.querySelector('input[name=status]');
    var data = new FormData(form);
    var nowDone = status.value === 'done';

    function apply(done) {
      row.classList.toggle('done', done);
      tick.textContent = done ? '✓' : '';
      tick.title = done ? 'Mark not done' : 'Mark done';
      status.value = done ? 'todo' : 'done';
    }
    apply(nowDone);
    row.classList.remove('ticking'); void row.offsetWidth; row.classList.add('ticking');

    fetch(form.action, { method: 'POST', body: data, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); })
      .catch(function () {
        apply(!nowDone);          // put it back, then fall back to a normal submit
        form.submit();
      });
  });
})();
