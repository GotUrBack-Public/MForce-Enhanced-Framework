"""Static website regression checks (no network or browser dependencies)."""
import re
import shutil
import subprocess
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
MAIN = WEB / "html/main.html"


class SiteParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.hrefs = []
        self.assets = []
        self.external_links = []
        self.image_alt_errors = []
        self.heading_levels = []
        self.main_ids = []
        self.navigation_labels = []
        self.card_labels = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.heading_levels.append(int(tag[1]))
        if tag == "main":
            self.main_ids.append(attrs.get("id"))
        if tag == "nav":
            self.navigation_labels.append((attrs.get("aria-label") or "").strip())
        if tag == "a" and "card-link" in (attrs.get("class") or "").split():
            self.card_labels.append((attrs.get("aria-label") or "").strip())
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "href" in attrs:
            self.hrefs.append(attrs["href"])
        if tag == "script" and "src" in attrs:
            self.assets.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.assets.append(attrs["href"])
        if tag == "img":
            alt = attrs.get("alt")
            line, _ = self.getpos()
            if alt is None:
                self.image_alt_errors.append((line, "missing alt value"))
            elif alt and not alt.strip():
                self.image_alt_errors.append((line, "whitespace-only alt"))
            elif alt == "" and (attrs.get("role") or "").strip().lower() == "img":
                labels = ("aria-label", "aria-labelledby")
                if not any((attrs.get(key) or "").strip() for key in labels):
                    self.image_alt_errors.append((line, 'role="img" needs a text alternative'))
        if tag == "a" and (attrs.get("target") or "").lower() == "_blank":
            self.external_links.append({
                "href": attrs.get("href", ""),
                "rel": attrs.get("rel"),
            })


def public_html_files(root):
    """Include root redirects and the multi-page site under web/."""
    return sorted({*root.glob("*.html"),
                   *(root / "web").rglob("*.html")})


def unsafe_blank_links(markup):
    """Enforce the project's explicit noopener+noreferrer link policy."""
    parser = SiteParser()
    parser.feed(markup)
    return [link for link in parser.external_links
            if not {"noopener", "noreferrer"}.issubset(
                (link["rel"] or "").lower().split())]


class WebsiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.markup = MAIN.read_text(encoding="utf-8")
        cls.parser = SiteParser()
        cls.parser.feed(cls.markup)

    def test_image_alt_text(self):
        errors = []
        for page in public_html_files(ROOT):
            parser = SiteParser()
            parser.feed(page.read_text(encoding="utf-8"))
            parser.close()
            for line, message in parser.image_alt_errors:
                errors.append(f"{page.relative_to(ROOT)}:{line}: <img> {message}")
        if errors:
            self.fail("\n".join(errors))

    def test_image_alt_fixtures(self):
        parser = SiteParser()
        parser.feed('\n'.join([
            '<img src="chart.png" alt="Build times fell by half">',
            '<img src="divider.svg" alt="">',
            '<!-- <img src="ignored.png"> -->',
            '<IMG src="missing.png">',
            '<img alt src="bare.png">',
            '<img alt=" &nbsp; " src="blank.png">',
            '<img alt="" role="img" src="chart.png">',
            '<img alt="" role="img" aria-label="Build times fell by half" src="chart.png">',
        ]))
        parser.close()
        self.assertEqual([line for line, _ in parser.image_alt_errors], [4, 5, 6, 7])

    def test_target_blank_links_use_safe_rel_attributes(self):
        pages = public_html_files(ROOT)
        self.assertTrue(pages, "No public HTML pages found")
        for html_file in pages:
            with self.subTest(file=str(html_file.relative_to(ROOT))):
                self.assertEqual(
                    unsafe_blank_links(html_file.read_text(encoding="utf-8")), [],
                    f"{html_file}: target=_blank links require noopener noreferrer",
                )

    def test_unsafe_target_blank_detection_fixture(self):
        unsafe_samples = [
            '<a href="https://example.com" target="_blank">Unsafe link</a>',
            '<a href="https://example.com" target="_blank" rel="noopener">Missing noreferrer</a>',
            '<a href="https://example.com" target="_blank" rel="noreferrer">Missing noopener</a>',
            '<a href="https://example.com" target="_BLANK" rel="">Empty rel</a>',
        ]
        for html_snippet in unsafe_samples:
            with self.subTest(snippet=html_snippet):
                self.assertEqual(len(unsafe_blank_links(html_snippet)), 1)

    def test_safe_target_blank_links(self):
        for snippet in (
            '<a href="https://example.com" target="_blank" rel="noopener noreferrer">OK</a>',
            '<a target="_BLANK" rel="NOREFERRER nofollow NOOPENER">OK</a>',
            '<a href="https://example.com">Same tab</a>',
        ):
            with self.subTest(snippet=snippet):
                self.assertEqual(unsafe_blank_links(snippet), [])

    def test_public_html_discovery_includes_root_and_pages(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            expected = [root / name for name in
                        ("index.html", "web/html/main.html", "web/html/wiki.html")]
            for path in expected:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('<a target="_blank">Unsafe</a>', encoding="utf-8")
            self.assertEqual(set(public_html_files(root)), set(expected))

    def test_homepage_headings_and_landmarks(self):
        self.assertEqual(self.parser.main_ids, ["main"])
        self.assertIn("#main", self.parser.hrefs)
        levels = self.parser.heading_levels
        self.assertEqual(levels[:1], [1])
        self.assertEqual(levels.count(1), 1)
        for previous, current in zip(levels, levels[1:]):
            self.assertLessEqual(current, previous + 1, f"Skipped from h{previous} to h{current}")
        labels = self.parser.navigation_labels
        self.assertGreaterEqual(len(labels), 2)
        self.assertTrue(all(labels))
        self.assertEqual(len(set(labels)), len(labels))

    def test_homepage_card_links_have_distinct_labels(self):
        labels = self.parser.card_labels
        self.assertTrue(labels)
        self.assertTrue(all(labels))
        self.assertEqual(len(set(labels)), len(labels))

    def test_unique_ids_and_working_internal_links(self):
        ids = Counter(self.parser.ids)
        self.assertFalse([key for key, count in ids.items() if count != 1])
        for href in self.parser.hrefs:
            if href.startswith("#") and len(href) > 1:
                with self.subTest(href=href):
                    self.assertIn(href[1:], ids)

    def test_keyboard_focus_styles(self):
        css = (WEB / "css/site.css").read_text(encoding="utf-8")
        self.assertRegex(css, r":focus-visible\s*\{[^}]*\boutline:\s*[^;}]*\bsolid\b")
        self.assertNotRegex(css, r"\.auth-field input:focus\s*\{[^}]*outline:\s*none")
        # Opacity and pointer-events alone leave invisible controls in the tab order.
        for control, active in (("back-to-top", "show"), ("auth-overlay", "open")):
            with self.subTest(control=control):
                self.assertRegex(css, rf"\.{control}\s*\{{[^}}]*visibility:\s*hidden")
                self.assertRegex(css, rf"\.{control}\.{active}\s*\{{[^}}]*visibility:\s*visible")

    def test_local_css_js_references_exist(self):
        for asset in self.parser.assets:
            parts = urlsplit(asset)
            if parts.scheme in ("http", "https"):
                # External assets (e.g. Google Fonts) are not local files.
                continue
            with self.subTest(asset=asset):
                path = parts.path
                self.assertTrue((MAIN.parent / path).resolve().is_file())

    def test_multipage_navigation_present(self):
        # The redesign is a multi-page site: Home, Wiki, Tutorials, Contributors, Konto.
        for page in ("wiki.html", "tutorial.html", "contributors.html", "konto.html"):
            with self.subTest(page=page):
                self.assertTrue((WEB / "html" / page).is_file())
                self.assertIn(page, self.markup)
        self.assertRegex(self.markup, r"site\.css\?v=\d+")

    def test_auth_module_present(self):
        # Firebase authentication is wired into every page via a shared module.
        auth_js = WEB / "js/auth.js"
        self.assertTrue(auth_js.is_file())
        source = auth_js.read_text(encoding="utf-8")
        self.assertIn("firebase-auth.js", source)
        self.assertIn("GoogleAuthProvider", source)
        self.assertIn("createUserWithEmailAndPassword", source)
        self.assertIn("signInWithPhoneNumber", source)
        self.assertIn('data-auth-toggle', self.markup)
        self.assertRegex(self.markup, r'auth\.js\?v=\d+')

    def test_site_never_performs_network_scans(self):
        script = (WEB / "js/site.js").read_text(encoding="utf-8")
        self.assertNotRegex(script, r"\bfetch\s*\(|XMLHttpRequest|WebSocket\s*\(")

    def test_muted_text_contrast(self):
        """WCAG 2.2 SC 1.4.3 for normal text on the site's opaque surfaces."""
        css = (WEB / "css/site.css").read_text(encoding="utf-8")
        colors = dict(re.findall(r"--([\w-]+):\s*#([\da-fA-F]{6})\s*;", css))

        def luminance(rgb):
            def linear(byte):
                value = byte / 255
                if value <= 0.04045:
                    return value / 12.92
                return ((value + 0.055) / 1.055) ** 2.4

            red, green, blue = map(linear, bytes.fromhex(rgb))
            return 0.2126 * red + 0.7152 * green + 0.0722 * blue

        for text in ("ink-3", "ink-4"):
            for surface in ("bg", "bg-soft", "panel", "panel-2"):
                with self.subTest(text=text, surface=surface):
                    pair = (luminance(colors[text]), luminance(colors[surface]))
                    ratio = (max(pair) + 0.05) / (min(pair) + 0.05)
                    self.assertGreaterEqual(ratio, 4.5, f"--{text} on --{surface}: {ratio:.3f}")

    def test_reduced_motion_and_responsive_breakpoints(self):
        style = (WEB / "css/site.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion:reduce", style)
        self.assertIn("max-width:760px", style)

    def test_reduced_motion_covers_hover_transforms(self):
        css = (WEB / "css/site.css").read_text(encoding="utf-8")
        normal, reduced = re.split(r"@media\s*\(prefers-reduced-motion:\s*reduce\)", css, maxsplit=1)
        reduced = reduced.split("\n}", 1)[0]
        reduced = re.sub(r"/\*.*?\*/", "", reduced, flags=re.S)
        rules = re.findall(r"([^{}]+)\{([^{}]*)\}", reduced)
        for selector in (".btn-primary:hover", ".card:hover", ".card-link:hover svg",
                         ".contrib-card:hover"):
            with self.subTest(selector=selector):
                self.assertRegex(normal, re.escape(selector) + r"\s*\{[^}]*transform:\s*translate")
                self.assertTrue(any(
                    selector in [item.strip() for item in selectors.split(",")]
                    and re.search(r"\btransform:\s*none\b", declarations)
                    for selectors, declarations in rules
                ), f"{selector} still moves with reduced motion")

    def test_accessibility_features_present(self):
        self.assertIn('class="skip-link"', self.markup)
        self.assertIn('aria-label="Main navigation"', self.markup)
        css = (WEB / "css/site.css").read_text(encoding="utf-8")
        self.assertIn(":focus-visible", css)

    @unittest.skipUnless(shutil.which("node"), "Node.js unavailable")
    def test_javascript_interactions(self):
        subprocess.run(["node", str(ROOT / "tests/site_interactions.js")],
                       check=True, capture_output=True, text=True)

    def test_javascript_whitespace(self):
        scripts = sorted((WEB / "js").glob("*.js"))
        self.assertTrue(scripts, "No web/js/*.js files found")
        errors = []
        for script in scripts:
            lines = script.read_text(encoding="utf-8").splitlines()
            for number, line in enumerate(lines, 1):
                location = f"{script.relative_to(ROOT)}:{number}"
                if line.endswith((" ", "\t")):
                    errors.append(f"{location}: trailing whitespace")
                if re.match(r"^ *\t", line):
                    errors.append(f"{location}: use spaces for indentation")
        if errors:
            self.fail("\n".join(errors))

    @unittest.skipUnless(shutil.which("node"), "Node.js unavailable")
    def test_javascript_syntax(self):
        for script in sorted((WEB / "js").glob("*.js")):
            with self.subTest(file=str(script.relative_to(ROOT))):
                result = subprocess.run(["node", "--check", str(script)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()