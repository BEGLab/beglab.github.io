"""Tests for scripts/update_publications.py (no network: fixtures + fakes)."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from update_publications import classify, to_yaml_entries  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "update_publications.py"
WORKS = json.loads((FIX / "openalex_works.json").read_text())
CROSSREF = json.loads((FIX / "crossref_ok.json").read_text())


def fake_crossref(doi):
    return CROSSREF.get(doi.lower())


def _run():
    kept, excluded = classify(WORKS, fake_crossref)
    reasons = {e["id"]: e["reason"] for e in excluded}
    return kept, reasons


def test_unverified_doi_excluded_and_reported():
    kept, reasons = _run()
    assert reasons["W3"] == "no_doi"
    assert reasons["W4"] == "doi_not_in_crossref"
    assert reasons["W8"] == "not_publication_type"
    assert "W4" not in [k["id"] for k in kept]


def test_title_mismatch_excluded():
    _, reasons = _run()
    assert reasons["W5"] == "title_mismatch"


def test_preprint_with_published_version_excluded():
    kept, reasons = _run()
    assert reasons["W6"] == "preprint_with_published_version"
    assert "W7" in [k["id"] for k in kept], "standalone preprint kept"


def test_entries_sorted_year_desc_then_title():
    kept, _ = _run()
    entries = to_yaml_entries(kept)
    assert [(e["year"], e["title"]) for e in entries] == [
        (2025, "A standalone preprint"),
        (2024, "A good paper on genomes."),
        (2024, "Another 2024 paper"),
        (2022, "An older paper"),
    ]
    first = entries[1]
    assert first["doi"] == "10.1000/good.2024"
    assert first["authors"] == "López, A.M. and Bombarely, A."
    assert first["journal"] == "Journal of Genomes"
    assert first["volume"] == "12" and first["pages"] == "1-10"
    assert entries[3]["pages"] == "e42"          # article number
    assert entries[0]["journal"] == "bioRxiv"     # preprint server


def test_cli_dry_run_writes_nothing(tmp_path):
    out = tmp_path / "run"
    r = subprocess.run([sys.executable, str(SCRIPT), "--output", str(out),
                        "--dry_run", "--disable_co2_tracking"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert not out.exists()
    assert "Dry run" in r.stderr


def test_cli_version():
    r = subprocess.run([sys.executable, str(SCRIPT), "--version"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "v0.2.1" in r.stdout


def _kept(record, work_type="article"):
    return [{"id": "W", "doi": "10.1/x", "type": work_type,
             "publication_year": 2025, "crossref": record}]


def test_title_whitespace_collapsed_and_italics_markdown():
    rec = {"title": ["Ecotypes,\n      <i>Wolbachia,</i>\n   and urbanization"],
           "author": [], "issued": {"date-parts": [[2025]]}}
    entry = to_yaml_entries(_kept(rec))[0]
    assert entry["title"] == "Ecotypes, *Wolbachia,* and urbanization"


def test_posted_content_named_by_platform_not_publisher():
    """Crossref gives no container-title for protocols.io or Preprints.org
    posts; the DOI prefix names the platform (not Springer or MDPI AG)."""
    for doi, publisher, platform in (
            ("10.17504/protocols.io.8epv5k5rnv1b/v1",
             "Springer Science and Business Media LLC", "protocols.io"),
            ("10.20944/preprints202008.0275.v1", "MDPI AG", "Preprints.org")):
        rec = {"title": ["A post"], "container-title": [], "publisher": publisher,
               "author": [], "issued": {"date-parts": [[2025]]}}
        kept = [{"id": "W", "doi": doi, "type": "preprint",
                 "publication_year": 2025, "crossref": rec}]
        assert to_yaml_entries(kept)[0]["journal"] == platform


def test_journal_falls_back_to_publisher():
    rec = {"title": ["A report"], "container-title": [], "publisher": "Some Press",
           "author": [], "issued": {"date-parts": [[2025]]}}
    assert to_yaml_entries(_kept(rec))[0]["journal"] == "Some Press"


def test_preprints_flagged():
    rec = {"title": ["A preprint"], "container-title": [], "institution": [{"name": "bioRxiv"}],
           "author": [], "issued": {"date-parts": [[2026]]}}
    assert to_yaml_entries(_kept(rec, "preprint"))[0]["preprint"] is True
    assert "preprint" not in to_yaml_entries(_kept(rec, "article"))[0]
