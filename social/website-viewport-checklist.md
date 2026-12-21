# Static website viewport checklist

Use the [local preview](../docs/WEBSITE.md#preview-locally) with browser
zoom at 100%. Block external requests, allow local scripts and styles,
and stay signed out. If the page, stylesheet or navigation script is
empty, record **blocked** with the path and commit. A blank page cannot
demonstrate a working layout.

## Screen sizes

In responsive mode, reload each page at each size in CSS pixels.
Start with `web/html/main.html`, then check `wiki.html`, `modules.html`,
`tutorial.html`, `contributors.html`, `konto.html` and `datenschutz.html`
in that directory.

| Viewport | Expected header |
| --- | --- |
| 320 × 640 and 390 × 844 | A visible menu button with the links initially collapsed |
| 760 × 900 | Last width with the collapsed menu |
| 761 × 900 and 1280 × 800 | Inline navigation with the menu button hidden |

## Checks

- [ ] Look for clipped labels, overlapping controls and sideways page
  movement. In the console, compare `document.documentElement.scrollWidth`
  with `document.documentElement.clientWidth`. Only individual elements
  such as long code samples should need horizontal scrolling.
- [ ] Press Tab to reveal the skip link. Activate it and check that the next
  Tab moves past the header. Reload and use Tab and Shift+Tab to visit the
  header controls. Check that focus stays visible and clear of the sticky header.
- [ ] At 760 px or narrower, focus the menu button and press Enter. Check
  that it announces the expanded state and keyboard focus reaches the
  first link. Tab through the links. From a link, press Escape and check
  that the menu closes and focus returns to the button. Repeat with Space.
- [ ] Open the menu with a pointer. Focus the account button with the
  keyboard and press Escape. Focus should remain on the account button.
- [ ] Above 760 px, tab through the inline navigation. Press Escape on
  a link. The links should stay visible and focus should stay put.
- [ ] Use a local contrast checker on the current page link, the menu
  button in both states and each focus indicator. Check normal text
  against its background (at least 4.5:1) and large text, essential
  control boundaries and focus indicators against adjacent colors
  (at least 3:1).

## Report

Record the commit, browser version, operating system, page, viewport and
result (pass, fail or blocked). For failures, include the keys pressed,
expected and actual behavior, and contrast measurements where relevant.
Omit personal data.

[Text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
· [Control contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)
