/* No external dependencies: simulated DOM smoke tests for site.js, konto.js, auth.js and modules.js. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const web = path.resolve(__dirname, '../web/js');
class Element {
  constructor(dataset = {}) {
    this.dataset = dataset;
    this.listeners = {};
    this.attrs = {};
    this.hidden = false;
    this.disabled = false;
    this.open = false;
    this.value = '';
    this.textContent = '';
    this.innerHTML = '';
    this.style = { setProperty() {}, removeProperty() {}, width: '' };
    this.classList = { add() {}, remove() {}, toggle() {} };
  }
  addEventListener(name, fn) { (this.listeners[name] ??= []).push(fn); }
  click() { for (const fn of this.listeners.click || []) fn({ target: this, preventDefault() {}, stopPropagation() {} }); }
  fire(name) { for (const fn of this.listeners[name] || []) fn({ target: this }); }
  setAttribute(key, value) { this.attrs[key] = value; }
  getAttribute(key) { return this.attrs[key]; }
  focus() {}
  scrollIntoView() {}
  getBoundingClientRect() { return { left: 0, top: 0, width: 500, height: 500 }; }
}

function environment() {
  const ids = new Map();
  const at = id => {
    if (!ids.has(id)) ids.set(id, new Element());
    return ids.get(id);
  };
  const groups = {
    '.wiki-toc a[href^="#"]': [],
    '[data-copy]': []
  };
  const emptySelectors = new Set(['.back-to-top', '.menu-button', '#navigation', '#year']);
  const document = {
    documentElement: { classList: { add() {}, remove() {} }, scrollHeight: 3000 },
    activeElement: new Element(),
    hidden: false,
    querySelector(selector) {
      if (emptySelectors.has(selector)) return null;
      if (selector.startsWith('#')) return at(selector.slice(1));
      return null;
    },
    querySelectorAll(selector) { return groups[selector] || []; },
    getElementById(id) { return at(id); },
    createElement() { return new Element(); },
    addEventListener() {}
  };
  const window = {
    matchMedia() { return { matches: true }; },
    addEventListener() {},
    scrollTo() {},
    scrollY: 0
  };
  const context = {
    document, window, navigator: { clipboard: { writeText: async () => {} } },
    performance: { now: () => 0 },
    requestAnimationFrame() {},
    addEventListener() {},
    innerWidth: 1440, innerHeight: 900, scrollY: 0,
    scrollTo() {}, HTMLElement: Element, HTMLButtonElement: Element,
    setTimeout() { return 1; }, clearTimeout() {},
    IntersectionObserver: undefined,
    console
  };
  window.setTimeout = context.setTimeout;
  return { at, groups, document, context };
}

function runScript(name, env) {
  const script = fs.readFileSync(path.join(web, name), 'utf8');
  vm.runInNewContext(script, env.context, { filename: name, timeout: 3000 });
}

function testMobileNavToggle() {
  const env = environment();
  const menu = new Element();
  menu.setAttribute('aria-expanded', 'false');
  const nav = new Element();
  const link = new Element();
  nav.querySelectorAll = () => [link];
  nav.contains = element => element === link;
  const { document } = env;
  menu.focus = () => { document.activeElement = menu; };
  let keydown;
  document.addEventListener = (name, handler) => {
    if (name === 'keydown') keydown = handler;
  };
  env.document.querySelector = selector => {
    if (selector === '.menu-button') return menu;
    if (selector === '#navigation') return nav;
    return null;
  };
  runScript('site.js', env);
  menu.click();
  assert.equal(menu.getAttribute('aria-expanded'), 'true');
  assert.equal(menu.getAttribute('aria-label'), 'Close navigation');
  menu.click();
  assert.equal(menu.getAttribute('aria-expanded'), 'false');

  menu.click();
  document.activeElement = link;
  keydown({ key: 'Tab', target: link });
  assert.equal(menu.getAttribute('aria-expanded'), 'true');
  assert.equal(document.activeElement, link);
  keydown({ key: 'Escape', target: link });
  assert.equal(menu.getAttribute('aria-expanded'), 'false');
  assert.equal(menu.getAttribute('aria-label'), 'Open navigation');
  assert.equal(document.activeElement, menu, 'Escape should return focus to the menu button');

  // An open menu must not take focus from a control outside the navigation.
  menu.click();
  const outside = new Element();
  document.activeElement = outside;
  keydown({ key: 'Escape', target: outside });
  assert.equal(menu.getAttribute('aria-expanded'), 'false');
  assert.equal(document.activeElement, outside);
}

function testCopyButton() {
  const env = environment();
  const code = new Element();
  code.innerText = 'bash xrm742.sh';
  const label = new Element();
  label.textContent = 'COPY';
  const btn = new Element({ copy: 'install-code' });
  btn.querySelector = () => label;
  env.document.getElementById = id => (id === 'install-code' ? code : new Element());
  env.document.querySelectorAll = selector => (selector === '[data-copy]' ? [btn] : []);
  runScript('site.js', env);
  btn.click();
  // No throw is sufficient; clipboard is async and stubbed.
}

function testAuthToggle() {
  const run = (auth, extra = {}) => {
    const env = environment();
    const btn = new Element();
    env.document.querySelectorAll = selector => (selector === '[data-auth-toggle]' ? [btn] : []);
    const window = env.context.window;
    window.location = { href: 'main.html' };
    window.auth = auth;
    Object.assign(window, extra);
    env.context.alert = () => { window.alerted = true; };
    runScript('site.js', env);
    btn.click();
    return { window, btn };
  };
  let opened = 0;
  run({ currentUser: null }, { openAuthModal: () => { opened += 1; } });
  assert.equal(opened, 1, 'signed-out click opens the sign-in modal');

  let anchor = null;
  const signedIn = run({ currentUser: { uid: 'u1' } }, { toggleMenu: el => { anchor = el; } });
  assert.equal(anchor, signedIn.btn, 'signed-in click opens the account menu');
  assert.equal(signedIn.window.location.href, 'main.html');

  const noMenu = run({ currentUser: { uid: 'u1' } });
  assert.equal(noMenu.window.location.href, 'konto.html', 'without auth.js menu, go to the account page');

  const loading = run(undefined);
  assert.equal(loading.window.alerted, true, 'missing auth module shows a hint');
}

/* ---------- konto.js: account page ---------- */
class FakeNode {
  constructor(id = '') {
    this.id = id;
    this.dataset = {};
    this.listeners = {};
    this.style = { display: '' };
    this.hidden = false;
    this.disabled = false;
    this.checked = false;
    this.value = '';
    this.textContent = '';
    this.innerHTML = '';
    this.files = [];
  }
  addEventListener(name, fn) { (this.listeners[name] ??= []).push(fn); }
  async fire(name, event = {}) {
    for (const fn of this.listeners[name] || []) await fn({ target: this, preventDefault() {}, ...event });
  }
  click() { return this.fire('click'); }
  closest() { return this; }
  focus() {}
}

function kontoEnvironment({ auth, storage = {}, confirmAnswer = true } = {}) {
  const ids = new Map();
  const node = id => {
    if (!ids.has(id)) ids.set(id, new FakeNode(id));
    return ids.get(id);
  };
  node('konto-add-profile-card').style.display = 'none';
  node('konto-content').style.display = 'none';
  const listeners = {};
  const store = new Map(Object.entries(storage).map(([k, v]) => [k, typeof v === 'string' ? v : JSON.stringify(v)]));
  const context = {
    console,
    document: {
      getElementById: node,
      createElement: () => new FakeNode(),
      addEventListener(name, fn) { (listeners[name] ??= []).push(fn); },
    },
    localStorage: {
      getItem: key => (store.has(key) ? store.get(key) : null),
      setItem: (key, value) => { store.set(key, String(value)); },
      removeItem: key => { store.delete(key); },
    },
    navigator: { clipboard: { writeText: async () => {} } },
    confirm: () => confirmAnswer,
    setTimeout: fn => { fn(); return 1; },
    Date, JSON, Number, Object, Array, String, Error, Math,
  };
  context.window = context;
  if (auth !== undefined) context.auth = auth;
  vm.createContext(context);
  const source = fs.readFileSync(path.join(web, 'konto.js'), 'utf8');
  vm.runInContext(source, context, { filename: 'konto.js', timeout: 3000 });
  const dispatch = (user, available = true) => {
    for (const fn of listeners['mforce:auth'] || []) fn({ detail: { user, available } });
  };
  return { node, store, context, dispatch, listeners };
}

const USER = {
  uid: 'u1', email: 'ada@example.org', displayName: 'Ada Lovelace',
  metadata: { creationTime: 'Tue, 01 Oct 2024 10:00:00 GMT' },
};

function testKontoSignedOutShowsPromptImmediately() {
  const { node } = kontoEnvironment();
  assert.equal(node('auth-required').style.display, 'block');
  assert.equal(node('konto-content').style.display, 'none');
  assert.equal(node('konto-auth-status').hidden, true);
}

function testKontoFirebaseUnavailable() {
  const { node } = kontoEnvironment({ auth: { ready: true, available: false, currentUser: null } });
  assert.equal(node('auth-required').style.display, 'block');
  assert.equal(node('konto-auth-status').hidden, false);
  assert.match(node('konto-auth-status').textContent, /Firebase/);
}

function testKontoSignedInRendersAccount() {
  const env = kontoEnvironment({
    storage: { 'mforce_tutorial_progress:u1': { setup: true, recon: true, web: true, bogus: true } },
  });
  env.dispatch(USER);
  assert.equal(env.node('konto-content').style.display, 'block');
  assert.equal(env.node('auth-required').style.display, 'none');
  assert.equal(env.node('konto-since').textContent, 'Mitglied seit: 2024-10-01');
  assert.equal(env.node('konto-name').textContent, 'Ada Lovelace');
  assert.equal(env.node('konto-avatar').textContent, 'A');
  assert.equal(env.node('konto-progress-pct').textContent, '50 %');
  assert.match(env.node('konto-tutorials').innerHTML, /width:50%/);
  assert.match(env.node('konto-tutorials').innerHTML, /3 von 6 Tutorials/);
  for (const id of ['konto-add-profile', 'konto-export', 'konto-import-btn', 'konto-signout', 'konto-clear']) {
    assert.equal((env.node(id).listeners.click || []).length, 1, id + ' wired once');
  }
  env.dispatch(USER);
  assert.equal(env.node('konto-add-profile').listeners.click.length, 1, 'handlers are not wired twice');
  env.dispatch(null);
  assert.equal(env.node('konto-content').style.display, 'none');
  assert.equal(env.node('auth-required').style.display, 'block');
}

function testKontoMemberSinceUnknownWithoutMetadata() {
  const env = kontoEnvironment({ auth: { ready: true, available: true, currentUser: { uid: 'u9', email: 'x@example.org' } } });
  assert.equal(env.node('konto-since').textContent, 'Mitglied seit: unbekannt');
}

function testKontoEscapesStoredProfiles() {
  const env = kontoEnvironment({
    storage: {
      'mforce_scan_profiles:u1': [
        { id: 1, name: '<b>lab</b>', target: 'lab.example', cmd: 'bash x.sh "a"', created: '<img src=x onerror=alert(1)>' },
        { id: 2, name: '', target: 'missing-name', cmd: 'x' },
        'not-a-profile',
      ],
    },
  });
  env.dispatch(USER);
  const html = env.node('konto-profiles-tbody').innerHTML;
  assert.ok(!html.includes('<img'), 'created date is never written raw');
  assert.ok(!html.includes('<b>'), 'profile names are escaped');
  assert.ok(html.includes('&lt;b&gt;lab&lt;/b&gt;'));
  assert.ok(html.includes('&quot;a&quot;'));
  assert.equal((html.match(/<tr>/g) || []).length, 1, 'invalid profiles are dropped');
  assert.ok(!/onclick=/.test(html), 'no inline event handlers');
  assert.equal(env.node('konto-profiles-table').style.display, 'table');
}

function testKontoStorageIsPerAccountAndMigratesLegacyData() {
  const env = kontoEnvironment({
    storage: {
      mforce_scan_profiles: [{ id: 1, name: 'old', target: 'lab.example', cmd: 'bash old.sh', created: '2026-01-02' }],
      mforce_member_since: '"2026-01-01"',
    },
  });
  env.dispatch(USER);
  assert.equal(env.store.has('mforce_scan_profiles'), false, 'legacy key removed');
  assert.equal(env.store.has('mforce_member_since'), false, 'first-visit date removed');
  assert.match(env.store.get('mforce_scan_profiles:u1'), /old\.sh/);
  assert.match(env.node('konto-profiles-tbody').innerHTML, /old\.sh/);
  env.dispatch({ uid: 'u2', email: 'bob@example.org' });
  assert.equal(env.node('konto-profiles-tbody').innerHTML, '', 'second account sees no foreign profiles');
  assert.equal(env.node('konto-profiles-empty').style.display, 'block');
}

async function testKontoAddProfileUsesDefaultTarget() {
  const env = kontoEnvironment({ storage: { 'mforce_settings:u1': { defaultTarget: 'lab.example' } } });
  env.dispatch(USER);
  assert.equal(env.node('konto-default-target').value, 'lab.example');
  await env.node('konto-add-profile').click();
  assert.equal(env.node('konto-add-profile-card').style.display, 'block');
  assert.equal(env.node('konto-profile-target').value, 'lab.example');
  env.node('konto-profile-name').value = 'Lab';
  env.node('konto-profile-cmd').value = 'bash src/functions/dns211.sh lab.example';
  await env.node('konto-add-profile-form').fire('submit');
  const saved = JSON.parse(env.store.get('mforce_scan_profiles:u1'));
  assert.equal(saved.length, 1);
  assert.equal(saved[0].target, 'lab.example');
  assert.match(saved[0].created, /^\d{4}-\d{2}-\d{2}$/);
  assert.equal(env.node('konto-add-profile-card').style.display, 'none');
}

async function testKontoSignOutUsesFirebase() {
  let calls = 0;
  const auth = { ready: true, available: true, currentUser: USER, signOut: async () => { calls += 1; } };
  const env = kontoEnvironment({ auth });
  await env.node('konto-signout').click();
  assert.equal(calls, 1, 'Abmelden calls window.auth.signOut');
  const offline = kontoEnvironment({ auth: { ready: true, available: false, currentUser: USER } });
  await offline.node('konto-signout').click();
  assert.match(offline.node('konto-message').textContent, /nicht möglich/);
}

async function testKontoClearRemovesOnlyThisAccount() {
  const env = kontoEnvironment({
    storage: {
      'mforce_settings:u1': { defaultTarget: 'a.example' },
      'mforce_settings:u2': { defaultTarget: 'b.example' },
    },
  });
  env.dispatch(USER);
  await env.node('konto-clear').click();
  assert.equal(env.store.has('mforce_settings:u1'), false);
  assert.equal(env.store.has('mforce_settings:u2'), true);
}

function testKontoImportValidation() {
  const env = kontoEnvironment();
  const api = env.context.mforceKonto;
  assert.throws(() => api.sanitizeImport([]));
  assert.throws(() => api.sanitizeImport({ exported: 'x' }));
  assert.throws(() => api.sanitizeImport({ profiles: 'nope' }));
  const clean = api.sanitizeImport({
    progress: { setup: true, recon: 'yes', evil: true },
    profiles: [{ name: 'a', target: 'b', cmd: 'c', created: '<svg onload=1>' }, { name: 1 }],
    settings: { defaultTarget: ' lab.example ', other: '<script>' },
  });
  assert.deepEqual(Object.keys(clean.progress), ['setup']);
  assert.equal(clean.profiles.length, 1);
  assert.match(clean.profiles[0].created, /^\d{4}-\d{2}-\d{2}$/);
  assert.deepEqual({ ...clean.settings }, { defaultTarget: 'lab.example' });
  assert.equal(api.progressPercent({}).pct, 0);
  assert.equal(api.progressPercent({ setup: true, recon: true, web: true, ports: true, secrets: true, update: true }).pct, 100);
  assert.equal(api.memberSince({ metadata: { creationTime: 'garbage' } }), null);
}

/* ---------- auth.js: Firebase integration ---------- */
class AuthNode {
  constructor(tag = 'div') {
    this.tag = tag;
    this.dataset = {};
    this.listeners = {};
    this.style = {};
    this.attrs = {};
    this.hidden = false;
    this.disabled = false;
    this.value = '';
    this.textContent = '';
    this.innerHTML = '';
    this.cache = new Map();
    const classes = new Set();
    this.classList = {
      add: c => classes.add(c),
      remove: c => classes.delete(c),
      contains: c => classes.has(c),
      toggle: (c, force) => {
        const on = force === undefined ? !classes.has(c) : force;
        if (on) classes.add(c); else classes.delete(c);
        return on;
      },
    };
  }
  /* Returns a node only if the selector's marker occurs in this node's markup,
     so querying the wrong container (overlay vs. menu) yields null as in a browser. */
  querySelector(selector) {
    const marker = selector.startsWith('#') ? `id="${selector.slice(1)}"`
      : selector.startsWith('[') ? selector.slice(1, -1)
      : selector.replace(/^\./, '');
    if (!this.innerHTML.includes(marker)) return null;
    if (!this.cache.has(selector)) this.cache.set(selector, new AuthNode());
    return this.cache.get(selector);
  }
  querySelectorAll() { return []; }
  addEventListener(name, fn) { (this.listeners[name] ??= []).push(fn); }
  async fire(name, event = {}) {
    for (const fn of this.listeners[name] || []) await fn({ target: this, preventDefault() {}, ...event });
  }
  appendChild(child) { return child; }
  setAttribute(k, v) { this.attrs[k] = v; }
  removeAttribute(k) { delete this.attrs[k]; }
  contains() { return false; }
  closest() { return null; }
  focus() {}
  getBoundingClientRect() { return { bottom: 40, right: 900 }; }
}

const FIREBASE_AUTH_EXPORTS = new Set([
  'getAuth', 'onAuthStateChanged', 'signOut', 'signInWithPopup', 'GoogleAuthProvider',
  'createUserWithEmailAndPassword', 'signInWithEmailAndPassword', 'sendPasswordResetEmail',
  'sendEmailVerification', 'updateProfile', 'RecaptchaVerifier', 'signInWithPhoneNumber',
]);

function fakeFirebase(calls) {
  let observer = null;
  const authImpl = {
    getAuth: app => ({ app, currentUser: null }),
    onAuthStateChanged: (auth, cb) => { observer = cb; },
    signOut: async () => { calls.push('signOut'); observer(null); },
    sendPasswordResetEmail: async (auth, email) => { calls.push(['reset', email]); },
    signInWithEmailAndPassword: async (auth, email) => { calls.push(['signin', email]); },
  };
  // Like an ES module namespace: unknown names are undefined, so a call to a
  // function Firebase does not export fails the same way it would in a browser.
  const authModule = new Proxy(authImpl, {
    get(target, name) {
      if (typeof name === 'string' && !FIREBASE_AUTH_EXPORTS.has(name)) return undefined;
      return target[name];
    },
  });
  return {
    app: { initializeApp: config => ({ config }) },
    auth: authModule,
    emit: user => observer(user),
  };
}

function authEnvironment(importer) {
  const events = [];
  const created = [];
  const accountBtn = new AuthNode('button');
  const documentListeners = {};
  const context = {
    console,
    document: {
      body: { appendChild: n => n, style: {} },
      createElement: tag => { const node = new AuthNode(tag); created.push(node); return node; },
      addEventListener: (name, fn) => { (documentListeners[name] ??= []).push(fn); },
      querySelectorAll: sel => (sel === '.account-btn[data-auth-toggle]' ? [accountBtn] : []),
      dispatchEvent: e => { events.push(e); return true; },
    },
    CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init.detail; } },
    setTimeout: () => 1,
    innerWidth: 1200,
    __import: importer,
    Promise, Object, Error, String, Math, Set, Map,
  };
  context.window = context;
  vm.createContext(context);
  const source = fs.readFileSync(path.join(web, 'auth.js'), 'utf8').replace(/\bimport\(/g, '__import(');
  vm.runInContext(source, context, { filename: 'auth.js', timeout: 3000 });
  return { context, events, accountBtn, created };
}

const settle = () => new Promise(resolve => setImmediate(resolve));

async function testAuthReportsUnavailableFirebase() {
  const env = authEnvironment(() => Promise.reject(new Error('offline')));
  await settle(); await settle();
  assert.equal(env.context.auth.ready, true);
  assert.equal(env.context.auth.available, false);
  assert.equal(env.events.length, 1);
  assert.equal(env.events[0].type, 'mforce:auth');
  assert.equal(env.events[0].detail.user, null);
  assert.equal(env.accountBtn.textContent, 'Sign in');
}

async function testAuthFlowsUseRealFirebaseExports() {
  const calls = [];
  const firebase = fakeFirebase(calls);
  const env = authEnvironment(url => Promise.resolve(url.endsWith('firebase-app.js') ? firebase.app : firebase.auth));
  await settle(); await settle();
  assert.equal(env.context.auth.available, true);
  firebase.emit(USER);
  assert.equal(env.context.auth.currentUser, USER);
  assert.match(env.accountBtn.innerHTML, /acct-avatar/);
  assert.equal(env.accountBtn.attrs['aria-label'], 'Account menu');
  assert.equal(env.events.at(-1).detail.user, USER);

  await env.context.auth.signOut();
  assert.deepEqual(calls, ['signOut']);
  assert.equal(env.context.auth.currentUser, null);
  assert.equal(env.accountBtn.textContent, 'Sign in');
  assert.equal(typeof env.context.toggleMenu, 'function');
  assert.equal(typeof env.context.openAuthModal, 'function');
}

async function testAuthPasswordResetFlow() {
  const calls = [];
  const firebase = fakeFirebase(calls);
  const env = authEnvironment(url => Promise.resolve(url.endsWith('firebase-app.js') ? firebase.app : firebase.auth));
  await settle(); await settle();
  // Reach the modal's nodes through the same selectors auth.js uses.
  const overlay = env.created.find(node => node.className === 'auth-overlay');
  const menu = env.created.find(node => node.className === 'acct-menu');
  assert.ok(overlay && menu);
  assert.ok(menu.querySelector('[data-signout]').listeners.click, 'sign-out button in the account menu is wired');
  assert.ok(menu.innerHTML.includes('href="konto.html"'), 'account menu links to the account page');
  await overlay.querySelector('[data-reset]').fire('click');
  overlay.querySelector('#auth-email').value = ' ada@example.org ';
  await overlay.querySelector('[data-auth-form]').fire('submit');
  assert.deepEqual(calls, [['reset', 'ada@example.org']]);
  assert.equal(overlay.querySelector('[data-auth-error]').textContent, '');

  await overlay.querySelector('#auth-password').fire('noop');
  overlay.querySelector('#auth-password').value = 'secret-value';
  await overlay.querySelector('[data-auth-form]').fire('submit');
  assert.deepEqual(calls.at(-1), ['signin', 'ada@example.org'], 'after a reset the form signs in again');
}

/* ---------- modules.js: Module Explorer ---------- */
class MNode {
  constructor(tag = 'div', id = '') {
    this.tagName = tag.toUpperCase();
    this.id = id;
    this.children = [];
    this.listeners = {};
    this.attrs = {};
    this.className = '';
    this.hidden = false;
    this.open = false;
    this.checked = false;
    this.value = '';
    this.href = '';
    this.target = '';
    this.rel = '';
    this.type = '';
    this._text = '';
  }
  get firstChild() { return this.children[0] || null; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  set textContent(value) { this.children = []; this._text = String(value); }
  appendChild(child) { this.children.push(child); return child; }
  removeChild(child) { this.children = this.children.filter(c => c !== child); return child; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  addEventListener(name, fn) { (this.listeners[name] ??= []).push(fn); }
  async fire(name) { for (const fn of this.listeners[name] || []) await fn({ target: this, preventDefault() {} }); }
  all() { return [this, ...this.children.flatMap(c => c.all())]; }
  querySelector(tag) { return this.all().slice(1).find(n => n.tagName === tag.toUpperCase()) || null; }
  find(predicate) { return this.all().find(predicate) || null; }
}

const MODULE_INDEX = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../web/data/modules.json'), 'utf8'));

function modulesEnvironment({ data = MODULE_INDEX, fetchImpl, protocol = 'https:', hash = '' } = {}) {
  const ids = new Map();
  const tags = new Set();
  const page = ['mx-results', 'mx-count', 'mx-error', 'mx-filters', 'mx-search', 'mx-category',
    'mx-permission', 'mx-enabled'];
  const tagFor = { 'mx-results': 'ul', 'mx-filters': 'form', 'mx-search': 'input', 'mx-category': 'select',
    'mx-permission': 'select', 'mx-enabled': 'input', 'mx-count': 'p' };
  for (const id of page) ids.set(id, new MNode(tagFor[id] || 'div', id));
  ids.get('mx-error').hidden = true;
  const requests = [];
  const document = {
    getElementById: id => {
      if (ids.has(id)) return ids.get(id);
      const results = ids.get('mx-results');
      return results.find(n => n.id === id);
    },
    createElement: tag => { tags.add(tag); return new MNode(tag); },
  };
  const context = {
    console, document, JSON, Promise, Error, String, Map, Array, Object, Boolean,
    navigator: { clipboard: { writeText: async () => {} } },
    location: { protocol, hash },
    setTimeout: fn => { fn(); return 1; },
    fetch: fetchImpl || (async (url, options) => {
      requests.push([url, options]);
      return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(data)) };
    }),
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(web, 'modules.js'), 'utf8'), context, { filename: 'modules.js', timeout: 3000 });
  const node = id => ids.get(id);
  return { node, tags, requests, context, ready: context.mforceModules.ready };
}

const cards = env => env.node('mx-results').children;

async function testModulesRenderAndFilter() {
  const env = modulesEnvironment();
  const state = await env.ready;
  assert.ok(state, 'index loaded');
  assert.deepEqual(env.requests.map(r => r[0]), ['../data/modules.json'], 'only the local index is requested');
  assert.equal(env.requests[0][1].credentials, 'same-origin');
  const total = MODULE_INDEX.modules.length;
  const enabled = MODULE_INDEX.modules.filter(m => m.enabled).length;
  assert.equal(cards(env).length, total);
  assert.equal(env.node('mx-count').textContent, `Showing all ${total} modules.`);
  const categoryOptions = env.node('mx-category').children.map(o => o.value);
  assert.ok(categoryOptions.includes('net') && categoryOptions.includes('defensive'));
  assert.deepEqual(env.node('mx-permission').children.map(o => o.value),
    ['local', 'passive-network', 'authorized-network', 'maintenance']);

  env.node('mx-search').value = 'DNS records';
  await env.node('mx-search').fire('input');
  assert.deepEqual(cards(env).map(c => c.id), ['mod-dns211']);
  assert.equal(env.node('mx-count').textContent, `Showing 1 of ${total} modules.`);

  env.node('mx-search').value = '';
  env.node('mx-enabled').checked = true;
  await env.node('mx-enabled').fire('change');
  assert.equal(cards(env).length, enabled);
  assert.ok(!cards(env).some(c => c.className.includes('is-disabled')));

  env.node('mx-permission').value = 'maintenance';
  await env.node('mx-permission').fire('change');
  assert.deepEqual(cards(env).map(c => c.id), ['mod-upd501']);

  env.node('mx-category').value = 'osint';
  await env.node('mx-category').fire('change');
  assert.equal(cards(env).length, 0);
  assert.match(env.node('mx-count').textContent, /^No module matches/);

  env.node('mx-category').value = '';
  env.node('mx-permission').value = '';
  env.node('mx-enabled').checked = false;
  await env.node('mx-filters').fire('reset');
  assert.equal(cards(env).length, total, 'reset shows every module again');
}

async function testModulesDetailsShowCommandAndDocs() {
  const env = modulesEnvironment();
  await env.ready;
  const card = cards(env).find(c => c.id === 'mod-dns211');
  const details = card.querySelector('details');
  assert.ok(details, 'details view present');
  assert.ok(details.find(n => n.tagName === 'CODE' && n.textContent === 'bash src/functions/dns211.sh --help'));
  const link = details.find(n => n.tagName === 'A');
  assert.equal(link.href, 'https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/blob/main/src/plugins/net/dns211/README.md');
  assert.equal(link.rel, 'noopener noreferrer');
  assert.equal(link.target, '_blank');
  const badge = card.find(n => n.className === 'perm-badge perm-passive-network');
  assert.equal(badge.attrs.title, MODULE_INDEX.permissions['passive-network'].explanation);

  const reserved = cards(env).find(c => c.id === 'mod-frc742');
  assert.ok(reserved.className.includes('is-disabled'));
  assert.equal(reserved.find(n => n.className === 'code mx-command'), null, 'disabled modules show no command');
  assert.match(reserved.textContent, /reserved and disabled/);
  assert.match(reserved.textContent, /No help summary available yet/);

  const copy = card.find(n => n.className === 'btn btn-ghost mx-copy');
  await copy.fire('click');
  assert.equal(copy.textContent, 'Copied');
}

async function testModulesRenderHostileDataAsText() {
  const hostile = JSON.parse(JSON.stringify(MODULE_INDEX));
  hostile.project.repository = 'evil.example/"><script>';
  hostile.modules[0].name = '<img src=x onerror=alert(1)>';
  hostile.modules[0].description = '<script>alert(1)</script>';
  hostile.modules[0].docs = 'javascript:alert(1)';
  hostile.modules[1].entry = 'x.sh; rm -rf /';
  hostile.modules[2].permission = 'root';
  const env = modulesEnvironment({ data: hostile });
  await env.ready;
  assert.equal(cards(env).length, MODULE_INDEX.modules.length - 2, 'malformed entries are dropped');
  const first = cards(env)[0];
  assert.equal(first.find(n => n.tagName === 'H2').textContent, '<img src=x onerror=alert(1)>');
  assert.equal(first.find(n => n.tagName === 'A'), null, 'invalid docs path gives no link');
  for (const tag of env.tags) assert.ok(!['img', 'script', 'iframe'].includes(tag), tag);
  const link = cards(env)[1].find(n => n.tagName === 'A');
  assert.match(link.href, /^https:\/\/github\.com\/GotUrBack-Public\/MForce-Enhanced-Framework\/blob\/main\//);
}

async function testModulesFetchFailureIsExplained() {
  const env = modulesEnvironment({ protocol: 'file:', fetchImpl: () => Promise.reject(new TypeError('Failed to fetch')) });
  assert.equal(await env.ready, null);
  assert.equal(env.node('mx-error').hidden, false);
  assert.match(env.node('mx-error').textContent, /file:\/\//);
  assert.match(env.node('mx-error').textContent, /python3 -m http\.server/);
  assert.equal(env.node('mx-count').textContent, 'The module index could not be loaded.');
  assert.equal(cards(env).length, 0);

  const http = modulesEnvironment({ fetchImpl: async () => ({ ok: false, status: 404 }) });
  assert.equal(await http.ready, null);
  assert.match(http.node('mx-error').textContent, /HTTP 404/);

  const broken = modulesEnvironment({ data: { modules: 'nope' } });
  assert.equal(await broken.ready, null);
  assert.match(broken.node('mx-error').textContent, /no "modules" list/);
}

async function testModulesDeepLinkOpensDetails() {
  const env = modulesEnvironment({ hash: '#mod-sec601' });
  await env.ready;
  const card = cards(env).find(c => c.id === 'mod-sec601');
  assert.equal(card.querySelector('details').open, true);
  assert.equal(cards(env).find(c => c.id === 'mod-dns211').querySelector('details').open, false);
}

function testModulesFilterHelpers() {
  const env = modulesEnvironment({ fetchImpl: () => new Promise(() => {}) });
  const api = env.context.mforceModules;
  const index = api.validateIndex(MODULE_INDEX);
  assert.equal(api.filterModules(index.modules, { query: 'secret scanner' }).map(m => m.id).join(), 'sec601');
  assert.equal(api.filterModules(index.modules, { query: 'zzzz-nothing' }).length, 0);
  assert.equal(api.cliCommand({ entry: 'tcp401.sh' }), 'bash src/functions/tcp401.sh --help');
  assert.equal(api.countText(0, 0), 'The module index is empty.');
}

(async () => {
  testMobileNavToggle();
  testCopyButton();
  testAuthToggle();
  testKontoSignedOutShowsPromptImmediately();
  testKontoFirebaseUnavailable();
  testKontoSignedInRendersAccount();
  testKontoMemberSinceUnknownWithoutMetadata();
  testKontoEscapesStoredProfiles();
  testKontoStorageIsPerAccountAndMigratesLegacyData();
  await testKontoAddProfileUsesDefaultTarget();
  await testKontoSignOutUsesFirebase();
  await testKontoClearRemovesOnlyThisAccount();
  testKontoImportValidation();
  await testAuthReportsUnavailableFirebase();
  await testAuthFlowsUseRealFirebaseExports();
  await testAuthPasswordResetFlow();
  await testModulesRenderAndFilter();
  await testModulesDetailsShowCommandAndDocs();
  await testModulesRenderHostileDataAsText();
  await testModulesFetchFailureIsExplained();
  await testModulesDeepLinkOpensDetails();
  testModulesFilterHelpers();
  console.log('MForce site interaction smoke tests: PASS');
})().catch(error => {
  console.error(error);
  process.exit(1);
});