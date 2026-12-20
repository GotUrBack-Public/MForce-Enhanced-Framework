/* MForce Enhanced Framework — Konto-Seite.
   Shows the signed-in Firebase account and manages tutorial progress, scan
   profiles and settings. These data live only in this browser's localStorage,
   separately for each signed-in account; they are not uploaded or synced.
   Auth state comes from auth.js (window.auth and the "mforce:auth" event). */
(() => {
  'use strict';

  const KEYS = {
    progress: 'mforce_tutorial_progress',
    profiles: 'mforce_scan_profiles',
    settings: 'mforce_settings',
  };
  const LEGACY_MEMBER_SINCE = 'mforce_member_since';
  const MAX_PROFILES = 100;
  const MAX_TEXT = 300;
  const MAX_IMPORT_BYTES = 256 * 1024;

  const TUTORIALS = [
    { id: 'setup', title: '01 · First launch' },
    { id: 'recon', title: '02 · Network basics' },
    { id: 'web', title: '03 · Website intelligence' },
    { id: 'ports', title: '04 · Authorized port checks' },
    { id: 'secrets', title: '05 · Local secret scan' },
    { id: 'update', title: '06 · Keep MForce current' },
  ];

  const el = (id) => document.getElementById(id);
  let account = null;   // { uid, user } of the signed-in user
  let wired = false;

  /* ---------- pure helpers (also exposed for tests) ---------- */
  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function isoDate(value) {
    if (typeof value !== 'string' && typeof value !== 'number') return null;
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? null : date.toISOString().slice(0, 10);
  }

  function memberSince(user) {
    const created = user && user.metadata && user.metadata.creationTime;
    return created ? isoDate(created) : null;
  }

  function progressPercent(progress) {
    const done = TUTORIALS.filter((t) => progress && progress[t.id] === true).length;
    return { done, total: TUTORIALS.length, pct: Math.round((done / TUTORIALS.length) * 100) };
  }

  function cleanText(value) {
    return typeof value === 'string' ? value.trim().slice(0, MAX_TEXT) : '';
  }

  function sanitizeProfile(profile) {
    if (!profile || typeof profile !== 'object' || Array.isArray(profile)) return null;
    const name = cleanText(profile.name);
    const target = cleanText(profile.target);
    const cmd = cleanText(profile.cmd);
    if (!name || !target || !cmd) return null;
    const id = Number.isSafeInteger(profile.id) ? profile.id : Date.now();
    return { id, name, target, cmd, created: isoDate(profile.created) || isoDate(Date.now()) };
  }

  function sanitizeProgress(progress) {
    const clean = {};
    if (!progress || typeof progress !== 'object' || Array.isArray(progress)) return clean;
    for (const t of TUTORIALS) if (progress[t.id] === true) clean[t.id] = true;
    return clean;
  }

  function sanitizeSettings(settings) {
    if (!settings || typeof settings !== 'object' || Array.isArray(settings)) return {};
    const defaultTarget = cleanText(settings.defaultTarget);
    return defaultTarget ? { defaultTarget } : {};
  }

  /* Validate a backup file. Throws on anything that is not a konto backup. */
  function sanitizeImport(data) {
    if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error('not an object');
    const known = ['progress', 'profiles', 'settings', 'exported'];
    if (!Object.keys(data).some((k) => known.includes(k) && k !== 'exported')) throw new Error('no konto data');
    const result = {};
    if ('progress' in data) result.progress = sanitizeProgress(data.progress);
    if ('profiles' in data) {
      if (!Array.isArray(data.profiles)) throw new Error('profiles must be a list');
      result.profiles = data.profiles.map(sanitizeProfile).filter(Boolean).slice(0, MAX_PROFILES);
    }
    if ('settings' in data) result.settings = sanitizeSettings(data.settings);
    return result;
  }

  /* ---------- per-account localStorage ---------- */
  function storageKey(name) {
    return account && account.uid ? `${KEYS[name]}:${account.uid}` : KEYS[name];
  }
  function read(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (_) {
      return fallback;
    }
  }
  function write(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch (_) { return false; }
  }
  function remove(key) {
    try { localStorage.removeItem(key); } catch (_) { /* storage unavailable */ }
  }
  const load = {
    progress: () => sanitizeProgress(read(storageKey('progress'), {})),
    profiles: () => {
      const list = read(storageKey('profiles'), []);
      return Array.isArray(list) ? list.map(sanitizeProfile).filter(Boolean) : [];
    },
    settings: () => sanitizeSettings(read(storageKey('settings'), {})),
  };
  const save = (name, value) => write(storageKey(name), value);

  /* Data saved before storage was kept per account belongs to the first
     account that signs in on this browser; move it there once. */
  function migrateLegacyData() {
    if (!account || !account.uid) return;
    for (const name of Object.keys(KEYS)) {
      const legacy = KEYS[name];
      let raw = null;
      try { raw = localStorage.getItem(legacy); } catch (_) { return; }
      if (raw === null) continue;
      if (read(storageKey(name), null) === null) {
        try { localStorage.setItem(storageKey(name), raw); } catch (_) { continue; }
      }
      remove(legacy);
    }
    remove(LEGACY_MEMBER_SINCE);
  }

  /* ---------- rendering ---------- */
  function show(node, visible, display = 'block') {
    if (node) node.style.display = visible ? display : 'none';
  }

  function renderStatus(available) {
    const status = el('konto-auth-status');
    if (!status) return;
    if (available === false) {
      status.textContent = 'Der Anmeldedienst (Firebase) konnte nicht geladen werden. Prüfen Sie Ihre Verbindung oder Inhaltsblocker und laden Sie die Seite neu.';
      status.hidden = false;
    } else {
      status.textContent = '';
      status.hidden = true;
    }
  }

  function renderProfileCard(user) {
    const initials = ((user.displayName || user.email || user.phoneNumber || 'U').trim()[0] || 'U').toUpperCase();
    const avatar = el('konto-avatar');
    if (avatar) avatar.textContent = initials;
    const name = el('konto-name');
    if (name) name.textContent = user.displayName || 'Ihr Konto';
    const email = el('konto-email');
    if (email) email.textContent = user.email || user.phoneNumber || '—';
    const since = el('konto-since');
    if (since) since.textContent = 'Mitglied seit: ' + (memberSince(user) || 'unbekannt');
  }

  function renderTutorials() {
    const container = el('konto-tutorials');
    if (!container) return;
    const progress = load.progress();
    const { done, total, pct } = progressPercent(progress);
    const rows = TUTORIALS.map((t) => {
      const isDone = progress[t.id] === true;
      return `<div class="konto-tutorial${isDone ? ' is-done' : ''}">
        <input type="checkbox" id="tp-${t.id}" data-tutorial="${t.id}"${isDone ? ' checked' : ''}>
        <label for="tp-${t.id}">${escapeHtml(t.title)}</label>
        <span>${isDone ? 'Erledigt' : 'offen'}</span>
      </div>`;
    });
    container.innerHTML = rows.join('') + `
      <div class="konto-progress">
        <div class="konto-progress-track" role="progressbar" aria-label="Tutorial-Fortschritt" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}">
          <div id="konto-progress-bar" style="width:${pct}%"></div>
        </div>
        <p>${done} von ${total} Tutorials abgeschlossen</p>
      </div>`;
    const tag = el('konto-progress-pct');
    if (tag) tag.textContent = pct + ' %';
  }

  function renderProfiles() {
    const empty = el('konto-profiles-empty');
    const table = el('konto-profiles-table');
    const tbody = el('konto-profiles-tbody');
    if (!empty || !table || !tbody) return;
    const profiles = load.profiles();
    show(empty, profiles.length === 0);
    show(table, profiles.length > 0, 'table');
    tbody.innerHTML = profiles.map((p, i) => `
      <tr>
        <td><strong>${escapeHtml(p.name)}</strong></td>
        <td><code>${escapeHtml(p.cmd)}</code></td>
        <td><code>${escapeHtml(p.target)}</code></td>
        <td class="konto-date">${escapeHtml(p.created)}</td>
        <td>
          <button class="btn btn-ghost btn-sm" type="button" data-action="copy" data-index="${i}">Kopieren</button>
          <button class="btn btn-ghost btn-sm konto-danger" type="button" data-action="delete" data-index="${i}">Löschen</button>
        </td>
      </tr>`).join('');
  }

  function renderSettings() {
    const input = el('konto-default-target');
    if (input) input.value = load.settings().defaultTarget || '';
  }

  function renderAll() {
    renderTutorials();
    renderProfiles();
    renderSettings();
    if (typeof lucide !== 'undefined' && typeof lucide.createIcons === 'function') lucide.createIcons();
  }

  function notify(message) {
    const status = el('konto-message');
    if (status) {
      status.textContent = message;
      status.hidden = !message;
    }
  }

  /* ---------- handlers (wired once) ---------- */
  function copyCommand(profile) {
    const done = () => notify('Befehl in die Zwischenablage kopiert: ' + profile.cmd);
    const fallback = () => notify('Befehl: ' + profile.cmd);
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      navigator.clipboard.writeText(profile.cmd).then(done, fallback);
    } else {
      fallback();
    }
  }

  function wireHandlers() {
    if (wired) return;
    wired = true;
    const card = el('konto-add-profile-card');
    const addBtn = el('konto-add-profile');
    const form = el('konto-add-profile-form');
    const targetInput = el('konto-profile-target');

    if (addBtn && card) addBtn.addEventListener('click', () => {
      const opening = card.style.display === 'none' || !card.style.display;
      show(card, opening);
      if (opening && targetInput && !targetInput.value) targetInput.value = load.settings().defaultTarget || '';
    });
    const cancel = el('konto-cancel-profile');
    if (cancel && card) cancel.addEventListener('click', () => show(card, false));

    if (form) form.addEventListener('submit', (e) => {
      e.preventDefault();
      const profile = sanitizeProfile({
        name: el('konto-profile-name').value,
        target: targetInput.value,
        cmd: el('konto-profile-cmd').value,
        created: Date.now(),
      });
      if (!profile) return;
      const profiles = load.profiles();
      if (profiles.length >= MAX_PROFILES) return notify(`Höchstens ${MAX_PROFILES} Scan-Profile möglich.`);
      profiles.push(profile);
      save('profiles', profiles);
      for (const id of ['konto-profile-name', 'konto-profile-target', 'konto-profile-cmd']) el(id).value = '';
      show(card, false);
      renderProfiles();
    });

    const tbody = el('konto-profiles-tbody');
    if (tbody) tbody.addEventListener('click', (e) => {
      const button = e.target && typeof e.target.closest === 'function' ? e.target.closest('[data-action]') : null;
      if (!button) return;
      const index = Number(button.dataset.index);
      const profiles = load.profiles();
      const profile = profiles[index];
      if (!profile) return;
      if (button.dataset.action === 'copy') copyCommand(profile);
      if (button.dataset.action === 'delete' && confirm('Dieses Scan-Profil wirklich löschen?')) {
        profiles.splice(index, 1);
        save('profiles', profiles);
        renderProfiles();
      }
    });

    const tutorials = el('konto-tutorials');
    if (tutorials) tutorials.addEventListener('change', (e) => {
      const id = e.target && e.target.dataset ? e.target.dataset.tutorial : null;
      if (!TUTORIALS.some((t) => t.id === id)) return;
      const progress = load.progress();
      if (e.target.checked) progress[id] = true; else delete progress[id];
      save('progress', progress);
      renderTutorials();
    });

    const defaultTarget = el('konto-default-target');
    if (defaultTarget) defaultTarget.addEventListener('change', () => {
      save('settings', sanitizeSettings({ ...load.settings(), defaultTarget: defaultTarget.value }));
    });

    const exportBtn = el('konto-export');
    if (exportBtn) exportBtn.addEventListener('click', () => {
      const data = {
        progress: load.progress(),
        profiles: load.profiles(),
        settings: load.settings(),
        exported: new Date().toISOString(),
      };
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'mforce-konto-backup.json';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 0);
    });

    const importBtn = el('konto-import-btn');
    const importFile = el('konto-import-file');
    if (importBtn && importFile) importBtn.addEventListener('click', () => importFile.click());
    if (importFile) importFile.addEventListener('change', (e) => {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      if (file.size > MAX_IMPORT_BYTES) return notify('Import fehlgeschlagen: Datei ist zu groß.');
      const reader = new FileReader();
      reader.onload = () => {
        try {
          const data = sanitizeImport(JSON.parse(reader.result));
          for (const name of Object.keys(data)) save(name, data[name]);
          renderAll();
          notify('Daten importiert.');
        } catch (_) {
          notify('Import fehlgeschlagen: ungültige Datei.');
        }
        importFile.value = '';
      };
      reader.readAsText(file);
    });

    const clearBtn = el('konto-clear');
    if (clearBtn) clearBtn.addEventListener('click', () => {
      if (!confirm('Fortschritt, Scan-Profile und Einstellungen dieses Kontos aus diesem Browser löschen?')) return;
      for (const name of Object.keys(KEYS)) remove(storageKey(name));
      renderAll();
      notify('Lokale Daten dieses Kontos wurden gelöscht.');
    });

    const signout = el('konto-signout');
    if (signout) signout.addEventListener('click', async (e) => {
      e.preventDefault();
      if (!window.auth || typeof window.auth.signOut !== 'function') {
        return notify('Abmelden ist gerade nicht möglich: der Anmeldedienst ist nicht geladen.');
      }
      signout.disabled = true;
      try {
        await window.auth.signOut();
        notify('');
      } catch (_) {
        notify('Abmelden fehlgeschlagen. Bitte erneut versuchen.');
      } finally {
        signout.disabled = false;
      }
    });
  }

  /* ---------- auth state ---------- */
  function update(user, available) {
    renderStatus(available);
    const content = el('konto-content');
    const required = el('auth-required');
    if (!user) {
      account = null;
      show(content, false);
      show(required, true);
      return;
    }
    account = { uid: typeof user.uid === 'string' && user.uid ? user.uid : null, user };
    migrateLegacyData();
    show(required, false);
    show(content, true);
    renderProfileCard(user);
    wireHandlers();
    renderAll();
  }

  document.addEventListener('mforce:auth', (e) => {
    const detail = (e && e.detail) || {};
    update(detail.user || null, detail.available);
  });
  // auth.js may already have resolved before this script ran.
  if (window.auth && window.auth.ready) update(window.auth.currentUser, window.auth.available);
  else update(null, window.auth ? window.auth.available : null);

  window.mforceKonto = Object.freeze({
    escapeHtml, isoDate, memberSince, progressPercent, sanitizeImport, sanitizeProfile, TUTORIALS,
  });
})();
