"""Share cards: Open Graph / Twitter tags on every page and the card images."""
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import content_pages, ROOT, html_of

SITE_URL = "https://bombarelylab.com/"
NEWS = sorted(p for p in (ROOT / "news").glob("20*.qmd"))


def _meta(html: str, key: str) -> str | None:
    m = re.search(rf'<meta (?:property|name)="{re.escape(key)}" content="([^"]*)"', html)
    return m.group(1) if m else None


def _png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} is not a PNG"
    return struct.unpack(">II", head[16:24])


def test_every_page_has_share_card(site_dir):
    for page in content_pages(site_dir):
        html = page.read_text(encoding="utf-8")
        name = page.relative_to(site_dir)
        img = _meta(html, "og:image")
        assert img and img.startswith(SITE_URL + "assets/social/"), f"{name}: og:image {img!r}"
        assert (site_dir / img[len(SITE_URL):]).exists(), f"{name}: {img} missing"
        assert _meta(html, "og:image:alt"), f"{name}: og:image:alt"
        assert _meta(html, "twitter:card") == "summary_large_image", name
        assert _meta(html, "og:title"), name


def test_news_posts_have_their_own_card(site_dir):
    assert NEWS
    for post in NEWS:
        html = html_of(f"news/{post.stem}.html")
        assert _meta(html, "og:image") == f"{SITE_URL}assets/social/news-{post.stem}.png", post.stem


def test_card_images_size_and_weight():
    cards = sorted((ROOT / "assets" / "social").glob("*.png"))
    assert cards
    for card in cards:
        assert _png_size(card) == (1200, 630), card.name
        assert card.stat().st_size < 1_000_000, card.name


def test_make_cards_writes_a_card_per_post(tmp_path):
    pytest.importorskip("PIL")
    news = tmp_path / "news"
    news.mkdir()
    (news / "2027-01-01-test.qmd").write_text(
        '---\ntitle: "A test post with a fairly long title to wrap"\n'
        'date: 2027-01-01\ncategories: [jobs]\n---\nBody\n', encoding="utf-8")
    out = tmp_path / "social"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_cards.py"),
                    "--news", str(news), "--output", str(out)], check=True,
                   capture_output=True)
    assert _png_size(out / "news-2027-01-01-test.png") == (1200, 630)
    assert _png_size(out / "card-default.png") == (1200, 630)
