#!/usr/bin/env python3
"""Verify local resources and inventory large or byte-identical files."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from check_links import collect, classify, BASE

PAGES_LIMIT = 1_000_000_000
GIT_FILE_LIMIT = 100 * 1024**2
TECHNICAL = ("wp-content/uploads", "wp-content/themes", "wp-content/plugins", "wp-includes",
             "wp-admin", "wp-json", "assets")


def audit(root, base):
    files = [path for path in root.rglob("*") if path.is_file()]
    sizes = {path: path.stat().st_size for path in files}
    by_size = defaultdict(list)
    by_type = Counter()
    for path, size in sizes.items():
        by_size[size].append(path)
        by_type[path.suffix.lower()] += 1
    duplicates = []
    for size, group in by_size.items():
        if not size or len(group) < 2:
            continue
        hashes = defaultdict(list)
        for path in group:
            with path.open("rb") as handle:
                hashes[hashlib.file_digest(handle, "sha256").hexdigest()].append(path.relative_to(root).as_posix())
        for digest, paths in hashes.items():
            if len(paths) > 1:
                duplicates.append({"bytes": size, "sha256": digest, "paths": sorted(paths)})
    missing = set()
    anchors = {}
    for page, url, kind in collect(root, base):
        if kind not in {"asset", "embed"}:
            continue
        _, issue, _ = classify(page, url, kind, root, base, anchors)
        if issue in {"missing_local_file", "outside_site_path"}:
            missing.add((page, url, kind))
    def describe(path):
        return {"file": path.relative_to(root).as_posix(), "bytes": sizes[path]}

    return {
        "bytes": sum(sizes.values()), "files": len(files),
        "pages_limit": PAGES_LIMIT, "git_file_limit": GIT_FILE_LIMIT,
        "over_git_limit": [describe(path) for path, size in sizes.items() if size > GIT_FILE_LIMIT],
        "largest": [describe(path) for path in sorted(files, key=sizes.get, reverse=True)[:15]],
        "counts_by_type": dict(sorted(by_type.items())),
        "directories": {directory: sum(path.is_relative_to(root / directory) for path in files)
                        for directory in TECHNICAL},
        "identical": sorted(duplicates, key=lambda duplicate: (-duplicate["bytes"], duplicate["paths"])),
        "missing_local_assets": [dict(zip(("page", "link", "type"), row)) for row in sorted(missing)],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", nargs="?", type=Path, default=Path("site"))
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--output", type=Path, default=Path("reports/asset_audit.json"))
    args = parser.parse_args()
    if not args.site.is_dir():
        parser.error("Provide a published site directory")
    report = audit(args.site.resolve(), args.base.rstrip("/") + "/")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(f'{report["files"]} files, {report["bytes"]} bytes, '
          f'{len(report["missing_local_assets"])} missing local assets')
    raise SystemExit(bool(report["over_git_limit"] or report["missing_local_assets"]
                          or report["bytes"] > PAGES_LIMIT))
