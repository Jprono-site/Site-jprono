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
