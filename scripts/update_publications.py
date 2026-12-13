#!/usr/bin/env python3
"""update_publications.py — build the lab's publication list from ORCID.

Module 1: fetch the works linked to an ORCID from OpenAlex.
Module 2: check every DOI in Crossref and keep only verified publications
          (journal articles, reviews, book chapters; preprints only when no
          published version exists). Everything dropped is reported with a
          reason.

The PI reviews results/mod02_excluded_{prefix}.tsv and the YAML, then copies
results/mod01_publications_{prefix}.yml to data/publications.yml.
"""
from __future__ import annotations

import argparse
import csv
import difflib
import getpass
import json
import os
import platform
import re
import resource
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Callable

import yaml

VERSION = "v0.2.1"
DEFAULT_ORCID = "0000-0001-6257-8914"
USER_AGENT = "bombarelylab-website/0.1 (publication list builder)"
OPENALEX = "https://api.openalex.org/works"
CROSSREF = "https://api.crossref.org/works/"
OPENALEX_FIELDS = "id,doi,title,publication_year,type"
KEPT_TYPES = ("article", "review", "book-chapter", "preprint")
TITLE_RATIO = 0.9
EXCLUDED_COLUMNS = ("doi", "reason", "id", "year", "type", "title")

_LOG_FH = None   # set in main() once logs/ dir exists


def _log(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, file=sys.stderr)
    if _LOG_FH is not None:
        print(line, file=_LOG_FH, flush=True)


def _banner(title: str) -> None:
    bar = "─" * (len(title) + 4)
    _log(f"┌{bar}┐")
    _log(f"│  {title}  │")
    _log(f"└{bar}┘")


_QUOTE_LINES = [
    "\"The most merciful thing in the world, I think, is the",
    " inability of the human mind to correlate all its contents.\"",
    "          — H.P. Lovecraft, The Call of Cthulhu (1928)",
]


def _print_quote() -> None:
    width = max(len(line) for line in _QUOTE_LINES) + 4
    border = "─" * width
    _log(f"┌{border}┐")
    for line in _QUOTE_LINES:
        padding = width - len(line) - 1
        _log(f"│ {line}{' ' * padding}│")
    _log(f"└{border}┘")


def _checkpoint(path: Path, label: str, force: bool) -> bool:
    if not force and path.exists() and path.stat().st_size > 0:
        _log(f"  [checkpoint] {label} — {path.name} already exists, skipping")
        return True
    return False


# --- Network ------------------------------------------------------------------

_SESSION = None


def _session():
    """One keep-alive session (requests handles gzip and chunked bodies,
    which urllib failed on behind the sandbox proxy)."""
    global _SESSION
    if _SESSION is None:
        import requests
        _SESSION = requests.Session()
        _SESSION.headers["User-Agent"] = USER_AGENT
    return _SESSION


def _get(url: str, params: dict | None = None, attempts: int = 3):
    import requests
    for attempt in range(1, attempts + 1):
        try:
            return _session().get(url, params=params, timeout=60)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == attempts:
                raise
            _log(f"  connection problem, retrying ({attempt}/{attempts})")
            time.sleep(2 * attempt)
    raise RuntimeError("unreachable")


def fetch_openalex_works(orcid: str) -> list[dict]:
    """All works linked to an ORCID, following OpenAlex cursor paging.
    No mailto is sent: the request carries a generic client name only."""
    works, cursor = [], "*"
    while cursor:
        resp = _get(OPENALEX, {"filter": f"author.orcid:{orcid}",
                               "per-page": 200, "select": OPENALEX_FIELDS,
                               "cursor": cursor})
        resp.raise_for_status()
        page = resp.json()
        works.extend(page.get("results", []))
        cursor = page.get("meta", {}).get("next_cursor")
        if not page.get("results"):
            break
    return works


def crossref_record(doi: str) -> dict | None:
    """The Crossref 'message' for a DOI, or None when Crossref returns 404."""
    resp = _get(CROSSREF + urllib.parse.quote(doi))
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()["message"]


# --- Classification -----------------------------------------------------------

def _bare_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", doi.strip()).lower()


def _norm_title(title: str | None) -> str:
    text = re.sub(r"<[^>]+>", "", title or "").casefold()
    return re.sub(r"[\W_]+", " ", text).strip()


def titles_match(a: str | None, b: str | None) -> bool:
    na, nb = _norm_title(a), _norm_title(b)
    if not na or not nb:
        return False
    return na == nb or difflib.SequenceMatcher(None, na, nb).ratio() >= TITLE_RATIO


def _first(values: list | None) -> str | None:
    return values[0] if values else None


def classify(works: list[dict], crossref: Callable[[str], dict | None]
             ) -> tuple[list[dict], list[dict]]:
    """Split OpenAlex works into (kept, excluded). Kept items carry the
    Crossref record under 'crossref'; excluded items carry a 'reason'."""
    kept, excluded, preprints, seen = [], [], [], set()

    def drop(work: dict, reason: str, doi: str | None) -> None:
        excluded.append({"id": work.get("id"), "doi": doi or "",
                         "year": work.get("publication_year"),
                         "type": work.get("type"),
                         "title": work.get("title") or "", "reason": reason})

    for work in works:
        doi = _bare_doi(work.get("doi"))
        if work.get("type") not in KEPT_TYPES:
            drop(work, "not_publication_type", doi)
            continue
        if not doi:
            drop(work, "no_doi", doi)
            continue
        if doi in seen:
            continue                      # same DOI listed twice in OpenAlex
        seen.add(doi)
        record = crossref(doi)
        if record is None:
            drop(work, "doi_not_in_crossref", doi)
            continue
        if not titles_match(work.get("title"), _first(record.get("title"))):
            drop(work, "title_mismatch", doi)
            continue
        item = {**work, "doi": doi, "crossref": record}
        (preprints if work["type"] == "preprint" else kept).append(item)

    for item in preprints:
        # Crossref links a preprint to its journal version; OpenAlex may
        # also list the journal version under the same title.
        linked = item["crossref"].get("relation", {}).get("is-preprint-of")
        same_title = any(titles_match(item.get("title"), k.get("title"))
                         for k in kept)
        if linked or same_title:
            drop(item, "preprint_with_published_version", item["doi"])
        else:
            kept.append(item)
    return kept, excluded


def _initials(given: str) -> str:
    parts = re.split(r"[\s\-]+", given.strip())
    return "".join(f"{p[0]}." for p in parts if p)


def _authors(record: dict) -> str:
    names = []
    for a in record.get("author", []):
        if a.get("family"):
            ini = _initials(a.get("given", ""))
            names.append(f"{a['family']}, {ini}" if ini else a["family"])
        elif a.get("name"):
            names.append(a["name"])
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _year(record: dict, work: dict) -> int | None:
    for key in ("issued", "published", "published-print", "published-online"):
        parts = record.get(key, {}).get("date-parts") or [[None]]
        if parts[0] and parts[0][0]:
            return int(parts[0][0])
    return work.get("publication_year")


def _clean_title(title: str) -> str:
    """Crossref JATS titles: <i> becomes Markdown italics, other tags go,
    whitespace collapses."""
    text = re.sub(r"\s*<(i|em)>\s*", " *", title)
    text = re.sub(r"\s*</(i|em)>", "* ", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\*\s+([,.;:])", r"*\1", text)


# Posting platforms whose Crossref records carry no container-title; without
# this the publisher would be listed as the journal (e.g. protocols.io ->
# "Springer Science and Business Media LLC", Preprints.org -> "MDPI AG").
PLATFORMS = {"10.17504/protocols.io.": "protocols.io",
             "10.20944/preprints": "Preprints.org"}


def _platform(doi: str) -> str | None:
    return next((name for prefix, name in PLATFORMS.items()
                 if doi.lower().startswith(prefix)), None)


def to_yaml_entries(kept: list[dict]) -> list[dict]:
    """Harvard-ready fields from the Crossref record, newest year first,
    then by title."""
    entries = []
    for item in kept:
        rec = item["crossref"]
        journal = (_first(rec.get("container-title"))
                   or _first([i.get("name") for i in rec.get("institution", [])])
                   or _platform(item["doi"])
                   or rec.get("publisher", ""))
        entries.append({
            "year": _year(rec, item),
            "title": _clean_title(_first(rec.get("title"))
                                  or item.get("title") or ""),
            "authors": _authors(rec),
            "journal": journal,
            "volume": rec.get("volume", ""),
            "pages": rec.get("page") or rec.get("article-number", ""),
            "doi": item["doi"],
        })
        if item.get("type") == "preprint":
            entries[-1]["preprint"] = True
    entries.sort(key=lambda e: (-(e["year"] or 0), e["title"].casefold()))
    return entries


# --- Outputs ------------------------------------------------------------------

def _write_excluded(rows: list[dict], path: Path) -> None:
    rows = sorted(rows, key=lambda r: (r["doi"], r["reason"], r["title"]))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=EXCLUDED_COLUMNS, delimiter="\t",
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _cached_crossref(cache_dir: Path, force: bool) -> Callable[[str], dict | None]:
    """crossref_record with one JSON file per DOI in workdir (checkpoint)."""
    cache_dir.mkdir(parents=True, exist_ok=True)

    def lookup(doi: str) -> dict | None:
        path = cache_dir / (re.sub(r"[^\w.-]", "_", doi) + ".json")
        if not force and path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        record = crossref_record(doi)
        path.write_text(json.dumps(record), encoding="utf-8")
        time.sleep(0.1)                   # be polite to the public API
        return record
    return lookup


def _open_log(logs_dir: Path) -> None:
    global _LOG_FH
    _LOG_FH = open(logs_dir / "Run_update_publications.log", "w",
                   encoding="utf-8")
    sep = "=" * 62
    _LOG_FH.write(f"{sep}\n  update_publications {VERSION}  —  Run Log\n{sep}\n")
    _LOG_FH.write(f"Date      : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    _LOG_FH.write(f"User      : {getpass.getuser()}\n")
    _LOG_FH.write(f"Server    : {platform.node()}\n")
    _LOG_FH.write(f"OS        : {platform.system()} {platform.release()} "
                  f"({platform.machine()})\n")
    _LOG_FH.write(f"Directory : {os.getcwd()}\n")
    _LOG_FH.write(f"Command   : {' '.join(sys.argv)}\n")
    _LOG_FH.write(f"{sep}\n\n")
    _LOG_FH.flush()


def _start_tracker(disabled: bool, logs_dir: Path, prefix: str):
    if disabled:
        _log("  Carbon footprint tracking disabled (--disable_co2_tracking)")
        return None
    try:
        from codecarbon import EmissionsTracker
    except ImportError:
        _log("  codecarbon not installed — carbon tracking skipped "
             "(conda install -c conda-forge codecarbon)")
        return None
    tracker = EmissionsTracker(output_dir=str(logs_dir),
                               output_file=f"{prefix}.emissions.csv",
                               project_name="update_publications",
                               log_level="warning")
    tracker.start()
    _log("  codecarbon tracker started")
    return tracker


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Build the publication list from ORCID (OpenAlex), "
                    "verified in Crossref.")
    ap.add_argument("--orcid", default=DEFAULT_ORCID,
                    help=f"ORCID iD (default: {DEFAULT_ORCID})")
    ap.add_argument("--output", type=Path, default=Path("publications_run"),
                    help="Run directory (default: publications_run/)")
    ap.add_argument("--force", action="store_true",
                    help="Rerun all steps from scratch even if intermediate "
                         "outputs exist in workdir/")
    ap.add_argument("--dry_run", action="store_true",
                    help="Validate inputs and print the steps that would run, "
                         "then exit without executing anything")
    ap.add_argument("--disable_co2_tracking", action="store_true",
                    help="Disable carbon footprint tracking even if "
                         "codecarbon is installed")
    ap.add_argument("--version", action="version",
                    version=f"%(prog)s {VERSION}")
    return ap.parse_args()


def main() -> None:
    _print_quote()
    args = _parse_args()
    args.output = args.output.resolve()
    if not re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", args.orcid):
        print(f"ERROR: --orcid is not a valid ORCID iD: {args.orcid}",
              file=sys.stderr)
        sys.exit(1)

    run_dir = args.output
    results, workdir, logs_dir = (run_dir / "results", run_dir / "workdir",
                                  run_dir / "logs")
    prefix = run_dir.name
    if args.dry_run:
        _banner("Dry run — no steps will be executed")
        _log(f"  ORCID       : {args.orcid}")
        _log(f"  Output      : {run_dir}/")
        _log("  Steps that would run:")
        _log("    [1] Module 1 — OpenAlex works  →  workdir/openalex_works.json")
        _log("    [2] Module 2 — Crossref check  →  results/"
             f"mod01_publications_{prefix}.yml, mod02_excluded_{prefix}.tsv")
        _log("  Exiting (--dry_run).")
        sys.exit(0)

    for d in (results, workdir, logs_dir):
        d.mkdir(parents=True, exist_ok=True)
    _open_log(logs_dir)
    t_start = time.monotonic()
    if args.force:
        _log("--force set: all steps will rerun regardless of existing outputs")
    elif any(workdir.iterdir()):
        _log("Existing workdir found — resuming from checkpoints "
             "(use --force to rerun all steps from scratch)")
    tracker = _start_tracker(args.disable_co2_tracking, logs_dir, prefix)

    _banner("Module 1 — OpenAlex works")
    works_json = workdir / "openalex_works.json"
    if not _checkpoint(works_json, "openalex", args.force):
        works_json.write_text(json.dumps(fetch_openalex_works(args.orcid)),
                              encoding="utf-8")
    works = json.loads(works_json.read_text(encoding="utf-8"))
    _log(f"  {len(works)} works for ORCID {args.orcid}")

    _banner("Module 2 — Crossref verification")
    kept, excluded = classify(works, _cached_crossref(workdir / "crossref",
                                                      args.force))
    entries = to_yaml_entries(kept)
    yml = results / f"mod01_publications_{prefix}.yml"
    with open(yml, "w", encoding="utf-8") as fh:
        yaml.safe_dump(entries, fh, allow_unicode=True, sort_keys=False,
                       width=1000)
    tsv = results / f"mod02_excluded_{prefix}.tsv"
    _write_excluded(excluded, tsv)
    reasons: dict[str, int] = {}
    for e in excluded:
        reasons[e["reason"]] = reasons.get(e["reason"], 0) + 1
    _log(f"  kept {len(entries)}, excluded {len(excluded)}: {reasons}")
    _log(f"  → {yml}")
    _log(f"  → {tsv}")

    emissions_kg = None
    if tracker is not None:
        try:
            emissions_kg = tracker.stop()
        except Exception:
            pass
    elapsed_s = time.monotonic() - t_start
    ru = resource.getrusage(resource.RUSAGE_SELF)
    peak_mem_mb = (ru.ru_maxrss / (1024 * 1024) if platform.system() == "Darwin"
                   else ru.ru_maxrss / 1024)
    summary = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "version": VERSION,
        "input_orcid": args.orcid,
        "n_works": len(works),
        "n_kept": len(entries),
        "n_excluded": len(excluded),
        "excluded_by_reason": reasons,
        "parameters": {"kept_types": list(KEPT_TYPES),
                       "title_ratio": TITLE_RATIO, "force": args.force},
        "resource_usage": {"wall_clock_s": round(elapsed_s, 1),
                           "peak_mem_mb": round(peak_mem_mb, 1),
                           "emissions_kg_CO2eq": emissions_kg},
    }
    with open(results / f"{prefix}.run_summary.json", "w") as fh:
        json.dump(summary, fh, indent=2)
        fh.write("\n")
    if _LOG_FH is not None:
        _LOG_FH.close()


if __name__ == "__main__":
    main()
