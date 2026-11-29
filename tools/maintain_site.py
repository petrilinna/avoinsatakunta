#!/usr/bin/env python3
"""Apply reviewed maintenance rules to the generated Avoin Satakunta snapshot."""
import argparse
from collections import Counter
from pathlib import Path
import json
import posixpath
import re
import shutil
from urllib.parse import parse_qsl, quote, unquote, urljoin, urlsplit, urlunsplit

from lxml import etree, html

from check_links import BASE, LIVE, Mirror, css_urls, page_url

OLD_HOSTS = {"www.avoinsatakunta.fi", "avoinsatakunta.fi"}
THEME = "wp-content/themes/twentythirteen/"
THEME_ASSETS = "assets/twentythirteen/"
PUBLISHER_META = {"generator", "wlwmanifest", "application-name"}
FORM_STYLES = {
    "contact-form-7-css": "wpcf7",
    "email-before-download-css": "email-before-download",
    "twb-global-css": "fm-form",
    "wp-polls-css": "wp-polls",
    "tablepress-default-css": "tablepress",
}
DROP_SCRIPT_IDS = {
    "wp-emoji-settings", "wp-i18n-js", "wp-i18n-js-after", "wp-hooks-js", "fm-frontend-js-extra",
}
CALENDAR_FEED = {"ical", "outlook-ical", "tribe-bar-date"}
OPEN_SANS = "https://fonts.googleapis.com/css?family=Open+Sans:300,400,500,600,700,800&display=swap"
XML = "http://www.sitemaps.org/schemas/sitemap/0.9"


def is_old_backend(parts):
    path = parts.path.lower()
    return (parts.hostname in OLD_HOSTS or not parts.netloc) and (
        path.startswith(("/wp-admin/", "/wp-json/")) or
        path.rstrip("/").endswith(("/wp-login.php", "/xmlrpc.php", "/wp-comments-post.php"))
    )


def local_ref(source, destination, fragment="", query=""):
    found = posixpath.relpath(destination, source.parent.as_posix())
    return quote(found, safe="/.-_~") + ("/" if destination.endswith("/") else "") + (
        "?" + query if query else "") + ("#" + fragment if fragment else "")


class Maintenance:
    def __init__(self, root, base, decisions):
        self.root = root
        self.base = base
        self.parts = urlsplit(base)
        self.decisions = decisions
        alias_script = root / "_mirror/aliases.js"
        self.aliases = json.loads(alias_script.read_text().strip().split("=", 1)[1].rstrip(";"))
        self.files = {file.relative_to(root).as_posix() for file in root.rglob("*") if file.is_file()}
        self.extractor = Mirror(argparse.Namespace(origin=base, cache=root, delay=1))
        self.counts = Counter()
        self.changes = []
        self.sitemap = []

    def log(self, file, value, kind, reason, replacement="", status=""):
        self.counts[reason] += 1
        self.changes.append(dict(file=file.as_posix(), link=value, type=kind,
                                 reason=reason, replacement=replacement, http_status=status,
                                 action="replace" if replacement else "remove"))

    def existing(self, path):
        path = unquote(path).lstrip("/")
        if path in {"", ".", "./"}:
            return "./" if "index.html" in self.files else None
        if path in self.files:
            return path
        directory = path.rstrip("/") + "/" if path else ""
        if directory + "index.html" in self.files:
            return directory or "./"
        return None

    def link_value(self, file, value, kind):
        if not value or value.startswith(("#", "data:", "mailto:", "javascript:", "tel:")):
            return value
        try:
            absolute = urlsplit(urljoin(page_url(file, self.base), value))
        except ValueError:
            return value
        path = unquote(absolute.path)
        url = urlunsplit(absolute)
        if decision := self.decisions.get(urlunsplit(absolute._replace(fragment=""))):
            if decision["action"] == "local":
                destination = decision["target"]
                if not self.existing(destination):
                    raise ValueError(f"Reviewed local replacement is missing: {destination}")
                target = local_ref(file, destination, absolute.fragment)
                return self.changed_value(file, value, kind, decision["reason"], target, decision.get("status", ""))
            if decision["action"] == "replace":
                target = decision["target"]
                if absolute.fragment and not urlsplit(target).fragment:
                    target += "#" + absolute.fragment
                return self.changed_value(file, value, kind, decision["reason"], target, decision.get("status", ""))
        inside = absolute.hostname == self.parts.hostname and path.startswith(self.parts.path)
        if inside:
            relative = path[len(self.parts.path):]
            if relative.startswith(THEME):
                target = local_ref(file, THEME_ASSETS + relative[len(THEME):], absolute.fragment, absolute.query)
                return self.changed_value(file, value, kind, "theme_path", target)
            target = self.aliases.get("/" + relative.rstrip("/") + "/") if relative else None
            if target and not absolute.query and self.existing(unquote(target)) and kind == "link":
                return self.changed_value(file, value, kind, "redirect_shortcut",
                                          local_ref(file, unquote(target), absolute.fragment))
        if absolute.hostname not in OLD_HOSTS or is_old_backend(absolute):
            return value
        query = dict(parse_qsl(absolute.query))
        if query.keys() & CALENDAR_FEED:
            return value
        normalized = path.rstrip("/") + "/"
        target = self.aliases.get(normalized + ("?" + absolute.query if absolute.query else ""))
        if not target and len(query) == 1:
            target = self.aliases.get("/?" + absolute.query)
        carry_query = ""
        if not target and (not query or all(key.startswith("utm_") for key in query)):
            target = self.existing(path)
            carry_query = absolute.query
        if target and self.existing(unquote(target)):
            return self.changed_value(file, value, kind, "localize_original",
                                      local_ref(file, unquote(target), absolute.fragment, carry_query))
        return value

    def changed_value(self, file, value, kind, reason, target, status=""):
        if target != value:
            if reason == "theme_path":
                self.counts[reason] += 1
            else:
                self.log(file, value, kind, reason, target, status)
        return target

    def html_file(self, file, doc):
        head = doc.find("head")
        body = doc.find("body")
        if head is None or body is None:
            return
        body_markup = html.tostring(body, encoding="unicode")
        refresh = head.xpath('./meta[translate(@http-equiv,"REFSH","refsh")="refresh"]')
        for node in doc.xpath('//comment()'):
            # Drop generated wrapper comments. Keep comments in article content.
            content = (node.text or "").strip()
            generated = re.fullmatch(r"(?:[.#][\w-]+|\.entry-(?:header|content|meta)|#post-\d+)", content)
            if generated:
                node.getparent().remove(node)
                self.counts["generated_comments"] += 1
        for node in doc.xpath('//*[contains(concat(" ",normalize-space(@class)," "), " site-info ")]//a[@href]'):
            if urlsplit(node.get("href")).hostname in {"wordpress.org", "www.wordpress.org", "wordpress.com", "www.wordpress.com"}:
                self.log(file, node.get("href"), "link", "wordpress_footer")
                node.drop_tree()
        for node in head.xpath('./meta|./link'):
            name = (node.get("name") or "").lower()
            rel = (node.get("rel") or "").lower()
            href = node.get("href", "")
            prop = node.get("property", "")
            ident = node.get("id", "")
            if (name in PUBLISHER_META or rel in {"shortlink", "edituri", "wlwmanifest", "pingback", "profile"}
                or is_old_backend(urlsplit(href))
                or rel == "dns-prefetch" and "sharethis.com" in href
                or "oembed" in href and rel == "alternate"):
                self.counts["wordpress_metadata"] += 1
                node.drop_tree()
            elif ident in FORM_STYLES and FORM_STYLES[ident] not in body_markup.lower():
                self.counts["unused_plugin_styles"] += 1
                node.drop_tree()
            elif ident == "twb-open-sans-css":
                if "fm-form" in body_markup:
                    node.set("href", OPEN_SANS)
                else:
                    self.counts["unused_plugin_styles"] += 1
                    node.drop_tree()
            elif prop == "og:url":
                node.set("content", page_url(file, self.base))
            elif rel == "canonical":
                node.drop_tree()
        if file.as_posix() == "404.html":
            for home in doc.xpath('//a[@id="home"]'):
                home.set("href", self.base)
        if not refresh and file.as_posix() not in {"404.html", "_haku/index.html"}:
            canonical = page_url(file, self.base)
            etree.SubElement(head, "link", rel="canonical", href=canonical)
            self.counts["canonicals"] += 1
            if not file.as_posix().startswith("_wp-query/") and "/feed/" not in canonical:
                self.sitemap.append(canonical)
        elif file.as_posix() in {"404.html", "_haku/index.html"} and not head.xpath('./meta[@name="robots"]'):
            etree.SubElement(head, "meta", name="robots", content="noindex,follow")
        if not doc.xpath('//*[@id="content"]') and doc.xpath('//a[@href="#content"]'):
            targets = doc.xpath('//*[@role="main"]|//*[@id="tribe-events-pg-template"]|//main')
            if targets:
                target = targets[0].get("id")
                if not target:
                    target = "content"
                    targets[0].set("id", target)
                for a in doc.xpath('//a[@href="#content"]'):
                    self.changed_value(file, "#content", "link", "fixed_skip_link", "#" + target)
                    a.set("href", "#" + target)
        for node in doc.xpath("//script"):
            script = node.text or ""
            ident = node.get("id", "")
            if (ident in DROP_SCRIPT_IDS or node.get("type") == "speculationrules"
                or "script#wp-emoji-settings" in script
                or "var tribe_l10n_datatables" in script
                or "facebook-jssdk" in script and file.as_posix() == "testailua/index.html"
                or "function geoFindMe()" in script and "</p>" in script
                or node.get("data-js") == "tribe-events-view-data"
                or node.get("type") == "application/json" and '"tvn1"' in script):
                node.drop_tree()
                self.counts["unused_backend_scripts"] += 1
        for node in body.xpath('//*[@data-view-rest-url or @data-view-rest-method] | //input[@disabled and @type="hidden"]'):
            if node.tag == "input":
                node.drop_tree()
            else:
                for attr in ("data-view-rest-url", "data-view-rest-method"):
                    node.attrib.pop(attr, None)
            self.counts["backend_fields"] += 1
        if file.as_posix() == "testailua/index.html":
            for node in body.xpath('//*[@id="fb-root" or @id="out" or contains(@class,"fb-comments")]'):
                remote = node.get("data-href")
                if remote:
                    self.log(file, remote, "asset", "legacy_comment_widget")
                node.drop_tree()
        self.clean_elements(doc, file)
        self.extractor.html_references(doc, lambda url, kind: self.link_value(file, url, kind))
        for a in doc.xpath('//a[@href and contains(@class,"synved-social-button-share")]'):
            parts = urlsplit(a.get("href"))
            pairs = parse_qsl(parts.query, keep_blank_values=True)
            if parts.scheme not in ("https", "mailto") or not pairs:
                continue
            updated = []
            for name, value in pairs:
                for match in re.findall(r"https?://(?:www\.)?avoinsatakunta\.fi[^\s]*", value):
                    localized = self.link_value(file, match, "share")
                    if localized != match:
                        value = value.replace(match, urljoin(page_url(file, self.base), localized))
                updated.append((name, value))
            if updated != pairs:
                from urllib.parse import urlencode
                a.set("href", urlunsplit(parts._replace(query=urlencode(updated))))

    def clean_elements(self, doc, file):
        for node in doc.xpath('//a[@href] | //iframe[@src] | //embed[@src] | //object[@data] | //video[@src] | //source[@src]'):
            attr = "href" if node.tag == "a" else "data" if node.tag == "object" else "src"
            value = node.get(attr)
            try:
                parts = urlsplit(urljoin(page_url(file, self.base), value))
            except ValueError:
                continue
            kind = "link" if node.tag == "a" else "asset" if node.tag in {"source", "video"} else "embed"
            decision = self.decisions.get(urlunsplit(parts._replace(fragment="")), {})
            if parts.hostname in LIVE or decision.get("action") == "remove":
                reason = "retired_livestream" if parts.hostname in LIVE else decision["reason"]
                self.log(file, value, kind, reason, status=decision.get("status", ""))
                parent = node.getparent()
                for img in node.xpath('.//img') if node.tag == "a" and parts.hostname in LIVE else []:
                    if re.search(r"\b(?:play|video|livestream)\b", " ".join((img.get("alt", ""), img.get("class", ""))), re.I):
                        img.drop_tree()
                node.drop_tag() if node.tag == "a" else node.drop_tree()
                while parent is not None and parent.tag in {"p", "span", "a", "li", "figure", "video"} and (
                        not len(parent) and not (parent.text or "").strip()):
                    empty = parent
                    parent = empty.getparent()
                    empty.drop_tree()
            elif (node.tag == "a" and parts.hostname in OLD_HOSTS and
                  re.search(r"^/events/(?:[^?]*)20[0-9]{2}-[0-9]{2}(?:-[0-9]{2})?/?$", parts.path)):
                self.log(file, value, kind, "unavailable_calendar_navigation")
                if not node.text_content().strip():
                    node.drop_tree()
                else:
                    node.drop_tag()
            elif node.tag == "a" and (is_old_backend(parts) or value == "#ViewPollResults"
                    or parts.hostname in OLD_HOSTS and dict(parse_qsl(parts.query)).keys() & CALENDAR_FEED
                    or "webcal%3a%2f%2fwww.avoinsatakunta.fi" in value.lower()
                    or value.startswith("webcal://www.avoinsatakunta.fi/")):
                self.log(file, value, "link", "backend_control")
                if value == "#ViewPollResults":
                    node.drop_tree()
                else:
                    node.drop_tag()
            elif node.tag == "iframe" and decision.get("action") == "iframe_link":
                backup = html.Element("a", href=decision["target"])
                backup.text = decision["label"]
                backup.tail = node.tail
                node.getparent().replace(node, backup)
                self.log(file, value, "embed", decision["reason"], decision["target"], decision.get("status", ""))

    def feed(self, file):
        path = self.root / file
        tree = etree.parse(str(path), etree.XMLParser(resolve_entities=False, no_network=True, strip_cdata=False))
        changed = False
        for node in tree.xpath('//*[local-name()="link" or local-name()="comments" or local-name()="enclosure"]'):
            attr = "href" if node.get("href") else "url" if node.get("url") else None
            value = node.get(attr) if attr else node.text
            target = self.link_value(file, value, "feed") if value else value
            if value and target != value:
                absolute = urljoin(page_url(file, self.base), target)
                if attr:
                    node.set(attr, absolute)
                else:
                    node.text = absolute
                changed = True
        for node in tree.xpath('//*[local-name()="generator"]'):
            node.getparent().remove(node)
            self.counts["wordpress_metadata"] += 1
            changed = True
        for node in tree.xpath('//*[local-name()="encoded" or local-name()="description"]'):
            if not node.text or "<" not in node.text:
                continue
            before = node.text
            doc = html.fragment_fromstring(before, create_parent="div")
            self.clean_elements(doc, file)
            def transform(value, kind):
                if value.startswith("wp-content/uploads/") and self.existing(urlsplit(value).path):
                    fixed = urljoin(self.base, value)
                    return self.changed_value(file, value, kind, "rss_attachment_path", fixed)
                new = self.link_value(file, value, kind)
                return urljoin(page_url(file, self.base), new) if new and not urlsplit(new).scheme else new
            self.extractor.html_references(doc, transform)
            content = (doc.text or "") + "".join(html.tostring(child, encoding="unicode") for child in doc)
            if content != before:
                node.text = etree.CDATA(content)
                changed = True
        if changed:
            tree.write(str(path), encoding="UTF-8", xml_declaration=True)

    def run(self):
        if (self.root / THEME).is_dir():
            destination = self.root / THEME_ASSETS
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                raise ValueError("Both theme trees exist")
            shutil.move(self.root / THEME, destination)
            self.counts["moved_theme_files"] = sum(path.is_file() for path in destination.rglob("*"))
        for name in sorted(self.files):
            file = Path(name)
            path = self.root / file
            if path.suffix.lower() in {".html", ".htm"}:
                before = path.read_bytes()
                doc = html.fromstring(before, parser=html.HTMLParser(encoding="utf-8"))
                self.html_file(file, doc)
                after = html.tostring(doc, method="html", encoding="UTF-8", doctype="<!DOCTYPE html>")
                if after != before:
                    path.write_bytes(after)
            elif path.suffix == ".xml" and path.name == "index.xml":
                self.feed(file)
            elif file.as_posix() == "wp-content/uploads/form-maker-frontend/css/fm-style-16.css":
                def replace_placeholder(value):
                    if "[SITE_ROOT]" in unquote(value):
                        self.log(file, value, "asset", "broken_form_placeholder", "data:,", 404)
                        return "data:,"
                    return value
                path.write_text(css_urls(path.read_text(), replace_placeholder))
        sitemap = etree.Element("urlset", nsmap={None: XML})
        for url in sorted(set(self.sitemap)):
            etree.SubElement(etree.SubElement(sitemap, "url"), "loc").text = url
        etree.ElementTree(sitemap).write(str(self.root / "sitemap.xml"), encoding="UTF-8",
                                        xml_declaration=True, pretty_print=True)
        (self.root / "robots.txt").write_text("User-agent: *\nAllow: /\n\nSitemap: " + self.base + "sitemap.xml\n")
        active = (self.root / "index.html").read_text()
        if "wp-hooks-js" not in active:
            for name in ("wp-includes/js/dist/hooks.min.js", "wp-includes/js/dist/i18n.min.js",
                         "wp-content/plugins/contact-form-7/includes/css/styles.css",
                         "wp-content/plugins/email-before-download/public/css/email-before-download-public.css"):
                # Preserve a file if a real HTML reference survived the reductions.
                if any(Path(name).name in path.read_text(errors="replace")
                       for path in self.root.rglob("*.html")):
                    continue
                path = self.root / name
                if path.is_file():
                    path.unlink()
                    self.counts["removed_runtime_files"] += 1
        self.counts["sitemap_urls"] = len(set(self.sitemap))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", nargs="?", default=Path("site"), type=Path)
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--decisions", type=Path, default=Path("tools/link_decisions.json"))
    parser.add_argument("--changes", type=Path)
    args = parser.parse_args()
    base = args.base.rstrip("/") + "/"
    maintenance = Maintenance(args.site, base, json.loads(args.decisions.read_text()))
    maintenance.run()
    if args.changes:
        args.changes.write_text(json.dumps(maintenance.changes, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(maintenance.counts, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
