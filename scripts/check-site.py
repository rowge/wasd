#!/usr/bin/env python3
"""Check the WASD site pages, assets, and anchors.

Offline mode reads site/. Live mode requests a base URL. --self-check
covers valid links, broken links, broken anchors, clean URLs, and a
soft 404, using a loopback server so the check needs no network.
"""

from __future__ import annotations

import argparse
import tempfile
import threading
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

SITE_HOSTS = {"wasd.run", "www.wasd.run"}
SKIP_SCHEMES = {"mailto", "tel", "javascript", "data"}
ASSET_TAGS = {"img", "script", "source", "iframe", "video", "audio", "embed"}
HREF_TAGS = {"a", "link", "area"}


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.refs = []

    def handle_starttag(self, tag, attrs):
        found = {key: value for key, value in attrs if value is not None}
        if "id" in found:
            self.ids.add(found["id"])
        if tag in HREF_TAGS and "href" in found:
            self.refs.append(found["href"])
        if tag in ASSET_TAGS and "src" in found:
            self.refs.append(found["src"])
        if "srcset" in found:
            for part in found["srcset"].split(","):
                url = part.strip().split(" ", 1)[0]
                if url:
                    self.refs.append(url)


def parse_page(path):
    parser = PageParser()
    parser.feed(path.read_text(encoding="utf-8"))
    parser.close()
    return parser


def html_pages(site):
    return sorted(path for path in site.glob("*.html") if path.is_file())


def clean_name(path):
    if path.name == "index.html":
        return "/"
    return "/" + path.stem


def resolve_site_path(site, url_path):
    """Map a URL path onto a file in site/. Clean URLs become .html files."""
    raw = unquote(url_path or "/")
    if not raw.startswith("/"):
        raw = "/" + raw
    relative = raw.lstrip("/")
    candidates = []
    if relative in {"", "."}:
        candidates.append(site / "index.html")
    else:
        target = (site / relative).resolve()
        site_root = site.resolve()
        if target != site_root and site_root not in target.parents:
            return None
        candidates.append(target)
        if target.suffix == "":
            candidates.append(Path(str(target) + ".html"))
            candidates.append(target / "index.html")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def is_internal(parsed, page_url):
    if parsed.scheme in SKIP_SCHEMES:
        return False
    if parsed.scheme in {"http", "https"}:
        return parsed.hostname in SITE_HOSTS
    if parsed.scheme:
        return False
    return True


def split_ref(page_url, ref):
    joined = urljoin(page_url, ref)
    parsed = urlparse(joined)
    path = parsed.path or "/"
    fragment = unquote(parsed.fragment) if parsed.fragment else ""
    return parsed, path, fragment


def offline_check(site):
    site = Path(site)
    errors = []
    pages = html_pages(site)
    if not pages:
        return [f"{site} has no HTML pages"]
    parsed_pages = {page: parse_page(page) for page in pages}
    ids = {page: parsed.ids for page, parsed in parsed_pages.items()}

    for page, parsed in parsed_pages.items():
        page_url = "https://wasd.run" + clean_name(page)
        if page.name != "index.html":
            page_url = "https://wasd.run/" + page.name
        for ref in parsed.refs:
            if not ref or ref.startswith("#"):
                fragment = unquote(ref[1:]) if ref.startswith("#") else ""
                if fragment and fragment not in parsed.ids:
                    errors.append(f"{page.name}: missing anchor #{fragment}")
                continue
            target, path, fragment = split_ref(page_url, ref)
            if not is_internal(target, page_url):
                continue
            found = resolve_site_path(site, path)
            if found is None:
                errors.append(f"{page.name}: missing {ref}")
                continue
            if fragment:
                if found.suffix != ".html":
                    errors.append(f"{page.name}: {ref} is not a page")
                    continue
                page_ids = ids.get(found)
                if page_ids is None:
                    page_ids = parse_page(found).ids
                    ids[found] = page_ids
                if fragment not in page_ids:
                    errors.append(f"{page.name}: missing anchor {ref}")
    return errors


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(NoRedirect)


def fetch(url, method="GET"):
    request = Request(url, method=method, headers={"User-Agent": "wasd-check-site"})
    try:
        with OPENER.open(request, timeout=20) as response:
            return response.status, dict(response.headers), response.geturl()
    except HTTPError as exc:
        return exc.code, dict(exc.headers or {}), url
    except URLError as exc:
        raise SystemExit(f"{url} could not be fetched: {exc}") from exc


def live_status_ok(status):
    return status in {200, 301, 308}


def live_check(base, site):
    base = base.rstrip("/")
    site = Path(site)
    errors = []
    live_host = urlparse(base).hostname
    pages = html_pages(site)
    for page in pages:
        clean = clean_name(page)
        url = base + ("" if clean == "/" else clean)
        status, headers, _final = fetch(url)
        if status in {301, 308}:
            location = headers.get("Location") or headers.get("location") or ""
            followed_url = urljoin(url if url.endswith("/") else url + "/", location)
            followed, _, _ = fetch(followed_url)
            if followed != 200:
                errors.append(f"{url} redirected to HTTP {followed}")
        elif status != 200:
            errors.append(f"{url} returned HTTP {status}")
        html_url = base + "/" + page.name
        html_status, _, _ = fetch(html_url)
        if not live_status_ok(html_status):
            errors.append(f"{html_url} returned HTTP {html_status}")
        parsed = parse_page(page)
        page_url = base + ("/" if clean == "/" else clean)
        for ref in parsed.refs:
            if not ref or ref.startswith("#"):
                continue
            target, path, _fragment = split_ref(page_url, ref)
            if target.scheme in SKIP_SCHEMES:
                continue
            if target.scheme in {"http", "https"}:
                if target.hostname not in SITE_HOSTS and target.hostname != live_host:
                    continue
            check_url = urljoin(base + "/", path.lstrip("/"))
            ref_status, _, _ = fetch(check_url)
            if not live_status_ok(ref_status):
                errors.append(f"{page.name}: {ref} returned HTTP {ref_status}")
    missing = base + "/wasd-check-site-missing-path"
    missing_status, _, _ = fetch(missing)
    if missing_status != 404:
        errors.append(f"{missing} returned HTTP {missing_status}, not 404")
    return errors


class SiteHandler(BaseHTTPRequestHandler):
    site = None
    soft_404 = False
    clean_redirect = True

    def log_message(self, format, *args):
        return

    def do_GET(self):
        self.serve()

    def do_HEAD(self):
        self.serve(body=False)

    def serve(self, body=True):
        parsed = urlparse(self.path)
        path = parsed.path or "/"
        if self.clean_redirect and path not in {"/", ""} and not Path(path).suffix:
            html = resolve_site_path(self.site, path)
            if html is not None and html.suffix == ".html" and path.rstrip("/") == clean_name(html):
                self.send_response(301)
                self.send_header("Location", "/" + html.name)
                self.end_headers()
                return
        found = resolve_site_path(self.site, path)
        if found is None:
            if self.soft_404:
                found = self.site / "index.html"
            else:
                self.send_error(404, "Not found")
                return
        data = found.read_bytes()
        self.send_response(200)
        content = "text/html; charset=utf-8" if found.suffix == ".html" else "application/octet-stream"
        self.send_header("Content-Type", content)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if body:
            self.wfile.write(data)


def start_server(site, soft_404=False, clean_redirect=True):
    handler = type(
        "BoundSiteHandler",
        (SiteHandler,),
        {"site": Path(site), "soft_404": soft_404, "clean_redirect": clean_redirect},
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}"


def write_fixture(root, broken=False, broken_anchor=False):
    root = Path(root)
    (root / "images").mkdir(parents=True, exist_ok=True)
    (root / "images" / "logo.png").write_bytes(b"png")
    (root / "styles.css").write_text("body{color:#fff}\n", encoding="utf-8")
    index = """<!DOCTYPE html>
<html><head>
<link rel="stylesheet" href="styles.css">
<link rel="icon" href="favicon.png">
</head><body>
<p id="downloads">Download</p>
<a href="/apps">Install</a>
<a href="/apps#launchers">Launchers</a>
<a href="#downloads">Downloads</a>
<img src="images/logo.png" alt="">
</body></html>
"""
    apps = """<!DOCTYPE html>
<html><body>
<h2 id="launchers">Launchers</h2>
<a href="/">Home</a>
<a href="/#downloads">Downloads</a>
</body></html>
"""
    (root / "favicon.png").write_bytes(b"png")
    if broken:
        index = index.replace('href="/apps"', 'href="/missing-page"')
        index = index.replace('src="images/logo.png"', 'src="images/gone.png"')
    if broken_anchor:
        apps = apps.replace('id="launchers"', 'id="other"')
        index = index.replace('href="#downloads"', 'href="#nowhere"')
    (root / "index.html").write_text(index, encoding="utf-8")
    (root / "apps.html").write_text(apps, encoding="utf-8")
    return root


def self_check():
    with tempfile.TemporaryDirectory(prefix="wasd-site-check-") as tmp:
        root = Path(tmp)
        good = write_fixture(root / "good")
        errors = offline_check(good)
        if errors:
            raise SystemExit("valid fixture failed: " + "; ".join(errors))
        if resolve_site_path(good, "/apps") != good / "apps.html":
            raise SystemExit("clean URL /apps did not map to apps.html")
        if resolve_site_path(good, "/") != good / "index.html":
            raise SystemExit("clean URL / did not map to index.html")

        broken = write_fixture(root / "broken", broken=True)
        broken_errors = offline_check(broken)
        if not any("missing-page" in item or "missing /missing-page" in item for item in broken_errors):
            raise SystemExit(f"a broken page link was missed: {broken_errors}")
        if not any("gone.png" in item for item in broken_errors):
            raise SystemExit(f"a broken asset was missed: {broken_errors}")

        anchors = write_fixture(root / "anchors", broken_anchor=True)
        anchor_errors = offline_check(anchors)
        if not any("#nowhere" in item for item in anchor_errors):
            raise SystemExit(f"a broken same-page anchor was missed: {anchor_errors}")
        if not any("#launchers" in item for item in anchor_errors):
            raise SystemExit(f"a broken cross-page anchor was missed: {anchor_errors}")

        server, base = start_server(good, soft_404=False, clean_redirect=True)
        try:
            live_errors = live_check(base, good)
            if live_errors:
                raise SystemExit("live fixture failed: " + "; ".join(live_errors))
            status, headers, _ = fetch(base + "/apps")
            if status not in {301, 308}:
                raise SystemExit(f"clean URL /apps returned HTTP {status}, not a redirect")
            location = headers.get("Location") or headers.get("location") or ""
            if not location.endswith("/apps.html") and location != "apps.html":
                raise SystemExit(f"clean URL /apps redirected to {location}")
        finally:
            server.shutdown()
            server.server_close()

        soft, soft_base = start_server(good, soft_404=True, clean_redirect=False)
        try:
            soft_errors = live_check(soft_base, good)
            if not any("not 404" in item for item in soft_errors):
                raise SystemExit(f"a soft 404 was missed: {soft_errors}")
        finally:
            soft.shutdown()
            soft.server_close()
    print("site self-check ok")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check WASD site links and anchors")
    parser.add_argument("--site", default="site", help="Site folder for offline checks")
    parser.add_argument("--live", metavar="BASE_URL", help="Also check a live base URL")
    parser.add_argument("--self-check", action="store_true", help="Run built-in checks")
    args = parser.parse_args(argv)
    if args.self_check:
        self_check()
        return 0
    site = Path(args.site)
    errors = offline_check(site)
    if args.live:
        errors.extend(live_check(args.live, site))
    if errors:
        for item in errors:
            print(item)
        return 1
    mode = "offline and live" if args.live else "offline"
    print(f"site {mode} check ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
