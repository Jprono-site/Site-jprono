/* JPRONO — scripts du site (aucune dépendance, aucune donnée envoyée à un serveur)
   1. Menu mobile  2. Copie des codes promo  3. Préparation d'un message WhatsApp dépôt/retrait */
(function () {
  'use strict';
  var WA = document.documentElement.getAttribute('data-wa') || '';

  /* Petit message de confirmation (lu par les lecteurs d'écran via role=status) */
  var toast = document.getElementById('toast');
  var toastTimer;
  function notify(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.classList.remove('show'); }, 2600);
  }

  /* 1. Menu mobile */
  var menuBtn = document.getElementById('menu-btn');
  var nav = document.getElementById('main-nav');
  if (menuBtn && nav) {
    function setMenu(open) {
      nav.classList.toggle('open', open);
      menuBtn.setAttribute('aria-expanded', String(open));
      menuBtn.querySelector('.menu-label').textContent = open ? 'Fermer' : 'Menu';
    }
    menuBtn.addEventListener('click', function () { setMenu(menuBtn.getAttribute('aria-expanded') !== 'true'); });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && nav.classList.contains('open')) { setMenu(false); menuBtn.focus(); }
    });
    nav.addEventListener('click', function (e) { if (e.target.closest('a')) setMenu(false); });
  }

  /* 2. Copie des codes promo */
  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }
  Array.prototype.forEach.call(document.querySelectorAll('[data-copy]'), function (btn) {
    btn.addEventListener('click', function () {
      var code = btn.getAttribute('data-copy');
      var done = function () { notify('Code ' + code + ' copié ✓'); btn.textContent = 'Copié ✓'; setTimeout(function () { btn.textContent = 'Copier le code ' + code; }, 2000); };
      var fail = function () { notify('Copie impossible : notez le code ' + code); };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(code).then(done, function () { fallbackCopy(code) ? done() : fail(); });
      } else { fallbackCopy(code) ? done() : fail(); }
    });
  });

  /* 3. Formulaire dépôt / retrait → message WhatsApp prérempli
     Rien n'est enregistré ni envoyé par le site : le message s'ouvre dans WhatsApp, le visiteur choisit de l'envoyer. */
  var form = document.getElementById('wa-form');
  if (form && WA) {
    var status = document.getElementById('wa-status');
    function showError(id, msg) {
      var el = document.getElementById(id + '-error');
      var input = form.querySelector('[name="' + id + '"]');
      if (el) { el.textContent = msg; el.classList.toggle('show', !!msg); }
      if (input && input.type !== 'radio') input.setAttribute('aria-invalid', msg ? 'true' : 'false');
    }
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var op = form.querySelector('input[name="operation"]:checked');
      var book = form.elements.bookmaker.value;
      var id = form.elements.joueur.value.trim();
      var firstBad = null;

      showError('operation', op ? '' : 'Choisissez « Dépôt » ou « Retrait ».');
      if (!op) firstBad = firstBad || form.querySelector('input[name="operation"]');
      showError('bookmaker', book ? '' : 'Choisissez votre bookmaker.');
      if (!book) firstBad = firstBad || form.elements.bookmaker;
      var idOk = /^[A-Za-z0-9]{4,20}$/.test(id);
      showError('joueur', idOk ? '' : (id ? 'L\'identifiant doit contenir 4 à 20 lettres ou chiffres, sans espace.' : 'Indiquez votre identifiant de compte joueur.'));
      if (!idOk) firstBad = firstBad || form.elements.joueur;

      if (firstBad) {
        status.className = 'status ko show';
        status.innerHTML = '<p><strong>Formulaire incomplet.</strong> Corrigez les champs signalés puis réessayez.</p>';
        firstBad.focus();
        return;
      }
      var text = 'Bonjour JPRONO, je souhaite faire un ' + op.value.toLowerCase() + ' sur ' + book + '. Mon ID joueur : ' + id + '.';
      var url = 'https://wa.me/' + WA + '?text=' + encodeURIComponent(text);
      status.className = 'status ok show';
      status.innerHTML = '';
      var p1 = document.createElement('p');
      p1.innerHTML = '<strong>Votre message est prêt.</strong> WhatsApp s\'ouvre : vérifiez le message puis appuyez sur Envoyer. Indiquez le montant directement dans la discussion.';
      var a = document.createElement('a');
      a.className = 'btn btn-wa btn-sm'; a.href = url; a.target = '_blank'; a.rel = 'noopener';
      a.textContent = 'WhatsApp ne s\'est pas ouvert ? Cliquez ici';
      status.appendChild(p1); status.appendChild(a);
      status.focus();
      window.open(url, '_blank', 'noopener');
    });
  }
})();

/* 4. Centre des matchs : jours, filtres, recherche, favoris (enregistrés seulement sur l'appareil du visiteur) */
(function () {
  'use strict';
  var mc = document.getElementById('matchs');
  if (!mc) return;
  document.documentElement.classList.add('js');
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || mc).querySelectorAll(sel)); };
  var OFF = { PST: 1, CANC: 1, ABD: 1, SUSP: 1, AWD: 1, WO: 1 };
  var favs = [];
  try { favs = JSON.parse(localStorage.getItem('jprono-favoris') || '[]') || []; } catch (e) { favs = []; }
  function saveFavs() { try { localStorage.setItem('jprono-favoris', JSON.stringify(favs)); } catch (e) {} }
  var state = { f: 'all', lg: 'all', q: '' };
  var iso = function (d) { return d.toISOString().slice(0, 10); }; // Ouagadougou = heure GMT
  var now = new Date(), today = iso(now);

  /* Libellés « Hier / Aujourd'hui / Demain » et jour sélectionné par défaut */
  var dates = $$('.mc-date');
  var names = {}; names[iso(new Date(now - 864e5))] = 'Hier'; names[today] = "Aujourd'hui"; names[iso(new Date(+now + 864e5))] = 'Demain';
  dates.forEach(function (b) { if (names[b.dataset.date]) b.querySelector('small').textContent = names[b.dataset.date]; });
  var list = dates.map(function (b) { return b.dataset.date; });
  state.date = list.indexOf(today) > -1 ? today : (list.filter(function (d) { return d > today; })[0] || list[list.length - 1]);

  function status(el) {
    var code = el.dataset.code;
    if (OFF[code]) return 'off';
    var diff = (now - new Date(el.dataset.ko)) / 6e4;
    if (code === 'FT' || diff > 115) return 'done';
    return diff >= 0 ? 'live' : 'up';
  }
  function paintStatus() {
    now = new Date();
    $$('.mc-row').forEach(function (r) {
      var s = status(r), st = r.querySelector('.mc-st');
      r.dataset.s = s;
      st.className = 'mc-st ' + s;
      if (s === 'live') st.textContent = 'En cours';
      else if (s === 'done') st.textContent = 'Terminé';
      else if (s === 'up') st.textContent = r.dataset.ko.slice(11, 16);
    });
  }

  function apply() {
    var shown = 0, lgsOfDay = {};
    dates.forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.date === state.date)); });
    $$('.mc-group').forEach(function (g) {
      var dayOk = g.dataset.date === state.date;
      if (dayOk) lgsOfDay[g.dataset.lg] = 1;
      var n = 0;
      $$('.mc-row', g).forEach(function (r) {
        var ok = dayOk && (state.lg === 'all' || g.dataset.lg === state.lg) &&
          (state.f === 'all' || (state.f === 'fav' ? favs.indexOf(r.dataset.fid) > -1 : r.dataset.s === state.f)) &&
          (!state.q || r.dataset.q.indexOf(state.q) > -1);
        r.hidden = !ok; if (ok) n++;
      });
      g.hidden = !n; shown += n;
      g.querySelector('.mc-count').textContent = n;
    });
    $$('.mc-chip').forEach(function (c) {
      c.hidden = c.dataset.lg !== 'all' && !lgsOfDay[c.dataset.lg];
      c.setAttribute('aria-pressed', String(c.dataset.lg === state.lg));
    });
    var feats = $$('.mc-feat'), nf = 0;
    feats.forEach(function (f) { var ok = f.dataset.date === state.date; f.hidden = !ok; if (ok) nf++; });
    mc.querySelector('.mc-h').hidden = !nf;
    mc.querySelector('.mc-feats').hidden = !nf;
    mc.querySelector('.mc-empty').hidden = shown > 0;
  }

  dates.forEach(function (b) { b.addEventListener('click', function () { state.date = b.dataset.date; state.lg = 'all'; apply(); }); });
  $$('.mc-f').forEach(function (b) {
    b.addEventListener('click', function () {
      state.f = b.dataset.f;
      $$('.mc-f').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
      apply();
    });
  });
  $$('.mc-chip').forEach(function (c) { c.addEventListener('click', function () { state.lg = c.dataset.lg; apply(); }); });
  var q = document.getElementById('mc-q');
  if (q) q.addEventListener('input', function () { state.q = q.value.trim().toLowerCase(); apply(); });
  $$('.mc-row').forEach(function (r) {
    var star = r.querySelector('.mc-star'), id = r.dataset.fid;
    var label = star.getAttribute('aria-label').replace('Ajouter ', '').replace(' aux favoris', '');
    function paint() {
      var on = favs.indexOf(id) > -1;
      star.setAttribute('aria-pressed', String(on));
      star.setAttribute('aria-label', (on ? 'Retirer ' : 'Ajouter ') + label + (on ? ' des favoris' : ' aux favoris'));
    }
    paint();
    star.addEventListener('click', function () {
      var i = favs.indexOf(id);
      if (i > -1) favs.splice(i, 1); else favs.push(id);
      saveFavs(); paint(); if (state.f === 'fav') apply();
    });
  });
  paintStatus(); apply();
  setInterval(function () { paintStatus(); apply(); }, 60000);
})();
