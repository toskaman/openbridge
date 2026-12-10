// Shared fixtures for the air-quality UI tests.
// The module under test is the shipped src/ui/airquality.js, unmodified, executed in a DOM shim.
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import { createSandbox } from './dom-shim.mjs';

// UI_ROOT lets the suite run from inside the repository (default) or from an audit workspace (env var).
// Accept both MSYS-style (/e/Repo) and Windows-style (E:/Repo) roots.
const normalizeRoot = (p) => {
  const m = /^\/([a-zA-Z])\/(.*)$/.exec(String(p));
  return m ? `${m[1].toUpperCase()}:/${m[2]}` : String(p);
};

// Walk up from this file until the shipped UI source is found, so the suite runs from any location
// (an audit workspace, the dossier, or a checkout with a different depth).
const findRoot = () => {
  let dir = fileURLToPath(new URL('.', import.meta.url));
  for (let i = 0; i < 8; i += 1) {
    if (existsSync(path.join(dir, 'src', 'ui', 'airquality.js'))) return dir;
    dir = path.dirname(dir);
  }
  throw new Error('could not locate the repository root from ' + import.meta.url);
};

export const UI_ROOT = process.env.UI_ROOT
  ? normalizeRoot(process.env.UI_ROOT)
  : findRoot();

export const SRC = {
  js: `${UI_ROOT}/src/ui/airquality.js`,
  html: `${UI_ROOT}/src/ui/index.html`,
  css: `${UI_ROOT}/src/ui/style.css`,
  i18n: `${UI_ROOT}/src/ui/i18n/fr.json`,
  server: `${UI_ROOT}/src/server.py`,
  py: `${UI_ROOT}/src/airquality.py`,
};

export const read = (path) => readFileSync(path, 'utf8');
export const JS_SOURCE = read(SRC.js);

const SENTENCES = {
  pm25: {
    fr: "Quelqu'un vape ou fume : les particules fines sont à plus de 500 µg/m³. Il faut aérer.",
    en: "Someone is vaping or smoking: fine particles are above 500 µg/m³. Air the room.",
  },
  co2: {
    fr: 'Il y a beaucoup de CO2 et pas assez d’air frais : il faut aérer la pièce.',
    en: 'There is a lot of CO2 and not enough fresh air: air the room.',
  },
  co2_danger: {
    fr: 'Danger : bien trop de CO2 dans la pièce (1\u202f925 ppm). Ouvrez tout maintenant.',
    en: 'Danger: far too much CO2 in the room (1,925 ppm). Open everything now.',
  },
};

const TITLES = { pm25: { fr: 'Alerte PM2.5', en: 'PM2.5 alert' }, co2: { fr: 'Alerte CO2', en: 'CO2 alert' }, 'co2-danger': { fr: 'Danger CO2', en: 'CO2 danger' } };

export function alert(key, level, value) {
  const kind = key === 'co2' && level === 'danger' ? 'co2-danger' : key;
  return {
    key,
    metric: key === 'pm25' ? 'pm02' : 'rco2',
    level,
    value,
    threshold: level === 'danger' ? 1800 : key === 'pm25' ? 500 : 1500,
    title: TITLES[kind],
    text: SENTENCES[key],
    say: SENTENCES[key],
  };
}

export function examples() {
  return [
    Object.assign(alert('pm25', 'warning', 721), { label: { fr: 'PM2.5 · au-dessus de 500 µg/m³', en: 'PM2.5 · above 500 µg/m³' }, example: true }),
    Object.assign(alert('co2', 'warning', 1683), { label: { fr: 'CO2 · au-dessus de 1\u202f500 ppm', en: 'CO2 · above 1,500 ppm' }, example: true }),
    Object.assign(alert('co2', 'danger', 1925), { label: { fr: 'CO2 · à partir de 1\u202f800 ppm', en: 'CO2 · from 1,800 ppm' }, example: true }),
  ];
}

export function snapshot(over = {}) {
  return Object.assign({
    ok: true,
    online: true,
    host: '192.168.1.50',
    device: 'AirGradient ONE',
    model: 'I-9PSL',
    firmware: '3.3.5',
    read_at: 1797000000,
    age_s: 4.2,
    error: null,
    metrics: { pm02: 12.4, rco2: 640, atmp: 21.5, rhum: 44 },
    thresholds: { pm25: 500, co2: 1500, co2_danger: 1800 },
    state: 'ok',
    alerts: [],
    examples: examples(),
    config: { host: '', enabled: true, poll_s: 15, repeat_s: 300, phone_alerts: true },
    tts: {
      languages: {
        fr: { voice: 'fr_FR-siwis-medium', label: 'Français (Piper)', installed: true, bytes: 64000000, engine: 'piper' },
        en: { voice: 'en_US-amy-medium', label: 'English (Piper)', installed: false, bytes: 0, engine: 'sapi' },
      },
      cache: 'C:/tts/cache',
      voices: 'C:/tts/voices',
    },
  }, over);
}

export function voiceStatus(over = {}) {
  return Object.assign({
    enabled: true,
    auto: true,
    volume: 80,
    lang: 'fr',
    configured: true,
    available: true,
    backend: 'winsapi',
    speaking: false,
    last_text: null,
    last_lang: null,
    last_at: null,
    error: null,
    // /api/voice.voices is tts.status(): both languages are always listed.
    voices: {
      languages: {
        fr: { voice: 'fr_FR-siwis-medium', installed: true, bytes: 64000000, label: 'Français (Piper)', engine: 'piper' },
        en: { voice: 'en_US-amy-medium', installed: false, bytes: 0, label: 'English (Piper)', engine: 'sapi' },
      },
      cache: 'C:/tts/cache',
      voices: 'C:/tts/voices',
    },
  }, over);
}

/**
 * Load the shipped module in a fresh sandbox.
 * `overrides` maps path -> handler(path, {method, body, calls}) returning {ok, status, json}.
 */
export async function boot({ lang = 'en', snapshotData = snapshot(), voice = voiceStatus({ lang }), overrides = {} } = {}) {
  const routes = Object.assign({
    '/api/airquality': () => ({ json: snapshotData }),
    '/api/voice': () => ({ json: voice }),
    '/api/session': () => ({ json: { csrf_token: 'csrf-test' } }),
    // The page syncs the interface language into the PC player on load; default: accept it.
    '/api/voice/settings': (path, req) => ({ json: Object.assign({}, voice, req.body || {}) }),
  }, overrides);
  const sb = createSandbox({
    lang,
    route: (path, req) => {
      const handler = routes[path];
      if (!handler) return Promise.resolve({ ok: false, status: 404, json: { error: 'not found' } });
      return Promise.resolve(handler(path, req, sb.calls));
    },
  });
  // index.html:263 ships the "Read now" button beside the view head; the module wires it by id.
  const readBtn = sb.document.createElement('button');
  readBtn.id = 'air-read';
  readBtn.className = 'secondary';
  readBtn.setAttribute('type', 'button');
  readBtn.textContent = 'Read now';
  sb.document.body.append(readBtn);
  vm.createContext(sb.sandbox);
  vm.runInContext(JS_SOURCE, sb.sandbox, { filename: 'src/ui/airquality.js' });
  await settle(sb);
  return sb;
}

/** Drain microtasks until quiet, so awaited fetch chains inside the module finish. */
export async function settle(sb, rounds = 40) {
  for (let i = 0; i < rounds; i++) await new Promise((r) => setImmediate(r));
  return sb;
}

export const text = (sb, sel) => {
  const el = sb.el(sel);
  return el ? el.textContent : null;
};

export const cards = (sb) => sb.document.querySelectorAll('#air-stats .stat');

// The module calls its own async functions from start()/schedule(); capture (do not crash) rejections.
export const rejections = [];
process.on('unhandledRejection', (reason) => { rejections.push(reason); });

/** i18n/fr.json, as shipped. */
export function frDict() {
  return JSON.parse(read(SRC.i18n));
}

/**
 * The exact rule of src/ui/i18n.js: trim, exact dictionary hit, else the first pattern that matches.
 * Returns the input untouched when nothing matches (that is how an untranslated string survives).
 */
export function makeTranslator(dict) {
  const patterns = (dict.patterns || []).map(([from, to]) => [new RegExp('^' + from + '$'), to]);
  return (raw) => {
    const key = String(raw).trim();
    if (!key) return raw;
    if (dict.strings[key] != null) return dict.strings[key] === key ? raw : String(raw).replace(key, dict.strings[key]);
    for (const [re, to] of patterns) {
      if (re.test(key)) {
        const out = key.replace(re, to);
        return out === key ? raw : String(raw).replace(key, out);
      }
    }
    return raw;
  };
}

/** Apply the translator to every text node and to placeholder / aria-label / title, as i18n.js does. */
export function translateTree(node, translate) {
  for (const kid of node.childNodes || []) {
    if (kid.nodeType === 3) kid.nodeValue = translate(kid.nodeValue);
    else if (kid.nodeType === 1) {
      for (const attr of ['placeholder', 'aria-label', 'title']) {
        const value = kid.getAttribute(attr);
        if (value) kid.setAttribute(attr, translate(value));
      }
      translateTree(kid, translate);
    }
  }
}

/** Collect every English-looking sentence the page shows in French mode (translator applied). */
export function englishLeaks(sb, translate) {
  const leaks = new Set();
  const walk = (node) => {
    for (const kid of node.childNodes || []) {
      if (kid.nodeType === 3) {
        const v = kid.nodeValue.trim();
        if (v.length > 3 && translate(v) === v && /[A-Za-z]/.test(v) && !/[àâçéèêëîïôûùüÿœ]/.test(v)) leaks.add(v);
      } else if (kid.nodeType === 1) {
        for (const attr of ['placeholder', 'aria-label', 'title']) {
          const v = kid.getAttribute(attr);
          if (v && v.trim().length > 3 && translate(v) === v && !/[àâçéèêëîïôûùüÿœ]/.test(v)) leaks.add(attr + '=' + v);
        }
        walk(kid);
      }
    }
  };
  walk(sb.root);
  return [...leaks].sort();
}

/**
 * Walk two renders of the same tree side by side and return the text nodes / named attributes
 * whose English and French values are identical. That is exactly the set of strings the page
 * left untranslated (the module builds French inline; anything identical means it has no FR branch).
 */
export function untranslatedPairs(rootEn, rootFr) {
  const flat = (node, path = '', out = []) => {
    (node.childNodes || []).forEach((kid, i) => {
      const p = `${path}/${i}`;
      if (kid.nodeType === 3) out.push({ path: p, text: kid.nodeValue.trim(), kind: 'text' });
      else if (kid.nodeType === 1) {
        for (const attr of ['placeholder', 'aria-label', 'title']) {
          const v = kid.getAttribute(attr);
          if (v) out.push({ path: `${p}@${attr}`, text: v.trim(), kind: attr });
        }
        flat(kid, p, out);
      }
    });
    return out;
  };
  const en = new Map(flat(rootEn).map((n) => [n.path, n]));
  const out = [];
  for (const fr of flat(rootFr)) {
    const other = en.get(fr.path);
    if (!other) continue;
    if (fr.text === other.text && fr.text.length > 3 && /[A-Za-zÀ-ÿ]/.test(fr.text)) out.push(fr.text);
  }
  return out;
}
