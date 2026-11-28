#!/usr/bin/env python3
"""Mirror public WordPress pages and linked files into a portable Pages tree."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from email.utils import parsedate_to_datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import tempfile
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

from lxml import etree, html

ORIGIN = "https://www.avoinsatakunta.fi/"
AGENT = "AvoinSatakuntaMigration/1.0"
ASSET = re.compile(
    r"\.(?:css|m?js|jpe?g|png|gif|webp|avif|svg|ico|woff2?|ttf|otf|eot|"
    r"pdf|docx?|pptx?|xlsx?|od[stp]|csv|tsv|txt|json|geojson|kml|kmz|gpx|"
    r"zip|gz|tgz|7z|rar|las|laz|shp|gpkg|tiff?|ipynb|mp[34]|m4[av]|wav|ogg|ogv|webm|mov|avi|vtt|xml|ics)$", re.I
)
IMAGE = re.compile(r"\.(?:jpe?g|png|gif|webp|avif|svg|ico)$", re.I)
BACKEND = re.compile(r"(?:^|/)(?:wp-admin|wp-json|wp-private|private)(?:/|$)|"
                     r"\.(?:php\d*|phtml|sql|bak|ini|log|env)(?:/|$)", re.I)
CSS_URL = re.compile(r"""url\(\s*(?:(["'])(.*?)\1|([^)]*?))\s*\)|@import\s+(["'])(.*?)\4""", re.I)
MAP_HOST = re.compile(r"maps?\.|arcgis|openstreetmap|kartta|mapbox|paikkatieto|wms|wmts|wfs", re.I)
FETCHABLE_QUERIES = {"cat", "p", "page_id", "attachment_id", "paged", "ical", "feed"}
LINK_REPAIRS = {
    "https://www.avoinsatakunta.fi/kiemi/a%20Simple%20Solution%20for%20Providing%20Building"
    "%20Data%20to%20Client%20Applications": "https://trepo.tuni.fi/handle/10024/221132",
}
VERSION_QUERIES = {"ver", "v", "version"}
SIZE_LIMIT = 1_000_000_000
GIT_LIMIT = 100 * 1024**2
ASSET_REPAIRS = {
    "wp-content/uploads/2014/02/ts1_1-300x193.png": "wp-content/uploads/2014/02/ts1_1.png",
    "wp-content/uploads/2014/02/ts1_2-300x116.png": "wp-content/uploads/2014/02/ts1_2.png",
    "sisalto-a4fr/wp-content/uploads/2014/02/avaras-ir02-140227-anna.pdf":
        "wp-content/uploads/2014/02/avaras-ir02-140227-anna.pdf",
    "sisalto-a4fr/wp-content/uploads/2014/05/avaras-ir03-140606-anna.pdf":
        "wp-content/uploads/2014/05/avaras-ir03-140606-anna.pdf",
}
REF_ATTRS = {
    "href", "src", "poster", "action", "cite", "longdesc", "background",
    "data-src", "data-lazy-src", "data-original", "data-href", "data-url", "data-thumb",
    "data-full-url", "data-large-file", "data-medium-file", "data-orig-file",
    "data-background", "data-poster", "data-lazy", "xlink:href",
}
STOCK_BACKEND = re.compile(r"form-maker|contact-form-7|email-before-download|wp-polls|comment-reply|"
                           r"google-analytics-for-wordpress|monsterinsights|googletagmanager|st_insights|"
                           r"the-events-calendar|tec-events|tribe-events", re.I)


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def write_json(path, value):
    atomic_write(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


def css_urls(source, transform):
    def replace(match):
        raw = match[2] if match[1] else match[3] if match[3] is not None else match[5]
        new = transform(raw.strip())
        if new == raw.strip():
            return match[0]
        return ('@import "' if match[5] is not None else 'url("') + new + (
            '"' if match[5] is not None else '")'
        )
    return CSS_URL.sub(replace, source)


SRCSET_URL = re.compile(r"(?:^|(?<=,))\s*(data:\S+|[^\s,]+)", re.I)


def srcset_urls(source, transform):
    return SRCSET_URL.sub(lambda m: m[0][:-len(m[1])] + transform(m[1]), source)


class OriginRedirect(HTTPRedirectHandler):
    def __init__(self, mirror):
        self.mirror = mirror

    def redirect_request(self, request, fp, code, message, headers, newurl):
        normalized = self.mirror.normalize(newurl)
        if (not normalized or not self.mirror.allowed(normalized) or
                urlsplit(normalized).path.startswith("/wp-json/") and
                not urlsplit(request.full_url).path.startswith("/wp-json/")):
            raise HTTPError(request.full_url, code, "Redirect outside public crawl scope", headers, fp)
        self.mirror.wait_turn()
        return super().redirect_request(request, fp, code, message, headers, normalized)


class Mirror:
    def __init__(self, args):
        self.args = args
        self.origin = args.origin.rstrip("/") + "/"
        self.host = urlsplit(self.origin).hostname
        self.hosts = {self.host, self.host.removeprefix("www."), "www." + self.host.removeprefix("www.")}
        self.cache = args.cache
        self.rate_lock = threading.Lock()
        self.next_request = 0.0
        self.next_transfer = 0.0
        self.delay = args.delay
        self.robots = None
        self.opener = build_opener(OriginRedirect(self))
        self.inventory = {}
        self.sources = {}
        self.reasons = defaultdict(set)
        self.references = defaultdict(set)
        self.results = {}
        self.errors = {}
        self.aliases = {}
        self.oversize = {}
        self.problems = defaultdict(set)
        self.imported = set()

    def normalize(self, value, base=None):
        try:
            url = urlsplit(urljoin(base or self.origin, value))
            if (url.scheme not in {"http", "https"} or url.hostname not in self.hosts
                or url.username or url.password or url.port not in {None, 80, 443, urlsplit(self.origin).port}):
                return None
            decoded = unquote(url.path or "/")
            if any(part in {".", ".."} for part in decoded.split("/")) or any(
                    char in decoded for char in ("\\", "\x00", "\r", "\n")):
                return None
            path = quote(decoded, safe="/:@!$&'()*+,;=-._~")
            origin = urlsplit(self.origin)
            return urlunsplit((origin.scheme, origin.netloc, path, url.query, ""))
        except ValueError:
            return None

    def allowed(self, url):
        path = unquote(urlsplit(url).path)
        # REST is requested only by explicit discovery calls. It is never mirrored.
        if BACKEND.search(path) and not path.startswith("/wp-json/"):
            return False
        return self.robots is None or self.robots.can_fetch(AGENT, url)

    def wait_turn(self):
        with self.rate_lock:
            now = time.monotonic()
            scheduled = max(now, self.next_request)
            self.next_request = scheduled + self.delay
        time.sleep(max(0, scheduled - now))

    def copy_response(self, response, target):
        limit = self.args.max_bytes_per_second
        if not limit:
            shutil.copyfileobj(response, target, 128 * 1024)
            return
        while chunk := response.read(128 * 1024):
            with self.rate_lock:
                now = time.monotonic()
                scheduled = max(now, self.next_transfer)
                self.next_transfer = scheduled + len(chunk) / limit
            time.sleep(max(0, scheduled - now))
            target.write(chunk)

    def cache_paths(self, url):
        key = hashlib.sha256(url.encode()).hexdigest()
        return self.cache / key[:2] / (key + ".body"), self.cache / key[:2] / (key + ".json")

    def fetch(self, url):
        if not self.allowed(url):
            raise ValueError("robots.txt or path restriction")
        body, metadata = self.cache_paths(url)
        negative = metadata.with_suffix(".error")
        if negative.is_file():
            failure = json.loads(negative.read_text())
            raise HTTPError(url, failure["code"], failure["reason"], {}, None)
        if body.is_file() and metadata.is_file():
            return json.loads(metadata.read_text()), body
        path = PurePosixPath(unquote(urlsplit(url).path))
        prefix = PurePosixPath("/wp-content/uploads")
        if self.args.uploads and path.is_relative_to(prefix) and ASSET.search(str(path)):
            relative = path.relative_to(prefix)
            root = self.args.uploads.resolve()
            local = (root / relative).resolve()
            if local.is_relative_to(root) and local.is_file() and local.stat().st_size:
                body.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(local, body)
                from mimetypes import guess_type
                info = {"url": url, "type": guess_type(local)[0] or "application/octet-stream",
                        "charset": None, "headers": {}, "local": True}
                write_json(metadata, info)
                return info, body
        for attempt in range(3):
            self.wait_turn()
            try:
                request = Request(url, headers={"User-Agent": AGENT})
                with self.opener.open(request, timeout=22) as response:
                    info = {"url": self.normalize(response.url), "type": response.headers.get_content_type(),
                            "charset": response.headers.get_content_charset(),
                            "headers": {k.lower(): v for k, v in response.headers.items()
                                        if k.lower().startswith("x-wp-total")}}
                    body.parent.mkdir(parents=True, exist_ok=True)
                    with tempfile.NamedTemporaryFile(dir=body.parent, delete=False) as target:
                        tmp = Path(target.name)
                        try:
                            self.copy_response(response, target)
                            expected = response.headers.get("Content-Length")
                            if expected and target.tell() != int(expected):
                                raise OSError("Incomplete response")
                        except BaseException:
                            tmp.unlink(missing_ok=True)
                            raise
                    os.replace(tmp, body)
                    write_json(metadata, info)
                    return info, body
            except HTTPError as exc:
                if exc.code in {404, 410}:
                    write_json(negative, {"code": exc.code, "reason": exc.reason})
                if exc.code not in {429, 500, 502, 503, 504} or attempt == 2:
                    raise
                retry_after = exc.headers.get("Retry-After", "")
                try:
                    seconds = int(retry_after)
                except ValueError:
                    try:
                        seconds = parsedate_to_datetime(retry_after).timestamp() - time.time()
                    except (TypeError, ValueError):
                        seconds = 2 ** (attempt + 1)
                with self.rate_lock:
                    self.next_request = max(self.next_request, time.monotonic() + max(1, seconds))
            except (OSError, URLError):
                if attempt == 2:
                    raise
                time.sleep(2 ** (attempt + 1))
        raise AssertionError("Fetch exhausted")

    def seed(self, value, kind, source=None):
        url = self.normalize(value, source)
        if not url or not self.allowed(url):
            return
        path = unquote(urlsplit(url).path)
        if BACKEND.search(path) or path.startswith("/wp-sitemap"):
            return
        queries = dict(parse_qsl(urlsplit(url).query))
        keys = set(queries)
        # Unlimited month/day browse controls need a live calendar. Keep the initial snapshots.
        if re.fullmatch(r"/events/(?:kuukausi|month|tanaan|today|day)/[0-9-]+/?", path) and kind != "seed":
            if source:
                self.problems["live_calendar_controls"].add((source, url))
            return
        calendar_query = path.startswith("/events/") and queries == {"eventDisplay": "past"}
        downloadable = bool(ASSET.search(path))
        if keys and not (keys <= FETCHABLE_QUERIES or calendar_query or downloadable or kind == "asset"):
            if source:
                self.problems["unmirrored_query"].add((source, url))
            return
        if kind == "asset" and not downloadable and not path.startswith("/wp-content/uploads/"):
            if source:
                self.problems["unrecognized_resource"].add((source, url))
            return
        self.reasons[url].add(kind)
        if source:
            self.references[url].add(source)

    def discovery_fetch(self, path):
        return self.fetch(urljoin(self.origin, path))

    def rest(self, collection, fields):
        rows = []
        per_page = 100
        for page in range(1, 1001):
            query = urlencode({"per_page": per_page, "page": page, "_fields": ",".join(fields),
                               "orderby": "id", "order": "asc"})
            info, body = self.discovery_fetch(f"wp-json/wp/v2/{collection}?{query}")
            batch = json.loads(body.read_bytes())
            rows.extend(batch)
            total_pages = info["headers"].get("x-wp-totalpages")
            last_page = page >= int(total_pages) if total_pages is not None else len(batch) < per_page
            if last_page:
                return rows
        raise ValueError(f"Too many REST pages: {collection}")

    def sitemap(self, url, seen):
        if url in seen:
            return
        seen.add(url)
        try:
            _, body = self.fetch(url)
            data = ElementTree.parse(body).getroot()
        except (OSError, ValueError, ElementTree.ParseError) as exc:
            self.sources[url] = str(exc)
            return
        is_index = data.tag.rsplit("}", 1)[-1] == "sitemapindex"
        links = [self.normalize(loc.text.strip(), url) for loc in data.findall("./*/{*}loc") if loc.text]
        self.sources[url] = len(links)
        for link in filter(None, links):
            if is_index:
                self.sitemap(link, seen)
            else:
                self.seed(link, "sitemap")

    def discover(self):
        sitemaps = set()
        try:
            _, body = self.discovery_fetch("robots.txt")
            lines = body.read_text().splitlines()
            self.robots = RobotFileParser()
            self.robots.parse(lines)
            sitemaps.update(self.robots.site_maps() or [])
            self.delay = max(self.delay, self.robots.crawl_delay(AGENT) or 0)
            rate = self.robots.request_rate(AGENT)
            if rate:
                self.delay = max(self.delay, rate.seconds / rate.requests)
        except (OSError, ValueError) as exc:
            self.sources["robots.txt"] = str(exc)
        self.seed(self.origin, "home")
        for seed in self.args.seed:
            self.seed(seed, "seed")
        seen = set()
        for candidate in sorted(sitemaps | {urljoin(self.origin, "wp-sitemap.xml"), urljoin(self.origin, "sitemap.xml")}):
            url = self.normalize(candidate)
            if url:
                self.sitemap(url, seen)
        base = ("id", "link", "slug", "name", "title")
        collections = {
            "posts": base + ("date", "author", "categories", "tags", "password"),
            "pages": base + ("parent", "password"),
            "categories": base + ("count", "parent"),
            "tags": base + ("count",),
            "users": base,
            "media": base + ("source_url", "mime_type", "post"),
            "tribe_events": base + ("date", "password"),
        }
        for collection, fields in collections.items():
            try:
                items = self.rest(collection, fields)
            except (OSError, ValueError) as exc:
                self.sources[collection] = str(exc)
                continue
            self.sources[collection] = len(items)
            self.inventory[collection] = items
            print(f"REST {collection}: {len(items)}", flush=True)
            if collection == "media":
                continue
            for item in items:
                if item.get("password") or not item.get("link"):
                    continue
                self.seed(item["link"], collection)
                if collection == "posts" and item.get("date"):
                    year, month, day = item["date"][:10].split("-")
                    for period in (year, f"{year}/{month}", f"{year}/{month}/{day}"):
                        self.seed(urljoin(self.origin, period + "/"), "date_archive")
                param = {"posts": "p", "pages": "page_id", "categories": "cat"}.get(collection)
                if param:
                    canonical = self.normalize(item["link"])
                    if canonical:
                        self.aliases[self.origin + f"?{param}={item['id']}"] = canonical
        self.seed(urljoin(self.origin, "events/"), "events_calendar")
        self.seed(urljoin(self.origin, "events/lista/?eventDisplay=past"), "events_calendar")
        self.discover_calendar()
        self.seed(self.origin + "?cat=-1", "all_posts")
        self.seed(urljoin(self.origin, "feed/"), "feed")
        self.seed(urljoin(self.origin, "comments/feed/"), "feed")
        self.aliases[self.origin + "index.php"] = self.origin
        if self.host in {"www.avoinsatakunta.fi", "avoinsatakunta.fi"}:
            for old, direct in ASSET_REPAIRS.items():
                self.aliases[urljoin(self.origin, old)] = urljoin(self.origin, direct)
                self.seed(urljoin(self.origin, direct), "verified_asset_repair")

    def discover_calendar(self):
        entries = []
        endpoint = "wp-json/tribe/events/v1/events"
        for page in range(1, 101):
            params = urlencode({"start_date": "2000-01-01", "end_date": str(date.today()),
                                "page": page, "per_page": 50})
            try:
                _, body = self.discovery_fetch(f"{endpoint}?{params}")
                data = json.loads(body.read_bytes())
            except (OSError, ValueError) as exc:
                self.sources[endpoint] = str(exc)
                return
            for event in data.get("events", []):
                if event.get("url"):
                    self.seed(event["url"], "calendar_event")
                    entries.append({key: event.get(key) for key in ("id", "url", "title", "start_date", "end_date")})
            if page >= data.get("total_pages", 0):
                self.sources[endpoint] = len(entries)
                self.inventory["events_calendar"] = entries
                return
        self.sources[endpoint] = "Calendar pagination exceeded 100 pages"

    def file_for(self, url, suffix=""):
        parts = urlsplit(url)
        path = unquote(parts.path).strip("/")
        if not suffix:
            return PurePosixPath(path, "index.html")
        if suffix == "asset":
            return PurePosixPath(path)
        return PurePosixPath(path, suffix)

    def output_path(self, url, kind):
        parsed = urlsplit(url)
        query = parse_qsl(parsed.query)
        if query and not (kind != "html" and {k for k, _ in query} <= VERSION_QUERIES):
            key = hashlib.sha256(parsed.query.encode()).hexdigest()[:16]
            base = PurePosixPath(unquote(parsed.path).strip("/"))
            if kind == "html":
                return PurePosixPath("_wp-query", base, key, "index.html")
            filename = base.name
            if "." not in filename:
                filename = "calendar.ics" if query == [("ical", "1")] else "download"
            return PurePosixPath("_wp-query", base.parent, key, filename)
        if kind == "html" and parsed.path.lower().endswith((".html", ".htm")):
            return self.file_for(url, "asset")
        if kind == "feed" and not ASSET.search(parsed.path):
            return self.file_for(url, "index.xml")
        return self.file_for(url, "" if kind == "html" else "asset")

    def retrieve(self, url):
        try:
            info, body = self.fetch(url)
            target = info["url"]
            path = urlsplit(target).path
            mime = info["type"]
            if mime in {"text/html", "application/xhtml+xml"}:
                if ASSET.search(path) and not path.lower().endswith((".html", ".htm")):
                    raise ValueError(f"Expected a file, received {mime}")
                kind = "html"
            elif mime in {"application/rss+xml", "application/atom+xml"} or re.search(r"/feed/?$", path):
                kind = "feed"
            elif (mime == "text/calendar" or ASSET.search(path) or path.startswith("/wp-content/uploads/")
                  or "asset" in self.reasons.get(url, ())):
                kind = "asset"
            else:
                raise ValueError(f"Unsupported content type {mime}")
            return info, body, kind, None
        except (OSError, ValueError) as exc:
            return None, None, None, str(exc)

    def crawl(self):
        done = set()
        with ThreadPoolExecutor(max_workers=self.args.workers) as workers:
            while batch := sorted(self.reasons.keys() - done,
                                  key=lambda url: ("asset" not in self.reasons[url], url)):
                if len(done) + len(batch) > self.args.max_urls:
                    raise ValueError(f"Crawl exceeded --max-urls ({self.args.max_urls})")
                print(f"Discovering {len(batch)} URLs, {len(done)} already processed", flush=True)
                done.update(batch)
                for url, result in zip(batch, workers.map(self.retrieve, batch)):
                    info, body, kind, error = result
                    if error:
                        self.errors[url] = error
                        continue
                    final = info["url"]
                    if final != url:
                        self.aliases[url] = final
                        self.reasons[final].update(self.reasons[url])
                        self.references[final].update(self.references[url])
                        done.add(final)
                    if final in self.results:
                        continue
                    self.results[final] = (info, body, kind)
                    if info.get("local"):
                        self.imported.add(final)
                    if kind == "html":
                        try:
                            self.inspect_html(self.parse_html(body, info), final)
                        except (etree.ParserError, ValueError) as exc:
                            self.errors[final] = str(exc)
                            del self.results[final]
                    elif urlsplit(final).path.lower().endswith(".css"):
                        css_urls(body.read_text(encoding=info["charset"] or "utf-8", errors="replace"),
                                 lambda ref: self.discover_reference(ref, final, "asset"))

    @staticmethod
    def parse_html(body, info):
        parser = html.HTMLParser(encoding=info["charset"] or "utf-8")
        root = html.parse(str(body), parser).getroot()
        if root is None:
            raise ValueError("Empty or invalid HTML response")
        return root

    @staticmethod
    def public_embed(url):
        parts = urlsplit(url)
        if parts.hostname == "www.google.com" and parts.path == "/maps/embed/v1/place":
            query = dict(parse_qsl(parts.query))
            if "key" in query and query.get("q"):
                return "https://www.google.com/maps?" + urlencode({"q": query["q"], "output": "embed"})
        return url

    def discover_reference(self, value, source, kind):
        if not value or value.startswith(("#", "data:", "javascript:", "mailto:", "tel:", "blob:")):
            return value
        absolute = urljoin(source, value)
        if self.normalize(absolute):
            if BACKEND.search(unquote(urlsplit(absolute).path)):
                self.problems["wordpress_endpoint"].add((source, absolute))
            else:
                self.seed(absolute, kind, source)
        elif urlsplit(absolute).scheme in {"http", "https"}:
            if kind == "embed":
                absolute = self.public_embed(absolute)
            self.problems["external_" + kind].add((source, absolute))
            parts = urlsplit(absolute)
            if MAP_HOST.search(parts.hostname or "") or "/maps" in parts.path or MAP_HOST.search(parts.query):
                self.problems["maps_and_geodata"].add((source, absolute))
        return value

    @staticmethod
    def backend_script(node):
        return node.tag == "script" and (
            STOCK_BACKEND.search(" ".join((node.get("id", ""), node.get("src", ""))))
            or node.get("id", "").startswith("twb-")
            or re.search(r"\b(?:gtag|MonsterInsightsDualTracker)\s*\(|\b(?:monsterinsights_frontend|MonsterInsightsDefaultLocations)\b",
                         node.text or "")
        )

    def html_references(self, doc, transform):
        for node in doc.iter():
            if not isinstance(node.tag, str):
                continue
            tag = node.tag
            for attr, value in list(node.attrib.items()):
                if not value.strip():
                    continue
                if attr in {"srcset", "data-srcset", "data-lazy-srcset", "imagesrcset"}:
                    node.set(attr, srcset_urls(value, lambda ref: transform(ref, "asset")))
                elif attr == "style":
                    node.set(attr, css_urls(value, lambda ref: transform(ref, "asset")))
                elif attr in REF_ATTRS or (attr == "data" and tag == "object") or (
                        attr == "content" and node.get("property", "") in
                        {"og:image", "og:image:secure_url", "og:video", "og:video:secure_url"}):
                    if tag == "form" or (tag == "link" and node.get("rel") in {
                            "canonical", "shortlink", "EditURI", "pingback", "dns-prefetch", "preconnect",
                            "https://api.w.org/", "profile"}):
                        continue
                    if tag in {"iframe", "embed", "object"} and attr in {"src", "data"}:
                        kind = "embed"
                    elif tag in {"a", "area"} or (tag == "link" and (
                            node.get("rel") in {"next", "prev", "alternate"})):
                        kind = "link"
                    else:
                        kind = "asset"
                    node.set(attr, transform(value, kind))
            if tag == "style" and node.text:
                node.text = css_urls(node.text, lambda ref: transform(ref, "asset"))

    def strip_archive_feed_metadata(self, doc, url):
        for node in doc.xpath('//link[@rel="alternate"][@type="application/rss+xml"][@href]'):
            feed = self.normalize(node.get("href"), url)
            if feed and urlsplit(feed).path not in {"/feed/", "/comments/feed/"}:
                self.problems["archive_feed_metadata"].add((url, feed))
                node.drop_tree()

    def inspect_html(self, doc, url):
        for form in doc.xpath("//form"):
            if not form.xpath(".//input[@name='s']"):
                details = " ".join(filter(None, [form.get("method"), form.get("action"),
                                                 form.get("id"), form.get("class")]))
                self.problems["forms"].add((url, details))
        for script in doc.xpath("//script"):
            if self.backend_script(script):
                self.problems["wordpress_scripts"].add((url, script.get("src") or script.get("id") or "inline"))
                script.drop_tree()
        self.strip_archive_feed_metadata(doc, url)
        self.html_references(doc, lambda ref, kind: self.discover_reference(ref, url, kind))

    def local_link(self, path, from_path):
        target = path.parent.as_posix() if path.name == "index.html" else path.as_posix()
        rel = posixpath.relpath(target, from_path.parent.as_posix())
        return quote(rel, safe="/.-_~") + ("/" if path.name == "index.html" else "")

    def resolve(self, url):
        seen = set()
        while url in self.aliases and url not in seen:
            seen.add(url)
            url = self.aliases[url]
        return url

    def rewrite_ref(self, value, kind, url, from_path, routes):
        if not value or value.startswith(("#", "data:", "javascript:", "mailto:", "tel:", "blob:")):
            return value
        absolute = urljoin(url, value)
        normalized = self.normalize(absolute)
        if not normalized:
            if kind == "embed":
                converted = self.public_embed(absolute)
                if converted != absolute:
                    return converted
            return value
        if kind == "link" and normalized in LINK_REPAIRS:
            self.problems["repaired_external_link"].add((url, LINK_REPAIRS[normalized]))
            return LINK_REPAIRS[normalized]
        target = self.resolve(normalized)
        if target not in routes and target not in self.oversize:
            bare = urlsplit(target)
            if not bare.query:
                more = bare.path.rstrip("/") + "/"
                alternate = self.resolve(urlunsplit(bare._replace(path=more)))
                if alternate in routes or alternate in self.oversize:
                    target = alternate
        if target in self.oversize:
            return self.oversize[target] + (("#" + urlsplit(absolute).fragment) if urlsplit(absolute).fragment else "")
        if target not in routes:
            if not BACKEND.search(unquote(urlsplit(normalized).path)) and kind in {"asset", "link", "embed"}:
                self.problems["origin_fallback_" + kind].add((url, normalized))
            return absolute
        fragment = urlsplit(absolute).fragment
        return self.local_link(routes[target], from_path) + ("#" + fragment if fragment else "")

    def prepare_html(self, doc, url, path, routes):
        self.strip_archive_feed_metadata(doc, url)
        for node in doc.xpath("//script|//link|//a[@href]|//base"):
            if self.backend_script(node) or node.tag == "base":
                node.drop_tree()
            elif node.tag == "link" and node.get("rel") == "alternate" and node.get("type") == "text/calendar":
                target = self.normalize(node.get("href") or "", url)
                if not target or self.resolve(target) not in routes:
                    node.drop_tree()
            elif node.tag == "link" and (
                    node.get("rel") in {"canonical", "shortlink", "EditURI", "pingback", "https://api.w.org/"}
                    or "/wp-json/" in node.get("href", "")):
                node.drop_tree()
            elif node.tag == "a" and "/wp-login.php" in node.get("href", ""):
                node.drop_tree()
        head = doc.find("head")
        for node in doc.xpath('//form'):
            if node.xpath(".//input[@name='s']"):
                node.set("action", self.local_link(PurePosixPath("_haku/index.html"), path))
            elif node.xpath(".//select[@name='cat']"):
                node.set("action", self.local_link(PurePosixPath("index.html"), path))
            elif self.normalize(node.get("action") or url, url) and (
                    node.get("method", "").lower() == "post" or
                    re.search(r"wpcf7|commentform|wp-polls|fm-form|tribe-events|email-before-download",
                              " ".join((node.get("id", ""), node.get("class", ""))), re.I)):
                msg = html.Element("p", {"class": "static-form-notice"})
                msg.text = "Lomake on arkistoitu. Lähetys ei ole käytettävissä."
                node.addprevious(msg)
                for control in node.xpath(".//button|.//input|.//select|.//textarea"):
                    control.set("disabled", "disabled")
                node.attrib.pop("action", None)
        self.html_references(doc, lambda ref, kind: self.rewrite_ref(ref, kind, url, path, routes))
        for node in doc.xpath('//meta[@property="og:url"]'):
            node.drop_tree()
        if head is not None:
            for node in head.xpath("./meta[@charset]"):
                node.set("charset", "UTF-8")
        body = doc.find("body")
        if body is not None:
            script = html.Element("script", {
                "src": self.local_link(PurePosixPath("_mirror/routes.js"), path),
                "data-root": self.local_link(PurePosixPath("index.html"), path),
                "defer": "defer",
            })
            body.append(script)
        return doc

    def search_item(self, doc, url, path):
        main = doc.xpath('//main|//*[@id="primary"]|//*[@id="content"]')
        areas = main[0].xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " entry-content ")]') if main else []
        if not areas and main:
            areas = main
        paragraphs = (text for area in areas
                      for text in area.xpath(".//text()[not(ancestor::script or ancestor::style)]"))
        text = " ".join(" ".join(paragraphs).split())
        title = " ".join(doc.xpath("//title/text()")).strip()
        return {"url": self.local_link(path, PurePosixPath("_haku/index.html")), "title": title,
                "text": text, "source": url}

    def build(self):
        target = self.args.output.resolve()
        if target.exists() and not (target / ".mirror-generated").is_file():
            raise ValueError(f"Build output already exists and was not generated by mirror.py: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        routes = {}
        used_paths = {}
        release_urls = {}
        if self.args.release_map:
            release_urls = json.loads(self.args.release_map.read_text())
        for url, (_, body, kind) in sorted(self.results.items()):
            if url in release_urls:
                parsed = urlsplit(release_urls[url])
                if parsed.scheme != "https" or not parsed.hostname:
                    raise ValueError(f"Invalid HTTPS release URL for {url}")
                self.oversize[url] = release_urls[url]
                continue
            path = self.output_path(url, kind)
            if any(part.startswith(".") for part in path.parts):
                self.errors[url] = "Hidden output path"
                continue
            if path in used_paths:
                existing = used_paths[path]
                if hash_file(self.results[existing][1]) != hash_file(body):
                    self.errors[url] = f"Different contents for shared path {path}"
                    continue
            used_paths[path] = url
            routes[url] = path
        if routes.get(self.origin) != PurePosixPath("index.html"):
            raise ValueError("Homepage is missing")
        staging = Path(tempfile.mkdtemp(prefix=".mirror-build-", dir=target.parent))
        try:
            search = []
            for path, url in sorted(used_paths.items()):
                info, body, kind = self.results[url]
                output = staging / path
                output.parent.mkdir(parents=True, exist_ok=True)
                if kind == "html":
                    doc = self.prepare_html(self.parse_html(body, info), url, path, routes)
                    reasons = self.reasons[url]
                    indexable = url == self.origin or reasons & {"posts", "pages", "tribe_events", "calendar_event"}
                    if indexable and not doc.xpath('//form[contains(@class, "post-password-form")]'):
                        search.append(self.search_item(doc, url, path))
                    atomic_write(output, html.tostring(doc, encoding="UTF-8", method="html", doctype="<!DOCTYPE html>"))
                elif path.suffix.lower() == ".css":
                    original = body.read_text(encoding=info["charset"] or "utf-8", errors="replace")
                    converted = css_urls(original, lambda ref: self.rewrite_ref(ref, "asset", url, path, routes))
                    atomic_write(output, converted.encode())
                else:
                    shutil.copyfile(body, output)
            self.build_generated(staging, routes, search)
            if target.exists():
                # Generated trees are replaced only after a complete render.
                with tempfile.TemporaryDirectory(prefix=".mirror-old-", dir=target.parent) as previous:
                    backup = Path(previous) / target.name
                    target.rename(backup)
                    try:
                        staging.rename(target)
                    except OSError:
                        backup.rename(target)
                        raise
            else:
                staging.rename(target)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
        return routes

    def build_generated(self, staging, routes, search):
        resources = Path(__file__).resolve().parent / "static"
        shutil.copytree(resources, staging, dirs_exist_ok=True)
        atomic_write(staging / ".nojekyll", b"")
        atomic_write(staging / ".mirror-generated", b"")
        write_json(staging / "_haku/index.json", sorted(search, key=lambda row: row["title"]))
        aliases = {}
        for url, route in routes.items():
            p = urlsplit(url)
            if not p.query and route.name == "index.xml" and p.path.rstrip("/").endswith("/feed"):
                page = staging / route.parent / "index.html"
                atomic_write(page, b'<!doctype html><html lang="fi"><meta charset="utf-8"><title>RSS</title>'
                                   b'<meta http-equiv="refresh" content="0; url=index.xml"><a href="index.xml">RSS</a></html>')
        special = {"_mirror", "_haku", "_wp-query"}
        for alt in sorted(set(self.aliases) | {url for url in routes if urlsplit(url).query}):
            final = self.resolve(alt)
            if final not in routes or alt == final and not urlsplit(alt).query:
                continue
            source = urlsplit(alt)
            key = unquote(source.path).rstrip("/") + "/" + (("?" + source.query) if source.query else "")
            aliases[key] = self.local_link(routes[final], PurePosixPath("index.html"))
            if (self.results[final][2] != "html" or source.query or BACKEND.search(source.path)
                    or not source.path.strip("/")
                    or source.path.strip("/").split("/")[0] in special):
                continue
            old = self.output_path(alt, "html")
            dest = staging / old
            if dest.exists() or any(parent.is_file() for parent in dest.parents if parent.is_relative_to(staging)):
                continue
            link = self.local_link(routes[final], old)
            page = html.Element("html", lang="fi")
            head = etree.SubElement(page, "head")
            etree.SubElement(head, "meta", charset="utf-8")
            etree.SubElement(head, "meta", {"http-equiv": "refresh", "content": f"0; url={link}"})
            etree.SubElement(head, "title").text = "Avoin Satakunta"
            etree.SubElement(etree.SubElement(page, "body"), "a", href=link).text = "Siirry sivulle"
            atomic_write(dest, html.tostring(page, encoding="UTF-8", doctype="<!DOCTYPE html>"))
        atomic_write(staging / "_mirror/aliases.js",
                     ("window.avoinSatakuntaAliases = " + json.dumps(aliases, ensure_ascii=True) + ";\n").encode())


    def report(self, routes):
        all_files = [path for path in self.args.output.rglob("*") if path.is_file()]
        sizes = {path.relative_to(self.args.output).as_posix(): path.stat().st_size for path in all_files}
        images_by_digest = defaultdict(list)
        for path in all_files:
            if IMAGE.search(path.name):
                images_by_digest[hash_file(path)].append(path.relative_to(self.args.output).as_posix())
        identical = [sorted(paths) for paths in images_by_digest.values() if len(paths) > 1]
        originals = {self.normalize(item.get("source_url", "")) for item in self.inventory.get("media", [])
                     if item.get("source_url")}
        copied_originals = originals & routes.keys()
        unreferenced = originals - self.reasons.keys()
        local_origin = set(self.reasons)
        missing = [{"url": url, "error": error, "kinds": sorted(self.reasons[url]),
                    "linked_from": sorted(self.references[url])}
                   for url, error in sorted(self.errors.items())
                   if self.resolve(url) not in routes and url not in LINK_REPAIRS]
        assets = [{
            "url": url, "file": path.as_posix(), "bytes": sizes[path.as_posix()],
            "type": self.results[url][0]["type"], "linked_from": sorted(self.references[url]),
        } for url, path in sorted(routes.items()) if self.results[url][2] == "asset"]
        inventory = {
            "origin": self.origin,
            "sources": self.sources,
            "summary": {
                "html": sum(self.results[url][2] == "html" for url in routes),
                "feeds": sum(self.results[url][2] == "feed" for url in routes),
                "assets": len(assets), "files": len(sizes), "bytes": sum(sizes.values()),
                "asset_types": dict(Counter(item["type"] for item in assets)),
                "url_count_by_kind": dict(Counter(kind for url in routes for kind in self.reasons[url])),
                "requested_urls": len(local_origin), "missing": len(missing),
                "static_search_entries": len(json.loads((self.args.output / "_haku/index.json").read_text())),
                "same_byte_image_groups": len(identical),
                "same_byte_extra_bytes": sum(sizes[paths[0]] * (len(paths) - 1) for paths in identical),
                "rest_media_paths": len(originals), "rest_media_paths_copied": len(copied_originals),
            },
            "pages": [{"url": url, "file": path.as_posix(), "kinds": sorted(self.reasons[url])}
                      for url, path in sorted(routes.items()) if self.results[url][2] == "html"],
            "assets": assets,
            "aliases": {url: target for url, target in sorted(self.aliases.items()) if self.resolve(url) in routes},
            "missing": missing,
            "possible_unlinked_media": sorted(unreferenced),
            "local_imports": sorted(self.imported),
            "release_links": self.oversize,
            "identical_images": identical,
            "largest_files": sorted(sizes.items(), key=lambda item: -item[1])[:30],
            "git_50_mib_warning": {name: size for name, size in sizes.items() if size > 50 * 1024**2},
            "git_100_mib_hard_limit": {name: size for name, size in sizes.items() if size > GIT_LIMIT},
            "observations": {key: [{"page": page, "value": value} for page, value in sorted(pairs)]
                             for key, pairs in sorted(self.problems.items())},
        }
        write_json(self.args.reports / "mirror.json", inventory)
        print(json.dumps(inventory["summary"], ensure_ascii=False, indent=2), flush=True)
        if inventory["summary"]["bytes"] >= SIZE_LIMIT or inventory["git_100_mib_hard_limit"]:
            raise ValueError("Pages/Git size budget exceeded. Move public large files using --release-map and rebuild.")


def hash_file(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default=ORIGIN)
    parser.add_argument("--cache", type=Path, default=Path(".cache/wordpress"))
    parser.add_argument("--output", type=Path, default=Path("site"))
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--uploads", type=Path)
    parser.add_argument("--release-map", type=Path)
    parser.add_argument("--seed", action="append", default=[])
    parser.add_argument("--delay", type=float, default=0.5, help="Minimum seconds between request starts")
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--max-bytes-per-second", type=int, default=2 * 1024**2,
                        help="Aggregate download bandwidth limit (0 disables the bandwidth cap)")
    parser.add_argument("--max-urls", type=int, default=5000)
    parser.add_argument("--inventory-only", action="store_true")
    args = parser.parse_args()
    origin = urlsplit(args.origin)
    if (origin.scheme not in {"http", "https"} or not origin.hostname or origin.path not in {"", "/"}
            or origin.query or origin.fragment or origin.username or origin.password):
        parser.error("--origin must be an HTTP(S) site root")
    if not (args.delay >= 0.1 and 1 <= args.workers <= 10 and args.max_urls > 0):
        parser.error("Use --delay ≥ 0.1, --workers 1–10 and --max-urls > 0")
    if args.max_bytes_per_second < 0:
        parser.error("--max-bytes-per-second must be non-negative")
    if args.uploads and not args.uploads.is_dir():
        parser.error("--uploads must point to a folder containing year subfolders")
    mirror = Mirror(args)
    mirror.discover()
    write_json(args.reports / "wordpress.json", {"sources": mirror.sources, "collections": mirror.inventory})
    if args.inventory_only:
        return
    mirror.crawl()
    routes = mirror.build()
    mirror.report(routes)


if __name__ == "__main__":
    main()
