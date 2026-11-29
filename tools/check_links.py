#!/usr/bin/env python3
"""Audit a static site. Network requests are opt-in and grouped by host."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from ipaddress import ip_address
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urldefrag, urljoin, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

from lxml import html

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from mirror import Mirror, atomic_write, css_urls  # noqa: E402

BASE = "https://petrilinna.github.io/avoinsatakunta/"
LIVE = {"livestream.com", "new.livestream.com", "www.livestream.com"}
SHARE = {
    ("twitter.com", "/intent/tweet"), ("www.linkedin.com", "/shareArticle"),
    ("www.facebook.com", "/sharer.php"), ("www.facebook.com", "/sharer/sharer.php"),
}
FIELDS = ("page", "link", "type", "http_status", "issue", "replacement", "correction", "manual_review")


def page_url(path, base):
    name = path.as_posix()
    if name == "index.html":
        name = ""
    elif name.endswith("/index.html"):
        name = name[:-len("index.html")]
    return urljoin(base, quote(name, safe="/"))


def collect(root, base):
    extractor = Mirror(argparse.Namespace(origin=base, cache=root, delay=1))
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if path.suffix.lower() not in {".html", ".htm", ".css", ".xml"} or not path.is_file():
            continue
        page = page_url(rel, base)
        refs = []

        def save(value, kind):
            if value and value.strip():
                refs.append((page, value.strip(), kind))
            return value

        if path.suffix.lower() == ".css":
            css_urls(path.read_text(errors="replace"), lambda value: save(value, "asset"))
        elif path.suffix.lower() == ".xml":
            from lxml import etree
            try:
                tree = etree.parse(str(path), etree.XMLParser(resolve_entities=False, no_network=True))
            except etree.XMLSyntaxError:
                continue
            for item in tree.xpath('//*[local-name()="loc"]'):
                save(item.text, "sitemap")
            for item in tree.xpath('//*[local-name()="link" or local-name()="comments" or local-name()="enclosure"]'):
                value = item.get("url") or item.get("href") or item.text
                save(value, "feed")
            for item in tree.xpath('//*[local-name()="encoded" or local-name()="description"]'):
                if item.text and "<" in item.text:
                    extractor.html_references(html.fragment_fromstring(item.text, create_parent=True), save)
        else:
            doc = html.parse(str(path), html.HTMLParser(encoding="utf-8")).getroot()
            if doc is None:
                continue
            extractor.html_references(doc, save)
            for href in doc.xpath('//link[@rel="canonical"]/@href'):
                save(href, "canonical")
            for node in doc.xpath('//form[@action]'):
                save(node.get("action"), "form")
            for content in doc.xpath('//meta[translate(@http-equiv,"REFSH","refsh")="refresh"]/@content'):
                if match := re.search(r";\s*url\s*=\s*(.+)$", content, re.I):
                    save(match[1].strip("\"'"), "redirect")
        for _, value, kind in refs:
            yield page, value, kind


def public_host(host):
    if not host:
        return False
    try:
        return ip_address(host).is_global
    except ValueError:
        return "." in host and not host.rstrip(".").endswith((".localhost", ".local", ".internal"))


class PublicRedirect(HTTPRedirectHandler):
    max_redirections = 6

    def __init__(self):
        self.hops = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.hops += 1
        url = urlsplit(newurl)
        if url.scheme not in ("https", "http") or not public_host(url.hostname) or url.username or url.password:
            raise HTTPError(req.full_url, code, "Unsupported redirect", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def probe(url, timeout):
    redirects = PublicRedirect()
    opener = build_opener(redirects)
    headers = {"User-Agent": "AvoinSatakunta-LinkAudit/1.0"}
    try:
        request = Request(url, headers=headers)
        with opener.open(request, timeout=timeout) as response:
            return {"status": response.status, "final": response.url, "hops": redirects.hops,
                    "media_type": response.headers.get_content_type(),
                    "frame": response.headers.get("X-Frame-Options", ""),
                    "csp": response.headers.get("Content-Security-Policy", "").split("frame-ancestors")[-1].split(";")[0].strip()
                    if "frame-ancestors" in response.headers.get("Content-Security-Policy", "") else ""}
    except HTTPError as error:
        error.close()
        return {"status": error.code, "final": error.url, "hops": redirects.hops}
    except (OSError, ValueError, URLError) as error:
        return {"status": "", "error": str(error)[:400]}


def network(urls, cache, workers, delay, timeout, ttl):
    cache.mkdir(parents=True, exist_ok=True)
    from hashlib import sha256
    hosts = defaultdict(list)
    for url in sorted(urls):
        hosts[urlsplit(url).hostname.removeprefix("www.")].append(url)

    def group(batch):
        results = {}
        for url in batch:
            path = cache / (sha256(url.encode()).hexdigest() + ".json")
            if path.is_file() and time.time() - path.stat().st_mtime <= ttl * 86400:
                try:
                    results[url] = json.loads(path.read_text())
                    continue
                except (OSError, ValueError):
                    pass
            started = time.monotonic()
            result = probe(url, timeout)
            atomic_write(path, json.dumps(result).encode())
            results[url] = result
            time.sleep(max(0, delay - (time.monotonic() - started)))
        return results

    result = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for batch in pool.map(group, sorted(hosts.values(), key=len, reverse=True)):
            result.update(batch)
    return result


def classify(page, value, kind, root, base, anchors):
    try:
        absolute = urljoin(page, value)
        parts = urlsplit(absolute)
    except ValueError:
        return "", "invalid_url", True
    if parts.scheme not in {"http", "https"}:
        return "", "", False
    if parts.username or parts.password:
        return "", "credentials_in_url", True
    if (parts.hostname, parts.path) in SHARE:
        return "", "share_intent", False
    if parts.hostname in LIVE:
        return "", "retired_livestream", False
    if parts.hostname != urlsplit(base).hostname:
        if not public_host(parts.hostname):
            return "", "nonpublic_host", True
        return urldefrag(absolute)[0], "external", False
    prefix = urlsplit(base).path
    if not parts.path.startswith(prefix):
        return "", "outside_site_path", True
    filename = (root / unquote(parts.path[len(prefix):])).resolve()
    if not filename.is_relative_to(root):
        return "", "outside_site_path", True
    if filename.is_dir():
        filename /= "index.html"
    if not filename.is_file():
        return "", "missing_local_file", True
    if parts.fragment and filename.suffix.lower() in {".html", ".htm"} and not parts.fragment.startswith((":~:", "!", "/")):
        if filename not in anchors:
            doc = html.parse(str(filename), html.HTMLParser(encoding="utf-8")).getroot()
            anchors[filename] = set(doc.xpath('//@id | //a/@name')) if doc is not None else set()
        if unquote(parts.fragment) not in anchors[filename]:
            return "", "missing_fragment", True
    return "", "", False


def assessment(result, url, kind):
    status = result.get("status", "")
    final = result.get("final", "")
    issues = []
    manual = False
    if not status:
        issues.append("network_or_timeout" if result else "network_not_checked")
        manual = True
    elif status >= 400:
        issues.append("http_" + str(status))
        manual = True
    elif status >= 300:
        issues.append("unresolved_redirect")
        manual = True
    elif final and final != url:
        issues.append("redirect")
        if urlsplit(url).path.rstrip("/") and not urlsplit(final).path.rstrip("/"):
            issues.append("redirect_to_homepage")
            manual = True
        if re.search(r"/(?:login|sign-?in|oauth)(?:/|$)", urlsplit(final).path, re.I):
            issues.append("login_redirect")
            manual = True
    media_file = re.search(r"\.(?:pdf|zip|jpe?g|png|gif|webp|svg|mp4|webm|woff2?)$", urlsplit(url).path, re.I)
    if status == 200 and media_file and result.get("media_type") == "text/html":
        issues.append("html_instead_of_file")
        manual = True
    if kind in {"embed", "asset"} and url.startswith("http://"):
        issues.append("mixed_content")
        manual = True
    if kind == "embed" and (result.get("frame", "").lower() in {"deny", "sameorigin"}
                             or result.get("csp") in {"'none'", "'self'"}):
        issues.append("frame_policy")
        manual = True
    if urlsplit(url).hostname in {"avoinsatakunta.fi", "www.avoinsatakunta.fi"}:
        issues.append("old_wordpress_origin")
        manual = True
    return status, "; ".join(issues), manual


def audit(args):
    root = args.site.resolve()
    base = args.base.rstrip("/") + "/"
    refs = Counter(collect(root, base))
    anchors = {}
    mapped = {key: classify(*key, root, base, anchors) for key in refs}
    targets = {entry[0] for entry in mapped.values() if entry[0]}
    print(f"{sum(refs.values())} references, {len(refs)} page/link/type rows, {len(targets)} external targets", flush=True)
    results = network(targets, args.cache, args.workers, args.delay, args.timeout, args.cache_days) if args.external else {}
    changes = {}
    if args.changes:
        for row in json.loads(args.changes.read_text()):
            changes[(page_url(Path(row["file"]), base), row["link"], row["type"])] = row
    summary = Counter()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS + ("occurrences", "final_url"))
        writer.writeheader()
        for key in sorted(refs.keys() | changes.keys()):
            page, link, kind = key
            target, issue, manual = mapped.get(key, ("", "", False))
            status, final = "", ""
            if target:
                result = results.get(target, {})
                status, issue, manual = assessment(result, target, kind)
                final = result.get("final", "")
            elif key in mapped:
                if issue in {"share_intent", "retired_livestream"}:
                    summary["special"] += refs[key]
                elif not issue or issue == "missing_fragment":
                    scheme = urlsplit(urljoin(page, link)).scheme
                    summary["local" if scheme in {"http", "https"} else "non_http"] += refs[key]
                else:
                    summary["unresolved_reference"] += refs[key]
            change = changes.get(key, {})
            if change:
                summary["change_rows"] += 1
                if key not in mapped:
                    manual = False
                    issue = change.get("reason", "")
                    status = change.get("http_status", "")
            if manual:
                summary["manual_rows"] += 1
            # Keep resolved and external targets plus all changes. Routine local links are tallied.
            if target or issue or manual or change:
                writer.writerow(dict(zip(FIELDS + ("occurrences", "final_url"),
                    (page, link, kind, status, issue, change.get("replacement", ""),
                     change.get("action", ""), "yes" if manual else "no", refs[key], final))))
    summary.update({"refs": sum(refs.values()), "external_targets": len(targets),
                    "probed_targets": len(results), "pages": len({p for p, _, _ in refs if not p.endswith((".css", ".xml"))}),
                    "external_refs": sum(refs[k] for k, info in mapped.items() if info[0])})
    if args.summary:
        args.summary.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", nargs="?", type=Path, default=Path("site"))
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--external", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("reports/link_audit.csv"))
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--changes", type=Path)
    parser.add_argument("--cache", type=Path, default=Path(".cache/link-audit"))
    parser.add_argument("--cache-days", type=int, default=7)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--timeout", type=float, default=8)
    args = parser.parse_args()
    if not args.site.is_dir() or not 1 <= args.workers <= 24 or args.delay < 0.5 or args.timeout <= 0:
        parser.error("Provide a site directory and positive timeout, 1–24 workers and delay ≥ 0.5")
    audit(args)
