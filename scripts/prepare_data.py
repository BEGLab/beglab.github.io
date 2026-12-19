#!/usr/bin/env python3
"""Quarto pre-render hook: turn data/*.yml into the generated/*.yml that the
listing pages read.

Only public, consented content reaches generated/: people without a valid
consent date are dropped, and the consent field itself is never published.
Projects must be awarded (status active or finished), and AEI or EU projects
must carry the funder's mandatory publicity. Software and genomes are
published only when marked public: true.
"""
from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ROLE_ORDER = ["PI", "Professor", "Associate Professor", "Postdoctoral Researcher",
              "PhD student", "Research Assistant", "Technician",
              "Master's student",
              "Undergraduate student"]
SECTIONS = ("members", "mentoring", "visiting")   # people.yml `section`
SITES = ("IBMCP", "UNIMI", "VT")                  # the lab's three stages
GROUP_ORDER = ("current", "current-visiting", "former", "mentoring", "visiting")
PEOPLE_PUBLIC_FIELDS = ("name", "role", "site", "photo", "description",
                        "joined", "left", "now", "profiles", "links")
PROFILE_KINDS = ("orcid", "scholar", "linkedin", "github", "researchgate",
                 "bluesky", "website")
PROJECT_STATUSES = ("active", "finished")
PROJECT_REQUIRED = ("id", "title", "funder", "call", "reference", "start",
                    "end", "role", "summary", "status")
PUBLICITY_FUNDERS = ("AEI", "EU")   # funders with mandatory publicity
FUNDER_TYPES = PUBLICITY_FUNDERS + ("USDA", "other")
SOFTWARE_REQUIRED = ("name", "description", "repo")
SOFTWARE_KINDS = ("lab", "community")
GENOME_REQUIRED = ("species", "description", "link")
COURSE_REQUIRED = ("title", "site", "programme", "years")
WORKSHOP_REQUIRED = ("title", "host", "date")
TRACK_START = 2014                               # the lab opened at Virginia Tech
LINE_IDS = ("annotation", "biodiversity-tools", "genome-evolution",
            "domestication", "genome-lyceum")   # = research/<id>.qmd
MAX_KEY_PAPERS = 6
STAGES = (("Virginia Tech, USA", 2014), ("Milan, Italy", 2019),
          ("IBMCP, Spain", 2021.4))              # the PI moved end of May 2021


def load_yaml(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data or []


def _consent_date(value) -> date | None:
    """An ISO date (string or YAML date) or None; anything else is no consent."""
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def _consented(items: list[dict], today: date) -> list[dict]:
    """People with a valid consent date on or before today; checks roles
    and profile keys of everyone, consented or not."""
    kept = []
    for item in items:
        role = item.get("role")
        if role not in ROLE_ORDER:
            raise ValueError(f"people.yml: {item.get('name')!r} has unknown "
                             f"role {role!r}; use one of {ROLE_ORDER}")
        _check_section_and_site(item)
        unknown = set(item.get("profiles") or {}) - set(PROFILE_KINDS)
        if unknown:
            raise ValueError(f"people.yml: {item.get('name')!r} has unknown "
                             f"profiles {sorted(unknown)}; use {PROFILE_KINDS}")
        consent = _consent_date(item.get("consent"))
        if consent is not None and consent <= today:
            kept.append(item)
    return kept


def _group(item: dict) -> str:
    """current / former members, mentoring, or current / former visiting
    scholars (a visitor without a `left` date is still here)."""
    section = item.get("section", "members")
    if section == "members":
        return "former" if item.get("left") else "current"
    if section == "visiting" and not item.get("left"):
        return "current-visiting"
    return section


def _check_section_and_site(item: dict) -> None:
    name = item.get("name")
    section = item.get("section", "members")
    if section not in SECTIONS:
        raise ValueError(f"people.yml: {name!r} has unknown section "
                         f"{section!r}; use one of {SECTIONS}")
    site = item.get("site")
    if site is not None and site not in SITES:
        raise ValueError(f"people.yml: {name!r} has unknown site {site!r}; "
                         f"use one of {SITES}")
    if site is None and _group(item) != "current":
        raise ValueError(f"people.yml: {name!r} needs a site ({SITES}): "
                         f"former members, mentoring and visiting scholars "
                         f"are listed by the lab's stage")


def _sort_key(item: dict) -> tuple:
    """Group, site, position; students we supervised before those we
    co-supervised, then newest start first; then name."""
    group = _group(item)
    site = SITES.index(item["site"]) if item.get("site") else -1
    student = "student" in item["role"]
    cosup = bool(item.get("cosupervised")) if student else False
    newest = -_year(item["joined"]) if student and item.get("joined") else 0
    return (GROUP_ORDER.index(group), site, ROLE_ORDER.index(item["role"]),
            cosup, newest, item["name"])


def select_people(items: list[dict], today: date) -> list[dict]:
    """Public fields of consented people plus their `group`, sorted by
    group, site and position; photos only for current members."""
    kept = []
    for item in sorted(_consented(items, today), key=_sort_key):
        group = _group(item)
        person = {k: item[k] for k in PEOPLE_PUBLIC_FIELDS if k in item
                  and not (k == "photo" and group != "current")}
        person["group"] = group
        kept.append(person)
    return kept


def _citation_name(name: str) -> str:
    """'Aureliano Bombarely' -> 'Bombarely, A.' (last word = family name)."""
    parts = name.split()
    initials = "".join(f"{w[0]}." for w in parts[:-1])
    return f"{parts[-1]}, {initials}" if initials else parts[-1]


def group_author_names(items: list[dict], today: date) -> list[str]:
    """Author-list spellings of consented group members, current or former:
    their pub_names, or a name derived from their full name."""
    names = []
    for item in _consented(items, today):
        names.extend(item.get("pub_names") or [_citation_name(item["name"])])
    return sorted(set(names), key=len, reverse=True)


def bold_group_authors(pubs: list[dict], names: list[str]) -> list[dict]:
    """Copies of the publications with group members' names in **bold**."""
    if not names:
        return [dict(p) for p in pubs]
    pattern = re.compile(
        r"(?<![\w*])(" + "|".join(re.escape(n) for n in names) + r")(?=,| and |$)")
    return [{**p, "authors": pattern.sub(r"**\1**", p.get("authors", ""))}
            for p in pubs]


def _check_project(item: dict) -> None:
    pid = item.get("id", "<no id>")
    missing = [k for k in PROJECT_REQUIRED if item.get(k) in (None, "")]
    if missing:
        raise ValueError(f"projects.yml: {pid!r} is missing {missing}")
    if item["status"] not in PROJECT_STATUSES:
        raise ValueError(f"projects.yml: {pid!r} has status "
                         f"{item['status']!r}; only awarded projects are "
                         f"listed, use one of {PROJECT_STATUSES}")
    if item.get("funder_type") not in FUNDER_TYPES:
        raise ValueError(f"projects.yml: {pid!r} has funder_type "
                         f"{item.get('funder_type')!r}; use one of {FUNDER_TYPES}")
    pub = item.get("publicity") or {}
    if item["funder_type"] in PUBLICITY_FUNDERS:
        lacking = [k for k in ("sentence", "logo") if not pub.get(k)]
        if lacking:
            raise ValueError(f"projects.yml: {pid!r} ({item['funder_type']}) "
                             f"needs publicity {lacking}")
    if pub.get("logo") and not (ROOT / pub["logo"]).is_file():
        raise ValueError(f"projects.yml: {pid!r} publicity logo not found: "
                         f"{pub['logo']}")


def select_projects(items: list[dict]) -> tuple[list[dict], list[dict]]:
    """Validate the projects and split them into (active, finished),
    each sorted by start date, newest first."""
    for item in items:
        _check_project(item)
    by_start = sorted(items, key=lambda p: str(p["start"]), reverse=True)
    active = [p for p in by_start if p["status"] == "active"]
    finished = [p for p in by_start if p["status"] == "finished"]
    return active, finished


def _require(item: dict, fields: tuple, label: str, source: str) -> None:
    missing = [k for k in fields if item.get(k) in (None, "")]
    if missing:
        raise ValueError(f"{source}: {label!r} is missing {missing}")


def select_software(items: list[dict]) -> list[dict]:
    """Released tools only (public: true), sorted by name, case ignored.
    Community tools (built with other groups) must name their partners."""
    for item in items:
        name = item.get("name", "<no name>")
        _require(item, SOFTWARE_REQUIRED, name, "software.yml")
        if item.get("kind") not in SOFTWARE_KINDS:
            raise ValueError(f"software.yml: {name!r} has kind "
                             f"{item.get('kind')!r}; use one of {SOFTWARE_KINDS}")
        if item.get("logo") and not (ROOT / item["logo"]).is_file():
            raise ValueError(f"software.yml: {name!r} logo not found: {item['logo']}")
        if item["kind"] == "community" and not item.get("partners"):
            raise ValueError(f"software.yml: {name!r} is a community tool "
                             f"and needs partners")
    kept = [t for t in items if t.get("public") is True]
    return sorted(kept, key=lambda t: t["name"].lower())


def select_genomes(items: list[dict]) -> list[dict]:
    """Released genomes only (public: true), sorted by species."""
    for item in items:
        _require(item, GENOME_REQUIRED, item.get("species", "<no species>"),
                 "genomes.yml")
    kept = [g for g in items if g.get("public") is True]
    return sorted(kept, key=lambda g: g["species"].lower())


def select_courses(items: list[dict]) -> list[dict]:
    """University courses by site (IBMCP, UNIMI, VT), latest year first,
    with the years joined in `years_text`."""
    out = []
    for item in items:
        _require(item, COURSE_REQUIRED, item.get("title", "<no title>"),
                 "courses.yml")
        if item["site"] not in SITES:
            raise ValueError(f"courses.yml: {item['title']!r} has unknown site "
                             f"{item['site']!r}; use one of {SITES}")
        years = sorted(int(y) for y in item["years"])
        out.append({**item, "years": years,
                    "years_text": ", ".join(str(y) for y in years)})
    out.sort(key=lambda c: (SITES.index(c["site"]), -c["years"][-1],
                            c["title"].casefold()))
    return out


def select_workshops(items: list[dict]) -> list[dict]:
    """Workshops, newest first (date is YYYY, YYYY-MM or YYYY-MM-DD)."""
    for item in items:
        _require(item, WORKSHOP_REQUIRED, item.get("title", "<no title>"),
                 "workshops.yml")
    return sorted(items, key=lambda w: str(w["date"]), reverse=True)


def coverage(pubs: list[dict]) -> list[tuple[int, int]]:
    """Papers per year, every year from the first to the last (gaps = 0)."""
    years = [int(p["year"]) for p in pubs if p.get("year")]
    if not years:
        return []
    return [(y, years.count(y)) for y in range(min(years), max(years) + 1)]


def _year(value) -> int:
    """The year of a YYYY, YYYY-MM or YYYY-MM-DD value (people.yml dates)."""
    return int(str(value)[:4])


def phd_reads(items: list[dict], today: date) -> list[dict]:
    """The lab's own PhD students (consented, section members, with a start
    year) as {name, start, end}; end is None while the PhD runs."""
    reads = [{"name": p["name"], "start": _year(p["joined"]),
              "end": _year(p["left"]) if p.get("left") else None}
             for p in _consented(items, today)
             if p.get("section", "members") == "members"
             and p["role"] == "PhD student" and p.get("joined")]
    return sorted(reads, key=lambda r: (r["start"], r["name"]))


def stage_students_html(items: list[dict], today: date, site: str) -> str:
    """About us: "PhD students: A, B and C." for one stage (VT, UNIMI or
    IBMCP; current students count as IBMCP), consented people only, each
    name linked to their ORCID when known. Empty when there are none."""
    people = sorted(
        (p for p in _consented(items, today)
         if p.get("section", "members") == "members" and p["role"] == "PhD student"
         and (p.get("site") or ("IBMCP" if _group(p) == "current" else None)) == site),
        key=lambda p: (_year(p["joined"]) if p.get("joined") else 0, p["name"]))
    names = []
    for p in people:
        name = html.escape(p["name"])
        orcid = (p.get("profiles") or {}).get("orcid")
        names.append(f'<a href="https://orcid.org/{html.escape(str(orcid), quote=True)}">{name}</a>'
                     if orcid else name)
    if not names:
        return ""
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return ("```{=html}\n<p class=\"stage-students\"><i class=\"bi bi-mortarboard\"></i> "
            f"PhD students: {joined}.</p>\n```\n")


def _pct(year: float, end: int) -> str:
    return f"{(year - TRACK_START) / (end - TRACK_START) * 100:.2f}%"


def lab_track_html(pubs: list[dict], people: list[dict], today: date) -> str:
    """Home-page "lab as a genome track": papers per year as a coverage
    track and PhD students as reads over the lab's three stages."""
    cov = coverage(pubs)
    top = max((n for _, n in cov), default=1) or 1
    bars = "".join(
        f'<div class="cov-col"><span class="cov-n">{n}</span>'
        f'<span class="cov-bar" style="height:{n / top * 80:.1f}%"></span>'
        f'<span class="cov-year">\'{str(y)[2:]}</span></div>' for y, n in cov)
    end = today.year + 1
    stages = "".join(
        f'<span class="stage" style="left:{_pct(start, end)};width:'
        f'{_pct(TRACK_START + ((STAGES[i + 1][1] if i + 1 < len(STAGES) else end) - start), end)}">'
        f'{html.escape(label)} · {int(start)}</span>'
        for i, (label, start) in enumerate(STAGES))
    reads = "".join(
        f'<span class="read{"" if r["end"] else " read-running"}" style="margin-left:'
        f'{_pct(r["start"], end)};width:{_pct(TRACK_START + (r["end"] or end) - r["start"], end)}"'
        f'>{html.escape(r["name"])}</span>' for r in phd_reads(people, today))
    label = (f"{len(pubs)} papers, {cov[0][0]}–{cov[-1][0]}" if cov else "No papers yet")
    return (
        "```{=html}\n"
        '<div class="lab-track">\n'
        f'<p class="track-title">Coverage: {label}</p>\n'
        f'<div class="coverage" role="img" aria-label="Papers per year, {label}">{bars}</div>\n'
        f'<p class="track-title">Reads: PhD students, {TRACK_START}–{today.year}</p>\n'
        f'<div class="reads"><div class="stages" aria-hidden="true">{stages}</div>{reads}</div>\n'
        '<p class="track-note">Dark reads are PhDs still running; former students are in lilac.</p>\n'
        "</div>\n```\n")


def tools_band_html(tools: list[dict]) -> str:
    """Home-page band: the count of released tools and one chip per tool."""
    chips = "".join(
        f'<a class="tool-chip" href="{html.escape(t["repo"], quote=True)}">'
        f'{html.escape(t["name"])}</a>'
        for t in sorted(tools, key=lambda t: t["name"].lower()))
    return ("```{=html}\n"
            f'<h2 class="band-title">{len(tools)} open-source tools</h2>\n'
            '<p class="band-lead">For genome annotation, assembly quality and genome '
            'evolution, all on GitHub. <a href="/software.html">See them all →</a></p>\n'
            f'<div class="tool-chips">{chips}</div>\n```\n')


def _pick(wanted: list, pool: dict, line_id: str, kind: str) -> list[dict]:
    """Items of `pool` (keyed by their lookup key) named in `wanted`, in
    order; a name missing from the pool fails the build."""
    missing = [w for w in wanted if _key(w) not in pool]
    if missing:
        raise ValueError(f"research_lines.yml: line {line_id!r} names "
                         f"unknown or unpublishable {kind} {missing}")
    return [pool[_key(w)] for w in wanted]


def _key(value) -> str:
    return str(value).lower()


def select_line(line: dict, pubs: list[dict], software: list[dict],
                projects: list[dict], people: list[dict],
                today: date) -> dict:
    """Resolve one research_lines.yml entry against the data files.

    software must already be select_software() output (public tools only).
    Papers come newest first; people are consented current members (a
    listed member who has left is dropped, an unknown or unconsented
    name fails)."""
    line_id = line.get("id")
    if line_id not in LINE_IDS:
        raise ValueError(f"research_lines.yml: unknown line {line_id!r}; "
                         f"use one of {LINE_IDS}")
    dois = line.get("papers") or []
    if len(dois) > MAX_KEY_PAPERS:
        raise ValueError(f"research_lines.yml: line {line_id!r} lists "
                         f"{len(dois)} papers; at most {MAX_KEY_PAPERS}")
    papers = _pick(dois, {_key(p["doi"]): p for p in pubs if p.get("doi")},
                   line_id, "paper DOIs")
    consented = {_key(p["name"]): p for p in select_people(people, today)}
    members = _pick(line.get("people") or [], consented, line_id, "people")
    return {
        "id": line_id,
        "papers": sorted(papers, key=lambda p: -int(p["year"])),
        "tools": _pick(line.get("tools") or [],
                       {_key(t["name"]): t for t in software}, line_id, "tools"),
        "projects": _pick(line.get("projects") or [],
                          {_key(p["id"]): p for p in projects}, line_id, "projects"),
        "people": [m for m in members if m["group"] == "current"],
    }


def _md_title(title: str) -> str:
    """Escape a title and turn markdown *italics* into <em>. Some stored
    fields already hold HTML entities (e.g. "&amp;"), so unescape first."""
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", html.escape(html.unescape(title)))


def _paper_li(p: dict) -> str:
    badge = '<span class="pub-preprint">Preprint</span> ' if p.get("preprint") else ""
    doi = html.escape(str(p["doi"]), quote=True)
    return (f'<li>{badge}{html.escape(p["authors"])} ({int(p["year"])}) '
            f'<a href="https://doi.org/{doi}">{_md_title(p["title"])}</a>, '
            f'<em>{_md_title(p["journal"])}</em>.</li>')


def _logo_img(tool: dict) -> str:
    """Decorative logo before a tool name (the name follows, so alt is empty)."""
    if not tool.get("logo"):
        return ""
    src = html.escape("/" + tool["logo"].lstrip("/"), quote=True)
    return f'<img class="tool-logo" src="{src}" alt="" loading="lazy"> '


def research_line_html(sel: dict) -> str:
    """Evidence block for a research line page: key papers, tools, funded
    projects and people, each section omitted when empty ("" if all are)."""
    sections = []
    if sel["papers"]:
        sections.append(("Key papers", "".join(_paper_li(p) for p in sel["papers"])))
    if sel["tools"]:
        sections.append(("Tools", "".join(
            f'<li>{_logo_img(t)}<a href="{html.escape(t["repo"], quote=True)}">'
            f'{html.escape(t["name"])}</a>: {html.escape(t["description"])}</li>'
            for t in sel["tools"])))
    if sel["projects"]:
        sections.append(("Funded by", "".join(
            f'<li><a href="/projects.html#{html.escape(p["id"], quote=True)}">'
            f'{html.escape(p.get("acronym") or p["title"])}</a>: '
            f'{html.escape(p["funder"])}</li>' for p in sel["projects"])))
    if sel["people"]:
        sections.append(("People on this line", "".join(
            f'<li><a href="/people.html">{html.escape(m["name"])}</a>, '
            f'{html.escape(m["role"])}</li>' for m in sel["people"])))
    if not sections:
        return ""
    body = "".join(f'<h3>{h}</h3>\n<ul>{items}</ul>\n' for h, items in sections)
    return f'```{{=html}}\n<div class="line-evidence">\n{body}</div>\n```\n'


def write_generated(out_dir: Path, name: str, items: list[dict]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{name}.yml"
    with open(out, "w", encoding="utf-8") as fh:
        yaml.safe_dump(items, fh, allow_unicode=True, sort_keys=False)
    return out


def main() -> None:
    data, gen = ROOT / "data", ROOT / "generated"
    today = date.today()
    people = load_yaml(data / "people.yml")
    pubs = load_yaml(data / "publications.yml")
    software = select_software(load_yaml(data / "software.yml"))
    write_generated(gen, "home_track", [{"html": lab_track_html(pubs, people, today)}])
    write_generated(gen, "home_tools", [{"html": tools_band_html(software)}])
    for site in SITES:
        html_ = stage_students_html(people, today, site)
        write_generated(gen, f"students_{site.lower()}", [{"html": html_}] if html_ else [])
    write_generated(gen, "people", select_people(people, today))
    write_generated(gen, "publications", bold_group_authors(
        pubs, group_author_names(people, today)))
    active, finished = select_projects(load_yaml(data / "projects.yml"))
    write_generated(gen, "projects_active", active)
    write_generated(gen, "projects_finished", finished)
    write_generated(gen, "software", software)
    write_generated(gen, "genomes",
                    select_genomes(load_yaml(data / "genomes.yml")))
    write_generated(gen, "courses",
                    select_courses(load_yaml(data / "courses.yml")))
    lines = {line.get("id"): line for line in load_yaml(data / "research_lines.yml")}
    projects = load_yaml(data / "projects.yml")
    for line_id in LINE_IDS:
        sel = select_line(lines.get(line_id, {"id": line_id}), pubs, software,
                          projects, people, today)
        html_ = research_line_html(sel)
        write_generated(gen, f"line_{line_id}", [{"html": html_}] if html_ else [])
    write_generated(gen, "workshops",
                    select_workshops(load_yaml(data / "workshops.yml")))


if __name__ == "__main__":
    main()
