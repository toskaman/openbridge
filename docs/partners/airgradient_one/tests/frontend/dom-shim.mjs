// Minimal dependency-free DOM shim: enough of the DOM for src/ui/airquality.js.
// No third-party package, no browser: this is a deterministic in-process double, used only in tests.
// It is deliberately small: elements, text nodes, attributes, class lists, dataset, events,
// querySelector/querySelectorAll for the simple selectors the module actually uses.

class ShimNode {
  constructor(doc) {
    this.ownerDocument = doc;
    this.parentNode = null;
    this.childNodes = [];
  }
  append(...kids) {
    for (const kid of kids) {
      const node = typeof kid === 'string' ? this.ownerDocument.createTextNode(kid) : kid;
      if (node.parentNode) node.parentNode.removeChild(node);
      node.parentNode = this;
      this.childNodes.push(node);
    }
    return this;
  }
  appendChild(kid) { return this.append(kid); }
  removeChild(kid) {
    const i = this.childNodes.indexOf(kid);
    if (i >= 0) this.childNodes.splice(i, 1);
    kid.parentNode = null;
    return kid;
  }
  replaceChildren(...kids) {
    for (const kid of this.childNodes) kid.parentNode = null;
    this.childNodes = [];
    return this.append(...kids);
  }
  get textContent() {
    return this.childNodes.map((k) => k.textContent).join('');
  }
  set textContent(value) {
    for (const kid of this.childNodes) kid.parentNode = null;
    this.childNodes = [];
    if (value !== '' && value !== null && value !== undefined) this.append(String(value));
  }
  contains(other) {
    for (let n = other; n; n = n.parentNode) if (n === this) return true;
    return false;
  }
}

class ShimText extends ShimNode {
  constructor(doc, value) {
    super(doc);
    this.nodeType = 3;
    this.nodeValue = String(value);
    this.data = this.nodeValue;
  }
  get textContent() { return this.nodeValue; }
  set textContent(v) { this.nodeValue = String(v); this.data = this.nodeValue; }
}

const VOID_ATTRS = new Set(['hidden', 'checked', 'disabled', 'selected', 'autofocus']);

class ShimElement extends ShimNode {
  constructor(doc, tagName) {
    super(doc);
    this.nodeType = 1;
    this.tagName = String(tagName).toUpperCase();
    this.attributes = new Map();
    this.dataset = new Proxy({}, {
      get: (_t, key) => this.attributes.get('data-' + camelToDashes(String(key))),
      set: (_t, key, value) => { this.attributes.set('data-' + camelToDashes(String(key)), String(value)); return true; },
      has: (_t, key) => this.attributes.has('data-' + camelToDashes(String(key))),
      deleteProperty: (_t, key) => { this.attributes.delete('data-' + camelToDashes(String(key))); return true; },
    });
    this.listeners = new Map();
    this._className = '';
    this._value = '';
    this._checked = false;
    this._style = {};
  }

  // --- attributes -------------------------------------------------------
  setAttribute(name, value) {
    if (value === null || value === undefined) return void this.removeAttribute(name);
    this.attributes.set(String(name), String(value));
    if (name === 'class') this._className = String(value);
    if (name === 'value') this._value = String(value);
  }
  getAttribute(name) {
    if (name === 'class') return this._className || null;
    if (name === 'value') return this._value;
    const v = this.attributes.get(String(name));
    return v === undefined ? null : v;
  }
  hasAttribute(name) {
    if (name === 'class') return !!this._className;
    return this.attributes.has(String(name)) || (name === 'value' && this._value !== '');
  }
  removeAttribute(name) {
    this.attributes.delete(String(name));
    if (name === 'class') this._className = '';
  }

  // --- properties used by the module ------------------------------------
  get className() { return this._className; }
  set className(v) { this._className = String(v); this.attributes.set('class', String(v)); }
  get classList() {
    const el = this;
    const parts = () => el._className.split(/\s+/).filter(Boolean);
    const write = (list) => { el.className = list.join(' '); };
    return {
      add: (...names) => write([...new Set([...parts(), ...names])]),
      remove: (...names) => write(parts().filter((c) => !names.includes(c))),
      contains: (name) => parts().includes(name),
      toggle: (name, force) => {
        const has = parts().includes(name);
        const want = force === undefined ? !has : !!force;
        if (want && !has) write([...parts(), name]);
        if (!want && has) write(parts().filter((c) => c !== name));
        return want;
      },
      get length() { return parts().length; },
      item: (i) => parts()[i] || null,
    };
  }
  get style() { return this._style; }
  get id() { return this.attributes.get('id') || ''; }
  set id(v) { this.attributes.set('id', String(v)); }
  get value() { return this._value; }
  set value(v) { this._value = String(v); }
  get checked() { return this._checked; }
  set checked(v) { this._checked = !!v; }
  get hidden() { return this.attributes.has('hidden') && this.attributes.get('hidden') !== 'false'; }
  set hidden(v) { if (v) this.attributes.set('hidden', ''); else this.attributes.delete('hidden'); }
  get disabled() { return this.attributes.has('disabled'); }
  set disabled(v) { if (v) this.attributes.set('disabled', ''); else this.attributes.delete('disabled'); }
  get title() { return this.attributes.get('title') || ''; }
  set title(v) { this.attributes.set('title', String(v)); }
  get type() { return this.attributes.get('type') || ''; }
  get innerHTML() { return this._innerHTML || ''; }
  set innerHTML(v) { this._innerHTML = String(v); this.childNodes = []; }

  focus() { this.ownerDocument.activeElement = this; }
  blur() { if (this.ownerDocument.activeElement === this) this.ownerDocument.activeElement = null; }

  // --- events ------------------------------------------------------------
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(fn);
  }
  removeEventListener(type, fn) {
    const list = this.listeners.get(type) || [];
    const i = list.indexOf(fn);
    if (i >= 0) list.splice(i, 1);
  }
  dispatchEvent(event) {
    event.target = event.target || this;
    event.currentTarget = this;
    for (const fn of (this.listeners.get(event.type) || []).slice()) fn.call(this, event);
    return !event.defaultPrevented;
  }
  click() {
    const ev = new ShimEvent('click');
    this.dispatchEvent(ev);
    return ev;
  }

  // --- queries -----------------------------------------------------------
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  querySelectorAll(sel) {
    const out = [];
    const walk = (node) => {
      for (const kid of node.childNodes) {
        if (kid.nodeType !== 1) continue;
        if (matches(kid, sel)) out.push(kid);
        walk(kid);
      }
    };
    walk(this);
    return out;
  }
}

function camelToDashes(key) { return key.replace(/[A-Z]/g, (c) => '-' + c.toLowerCase()); }

function matches(el, selector) {
  // Descendant combinators only ("A B", whitespace-separated); no child/sibling combinators are used by the page.
  const groups = String(selector).split(',').map((s) => s.trim()).filter(Boolean);
  for (const group of groups) {
    const parts = group.split(/\s+/).filter(Boolean);
    if (matchParts(el, parts)) return true;
  }
  return false;
}

function matchParts(el, parts) {
  if (!matchCompound(el, parts[parts.length - 1])) return false;
  let remaining = parts.slice(0, -1);
  for (let node = el.parentNode; node && remaining.length; node = node.parentNode) {
    if (node.nodeType !== 1) continue;
    if (matchCompound(node, remaining[remaining.length - 1])) remaining = remaining.slice(0, -1);
  }
  return remaining.length === 0;
}

function matchCompound(el, part) {
  const m = /^([a-zA-Z][a-zA-Z0-9-]*|\*)?((?:[.#][^.#[\s]+)*)((?:\[[^\]]+\])*)$/.exec(part);
  if (!m) return false;
  const [, tag, classesAndIds, attrs] = m;
  if (tag && tag !== '*' && el.tagName !== tag.toUpperCase()) return false;
  for (const token of classesAndIds.match(/[.#][^.#]+/g) || []) {
    if (token[0] === '.' && !el.classList.contains(token.slice(1))) return false;
    if (token[0] === '#' && el.id !== token.slice(1)) return false;
  }
  for (const token of attrs.match(/\[[^\]]+\]/g) || []) {
    const body = token.slice(1, -1);
    const eq = body.indexOf('=');
    const name = (eq < 0 ? body : body.slice(0, eq)).trim();
    if (!el.hasAttribute(name)) return false;
  }
  return true;
}

class ShimEvent {
  constructor(type, init = {}) {
    this.type = type;
    this.detail = init.detail;
    this.defaultPrevented = false;
    this.target = null;
    this.currentTarget = null;
  }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() {}
}

class ShimDocument extends ShimNode {
  constructor() {
    super(null);
    this.ownerDocument = this;
    this.nodeType = 9;
    this.hidden = false;
    this.readyState = 'complete';
    this.activeElement = null;
    this.documentElement = new ShimElement(this, 'html');
    this.body = new ShimElement(this, 'body');
    this.documentElement.append(this.body);
    this.childNodes = [this.documentElement];
    this.listeners = new Map();
    this.title = '';
  }
  createElement(tag) { return new ShimElement(this, tag); }
  createTextNode(value) { return new ShimText(this, value); }
  getElementById(id) { return this.querySelector('#' + id); }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(fn);
  }
  removeEventListener(type, fn) {
    const list = this.listeners.get(type) || [];
    const i = list.indexOf(fn);
    if (i >= 0) list.splice(i, 1);
  }
  dispatchEvent(event) {
    event.currentTarget = this;
    for (const fn of (this.listeners.get(event.type) || []).slice()) fn.call(this, event);
    return !event.defaultPrevented;
  }
  querySelector(sel) { return this.body.querySelector(sel) || (matches(this.documentElement, sel) ? this.documentElement : null); }
  querySelectorAll(sel) { return this.body.querySelectorAll(sel); }
}

/**
 * Build a sandbox in which src/ui/airquality.js can run.
 * `route(path, {method, body})` returns {ok, status, json} like a Response.
 */
export function createSandbox({ route, lang = 'en', hostId = 'air-root' } = {}) {
  const document = new ShimDocument();
  const root = document.createElement('div');
  root.id = hostId;
  document.body.append(root);

  const calls = [];
  const fetch = async (path, init = {}) => {
    const method = init.method || 'GET';
    calls.push({ path: String(path), method, body: init.body ? JSON.parse(init.body) : null });
    const answer = await route(String(path), { method, body: init.body ? JSON.parse(init.body) : null });
    return {
      ok: answer.ok !== false,
      status: answer.status || (answer.ok === false ? 500 : 200),
      json: async () => answer.json,
    };
  };

  const timers = [];
  const localStorageData = new Map();
  const dispatched = [];

  const window = {
    OBI18N: { lang },
    OBAirQuality: null,
  };

  const sandbox = {
    window,
    document,
    Node: ShimNode,
    fetch,
    localStorage: {
      getItem: (k) => (localStorageData.has(k) ? localStorageData.get(k) : null),
      setItem: (k, v) => localStorageData.set(k, String(v)),
      removeItem: (k) => localStorageData.delete(k),
    },
    CustomEvent: class extends ShimEvent {
      constructor(type, init = {}) { super(type, init); }
    },
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    clearTimeout: () => {},
    console,
  };
  sandbox.globalThis = sandbox;
  sandbox.window.document = document;

  document.addEventListener = document.addEventListener.bind(document);
  const originalDispatch = document.dispatchEvent.bind(document);
  // Custom events dispatched on document (ob:airvoice) are recorded for shell.js integration checks.
  document.dispatchEvent = (ev) => { dispatched.push(ev); return originalDispatch(ev); };

  return {
    sandbox, document, window, root, calls, timers, dispatched,
    /** Run a task list to a stable state (the module's async functions settle on microtasks). */
    flush: () => new Promise((r) => setImmediate(r)),
    el: (sel) => document.querySelector(sel),
  };
}

export { ShimNode, ShimElement, ShimDocument };
