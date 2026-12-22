"""Shared fixtures: render the site once per test session."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"


@pytest.fixture(scope="session")
def site_dir() -> Path:
    quarto = shutil.which("quarto")
    if quarto is None:
        pytest.fail("quarto not on PATH — run: . scripts/qenv.sh")
    result = subprocess.run([quarto, "render"], cwd=ROOT,
                            capture_output=True, text=True)
    assert result.returncode == 0, (result.stdout[-2000:] + result.stderr[-3000:])
    return SITE


def content_pages(site_dir: Path) -> list[Path]:
    """Rendered pages, without Quarto's alias redirect stubs (old URLs of
    renamed pages) and without standalone handouts under teaching/files/;
    neither carries the site's navbar, footer or metadata."""
    files = site_dir / "teaching" / "files"   # standalone course handouts, copied as-is
    return [p for p in sorted(site_dir.rglob("*.html"))
            if files not in p.parents
            and "<title>Redirect</title>" not in p.read_text(encoding="utf-8")]


def html_of(page: str) -> str:
    return (SITE / page).read_text(encoding="utf-8")


IGNORE = shutil.ignore_patterns("_site", "generated", ".git", ".quarto",
                                ".superpowers", ".pytest_cache", "__pycache__")


def render_with_data(tmp_path: Path, files: dict[str, str]) -> Path:
    """Render a temporary copy of the project with data/ files replaced.

    files maps a path relative to the project root to its new content.
    Returns the copy's _site directory.
    """
    copy = tmp_path / "site"
    shutil.copytree(ROOT, copy, ignore=IGNORE)
    # The real research_lines.yml names real papers and people, which fixture
    # data replaces; give such renders empty lines unless a test sets them.
    files = {"data/research_lines.yml": "".join(
        f"- id: {line_id}\n" for line_id in ("annotation", "biodiversity-tools",
                                             "genome-evolution", "domestication",
                                             "genome-lyceum")), **files}
    for rel, text in files.items():
        (copy / rel).write_text(text, encoding="utf-8")
    result = subprocess.run([shutil.which("quarto"), "render"], cwd=copy,
                            capture_output=True, text=True)
    assert result.returncode == 0, (result.stdout[-2000:] + result.stderr[-3000:])
    return copy / "_site"
