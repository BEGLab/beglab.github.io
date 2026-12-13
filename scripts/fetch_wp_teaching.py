#!/usr/bin/env python3
"""Download the 2020 teaching PDFs from the old WordPress site.

Reads teaching/files/urls.txt (one "<collection> <url>" per line), saves each
file under teaching/files/<collection>/ and writes teaching/files/MANIFEST.tsv
(url, file, bytes, sha256; sorted by file). Already downloaded files are kept
unless --force is given. Run it before the DNS switch: the files live on
WordPress.com and disappear with the old site.
"""
import argparse
import csv
import hashlib
import sys
from datetime import datetime
from pathlib import Path

import requests

VERSION = "v0.1.0"
ROOT = Path(__file__).resolve().parent.parent
FILES = ROOT / "teaching" / "files"
USER_AGENT = "bombarelylab-website/0.1 (site migration)"

_QUOTE_LINES = [
    "\"I have seen the dark universe yawning",
    " Where the black planets roll without aim.\"",
    "          — H.P. Lovecraft, Nemesis (1917)",
]


def _log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", file=sys.stderr)


def _print_quote() -> None:
    width = max(len(line) for line in _QUOTE_LINES) + 4
    _log(f"┌{'─' * width}┐")
    for line in _QUOTE_LINES:
        _log(f"│ {line}{' ' * (width - len(line) - 1)}│")
    _log(f"└{'─' * width}┘")


def read_url_list(path: Path) -> list[tuple[str, str]]:
    """(collection, url) pairs; blank lines and # comments skipped."""
    pairs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            collection, url = line.split()
            pairs.append((collection, url))
    return pairs


def fetch(url_list: Path, out_dir: Path,
          force: bool = False) -> list[tuple[str, str, int]]:
    """Download every URL in url_list into out_dir/<collection>/.
    Returns (url, local path relative to out_dir, bytes)."""
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    done = []
    for collection, url in read_url_list(url_list):
        rel = f"{collection}/{url.rsplit('/', 1)[-1]}"
        dest = out_dir / rel
        if not force and dest.exists() and dest.stat().st_size > 0:
            _log(f"  [checkpoint] {rel} already downloaded")
        else:
            resp = session.get(url, timeout=60)
            resp.raise_for_status()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(resp.content)
            _log(f"  {rel} ({len(resp.content):,} bytes)")
        done.append((url, rel, dest.stat().st_size))
    return done


def write_manifest(rows: list[tuple[str, str, int]], out_dir: Path) -> Path:
    path = out_dir / "MANIFEST.tsv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t")
        w.writerow(["url", "file", "bytes", "sha256"])
        for url, rel, size in sorted(rows, key=lambda r: r[1]):
            digest = hashlib.sha256((out_dir / rel).read_bytes()).hexdigest()
            w.writerow([url, rel, size, digest])
    return path


def main() -> None:
    _print_quote()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--urls", type=Path, default=FILES / "urls.txt",
                    help="URL list (default: teaching/files/urls.txt)")
    ap.add_argument("--output", type=Path, default=FILES,
                    help="Where the files go (default: teaching/files/)")
    ap.add_argument("--force", action="store_true",
                    help="Download again even if a file already exists")
    ap.add_argument("--dry_run", action="store_true",
                    help="List what would be downloaded, then exit")
    ap.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    args = ap.parse_args()
    args.urls, args.output = args.urls.resolve(), args.output.resolve()
    if not args.urls.exists():
        print(f"ERROR: --urls not found: {args.urls}", file=sys.stderr)
        sys.exit(1)
    if args.dry_run:
        for collection, url in read_url_list(args.urls):
            _log(f"  would fetch {url} → {collection}/")
        _log("  Exiting (--dry_run).")
        sys.exit(0)
    rows = fetch(args.urls, args.output, args.force)
    _log(f"  {len(rows)} files; manifest → {write_manifest(rows, args.output)}")


if __name__ == "__main__":
    main()
