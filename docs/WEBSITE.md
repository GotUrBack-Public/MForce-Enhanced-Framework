# Website structure

This guide describes the static site layout under `web/`. Check the revision
before starting a preview. If the pages or shared assets are empty, record
the [viewport check](#viewport-regression-check) as blocked.

## Layout

| Path | Purpose |
| --- | --- |
| `index.html` | Root redirect to the site home (`web/html/main.html`). |
| `main.html` | Root redirect to the site home (`web/html/main.html`). |
| `web/html/` | Page documents. |
| `web/html/main.html` | Home page (landing/overview). |
| `web/html/wiki.html` | Wiki/reference page. |
| `web/html/modules.html` | Module Explorer: searchable, filterable list of every registered module (see [Module Explorer](#module-explorer)). |
| `web/html/tutorial.html` | Tutorials page. |
| `web/html/contributors.html` | Contributors page. |
| `web/html/konto.html` | Account page: Firebase profile, tutorial progress, scan profiles and settings stored in the browser. |
| `web/html/datenschutz.html` | German privacy overview of the site's data flows (AdSense, Firebase, CDNs, LocalStorage). Not a legal privacy policy. |
| `web/css/site.css` | Shared stylesheet for all pages. |
| `web/js/site.js` | Shared progressive-enhancement behavior (mobile nav, footer year, back-to-top, wiki TOC scroll-spy, code copy buttons, optional CDN library init, auth button wiring). |
| `web/js/auth.js` | Firebase authentication module (Google/email/phone flows, account menu, sign-out) loaded by pages as an ES module. Exposes `window.auth` (`currentUser`, `ready`, `available`, `signOut()`) and dispatches a `mforce:auth` event on every state change. |
| `web/js/modules.js` | Module Explorer logic. Loads `../data/modules.json` from the same origin and renders it with `createElement`/`textContent` only. |
| `web/data/modules.json` | Generated module index used by the Module Explorer. Do not edit by hand; run `scripts/build_module_index.py`. |
| `web/js/konto.js` | Account page logic. Stores data per Firebase user in `localStorage` (`mforce_*:<uid>` keys), validates imports and escapes all rendered values. |
| `ads.txt` | AdSense seller declaration. Only effective when served from the domain root (see [MAINTAINERS.md](MAINTAINERS.md)). |
| `assets/banners/logo.png` | Logo image referenced by the pages (lives outside `web/`). |

## Assets and dependencies

- **Local assets** are referenced with relative paths from `web/html/` (for example `../css/site.css?v=5`, `../js/site.js?v=5`, `../../assets/banners/logo.png`). All pages use the same `?v=` value for every local stylesheet and script, page-specific ones (`konto.js`, `modules.js`) included; bump it on every page when a shared file changes. `tests/test_website.py` fails on mixed or missing versions.
- **External CDN assets** (loaded by every page): Google Fonts, AOS, Lucide icons (pinned version), highlight.js (including the Bash language). These require internet access; `site.js` guards optional UI libraries so the page still works when a CDN is unavailable.
- **Google AdSense** is loaded on every page for advertising. It is a third-party advertising script from Google that can set cookies or similar identifiers; it is not part of the sign-in flow.
- **Firebase Authentication** (`auth.js`) loads the Firebase SDK from `www.gstatic.com` on every page to show the sign-in state and sends sign-in data (e-mail and password, phone number with reCAPTCHA, or Google identity) to Google. The Analytics SDK is not loaded.
- **Third-party scripts:** the pinned CDN assets (AOS, Lucide, highlight.js scripts and stylesheets) carry Subresource Integrity (`integrity="sha384-…"`, `crossorigin="anonymous"`); the browser refuses a file whose content differs from the recorded hash. `tests/test_website.py` checks that every unpkg/cdnjs asset is pinned to a version and has an SRI hash. When you change a CDN version, recompute the hash from the exact file (`openssl dgst -sha384 -binary FILE | openssl base64 -A`) and cross-check it against the npm tarball or the cdnjs SRI list. **Accepted residual risk:** AdSense cannot carry SRI because Google serves it dynamically, and the Firebase modules are loaded by `auth.js` with dynamic `import()`, which has no integrity attribute. Both run in the same origin as the sign-in dialog, so a compromised ad or Firebase CDN could read what is typed into the sign-in form. This is recorded in `DSGVO/DATENFLUESSE.md`; leaving AdSense off `konto.html` and the sign-in pages remains a maintainer decision.
- **Privacy documentation:** every external host must be listed in `web/html/datenschutz.html` and `DSGVO/DATENFLUESSE.md`. `tests/test_website.py` fails otherwise.
- **No network scanning:** the site JavaScript does not perform network scans. `site.js` and `konto.js` contain no `fetch`/`XMLHttpRequest`/`WebSocket` usage; `auth.js` is limited to the Firebase authentication integration; `modules.js` makes exactly one same-origin request, for the static file `web/data/modules.json`, and only builds (never requests) links to `github.com`.

## Module Explorer

`web/html/modules.html` lists every module from the registry (enabled and reserved ones) in the same layout as the other pages.

- **Search** matches every typed word against name, ID, description, help summary, category, permission and entry script.
- **Filters:** category, permission label and "Enabled only". "Reset filters" restores the full list. The result count ("Showing 5 of 32 modules.") is announced through an `aria-live` status region.
- **Permission badges** (`local`, `passive-network`, `authorized-network`, `maintenance`) carry their explanation as a tooltip and in the details view; the legend at the bottom of the page explains all four. The texts come from `PERMISSIONS` in the generator, and the static legend must repeat them word for word (tested).
- **Details** (a native `<details>` element per module) show the help summary, the permission explanation, the entry script, the command line `bash src/functions/<entry> --help` with a copy button, and a link to the plugin README on GitHub. Disabled modules show a "reserved" note instead of a command.
- **Deep links:** `modules.html#mod-<id>` (for example `#mod-sec601`) opens that module's details.
- **Errors:** if the index cannot be loaded (for example when the page is opened via `file://`, or on an HTTP error), the page shows a message with the local preview command instead of an empty list. Without JavaScript a `<noscript>` note links the JSON file.
- **Safety:** all values are inserted with `createElement`/`textContent`; `modules.js` contains no `innerHTML`, `eval` or similar (tested). Malformed entries (bad ID, entry, permission or docs path) are dropped, and README links are only built for `src/plugins/<cat>/<id>/README.md` paths.

### Module index generator

`scripts/build_module_index.py` (standard library only) builds `web/data/modules.json` from `src/data/cats.json`, `src/data/funcs.json`, every `src/plugins/<cat>/<id>/manifest.json`, the first non-empty line of each `src/lib/<id>/<id>.help` and the project data in `cfg/zrk391.json`. It fails (exit 2) when the registry and the manifests disagree (missing or unregistered module, different name, entry, category or enabled flag).

The output is deterministic: no timestamps, sorted keys, modules sorted by ID, categories in registry order. Top-level fields: `schema`, `generator` (name and version), `project` (name, version, repository), `permissions` (label and explanation per permission), `categories` (id, name, enabled, module counts) and `modules`. Each module has `id`, `name`, `category` (`id`, `name`), `enabled`, `permission`, `entry`, `version`, `description`, `help_summary` (`null` without a help file), `docs` (plugin README path) and `manifest`.

```bash
python3 scripts/build_module_index.py           # rewrite web/data/modules.json
python3 scripts/build_module_index.py --check   # exit 1 with a diff summary if the file is stale
```

Run the generator after adding, renaming or re-labelling a module and commit the updated `web/data/modules.json`. The "Modular architecture checks" workflow (`.github/workflows/modularity.yml`) runs `--check` on every push and pull request.

## Account page behaviour

- The sign-in prompt is visible immediately; it switches to the account view as soon as `auth.js` reports a signed-in user, and it shows a notice when Firebase cannot be loaded.
- "Mitglied seit" is the Firebase account creation time (`user.metadata.creationTime`).
- "Abmelden" signs out of Firebase through `window.auth.signOut()`. The account menu (click on the account button while signed in) offers "My account" and "Sign out".
- Progress, scan profiles and settings are kept per account in this browser only. Data saved by older versions without an account key is moved to the first account that signs in. "Lokale Daten löschen" removes the current account's entries.
- Imported backups are validated (known tutorials, at most 100 profiles, 300 characters per field) before they are stored.

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_website.py' -v
python3 -m unittest discover -s tests -p 'test_module_index.py' -v
node tests/site_interactions.js
```

`test_website.py` checks every page (ids, anchors, local assets and relative links), runs `node --check` on all scripts including inline ones, verifies that `auth.js` only calls functions the pinned Firebase SDK exports and that its error messages use real Firebase error codes. It also checks that every page links the Module Explorer in its navigation, that all local assets share one `?v=` value, that the home page shows the project version and the enabled-module count from the index, and that `modules.js` neither parses data as HTML nor requests anything but the local index. `test_module_index.py` checks the generator (determinism, `--check` on a stale temporary copy, registry errors) and the index (every registered module present, values equal to the manifests and the registry, entry schema). `site_interactions.js` runs `site.js`, `konto.js`, `auth.js` and `modules.js` against a small simulated DOM, including the signed-out, signed-in, sign-out, password-reset and "Firebase unavailable" paths, and for the Module Explorer search, filters, reset, details, hostile data, deep links and the fetch-failure message.

## Editing notes

- Keep page-to-asset relative paths correct for files under `web/html/`.
- When changing shared behavior or styles, update `web/js/site.js` / `web/css/site.css` and keep the `?v=` cache-busting query in the HTML pages in sync if needed.
- Preserve accessibility features already present (skip link, labeled navigation, visible focus styles, reduced-motion handling).
- A new page needs the same header navigation (Home, Wiki, Modules, Tutorials, Contributors), the footer links (including `datenschutz.html`) and an entry in `PAGES` in `tests/test_website.py`.

## Muted text contrast

The active stylesheet is `web/css/site.css`. Footer headings, field labels
and secondary text use two muted colors. The table shows their lowest
contrast across the four solid backgrounds (`--bg`, `--bg-soft`, `--panel`
and `--panel-2`). The lightest panel, `#161a20`, gives the lowest ratio.

| Text color | Previous minimum | Current minimum |
| --- | --- | --- |
| `--ink-3` | `#6d747c` at 3.69:1 | `#929ba5` at 6.20:1 |
| `--ink-4` | `#484e56` at 2.08:1 | `#828c96` at 5.11:1 |

Run `python3 -m unittest discover -s tests -p test_website.py -k muted_text`.
The test compares unrounded ratios against the [WCAG 2.2 AA minimum for
normal text](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
of 4.5:1. Inspect gradients, transparent overlays and third-party styles
separately in a browser.

## Image alternatives

Give informative images concise alt text that conveys their purpose in context.
Use `alt=""` for decoration or for images that repeat adjacent text. An image
that is the only label for a link or button should describe the action.

Run `python3 -m unittest discover -s tests -p test_website.py` offline.
The check reports the file and line of each static `<img>` with missing,
valueless or whitespace-only alt text. It treats an explicit empty value as
decorative. An explicit `role="img"` with empty alt text needs an accessible
label. Review the wording, label references, decorative choices and any
JavaScript-generated images manually.

## JavaScript checks

From the repository root, run the offline checks with Python 3 and Node.js
on your PATH.

```bash
python3 -m unittest discover -s tests -p test_website.py -k javascript
```

The syntax test calls `node --check` on every `web/js/*.js` file without
executing it. The formatting test reports trailing spaces or tabs and tabs
in indentation by file and line. It runs even when Node.js is unavailable.
The separate interaction test runs `site.js` with a simulated DOM. No npm
install is needed.

## Viewport regression check

Use the [viewport checklist](../social/website-viewport-checklist.md) with
a local preview at 100% zoom. At each size, reload every page, check for
horizontal overflow and use only the keyboard to open and dismiss the
menu where present. Record the commit, browser, page, size and result.

| Size in CSS pixels | Check |
| --- | --- |
| 320 × 640 and 390 × 844 | Check wrapping, focus, contrast and the collapsed menu. |
| 760 × 900 and 761 × 900 | Check both sides of the navigation breakpoint. |
| 1280 × 800 | Check the full header and the order of keyboard navigation. |

## Preview locally

Because `web/js/auth.js` is loaded as an ES module (`type="module"`), preview the site over HTTP rather than opening the HTML files directly with `file://`.

From the repository root:

```bash
python3 -m http.server 8000
```

Then open:

- `http://localhost:8000/` (redirects to the home page), or
- `http://localhost:8000/web/html/main.html` (home page directly), or
- `http://localhost:8000/web/html/modules.html` (Module Explorer; it needs HTTP because browsers block `fetch` from `file://` pages).

To stop the server, press `Ctrl+C` in the terminal.

Notes:

- External fonts/icons/highlighting/auth depend on CDN/network availability; core content and local styles/scripts still load from the local server.
- No build or dependency installation is required for the static site itself.
