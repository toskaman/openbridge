/* OpenBridge interface language (English / French).
   The interface is written in English; in French, every text node and the placeholder / aria-label / title
   attributes are translated from /i18n/fr.json (exact sentences, then a few patterns for sentences with numbers or
   names). New text added by the app is translated as it appears. The choice is a per-browser convenience
   (localStorage), defaulting to the browser's language. */
(function () {
  'use strict';
  var KEY = 'ob.lang', lang = null;
  try { lang = localStorage.getItem(KEY); } catch (e) { lang = null; }
  if (lang !== 'fr' && lang !== 'en') lang = (navigator.language || 'en').toLowerCase().indexOf('fr') === 0 ? 'fr' : 'en';
  var api = window.OBI18N = {
    lang: lang,
    set: function (l) { try { localStorage.setItem(KEY, l); } catch (e) { /* private window: this page only */ } location.reload(); },
    t: function (s) { return s; }
  };
  function wireSwitch() {
    var bs = document.querySelectorAll('[data-lang]');
    for (var i = 0; i < bs.length; i++) {
      bs[i].setAttribute('aria-pressed', String(bs[i].getAttribute('data-lang') === lang));
      bs[i].addEventListener('click', function (e) { var l = e.currentTarget.getAttribute('data-lang'); if (l !== lang) api.set(l); });
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', wireSwitch); else wireSwitch();
  if (lang !== 'fr') return;
  var root = document.documentElement;
  root.lang = 'fr';
  root.classList.add('i18n-pending');
  var dict = null, pats = [], ATTRS = ['placeholder', 'aria-label', 'title'], SKIP = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, CODE: 1, PRE: 1 };
  function tr(s) {
    var k = s.trim();
    if (!k || !dict) return null;
    var v = dict[k];
    if (v != null) return v === k ? null : s.replace(k, function () { return v; });
    for (var i = 0; i < pats.length; i++) {
      var m = pats[i][0].exec(k);
      if (m) {
        // $1 keeps the captured text; {1} translates it first when the dictionary knows it
        var out = pats[i][1].replace(/\$(\d)|\{(\d)\}/g, function (_, raw, sub) { return raw ? (m[raw] || '') : (tr(m[sub] || '') || m[sub] || ''); });
        return out === k ? null : s.replace(k, function () { return out; });
      }
    }
    return null;
  }
  api.t = function (s) { return tr(s) || s; };
  function fixText(n) {
    if (n.parentNode && SKIP[n.parentNode.nodeName]) return;
    var v = tr(n.nodeValue);
    if (v !== null && v !== n.nodeValue) n.nodeValue = v;
  }
  function fixAttrs(el) {
    for (var i = 0; i < ATTRS.length; i++) {
      var a = el.getAttribute && el.getAttribute(ATTRS[i]);
      if (a) { var v = tr(a); if (v !== null && v !== a) el.setAttribute(ATTRS[i], v); }
    }
  }
  function walk(node) {
    if (node.nodeType === 3) { fixText(node); return; }
    if (node.nodeType !== 1 || SKIP[node.nodeName]) return;
    fixAttrs(node);
    var w = document.createTreeWalker(node, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, null);
    var n;
    while ((n = w.nextNode())) { if (n.nodeType === 3) fixText(n); else fixAttrs(n); }
  }
  function start(d) {
    dict = d.strings || {};
    pats = (d.patterns || []).map(function (p) { return [new RegExp('^' + p[0] + '$'), p[1]]; });
    walk(document.body);
    if (document.title) { var t = tr(document.title); if (t) document.title = t; }
    root.classList.remove('i18n-pending');
    new MutationObserver(function (ms) {
      for (var i = 0; i < ms.length; i++) {
        var m = ms[i];
        if (m.type === 'characterData') fixText(m.target);
        else if (m.type === 'attributes') fixAttrs(m.target);
        else for (var j = 0; j < m.addedNodes.length; j++) walk(m.addedNodes[j]);
      }
    }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }
  setTimeout(function () { root.classList.remove('i18n-pending'); }, 1500);   // never keep the page hidden
  var ready = fetch('/i18n/fr.json', { credentials: 'same-origin' }).then(function (r) { return r.json(); });
  function go() { ready.then(start, function () { root.classList.remove('i18n-pending'); }); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go); else go();
})();
