"""Static website regression checks (no network or browser dependencies)."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
MAIN = WEB / "html/main.html"
KONTO = WEB / "html/konto.html"
PRIVACY = WEB / "html/datenschutz.html"
MODULES = WEB / "html/modules.html"
MODULE_INDEX = WEB / "data/modules.json"
PAGES = ("main.html", "wiki.html", "modules.html", "tutorial.html", "contributors.html",
         "konto.html", "datenschutz.html")

# Every function auth.js calls on the Firebase modules must be a real export of
# the pinned SDK (firebase-app.js / firebase-auth.js, modular API). A typo such
# as sendPasswordReset (instead of sendPasswordResetEmail) fails here offline.
FIREBASE_APP_EXPORTS = {"initializeApp", "getApp", "getApps", "deleteApp"}
FIREBASE_AUTH_EXPORTS = {
    "getAuth", "initializeAuth", "onAuthStateChanged", "onIdTokenChanged", "signOut",
    "signInWithPopup", "signInWithRedirect", "getRedirectResult", "GoogleAuthProvider",
    "createUserWithEmailAndPassword", "signInWithEmailAndPassword", "sendPasswordResetEmail",
    "confirmPasswordReset", "verifyPasswordResetCode", "sendEmailVerification", "updateProfile",
    "RecaptchaVerifier", "signInWithPhoneNumber", "setPersistence", "browserLocalPersistence",
    "browserSessionPersistence",
}
# Error codes the Firebase Auth SDK actually reports (MESSAGES keys must match).
FIREBASE_AUTH_ERROR_CODES = {
    "auth/invalid-credential", "auth/wrong-password", "auth/user-not-found", "auth/user-disabled",
    "auth/email-already-in-use", "auth/weak-password", "auth/invalid-email", "auth/missing-email",
    "auth/missing-password", "auth/popup-closed-by-user", "auth/cancelled-popup-request",
    "auth/popup-blocked", "auth/operation-not-allowed", "auth/unauthorized-domain",
    "auth/too-many-requests", "auth/invalid-verification-code", "auth/missing-verification-code",
    "auth/invalid-phone-number", "auth/captcha-check-failed", "auth/quota-exceeded",
    "auth/network-request-failed",
}


class SiteParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.hrefs = []
        self.assets = []
        self.external_links = []
        self.references = []
        self.inline_scripts = []
        self._script = None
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
        for name in ("href", "src"):
            if attrs.get(name):
                self.references.append(attrs[name])
        if tag == "script" and "src" in attrs:
            self.assets.append(attrs["src"])
        if tag == "script" and "src" not in attrs:
            self._script = {"type": (attrs.get("type") or "").lower(), "code": []}
        if tag == "link" and attrs.get("rel") in ("stylesheet", "icon"):
            self.assets.append(attrs["href"])
        if tag == "img" and attrs.get("src"):
            self.assets.append(attrs["src"])
        if tag == "img":
            alt = attrs.get("alt")
            line, _ = self.getpos()
            if alt is None:
                self.image_alt_errors.append((line, "missing alt value"))
            elif alt and not alt.strip():
                self.image_alt_errors.append((line, "whitespace-only alt"))
            elif alt and attrs.get("src") and self._alt_matches_filename(alt, attrs["src"]):
                self.image_alt_errors.append((line, "alt repeats the image filename"))
            elif alt == "" and (attrs.get("role") or "").strip().lower() == "img":
                labels = ("aria-label", "aria-labelledby")
                if not any((attrs.get(key) or "").strip() for key in labels):
                    self.image_alt_errors.append((line, 'role="img" needs a text alternative'))
        if tag == "a" and (attrs.get("target") or "").lower() == "_blank":
            self.external_links.append({
                "href": attrs.get("href", ""),
                "rel": attrs.get("rel"),
            })

    @staticmethod
    def _alt_matches_filename(alt, src):
        # Flag a common placeholder, not every short or decorative alternative.
        try:
            parts = urlsplit(src)
        except ValueError:
            return False
        if parts.scheme not in ("", "http", "https"):
            return False
        filename = unquote(parts.path).rsplit("/", 1)[-1]
        return bool(Path(filename).suffix and alt.strip().casefold() == filename.casefold())

    def handle_data(self, data):
        if self._script is not None:
            self._script["code"].append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._script is not None:
            self.inline_scripts.append((self._script["type"], "".join(self._script["code"])))
            self._script = None


def parse(path):
    parser = SiteParser()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser


def public_html_files(root):
    """Include root redirects and the multi-page site under web/."""
    return sorted({*root.glob("*.html"),
                   *(root / "web").rglob("*.html")})


def image_html_files(root):
    """Also inspect Academy lessons when that optional directory exists."""
    return sorted({*public_html_files(root), *(root / "academy").rglob("*.html")})


def unsafe_blank_links(markup):
    """Enforce the project's explicit noopener+noreferrer link policy."""
    parser = SiteParser()
    parser.feed(markup)
    return [link for link in parser.external_links
            if not {"noopener", "noreferrer"}.issubset(
                (link["rel"] or "").lower().split())]


def local_path(reference):
    """Return the decoded local path of a relative reference, or None."""
    parts = urlsplit(reference)
    if parts.scheme or parts.netloc or not parts.path or parts.path.startswith("/"):
        return None
    return unquote(parts.path)


def module_calls(source, alias):
    return set(re.findall(rf"\b{alias}\.([A-Za-z_$][\w$]*)", source))


class ImageAltTests(unittest.TestCase):
    # These checks need only HTML, not the generated module index or JavaScript.
    def test_image_alt_text(self):
        errors = []
        for page in image_html_files(ROOT):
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
            '<img src="images/course%20map.png?v=2" alt="Course Map.PNG">',
            '<img src="/images/map.png" alt="Map of the course modules">',
            '<img src="https://example.invalid/icons/logo.svg#icon" alt="logo.svg">',
        ]))
        parser.close()
        self.assertEqual([line for line, _ in parser.image_alt_errors], [4, 5, 6, 7, 9, 11])
        self.assertEqual(parser.image_alt_errors[-1][1], "alt repeats the image filename")

    def test_image_html_discovery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            page = root / "web" / "html" / "main.html"
            page.parent.mkdir(parents=True)
            page.write_text('<img alt="Diagram" src="diagram.png">', encoding="utf-8")
            self.assertEqual(image_html_files(root), [page])
            lesson = root / "academy" / "unit" / "lesson.html"
            lesson.parent.mkdir(parents=True)
            lesson.write_text('<img src="diagram.png">', encoding="utf-8")
            self.assertEqual(set(image_html_files(root)), {page, lesson})
            self.assertEqual(public_html_files(root), [page])
            self.assertEqual(parse(lesson).image_alt_errors, [(1, "missing alt value")])


class WebsiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.markup = MAIN.read_text(encoding="utf-8")
        cls.parser = SiteParser()
        cls.parser.feed(cls.markup)
        cls.pages = {path: parse(path) for path in public_html_files(ROOT)}
        cls.auth_js = (WEB / "js/auth.js").read_text(encoding="utf-8")
        cls.konto_js = (WEB / "js/konto.js").read_text(encoding="utf-8")
        cls.modules_js = (WEB / "js/modules.js").read_text(encoding="utf-8")
        cls.module_index = json.loads(MODULE_INDEX.read_text(encoding="utf-8"))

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
        for path, parser in self.pages.items():
            ids = Counter(parser.ids)
            with self.subTest(page=path.name):
                self.assertFalse([key for key, count in ids.items() if count != 1])
            for href in parser.hrefs:
                if href.startswith("#") and len(href) > 1:
                    with self.subTest(page=path.name, href=href):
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
        for path, parser in self.pages.items():
            for asset in parser.assets:
                target = local_path(asset)
                if target is None:
                    continue
                with self.subTest(page=path.name, asset=asset):
                    self.assertTrue((path.parent / target).resolve().is_file())

    def test_relative_links_between_pages_resolve(self):
        for path, parser in self.pages.items():
            for reference in parser.references:
                target = local_path(reference)
                if target is None:
                    continue
                resolved = (path.parent / target).resolve()
                with self.subTest(page=path.name, reference=reference):
                    self.assertTrue(resolved.is_relative_to(ROOT))
                    self.assertTrue(resolved.exists(), f"{path.name}: broken reference {reference}")
                    fragment = urlsplit(reference).fragment
                    if fragment and resolved.suffix == ".html":
                        self.assertIn(fragment, parse(resolved).ids)

    def test_multipage_navigation_present(self):
        # The redesign is a multi-page site: Home, Wiki, Tutorials, Contributors, Konto.
        for page in ("wiki.html", "modules.html", "tutorial.html", "contributors.html", "konto.html"):
            with self.subTest(page=page):
                self.assertTrue((WEB / "html" / page).is_file())
                self.assertIn(page, self.markup)
        self.assertRegex(self.markup, r"site\.css\?v=\d+")

    def test_every_page_links_the_privacy_overview(self):
        for page in PAGES:
            with self.subTest(page=page):
                self.assertIn('href="datenschutz.html"', (WEB / "html" / page).read_text(encoding="utf-8"))

    def test_shared_assets_use_one_cache_version(self):
        versions = set()
        for page in PAGES:
            markup = (WEB / "html" / page).read_text(encoding="utf-8")
            for name in ("site.css", "site.js", "auth.js"):
                found = re.findall(rf"{re.escape(name)}\?v=(\d+)", markup)
                with self.subTest(page=page, asset=name):
                    self.assertEqual(len(found), 1)
                versions.update(found)
        self.assertEqual(len(versions), 1, versions)
        # Page-specific scripts (konto.js, modules.js) use the same shared value.
        for page in PAGES:
            markup = (WEB / "html" / page).read_text(encoding="utf-8")
            local = set(re.findall(r'"\.\./(?:css|js)/[a-z]+\.(?:css|js)\?v=(\d+)"', markup))
            with self.subTest(page=page):
                self.assertEqual(local, versions)
                self.assertNotRegex(markup, r'"\.\./(?:css|js)/[a-z]+\.(?:css|js)"', "unversioned local asset")

    def test_every_page_links_the_module_explorer_in_the_navigation(self):
        for page in PAGES:
            markup = (WEB / "html" / page).read_text(encoding="utf-8")
            nav = re.search(r'<nav class="nav" id="navigation".*?</nav>', markup, re.S).group(0)
            links = re.findall(r'<a href="([^"]+)"', nav)
            with self.subTest(page=page):
                self.assertEqual(links[:5], ["../../", "wiki.html", "modules.html", "tutorial.html",
                                             "contributors.html"])
                current = re.findall(r'<a href="([^"]+)" aria-current="page"', nav)
                if page == "modules.html":
                    self.assertEqual(current, ["modules.html"])
                else:
                    self.assertNotIn("modules.html", current)
                self.assertIn('<a href="modules.html">Modules</a>', markup.split("<footer", 1)[1])

    def test_module_explorer_page_structure(self):
        markup = MODULES.read_text(encoding="utf-8")
        parser = self.pages[MODULES]
        self.assertEqual([code for kind, code in parser.inline_scripts if code.strip()], [])
        self.assertRegex(markup, r'<script defer src="\.\./js/modules\.js\?v=\d+"></script>')
        self.assertNotRegex(markup, r"\son[a-z]+=|javascript:")
        ids = set(parser.ids)
        used = set(re.findall(r"getElementById\('([a-z-]+)'\)", self.modules_js))
        self.assertIn("mx-results", used)
        self.assertEqual(used - ids, set())
        self.assertRegex(markup, r'id="mx-count" role="status" aria-live="polite"')
        for control in ("mx-search", "mx-category", "mx-permission", "mx-enabled"):
            with self.subTest(control=control):
                self.assertIn(f'<label for="{control}">', markup)
        # The static legend repeats the generated explanations word for word.
        legend = re.search(r'<dl class="mx-legend-list".*?</dl>', markup, re.S).group(0)
        for key, info in self.module_index["permissions"].items():
            with self.subTest(permission=key):
                row = re.search(rf'perm-{key}">([^<]+)</span></dt><dd>(.*?)</dd>', legend)
                self.assertIsNotNone(row)
                self.assertEqual(row.group(1), info["label"])
                self.assertEqual(re.sub(r"<[^>]+>", "", row.group(2)), info["explanation"])
                self.assertIn(f".perm-{key}", (WEB / "css/site.css").read_text(encoding="utf-8"))

    def test_module_explorer_script_never_parses_data_as_html(self):
        for pattern in (r"innerHTML", r"outerHTML", r"insertAdjacentHTML", r"document\.write",
                        r"\beval\s*\(", r"new Function", r"DOMParser", r"createContextualFragment"):
            with self.subTest(pattern=pattern):
                self.assertNotRegex(self.modules_js, pattern)

    def test_module_explorer_only_loads_the_local_index(self):
        self.assertEqual(len(re.findall(r"\bfetch\s*\(", self.modules_js)), 1)
        self.assertIn("win.fetch(DATA_URL,", self.modules_js)
        self.assertIn("const DATA_URL = '../data/modules.json';", self.modules_js)
        self.assertTrue((MODULES.parent / "../data/modules.json").resolve().is_file())
        self.assertNotRegex(self.modules_js, r"XMLHttpRequest|WebSocket\s*\(|sendBeacon|localStorage")
        hosts = set(re.findall(r"https://([a-z0-9.-]+)/", self.modules_js))
        self.assertEqual(hosts, {"github.com"}, "only GitHub links are built, never requested")

    def test_displayed_version_and_counts_match_the_project(self):
        version = json.loads((ROOT / "cfg/zrk391.json").read_text(encoding="utf-8"))["version"]
        self.assertEqual(self.module_index["project"]["version"], version)
        eyebrow = re.search(r'<span class="eyebrow".*?</span></span>', self.markup, re.S).group(0)
        self.assertIn(f" {version} ", eyebrow)
        for path in (WEB / "html").glob("*.html"):
            for found in re.findall(r"\bv\d+\.\d+\.\d+\b", path.read_text(encoding="utf-8")):
                with self.subTest(page=path.name, version=found):
                    if path.name != "contributors.html":  # historical changelog credits
                        self.assertEqual(found, version)
        enabled = sum(module["enabled"] for module in self.module_index["modules"])
        self.assertIn(f"<strong>{enabled}</strong><span>ENABLED MODULES</span>", self.markup)
        self.assertIn(f"<strong>{len(self.module_index['categories'])}</strong><span>CATEGORIES</span>",
                      self.markup)

    def test_auth_module_present(self):
        # Firebase authentication is wired into every page via a shared module.
        auth_js = WEB / "js/auth.js"
        self.assertTrue(auth_js.is_file())
        source = self.auth_js
        self.assertIn("firebase-auth.js", source)
        self.assertIn("GoogleAuthProvider", source)
        self.assertIn("createUserWithEmailAndPassword", source)
        self.assertIn("signInWithPhoneNumber", source)
        self.assertIn('data-auth-toggle', self.markup)
        self.assertRegex(self.markup, r'auth\.js\?v=\d+')
        for page in PAGES:
            with self.subTest(page=page):
                self.assertRegex((WEB / "html" / page).read_text(encoding="utf-8"),
                                 r'<script type="module" src="\.\./js/auth\.js\?v=\d+"></script>')

    def test_auth_uses_only_real_firebase_exports(self):
        self.assertEqual(len(set(re.findall(r"firebasejs/(\d+\.\d+\.\d+)/", self.auth_js))
                             | set(re.findall(r'FIREBASE_VERSION = "(\d+\.\d+\.\d+)"', self.auth_js))), 1)
        auth_calls = module_calls(self.auth_js, "authModule") | module_calls(self.auth_js, "authMod")
        app_calls = module_calls(self.auth_js, "appModule") | module_calls(self.auth_js, "appMod")
        self.assertTrue(auth_calls)
        self.assertTrue(app_calls)
        self.assertEqual(auth_calls - FIREBASE_AUTH_EXPORTS, set())
        self.assertEqual(app_calls - FIREBASE_APP_EXPORTS, set())
        self.assertIn("sendPasswordResetEmail", auth_calls)
        self.assertIn("signOut", auth_calls)
        self.assertNotIn("getAnalytics", self.auth_js, "Analytics must be documented before it is loaded")

    def test_auth_error_messages_use_real_firebase_codes(self):
        block = re.search(r"const MESSAGES = \{(.*?)\n\};", self.auth_js, re.S).group(1)
        codes = set(re.findall(r'"(auth/[a-z-]+)"\s*:', block))
        self.assertTrue(codes)
        self.assertEqual(codes - FIREBASE_AUTH_ERROR_CODES, set())

    def test_auth_exposes_sign_out_and_state_for_other_scripts(self):
        self.assertRegex(self.auth_js, r"window\.auth = \{")
        self.assertRegex(self.auth_js, r"async signOut\(\)")
        self.assertIn('"mforce:auth"', self.auth_js)
        # The account menu is a separate element from the modal overlay.
        self.assertIn('$menu("[data-signout]")', self.auth_js)
        self.assertNotIn('$("[data-signout]")', self.auth_js)

    def test_konto_page_uses_external_script_without_inline_handlers(self):
        markup = KONTO.read_text(encoding="utf-8")
        parser = self.pages[KONTO]
        self.assertEqual([code for kind, code in parser.inline_scripts if code.strip()], [])
        self.assertRegex(markup, r'<script defer src="\.\./js/konto\.js\?v=\d+"></script>')
        self.assertNotRegex(markup + self.konto_js, r"\sonclick=|javascript:")
        # The sign-in prompt is visible without JavaScript; account content is not.
        self.assertRegex(markup, r'<section class="section" id="auth-required">')
        self.assertRegex(markup, r'id="konto-content" style="display:none"')

    def test_konto_script_ids_exist_in_page(self):
        used = set(re.findall(r"el\('([a-z0-9-]+)'\)", self.konto_js))
        used |= set(re.findall(r"'(konto-profile-[a-z]+)'", self.konto_js))
        self.assertIn("konto-progress-pct", used)
        ids = set(self.pages[KONTO].ids)
        self.assertEqual(used - ids, set())

    def test_konto_texts_describe_real_data_flows(self):
        text = KONTO.read_text(encoding="utf-8")
        for phrase in ("Firebase Authentication", "Google AdSense", "LocalStorage", "datenschutz.html"):
            self.assertIn(phrase, text)
        for claim in ("verlassen Ihren Rechner nicht", "nichts wird ohne Ihr Zutun hochgeladen"):
            self.assertNotIn(claim, text)

    def test_privacy_page_documents_every_external_host(self):
        privacy = PRIVACY.read_text(encoding="utf-8")
        hosts = set(re.findall(r"https://([a-z0-9.-]+)/", self.auth_js))
        for path, parser in self.pages.items():
            hosts |= {urlsplit(a).hostname for a in parser.assets if urlsplit(a).scheme == "https"}
        hosts.discard(None)
        self.assertIn("pagead2.googlesyndication.com", hosts)
        self.assertIn("www.gstatic.com", hosts)
        flows = (ROOT / "DSGVO/DATENFLUESSE.md").read_text(encoding="utf-8")
        for host in sorted(hosts):
            with self.subTest(host=host):
                self.assertTrue(host in privacy, f"{host} missing from web/html/datenschutz.html")
                self.assertTrue(host in flows, f"{host} missing from DSGVO/DATENFLUESSE.md")

    def test_privacy_page_documents_local_storage_keys(self):
        privacy = PRIVACY.read_text(encoding="utf-8")
        keys = set(re.findall(r"'(mforce_[a-z_]+)'", self.konto_js))
        keys.discard("mforce_member_since")  # legacy key, only removed by konto.js
        self.assertEqual(keys, {"mforce_tutorial_progress", "mforce_scan_profiles", "mforce_settings"})
        for key in keys:
            self.assertIn(key, privacy)

    def test_external_scripts_are_pinned(self):
        for path, parser in self.pages.items():
            for asset in parser.assets:
                with self.subTest(page=path.name, asset=asset):
                    self.assertNotIn("@latest", asset)

    def test_site_never_performs_network_scans(self):
        for name in ("site.js", "konto.js"):
            script = (WEB / "js" / name).read_text(encoding="utf-8")
            with self.subTest(script=name):
                self.assertNotRegex(script, r"\bfetch\s*\(|XMLHttpRequest|WebSocket\s*\(|sendBeacon")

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
        for path, parser in self.pages.items():
            if path.parent.name == "html":
                with self.subTest(page=path.name):
                    self.assertIn("main", parser.ids)

    @unittest.skipUnless(shutil.which("node"), "Node.js unavailable")
    def test_javascript_interactions(self):
        result = subprocess.run(["node", str(ROOT / "tests/site_interactions.js")],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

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
        scripts = sorted((WEB / "js").glob("*.js")) + [ROOT / "tests/site_interactions.js"]
        self.assertGreaterEqual(len(scripts), 4)
        for script in scripts:
            with self.subTest(script=script.name):
                result = subprocess.run(["node", "--check", str(script)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js unavailable")
    def test_inline_script_syntax(self):
        checked = 0
        with tempfile.TemporaryDirectory() as temp:
            for path, parser in self.pages.items():
                for index, (kind, code) in enumerate(parser.inline_scripts):
                    if not code.strip() or kind not in ("", "text/javascript", "module"):
                        continue
                    suffix = ".mjs" if kind == "module" else ".js"
                    script = Path(temp) / f"{path.stem}-{index}{suffix}"
                    script.write_text(code, encoding="utf-8")
                    checked += 1
                    with self.subTest(page=path.name, script=index):
                        result = subprocess.run(["node", "--check", str(script)],
                                                capture_output=True, text=True)
                        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertGreaterEqual(checked, 2, "root redirect pages contain inline scripts")


    def test_cdn_assets_are_pinned_with_subresource_integrity(self):
        tag = re.compile(r"<(?:script|link)\b[^>]*>", re.I)
        checked = 0
        for path in public_html_files(ROOT):
            for markup in tag.findall(path.read_text(encoding="utf-8")):
                if "unpkg.com" not in markup and "cdnjs.cloudflare.com" not in markup:
                    continue
                checked += 1
                with self.subTest(page=path.name, tag=markup[:90]):
                    self.assertRegex(markup, r'integrity="sha(384|512)-[A-Za-z0-9+/=]{40,}"')
                    self.assertIn('crossorigin="anonymous"', markup)
                    self.assertNotIn("@latest", markup)
        self.assertGreater(checked, 0)

if __name__ == "__main__":
    unittest.main()
