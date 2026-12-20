# Website structure

The repository includes a static, multi-page website under `web/`. It is plain HTML/CSS/JS with no build step, bundler, or package install.

## Layout

| Path | Purpose |
| --- | --- |
| `index.html` | Root redirect to the site home (`web/html/main.html`). |
| `main.html` | Root redirect to the site home (`web/html/main.html`). |
| `web/html/` | Page documents. |
| `web/html/main.html` | Home page (landing/overview). |
| `web/html/wiki.html` | Wiki/reference page. |
| `web/html/tutorial.html` | Tutorials page. |
| `web/html/contributors.html` | Contributors page. |
| `web/html/konto.html` | Account page: Firebase profile, tutorial progress, scan profiles and settings stored in the browser. |
| `web/html/datenschutz.html` | German privacy overview of the site's data flows (AdSense, Firebase, CDNs, LocalStorage). Not a legal privacy policy. |
| `web/css/site.css` | Shared stylesheet for all pages. |
| `web/js/site.js` | Shared progressive-enhancement behavior (mobile nav, footer year, back-to-top, wiki TOC scroll-spy, code copy buttons, optional CDN library init, auth button wiring). |
| `web/js/auth.js` | Firebase authentication module (Google/email/phone flows, account menu, sign-out) loaded by pages as an ES module. Exposes `window.auth` (`currentUser`, `ready`, `available`, `signOut()`) and dispatches a `mforce:auth` event on every state change. |
| `web/js/konto.js` | Account page logic. Stores data per Firebase user in `localStorage` (`mforce_*:<uid>` keys), validates imports and escapes all rendered values. |
| `ads.txt` | AdSense seller declaration. Only effective when served from the domain root (see [MAINTAINERS.md](MAINTAINERS.md)). |
| `assets/banners/logo.png` | Logo image referenced by the pages (lives outside `web/`). |

## Assets and dependencies

- **Local assets** are referenced with relative paths from `web/html/` (for example `../css/site.css?v=4`, `../js/site.js?v=4`, `../../assets/banners/logo.png`). All pages use the same `?v=` value; bump it on every page when a shared file changes.
- **External CDN assets** (loaded by every page): Google Fonts, AOS, Lucide icons (pinned version), highlight.js (including the Bash language). These require internet access; `site.js` guards optional UI libraries so the page still works when a CDN is unavailable.
- **Google AdSense** is loaded on every page for advertising. It is a third-party advertising script from Google that can set cookies or similar identifiers; it is not part of the sign-in flow.
- **Firebase Authentication** (`auth.js`) loads the Firebase SDK from `www.gstatic.com` on every page to show the sign-in state and sends sign-in data (e-mail and password, phone number with reCAPTCHA, or Google identity) to Google. The Analytics SDK is not loaded.
- **Privacy documentation:** every external host must be listed in `web/html/datenschutz.html` and `DSGVO/DATENFLUESSE.md`. `tests/test_website.py` fails otherwise.
- **No network scanning:** the site JavaScript does not perform network scans (`site.js` and `konto.js` contain no `fetch`/`XMLHttpRequest`/`WebSocket` usage; `auth.js` is limited to the Firebase authentication integration).

## Account page behaviour

- The sign-in prompt is visible immediately; it switches to the account view as soon as `auth.js` reports a signed-in user, and it shows a notice when Firebase cannot be loaded.
- "Mitglied seit" is the Firebase account creation time (`user.metadata.creationTime`).
- "Abmelden" signs out of Firebase through `window.auth.signOut()`. The account menu (click on the account button while signed in) offers "My account" and "Sign out".
- Progress, scan profiles and settings are kept per account in this browser only. Data saved by older versions without an account key is moved to the first account that signs in. "Lokale Daten löschen" removes the current account's entries.
- Imported backups are validated (known tutorials, at most 100 profiles, 300 characters per field) before they are stored.

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_website.py' -v
node tests/site_interactions.js
```

`test_website.py` checks every page (ids, anchors, local assets and relative links), runs `node --check` on all scripts including inline ones, verifies that `auth.js` only calls functions the pinned Firebase SDK exports and that its error messages use real Firebase error codes. `site_interactions.js` runs `site.js`, `konto.js` and `auth.js` against a small simulated DOM, including the signed-out, signed-in, sign-out, password-reset and "Firebase unavailable" paths.

## Editing notes

- Keep page-to-asset relative paths correct for files under `web/html/`.
- When changing shared behavior or styles, update `web/js/site.js` / `web/css/site.css` and keep the `?v=` cache-busting query in the HTML pages in sync if needed.
- Preserve accessibility features already present (skip link, labeled navigation, visible focus styles, reduced-motion handling).

## Preview locally

Because `web/js/auth.js` is loaded as an ES module (`type="module"`), preview the site over HTTP rather than opening the HTML files directly with `file://`.

From the repository root:

```bash
python3 -m http.server 8000
```

Then open:

- `http://localhost:8000/` (redirects to the home page), or
- `http://localhost:8000/web/html/main.html` (home page directly).

To stop the server, press `Ctrl+C` in the terminal.

Notes:

- External fonts/icons/highlighting/auth depend on CDN/network availability; core content and local styles/scripts still load from the local server.
- No build or dependency installation is required for the static site itself.
