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
| `web/html/konto.html` | Account/sign-in page. |
| `web/css/site.css` | Shared stylesheet for all pages. |
| `web/js/site.js` | Shared progressive-enhancement behavior (mobile nav, footer year, back-to-top, wiki TOC scroll-spy, code copy buttons, optional CDN library init, auth button wiring). |
| `web/js/auth.js` | Firebase authentication module (Google/email/phone flows) loaded by pages as an ES module. |
| `assets/banners/logo.png` | Logo image referenced by the pages (lives outside `web/`). |

## Assets and dependencies

- **Local assets** are referenced with relative paths from `web/html/` (for example `../css/site.css?v=3`, `../js/site.js?v=3`, `../../assets/banners/logo.png`).
- **External CDN assets** (loaded by pages): Google Fonts, AOS, Lucide icons, highlight.js (including the Bash language), and Google AdSense/Firebase SDK scripts used by the auth flow. These require internet access; `site.js` guards optional UI libraries so the page still works when a CDN is unavailable.
- **No network scanning:** the site JavaScript does not perform network scans (`site.js` contains no `fetch`/`XMLHttpRequest`/`WebSocket` usage; `auth.js` is limited to the Firebase authentication integration).

## Editing notes

- Keep page-to-asset relative paths correct for files under `web/html/`.
- When changing shared behavior or styles, update `web/js/site.js` / `web/css/site.css` and keep the `?v=` cache-busting query in the HTML pages in sync if needed.
- Preserve accessibility features already present (skip link, labeled navigation, visible focus styles, reduced-motion handling).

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
