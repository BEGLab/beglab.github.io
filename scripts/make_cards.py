#!/usr/bin/env python3
"""Make the 1200x630 share cards (Open Graph / Twitter) for the site.

Writes assets/social/card-default.png and one assets/social/news-<post>.png
per news post (news/20*.qmd), from the post's title, date and first
category. Each card ends with a gene model drawn from a hash of the page
name, so cards differ but read as one family. Job posts (category "jobs")
are inverted, white on purple, so they stand out in a feed.

Run it after adding or retitling a news post, then commit the PNGs:
the cards are committed like photos, so rendering the site needs no Pillow.
A card is redrawn only when its post is newer than the card (or --force).
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

VERSION = "v0.1.0"
ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
BADGE = ROOT / "assets" / "logos" / "lab_badge.png"
W, H = 1200, 630
BAND = 120                       # height of the gene-model band
DEFAULT_TITLE = "How do genomes change, and how do we read them?"
DEFAULT_LINE = "Plant genome evolution and AI-based annotation"
CHIPS = {"papers": "Paper", "software": "Software", "jobs": "Job",
         "genomes": "Genome", "people": "People", "events": "Event",
         "courses": "Course"}
DARK = {"bg": "#3B1F4F", "band": "#2C173B", "title": "#FFFFFF",
        "text": "#DCCFE6", "exon": "#8E52B4", "utr": "#C9A3E0",
        "chip_bg": "#FFFFFF", "chip_fg": "#3B1F4F"}
LIGHT = {"bg": "#FFFFFF", "band": "#F1EBF6", "title": "#3B1F4F",
         "text": "#3A2E42", "exon": "#773E9C", "utr": "#B48CCB",
         "chip_bg": "#773E9C", "chip_fg": "#FFFFFF"}

_QUOTE_LINES = [
    "\"The most merciful thing in the world, I think,",
    " is the inability of the human mind to correlate",
    " all its contents.\"",
    "          — H.P. Lovecraft, The Call of Cthulhu (1928)",
]


def _log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", file=sys.stderr)


def _print_quote() -> None:
    width = max(len(line) for line in _QUOTE_LINES) + 4
    _log(f"┌{'─' * width}┐")
    for line in _QUOTE_LINES:
        _log(f"│ {line}{' ' * (width - len(line) - 1)}│")
    _log(f"└{'─' * width}┘")


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"{name}.woff2"), size)


def front_matter(path: Path) -> dict:
    m = re.match(r"---\n(.*?)\n---", path.read_text(encoding="utf-8"), re.S)
    return yaml.safe_load(m.group(1)) if m else {}


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + [line] if line else lines


def _gene_model(draw: ImageDraw.ImageDraw, seed: str, pal: dict) -> None:
    """Exons, introns and a strand arrow from a hash of seed (x 6%–58%)."""
    h = hashlib.sha256(seed.encode()).digest()
    mid = H - BAND // 2
    x0, x1 = int(W * 0.06), int(W * 0.58)
    draw.rectangle([x0, mid - 2, x1, mid + 2], fill=pal["utr"])
    n = 3 + h[0] % 4
    slot = (x1 - x0) / n
    for i in range(n):
        width = slot * (0.35 + h[i + 1] / 255 * 0.4)
        left = x0 + i * slot + (slot - width) / 2
        utr = i in (0, n - 1)
        half = 14 if utr else 22
        draw.rectangle([left, mid - half, left + width, mid + half],
                       fill=pal["utr"] if utr else pal["exon"])
    draw.polygon([(x1 + 4, mid - 17), (x1 + 26, mid), (x1 + 4, mid + 17)],
                 fill=pal["utr"])


def draw_card(title: str, line: str, chip: str | None, seed: str,
              light: bool, out: Path) -> Path:
    pal = LIGHT if light else DARK
    img = Image.new("RGB", (W, H), pal["bg"])
    draw = ImageDraw.Draw(img)
    y = 64
    if chip:
        f = _font("ibm-plex-mono-latin-500-normal", 22)
        tw = draw.textlength(chip, font=f)
        draw.rounded_rectangle([100, y, 100 + tw + 32, y + 40], radius=20,
                               fill=pal["chip_bg"])
        draw.text((116, y + 7), chip, font=f, fill=pal["chip_fg"])
        y += 68
    for size in (60, 54, 48):
        f = _font("ibm-plex-sans-latin-700-normal", size)
        lines = _wrap(draw, title, f, 1000)
        if len(lines) <= 3:
            break
    for text in lines[:3]:
        draw.text((100, y), text, font=f, fill=pal["title"])
        y += int(size * 1.12)
    draw.text((100, y + 14), line, font=_font("ibm-plex-sans-latin-400-normal", 26),
              fill=pal["text"])
    draw.rectangle([0, H - BAND, W, H], fill=pal["band"])
    _gene_model(draw, seed, pal)
    badge = Image.new("RGBA", (84, 84), (0, 0, 0, 0))
    ImageDraw.Draw(badge).ellipse([0, 0, 83, 83], fill="#FFFFFF")
    logo = Image.open(BADGE).convert("RGBA").resize((72, 72), Image.LANCZOS)
    badge.alpha_composite(logo, (6, 6))
    img.paste(badge, (W - 64 - 84, H - BAND // 2 - 42), badge)
    f = _font("ibm-plex-sans-latin-600-normal", 20)
    for i, text in enumerate(("bombarelylab.com", "IBMCP (CSIC-UPV)")):
        tw = draw.textlength(text, font=f)
        draw.text((W - 64 - 84 - 16 - tw, H - BAND // 2 - 26 + i * 26), text,
                  font=f, fill=pal["title"] if light else "#FFFFFF")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, optimize=True)
    return out


def _stale(card: Path, source: Path | None, force: bool) -> bool:
    if force or not card.exists():
        return True
    return source is not None and source.stat().st_mtime > card.stat().st_mtime


def make_cards(news_dir: Path, out_dir: Path, force: bool = False) -> list[Path]:
    done = []
    default = out_dir / "card-default.png"
    if _stale(default, Path(__file__), force):
        done.append(draw_card(DEFAULT_TITLE, DEFAULT_LINE, "Bombarely Lab", "bombarelylab",
                              False, default))
    for post in sorted(news_dir.glob("20*.qmd")):
        card = out_dir / f"news-{post.stem}.png"
        if not _stale(card, post, force):
            _log(f"  [checkpoint] {card.name} is up to date")
            continue
        meta = front_matter(post)
        cats = meta.get("categories") or []
        kind = cats[0] if cats else None
        line = f"{meta.get('date', '')} · Bombarely Lab news".lstrip(" ·")
        done.append(draw_card(str(meta["title"]), line, CHIPS.get(kind, "News"),
                              post.stem, kind == "jobs", card))
    for card in done:
        _log(f"  wrote {card.name}")
    return done


def main() -> None:
    _print_quote()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--news", type=Path, default=ROOT / "news",
                    help="Folder of news posts (default: news/)")
    ap.add_argument("--output", type=Path, default=ROOT / "assets" / "social",
                    help="Where the cards go (default: assets/social/)")
    ap.add_argument("--force", action="store_true",
                    help="Redraw every card even if it is up to date")
    ap.add_argument("--dry_run", action="store_true",
                    help="List the cards that would be drawn, then exit")
    ap.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    args = ap.parse_args()
    args.news, args.output = args.news.resolve(), args.output.resolve()
    if not args.news.is_dir():
        print(f"ERROR: --news not found: {args.news}", file=sys.stderr)
        sys.exit(1)
    if args.dry_run:
        for post in sorted(args.news.glob("20*.qmd")):
            _log(f"  would draw news-{post.stem}.png")
        _log("  Exiting (--dry_run).")
        sys.exit(0)
    _log(f"  {len(make_cards(args.news, args.output, args.force))} card(s) drawn")


if __name__ == "__main__":
    main()
