"""Unit tests for scripts/prepare_data.py."""
import re
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from prepare_data import (bold_group_authors, group_author_names,  # noqa: E402
                          coverage, lab_track_html, phd_reads, stage_students_html,
                          tools_band_html, LINE_IDS, research_line_html,
                          select_line,
                          load_yaml, select_courses, select_genomes,
                          select_people, select_workshops,
                          select_projects, select_software,
                          write_generated)

TODAY = date(2026, 12, 11)


def _p(name, role="Postdoctoral Researcher", **kw):
    return {"name": name, "role": role, **kw}


def test_people_without_valid_consent_dropped():
    items = [
        _p("No Field"),
        _p("Empty", consent=""),
        _p("Future", consent="2099-01-01"),
        _p("Word", consent="yes"),
        _p("Bool", consent=True),          # YAML `consent: yes` parses to True
        _p("Today", consent="2026-12-11"),
        _p("YamlDate", consent=date(2026, 1, 5)),  # unquoted YAML date
    ]
    kept = [p["name"] for p in select_people(items, TODAY)]
    assert kept == ["Today", "YamlDate"]


def test_people_grouped_by_section_site_and_position():
    c = "2026-01-01"
    items = [
        _p("Vis", "PhD student", section="visiting", site="VT", left="2018", consent=c),
        _p("MenU", "Master's student", section="mentoring", site="UNIMI", consent=c),
        _p("MenI", "PhD student", section="mentoring", site="IBMCP", consent=c),
        _p("FormVT", "PhD student", site="VT", left="2019", consent=c),
        _p("FormI", "Technician", site="IBMCP", left="2024", consent=c),
        _p("FormIP", "Postdoctoral Researcher", site="IBMCP", left="2023", consent=c),
        _p("Tech", "Technician", consent=c),
        _p("Bea", "PhD student", consent=c),
        _p("Adam", "PhD student", consent=c),
        _p("Aurel", "PI", consent=c),
    ]
    out = [(p["group"], p["name"]) for p in select_people(items, TODAY)]
    assert out == [("current", "Aurel"), ("current", "Adam"), ("current", "Bea"),
                   ("current", "Tech"),
                   ("former", "FormIP"), ("former", "FormI"), ("former", "FormVT"),
                   ("mentoring", "MenI"), ("mentoring", "MenU"),
                   ("visiting", "Vis")]


def test_visitors_without_end_date_follow_current_members():
    c = "2026-01-01"
    items = [
        _p("Old", "PhD student", section="visiting", site="IBMCP", left="2023", consent=c),
        _p("Former", "PhD student", site="IBMCP", left="2024", consent=c),
        _p("Post", "Postdoctoral Researcher", section="visiting", site="IBMCP", consent=c),
        _p("Prof", "Professor", section="visiting", site="IBMCP", consent=c),
        _p("Aurel", "PI", consent=c),
    ]
    out = [(p["group"], p["name"]) for p in select_people(items, TODAY)]
    assert out == [("current", "Aurel"),
                   ("current-visiting", "Prof"), ("current-visiting", "Post"),
                   ("former", "Former"), ("visiting", "Old")]


def test_students_supervised_first_then_newest():
    c = "2026-01-01"
    m = {"section": "mentoring", "site": "IBMCP", "consent": c}
    items = [
        _p("CoNew", "Master's student", joined="2023", cosupervised=True, **m),
        _p("SupOld", "Master's student", joined="2019", left="2021", **m),
        _p("SupNew", "Master's student", joined="2022", left="2024", **m),
        _p("CoOld", "Master's student", joined="2020", cosupervised=True, **m),
        _p("PhdCo", "PhD student", joined="2023", cosupervised=True, **m),
        _p("PhdSup", "PhD student", joined="2020", **m),
    ]
    assert [p["name"] for p in select_people(items, TODAY)] == [
        "PhdSup", "PhdCo", "SupNew", "SupOld", "CoNew", "CoOld"]
    assert all("cosupervised" not in p for p in select_people(items, TODAY))


def test_research_assistant_after_phd_students():
    c = "2026-01-01"
    items = [_p("T", "Technician", consent=c), _p("R", "Research Assistant", consent=c),
             _p("P", "PhD student", consent=c)]
    assert [p["name"] for p in select_people(items, TODAY)] == ["P", "R", "T"]


def test_site_required_outside_current_members():
    for kw in ({"left": "2020"}, {"section": "mentoring"}, {"section": "visiting"}):
        with pytest.raises(ValueError, match="site"):
            select_people([_p("X", consent="2026-01-01", **kw)], TODAY)


def test_unknown_section_or_site_rejected():
    with pytest.raises(ValueError, match="alumni"):
        select_people([_p("X", section="alumni", consent="2026-01-01")], TODAY)
    with pytest.raises(ValueError, match="Cornell"):
        select_people([_p("X", left="2020", site="Cornell", consent="2026-01-01")], TODAY)


def test_unknown_role_rejected():
    with pytest.raises(ValueError, match="Emeritus"):
        select_people([_p("X", "Emeritus", consent="2026-01-01")], TODAY)


def test_consent_not_published(tmp_path):
    out = write_generated(tmp_path, "people",
                          select_people([_p("A", consent="2026-01-01")], TODAY))
    assert out == tmp_path / "people.yml"
    rows = load_yaml(out)
    assert rows == [{"name": "A", "role": "Postdoctoral Researcher", "group": "current"}]


def test_load_yaml_empty_file(tmp_path):
    f = tmp_path / "x.yml"
    f.write_text("")
    assert load_yaml(f) == []


def test_people_public_fields_kept():
    item = _p("A", "PhD student", consent="2026-01-01", site="VT",
              description="Annotated the tobacco genome.",
              joined="2019-09", left="2022-06", now="Postdoc at X",
              photo="assets/people/a.jpg",
              profiles={"orcid": "0000-0000-0000-0001",
                        "scholar": "https://scholar.google.com/citations?user=X",
                        "linkedin": "https://www.linkedin.com/in/a"},
              links=[{"text": "Project", "href": "projects.html#katulu"}])
    out = select_people([item], TODAY)[0]
    assert out["description"] == "Annotated the tobacco genome."
    assert out["joined"] == "2019-09" and out["left"] == "2022-06"
    assert out["now"] == "Postdoc at X"
    assert out["profiles"]["scholar"].startswith("https://scholar.google.com")
    assert out["links"][0]["href"] == "projects.html#katulu"
    assert "consent" not in out


def test_photo_only_for_current_members():
    current = _p("Cur", "PhD student", consent="2026-01-01", photo="assets/people/c.jpg")
    former = _p("For", "PhD student", consent="2026-01-01", site="VT", left="2019",
                photo="assets/people/f.jpg")
    out = {p["name"]: p for p in select_people([current, former], TODAY)}
    assert out["Cur"]["photo"] == "assets/people/c.jpg"
    assert "photo" not in out["For"]


def test_unknown_profile_rejected():
    item = _p("Typo", consent="2026-01-01", profiles={"twiter": "x"})
    with pytest.raises(ValueError, match="twiter"):
        select_people([item], TODAY)


def test_group_author_names_from_consented_people():
    items = [_p("Aureliano Bombarely", "PI", consent="2026-01-01"),
             _p("Víctor García-Carpintero", "PhD student", consent="2026-01-01",
                pub_names=["Garcia-Carpintero, V.", "García-Carpintero, V."]),
             _p("No Consent")]
    names = group_author_names(items, TODAY)
    assert "Bombarely, A." in names                 # derived from the name
    assert "Garcia-Carpintero, V." in names         # explicit variants
    assert not any("Consent" in n for n in names)


def test_publications_bold_group_authors():
    pubs = [{"authors": "Postigo-Luque, R., Bombarely, A. and Die, J.V.",
             "title": "T", "year": 2026, "doi": "10.1/x"},
            {"authors": "Bombarely, A.", "title": "U", "year": 2025,
             "doi": "10.1/y"},
            {"authors": "Bombarelyson, A. and Smith, J.", "title": "V",
             "year": 2024, "doi": "10.1/z"}]
    out = bold_group_authors(pubs, ["Bombarely, A."])
    assert out[0]["authors"] == "Postigo-Luque, R., **Bombarely, A.** and Die, J.V."
    assert out[1]["authors"] == "**Bombarely, A.**"
    assert "**" not in out[2]["authors"]
    assert pubs[0]["authors"].count("**") == 0, "input not modified"


# --- Projects -------------------------------------------------------------

def _proj(pid, start="2023-09-01", status="active", **kw):
    base = {"id": pid, "title": f"Title {pid}", "funder": "Funder",
            "call": "Call", "reference": f"REF-{pid}", "start": start,
            "end": "2027-02-28", "role": "PI", "summary": "Summary.",
            "status": status, "funder_type": "other"}
    base.update(kw)
    return base


def test_project_bad_status_fails():
    with pytest.raises(ValueError, match="evaluated"):
        select_projects([_proj("evaluated", status="submitted")])


def test_project_missing_field_fails():
    item = _proj("nosummary")
    del item["summary"]
    with pytest.raises(ValueError, match="nosummary"):
        select_projects([item])


def test_project_missing_publicity_fails():
    item = _proj("aeiproj", funder_type="AEI",
                 publicity={"logo": "assets/logos/funders/miciu_aei.png"})
    with pytest.raises(ValueError, match="aeiproj"):
        select_projects([item])


def test_projects_split_and_sorted():
    items = [
        _proj("old", start="2020-01-01", status="finished"),
        _proj("a1", start="2023-09-01"),
        _proj("a2", start="2025-02-01"),
        _proj("newer_finished", start="2023-01-01", status="finished"),
    ]
    active, finished = select_projects(items)
    assert [p["id"] for p in active] == ["a2", "a1"]
    assert [p["id"] for p in finished] == ["newer_finished", "old"]


# --- Software and Data ---------------------------------------------------------

def _tool(name, **kw):
    base = {"name": name, "description": "Does things.",
            "repo": f"https://github.com/x/{name}", "kind": "lab",
            "public": True}
    base.update(kw)
    return base


def test_private_software_hidden():
    out = select_software([_tool("Open"), _tool("Secret", public=False),
                           _tool("Unset", public=None)])
    assert [t["name"] for t in out] == ["Open"]


def test_community_tool_needs_partners():
    with pytest.raises(ValueError, match="Joint"):
        select_software([_tool("Joint", kind="community")])


def test_software_sorted_case_insensitive():
    out = select_software([_tool("beta"), _tool("Alpha"), _tool("Gamma")])
    assert [t["name"] for t in out] == ["Alpha", "beta", "Gamma"]


def test_software_missing_repo_fails():
    item = _tool("NoRepo")
    del item["repo"]
    with pytest.raises(ValueError, match="NoRepo"):
        select_software([item])


def _genome(species, **kw):
    base = {"species": species, "description": "A genome.",
            "link": "https://example.org/g", "public": True}
    base.update(kw)
    return base


def test_private_genome_hidden():
    out = select_genomes([_genome("Zea mays"),
                          _genome("Secretus plantus", public=False)])
    assert [g["species"] for g in out] == ["Zea mays"]


def test_genome_missing_link_fails():
    item = _genome("Nolinkia")
    del item["link"]
    with pytest.raises(ValueError, match="Nolinkia"):
        select_genomes([item])


# --- Teaching -------------------------------------------------------------------

def _course(title, site, years, **kw):
    return {"title": title, "site": site, "years": years, "programme": "P", **kw}


def test_courses_sorted_by_site_then_latest_year():
    out = select_courses([_course("Old VT", "VT", [2015]),
                          _course("Milan A", "UNIMI", [2019]),
                          _course("Milan B", "UNIMI", [2020, 2021]),
                          _course("UPV", "IBMCP", [2022, 2026]),
                          _course("New VT", "VT", [2016, 2018])])
    assert [c["title"] for c in out] == ["UPV", "Milan B", "Milan A", "New VT", "Old VT"]
    assert out[1]["years_text"] == "2020, 2021"
    assert out[0]["years_text"] == "2022, 2026"


def test_course_needs_known_site_and_years():
    with pytest.raises(ValueError, match="site"):
        select_courses([_course("X", "Cornell", [2015])])
    with pytest.raises(ValueError, match="years"):
        select_courses([{"title": "X", "site": "VT", "programme": "P"}])


def test_workshops_newest_first_and_required_fields():
    out = select_workshops([{"title": "A", "host": "H", "date": "2017-09"},
                            {"title": "B", "host": "H", "date": "2025-05"},
                            {"title": "C", "host": "H", "date": "2025-09"}])
    assert [w["title"] for w in out] == ["C", "B", "A"]
    with pytest.raises(ValueError, match="host"):
        select_workshops([{"title": "A", "date": "2017"}])


def test_coverage_fills_empty_years():
    pubs = [{"year": 2010}, {"year": 2012}, {"year": 2012}]
    assert coverage(pubs) == [(2010, 1), (2011, 0), (2012, 2)]
    assert coverage([]) == []


def test_phd_reads_consented_phd_members_only():
    c = "2026-01-01"
    items = [
        _p("Running", "PhD student", joined=2024, consent=c),
        _p("Done", "PhD student", site="VT", joined=2015, left=2019, consent=c),
        _p("NoConsent", "PhD student", joined=2020),
        _p("Postdoc", joined=2020, consent=c),
        _p("CoSup", "PhD student", section="mentoring", site="IBMCP", joined=2022, consent=c),
        _p("NoStart", "PhD student", consent=c),
    ]
    reads = phd_reads(items, TODAY)
    assert [(r["name"], r["start"], r["end"]) for r in reads] == [
        ("Done", 2015, 2019), ("Running", 2024, None)]


def test_lab_track_html_bars_reads_and_escaping():
    c = "2026-01-01"
    pubs = [{"year": 2010}, {"year": 2012}, {"year": 2012}]
    people = [_p("A <b>", "PhD student", joined=2024, consent=c),
              _p("Old One", "PhD student", site="VT", joined=2015, left=2019, consent=c)]
    html = lab_track_html(pubs, people, TODAY)
    assert html.count('class="cov-bar"') == 3
    assert "3 papers, 2010–2012" in html
    assert "A &lt;b&gt;" in html and "A <b>" not in html
    assert html.count('class="read read-running"') == 1
    assert html.count('class="read"') == 1
    assert "```{=html}" in html


def test_tools_band_counts_public_tools():
    tools = [{"name": "Zeta", "description": "z", "repo": "https://x/z", "kind": "lab"},
             {"name": "alpha", "description": "a", "repo": "https://x/a", "kind": "community"}]
    html = tools_band_html(tools)
    assert "2 open-source tools" in html
    assert html.index("alpha") < html.index("Zeta")


def test_phd_reads_accept_year_month_dates():
    c = "2026-01-01"
    items = [_p("YM", "PhD student", joined="2025-09", consent=c),
             _p("Old", "PhD student", site="VT", joined="2015-01", left="2019-06", consent=c)]
    assert [(r["name"], r["start"], r["end"]) for r in phd_reads(items, TODAY)] == [
        ("Old", 2015, 2019), ("YM", 2025, None)]


def test_project_funder_type_required_from_fixed_set():
    for bad in (None, "aei", "Spanish agency"):
        item = _proj("ftype", funder_type=bad)
        if bad is None:
            del item["funder_type"]
        with pytest.raises(ValueError, match="ftype"):
            select_projects([item])


def test_project_eu_missing_publicity_fails():
    with pytest.raises(ValueError, match="euproj"):
        select_projects([_proj("euproj", funder_type="EU",
                               publicity={"sentence": "Funded by the EU."})])


def test_project_publicity_logo_must_exist():
    item = _proj("badlogo", funder_type="AEI",
                 publicity={"sentence": "Financiado por…",
                            "logo": "assets/logos/funders/no_such_logo.png"})
    with pytest.raises(ValueError, match="badlogo.*no_such_logo"):
        select_projects([item])


def test_stage_students_html():
    c = "2026-01-01"
    items = [_p("A <x>", "PhD student", site="VT", joined=2015, left=2019, consent=c,
                profiles={"orcid": "0000-0000-0000-0001"}),
             _p("B", "PhD student", site="VT", joined=2016, left=2020, consent=c),
             _p("C", "PhD student", site="VT", joined=2017, left=2021, consent=c),
             _p("Hidden", "PhD student", site="VT", joined=2017, left=2020),
             _p("Now", "PhD student", joined=2024, consent=c)]
    vt = stage_students_html(items, TODAY, "VT")
    assert 'class="stage-students"' in vt
    assert '<a href="https://orcid.org/0000-0000-0000-0001">A &lt;x&gt;</a>, B and C.' in vt
    assert "Hidden" not in vt and "Now" not in vt
    assert "Now" in stage_students_html(items, TODAY, "IBMCP")   # current = IBMCP
    assert stage_students_html(items, TODAY, "UNIMI") == ""


def test_every_committed_person_has_consent():
    """The repository is public: nobody is committed before they agree."""
    from datetime import date as _date
    root = Path(__file__).resolve().parent.parent
    people = load_yaml(root / "data" / "people.yml")
    kept = {p["name"] for p in select_people(people, _date.today())}
    missing = [p["name"] for p in people if p["name"] not in kept]
    assert not missing, f"people.yml entries without a valid past consent date: {missing}"


# ---- research lines ---------------------------------------------------------

def _pub(doi, year, title="A paper", **kw):
    return {"doi": doi, "year": year, "title": title, "authors": "Doe, J.",
            "journal": "J", **kw}


TOOL = {"name": "GAQET2", "description": "d", "repo": "https://x/g", "kind": "lab",
        "public": True}
PRIVATE_TOOL = {"name": "Secret", "description": "d", "repo": "https://x/s",
                "kind": "lab"}
PROJECT = {"id": "katulu", "acronym": "KATULU", "title": "T", "funder": "AEI"}
MEMBER = _p("Ana Uno", "PhD student", consent="2026-01-01")
LEFT = _p("Bea Dos", "PhD student", consent="2026-01-01", left="2024",
          site="IBMCP")
NO_CONSENT = _p("Carla Tres", "PhD student")


def _line(**kw):
    return {"id": "annotation", **kw}


def _select(line, pubs=(), people=(MEMBER, LEFT, NO_CONSENT)):
    return select_line(line, list(pubs), select_software([TOOL, PRIVATE_TOOL]), [PROJECT],
                       list(people), TODAY)


def test_line_resolves_and_sorts_papers_newest_first():
    sel = _select(_line(papers=["10.1/old", "10.1/new"], tools=["GAQET2"],
                        projects=["katulu"], people=["Ana Uno"]),
                  pubs=[_pub("10.1/old", 2019), _pub("10.1/new", 2024)])
    assert [p["doi"] for p in sel["papers"]] == ["10.1/new", "10.1/old"]
    assert [t["name"] for t in sel["tools"]] == ["GAQET2"]
    assert [p["id"] for p in sel["projects"]] == ["katulu"]
    assert [p["name"] for p in sel["people"]] == ["Ana Uno"]


def test_line_doi_match_ignores_case():
    sel = _select(_line(papers=["10.1/ABC"]), pubs=[_pub("10.1/abc", 2020)])
    assert len(sel["papers"]) == 1


def test_line_unknown_doi_fails():
    with pytest.raises(ValueError, match=r"annotation.*10\.1/x"):
        _select(_line(papers=["10.1/x"]))


def test_line_more_than_six_papers_fails():
    pubs = [_pub(f"10.1/{i}", 2020) for i in range(7)]
    with pytest.raises(ValueError, match="at most 6"):
        _select(_line(papers=[p["doi"] for p in pubs]), pubs=pubs)


def test_line_private_tool_fails():
    with pytest.raises(ValueError, match="Secret"):
        _select(_line(tools=["Secret"]))


def test_line_unknown_project_fails():
    with pytest.raises(ValueError, match="nope"):
        _select(_line(projects=["nope"]))


def test_line_unconsented_person_fails():
    with pytest.raises(ValueError, match="Carla Tres"):
        _select(_line(people=["Carla Tres"]))


def test_line_person_who_left_is_dropped():
    sel = _select(_line(people=["Ana Uno", "Bea Dos"]))
    assert [p["name"] for p in sel["people"]] == ["Ana Uno"]


def test_line_unknown_id_fails():
    with pytest.raises(ValueError, match="crops"):
        _select({"id": "crops"})


def test_line_html_omits_empty_sections_and_escapes():
    sel = _select(_line(papers=["10.1/a"], projects=["katulu"], people=["Ana Uno"]),
                  pubs=[_pub("10.1/a", 2021, title="*Nicotiana* & co",
                             preprint=True)])
    html = research_line_html(sel)
    assert html.startswith("```{=html}")
    assert ">Tools<" not in html
    assert "<em>Nicotiana</em> &amp; co" in html
    assert 'href="https://doi.org/10.1/a"' in html
    assert 'href="/projects.html#katulu"' in html
    assert "pub-preprint" in html
    assert "Ana Uno" in html and "PhD student" in html


def test_line_html_empty_line_is_empty():
    assert research_line_html(_select(_line())) == ""


def test_committed_research_lines_resolve():
    root = Path(__file__).resolve().parent.parent / "data"
    lines = load_yaml(root / "research_lines.yml")
    assert {line["id"] for line in lines} == set(LINE_IDS)
    for line in lines:
        select_line(line, load_yaml(root / "publications.yml"),
                    select_software(load_yaml(root / "software.yml")),
                    load_yaml(root / "projects.yml"),
                    load_yaml(root / "people.yml"), date.today())


def test_line_html_does_not_double_escape_stored_entities():
    sel = _select(_line(papers=["10.1/a"]),
                  pubs=[_pub("10.1/a", 2022, journal="Trends in Ecology &amp; Evolution")])
    html = research_line_html(sel)
    assert "Trends in Ecology &amp; Evolution" in html
    assert "&amp;amp;" not in html


def test_software_logo_must_exist():
    tool = {"name": "Nologo", "description": "d", "repo": "https://x/n",
            "kind": "lab", "public": True, "logo": "assets/tools/no_such.svg"}
    with pytest.raises(ValueError, match="Nologo.*no_such.svg"):
        select_software([tool])


def test_line_html_shows_tool_logo():
    tool = {**TOOL, "logo": "assets/tools/gaqet2.svg"}
    sel = select_line(_line(tools=["GAQET2"]), [], [tool], [PROJECT], [], TODAY)
    html = research_line_html(sel)
    assert re.search(r'<img class="tool-logo" src="/assets/tools/gaqet2\.svg" alt=""', html)
