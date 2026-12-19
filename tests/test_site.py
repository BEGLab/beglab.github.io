"""Site-wide checks: render, branding, footer, privacy."""
import html
import re

from conftest import ROOT, content_pages, html_of, render_with_data

TRACKERS = ("google-analytics", "gtag(", "plausible")


def _footer(html: str) -> str:
    m = re.search(r"<footer.*?</footer>", html, re.S)
    assert m, "no <footer> element"
    return m.group(0)


def test_render_ok(site_dir):
    assert (site_dir / "index.html").exists()


def test_footer_logos_every_page(site_dir):
    pages = content_pages(site_dir)
    assert pages
    for page in pages:
        footer = _footer(page.read_text(encoding="utf-8"))
        idx = [footer.find(n) for n in ("ibmcp_so.png", "csic.png", "upv.png")]
        assert all(i >= 0 for i in idx), f"{page.name}: missing logo {idx}"
        assert idx == sorted(idx), f"{page.name}: logo order {idx}"


def test_navbar_badge_and_favicon(site_dir):
    html = html_of("index.html")
    nav = re.search(r"<nav.*?</nav>", html, re.S).group(0)
    assert re.search(r"<img[^>]+lab_badge\.png", nav)
    icons = [t for t in re.findall(r"<link[^>]+>", html) if 'rel="icon"' in t]
    assert any("lab_badge.png" in t for t in icons), icons


def test_no_tracking(site_dir):
    for page in site_dir.rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        for t in TRACKERS:
            assert t not in html, f"{page.name} contains {t}"


RESEARCH_SLUGS = ("annotation", "genome-evolution", "biodiversity-tools",
                  "domestication", "genome-lyceum")
BRIDGE_SLUG = "genome-lyceum"     # full-width card below both groups
RESEARCH_TITLES = {   # PI, 2026-12-17: card heading / page title
    "annotation": ("AI-based genome annotation", "fast, accurate and benchmarked"),
    "biodiversity-tools": ("Tools for biodiversity genomics", "from data to knowledge"),
    "genome-evolution": ("Genome evolution",
                         "how changing genetic information drives species diversification"),
    "domestication": ("Plant domestication",
                      "do transposable elements drive the domestication syndrome?"),
    "genome-lyceum": ("Genome lyceum", "where genomes are shared, studied and taught"),
}
RENAMED = {"biodiversity-genomics": "biodiversity-tools",
           "repeatable-evolution": "domestication",
           "crops-and-trees": "genome-lyceum"}


GROUPS = ("Development and benchmarking of new tools",
          "Answering biological questions about genome evolution")


def test_home_has_lead_and_join(site_dir):
    html = html_of("index.html")
    assert "lab_flower.jpeg" not in html          # PI 2026-12-11: no logo on home
    assert re.search(r'href="[^"]*join\.html"', html)


def test_research_grouped_with_icons(site_dir):
    for page in ("index.html", "research/index.html"):
        html = html_of(page)
        for g in GROUPS:
            assert g in html, f"{page}: missing group {g!r}"
        for slug in RESEARCH_SLUGS:
            m = re.search(rf'<i class="bi bi-[\w-]+"[^>]*></i>[^<]*<a[^>]+{slug}\.html', html)
            assert m, f"{page}: no icon before link to {slug}"


def test_research_pages(site_dir):
    index = html_of("research/index.html")
    for slug in RESEARCH_SLUGS:
        assert (site_dir / "research" / f"{slug}.html").exists(), slug
        assert f"{slug}.html" in index, f"{slug} not linked from research/"


def test_contact_has_address(site_dir):
    html = html_of("contact.html")
    assert "Ingeniero Fausto Elio" in html
    assert "46022 Valencia" in html


def test_groups_in_two_columns_of_cards(site_dir):
    for page in ("index.html", "research/index.html"):
        html = html_of(page)
        cols = re.findall(r'<(?:div|section)[^>]*class="[^"]*g-col-12 g-col-lg-6 research-group"[^>]*>(.*?)<!--/group-->',
                          html, re.S)
        assert len(cols) == 2, page
        for col, group in zip(cols, GROUPS):
            assert group in col, f"{page}: {group!r} not in its column"
        n_cards = sum(len(re.findall(r'class="[^"]*\bcard\b', c)) for c in cols)
        assert n_cards == len(RESEARCH_SLUGS) - 1, f"{page}: {n_cards} cards"
        bridge = re.search(r'class="[^"]*research-bridge[^"]*".*?<!--/bridge-->', html, re.S)
        assert bridge, f"{page}: no bridge card"
        assert "Connecting both" in bridge.group(0)
        assert f"{BRIDGE_SLUG}.html" in bridge.group(0)
        assert html.index("<!--/group-->") < bridge.start(), "bridge after groups"


PEOPLE_FIXTURE = """\
- name: Consented Person
  role: Postdoctoral Researcher
  description: Builds annotation pipelines.
  photo: assets/logos/lab_badge.png
  consent: 2026-12-01
- name: Former Person
  role: PhD student
  site: VT
  joined: '2019'
  left: '2022'
  now: Researcher at Somewhere
  photo: assets/logos/lab_badge.png
  profiles:
    orcid: 0000-0000-0000-0001
    scholar: https://scholar.google.com/citations?user=FORMER
    linkedin: https://www.linkedin.com/in/former-person
    github: https://github.com/formerperson
  consent: 2026-12-01
- name: Hidden Person
  role: PhD student
- name: Mentored Person
  role: Master's student
  section: mentoring
  site: UNIMI
  joined: '2019'
  left: '2021'
  consent: 2026-12-01
- name: Visiting Person
  role: Postdoctoral Researcher
  section: visiting
  site: IBMCP
  joined: '2023-09'
  left: '2023-09'
  consent: 2026-12-01
"""


def test_people_page_lists_only_consented(tmp_path):
    site = render_with_data(tmp_path, {"data/people.yml": PEOPLE_FIXTURE})
    html = (site / "people.html").read_text(encoding="utf-8")
    assert re.search(r'<h3 class="person-name[^"]*"[^>]*>\s*Consented Person\s*</h3>', html)
    assert "&lt;h3" not in html, "card markup escaped (rendered as code)"
    assert "Hidden Person" not in html
    assert not list(site.rglob("people.yml")), "raw people data published"
    assert "Builds annotation pipelines." in html
    assert "Former members" in html
    former = html[html.index("Former members"):]
    assert "Former Person" in former and "2019 – 2022" in former
    assert "Researcher at Somewhere" in former
    for url in ("https://orcid.org/0000-0000-0000-0001",
                "https://scholar.google.com/citations?user=FORMER",
                "https://www.linkedin.com/in/former-person",
                "https://github.com/formerperson"):
        assert f'href="{url}"' in former, url
    current = html[:html.index("Former members")]
    assert re.search(r'<img[^>]*lab_badge\.png[^>]*class="person-photo"', current)
    assert "person-photo" not in former, "no picture or initials for former members"
    heads = [h.strip() for h in re.findall(r'<h2 class="people-section[^"]*"[^>]*>([^<]+)', html)]
    assert heads == ["Current members", "Former members", "Mentoring", "Former visiting scholars"], heads
    subs = [h.strip() for h in re.findall(r'<h3 class="people-site[^"]*"[^>]*>([^<]+)', html)]
    assert subs == ["Virginia Tech (VT)", "University of Milan (UNIMI)", "IBMCP (CSIC-UPV)"], subs
    for n in ("Former Person", "Mentored Person", "Visiting Person"):
        card = re.search(rf'<div class="([^"]*)"[^>]*>(?:(?!<div class="g-col).)*?{n}', html, re.S)
        assert "person-compact" in card.group(1), n
    assert "Postdoctoral Researcher" in current, "position tag on cards"


JOIN_SECTIONS = ("Postdoctoral researchers", "PhD students",
                 "Undergraduate and master's students")


def test_join_page(site_dir):
    html = html_of("join.html")
    assert re.search(r'href="[^"]*contact\.html"', html)
    for sec in JOIN_SECTIONS:
        pattern = re.escape(sec).replace("'", "['’]")   # smart quotes
        assert re.search(rf"<h2[^>]*>\s*{pattern}", html), sec
    for url in ("marie-sklodowska-curie-actions.ec.europa.eu",
                "aei.gob.es", "gva.es"):
        assert url in html, url


def test_no_unapproved_positions_in_source(site_dir):
    # The repository is public: a position or proposal still under
    # evaluation must not be in the source, hidden or not.
    src = (ROOT / "join.qmd").read_text(encoding="utf-8")
    for text in ("content-hidden", "TO BE ADDED", "<!--"):
        assert text not in src, text
    assert "TO BE ADDED" not in html_of("join.html")


def test_join_excludes_calls_needing_director_approval(site_dir):
    # PI 2026-12-11: these need the institute director's approval.
    html = html_of("join.html")
    for gone in ("Ramón y Cajal", "APOSTD", "la Caixa", "INPhINIT",
                 "Junior Leader", "FPI", "Doctoral Networks"):
        assert gone not in html, gone


# --- Task 4: projects --------------------------------------------------------

PROJECTS_FIXTURE = """\
- id: fixaei
  acronym: FIXAEI
  title: A fixture AEI project
  funder: Agencia Estatal de Investigación
  funder_type: AEI
  call: Proyectos de Generación de Conocimiento 2022
  reference: PID0000-000000XX-I00
  start: 2023-09-01
  end: 2027-02-28
  role: PI
  summary: Fixture summary text.
  status: active
  publicity:
    logo: assets/logos/funders/miciu_aei.png
    sentence: Fixture publicity sentence for AEI.
- id: fixold
  title: A finished fixture project
  funder: Some Foundation
  funder_type: other
  call: Old call
  reference: OLD-1
  start: 2019-01-01
  end: 2021-12-31
  role: Partner
  summary: Old fixture summary.
  status: finished
"""


def test_projects_page_publicity(tmp_path):
    site = render_with_data(tmp_path, {"data/projects.yml": PROJECTS_FIXTURE})
    html = (site / "projects.html").read_text(encoding="utf-8")
    assert "&lt;h3" not in html, "card markup escaped (rendered as code)"
    assert 'id="fixaei"' in html, "anchor for links from People"
    assert "Fixture publicity sentence for AEI." in html
    assert "miciu_aei.png" in html
    assert "PID0000-000000XX-I00" in html
    cur, past = html.index("Current projects"), html.index("Past projects")
    assert cur < html.index("A fixture AEI project") < past
    assert past < html.index("A finished fixture project")
    assert not list(site.rglob("projects*.yml")), "raw project data published"


# --- Task 5: software, news, data --------------------------------------------

SOFTWARE_FIXTURE = """\
- name: LabTool
  description: A lab tool.
  repo: https://github.com/example/LabTool
  kind: lab
  public: true
- name: JointTool
  authors: [Ana Author, Bea Builder]
  description: A community tool.
  repo: https://github.com/example/JointTool
  kind: community
  partners: [Partner Lab]
  public: true
- name: HiddenTool
  description: Not released.
  repo: https://github.com/example/HiddenTool
  kind: lab
  public: false
"""


def test_software_page_marks_joint_tools(tmp_path):
    site = render_with_data(tmp_path, {"data/software.yml": SOFTWARE_FIXTURE})
    html = (site / "software.html").read_text(encoding="utf-8")
    assert "&lt;h3" not in html, "card markup escaped (rendered as code)"
    assert 'href="https://github.com/example/LabTool"' in html
    assert "with Partner Lab" in html
    assert "Ana Author, Bea Builder" in html
    assert "HiddenTool" not in html


def test_news_feed(site_dir):
    feed = site_dir / "news" / "index.xml"
    assert feed.exists()
    items = sorted((site_dir.parent / "news").glob("20*.qmd"))
    assert items, "no news items"
    newest = items[-1].read_text(encoding="utf-8")
    title = re.search(r'^title:\s*"?(.*?)"?\s*$', newest, re.M).group(1)
    assert title in feed.read_text(encoding="utf-8")


def test_data_page_lists_public_genomes(tmp_path):
    fixture = ("- species: Publica plantus\n  description: Public genome.\n"
               "  link: https://example.org/pp\n  public: true\n"
               "- species: Secreta plantus\n  description: Hidden.\n"
               "  link: https://example.org/sp\n  public: false\n")
    site = render_with_data(tmp_path, {"data/genomes.yml": fixture})
    html = (site / "data.html").read_text(encoding="utf-8")
    assert "Publica plantus" in html and "Secreta plantus" not in html
    assert 'href="https://example.org/pp"' in html


# --- Task 6: publications ----------------------------------------------------

PUBLICATIONS_FIXTURE = """\
- year: 2026
  title: A *Castanea* paper
  authors: Postigo-Luque, R. and Bombarely, A.
  journal: Frontiers in Bioinformatics
  volume: '6'
  pages: '1993406'
  doi: 10.3389/fbinf.2026.1993406
- year: 2024
  title: An older paper
  authors: Bombarely, A.
  journal: Plant Reviews
  volume: ''
  pages: ''
  doi: 10.1000/old
- year: 2024
  title: A preprint not yet reviewed
  authors: Bombarely, A.
  journal: bioRxiv
  volume: ''
  pages: ''
  doi: 10.1101/pre
  preprint: true
"""


def test_publications_have_doi_links(tmp_path):
    site = render_with_data(tmp_path,
                            {"data/publications.yml": PUBLICATIONS_FIXTURE})
    html = (site / "publications.html").read_text(encoding="utf-8")
    assert "&lt;" not in html.split("<main", 1)[1], "markup escaped"
    assert 'href="https://doi.org/10.3389/fbinf.2026.1993406"' in html
    assert 'href="https://doi.org/10.1000/old"' in html
    assert re.search(r"<h2[^>]*>\s*2026", html) and re.search(r"<h2[^>]*>\s*2024", html)
    assert html.index("2026") < html.index("An older paper")
    assert "<em>Castanea</em>" in html
    assert "<strong>Bombarely, A.</strong>" in html, "group author in bold"
    assert not list(site.rglob("publications*.yml")), "raw data published"
    listing = html[html.index('id="listing-publications"'):]
    badges = re.findall(r'<span class="pub-preprint[^"]*">Preprint</span>', listing)
    assert len(badges) == 1, badges
    entry = listing[listing.index('class="pub-preprint'):]
    assert entry.index("A preprint not yet reviewed") < entry.index("</p>")
    assert "not yet been peer reviewed" in html, "legend for the mark"


# --- About us (lab history) ------------------------------------------------------

def test_about_page_history_in_order_with_flags(site_dir):
    html = html_of("about.html")
    stages = ["Virginia Tech", "University of Milan", "IBMCP"]
    years = ["2014", "2019", "2021"]
    pos = [html.index(y) for y in years]
    assert pos == sorted(pos), "stages in chronological order"
    for s in stages:
        assert s in html, s
    assert "2018" not in html, "Milan started in January 2019"
    assert "Associate Professor" in html and "Botany" in html
    for doi in ("10.1002/tpg2.20010", "10.3390/plants10112514", "10.3390/plants10112374",
                "10.1079/9781789247350.0005", "10.1186/s12870-021-02858-1"):
        assert f'href="https://doi.org/{doi}"' in html, doi
    main = html.split("<main", 1)[1]
    students = [("2014", ["Tomas Hasing", "Haidong Yan"]),
                ("2019", ["James Friel"]),
                ("2021", ["Victor García-Carpintero Burgos", "Alberto Sánchez Soto"])]
    bounds = [main.index(y + " ·") for y, _ in students] + [len(main)]
    for i, (year, names) in enumerate(students):
        stage = main[bounds[i]:bounds[i + 1]]
        for n in names:
            assert n in stage, (year, n)
    flags = re.findall(r'<img[^>]*src="[^"]*assets/flags/(us|it|es)\.svg"[^>]*>', html)
    assert flags == ["us", "it", "es"], flags
    for code in ("us", "it", "es"):
        assert (site_dir / "assets" / "flags" / f"{code}.svg").exists(), code
    assert not (site_dir / "history.html").exists(), "old page left behind"


def test_about_in_navbar_and_linked(site_dir):
    assert re.search(r'href="[^"]*about\.html"', _nav(html_of("index.html")))
    for page in ("index.html", "people.html"):
        assert re.search(r'href="[^"]*about\.html"[^>]*>[^<]*history', html_of(page)), page


# --- PhD students: bolded, on People, linked from About us ---------------------

STUDENT_ORCIDS = {"Haidong Yan": "0000-0002-9903-2672",
                  "James Friel": "0000-0002-1683-9527",
                  "Victor García-Carpintero Burgos": "0000-0001-9353-9846",
                  "Alberto Sánchez Soto": "0009-0001-4039-9453",
                  "Tomas Hasing": "0000-0003-4747-6834"}


def test_students_bold_in_publications(site_dir):
    html = html_of("publications.html")
    for n in ("Hasing, T.", "Yan, H.", "Friel, J.", "Garcia-Carpintero, V.",
              "Garcia-Carpintero Burgos, V."):
        assert f"<strong>{n}</strong>" in html, n


def test_students_on_people_and_about_with_orcid(site_dir):
    people, about = html_of("people.html"), html_of("about.html")
    for n in ("Tomas Hasing", "Haidong Yan", "James Friel",
              "Victor García-Carpintero Burgos", "Alberto Sánchez Soto"):
        assert n in people, n
    for n, oid in STUDENT_ORCIDS.items():
        assert f'href="https://orcid.org/{oid}"' in people, n
        assert re.search(rf'<a href="https://orcid.org/{oid}"[^>]*>{n}</a>', about), n


def test_people_current_then_former_members(site_dir):
    html = html_of("people.html")
    m = re.search(r'<h2 class="people-section[^"]*"[^>]*>\s*Former members', html)
    assert m, "Former members section"
    current, former = html[:m.start()], html[m.start():]
    for n in ("Victor García-Carpintero Burgos", "Alberto Sánchez Soto"):
        assert n in current and n not in former, n
    for n in ("Tomas Hasing", "Haidong Yan", "James Friel"):
        assert n in former and n not in current, n


def test_student_cards_dates_and_projects_from_cv(site_dir):
    html = html_of("people.html")
    cards = {m.group(1): m.group(0) for m in re.finditer(
        r'<h3 class="person-name[^"]*"[^>]*>\s*([^<]+?)\s*</h3>.*?(?=<h3 class="person-name|$)', html, re.S)}
    expected = {"Tomas Hasing": ("2015 – 2019", "Sinningia"),
                "Haidong Yan": ("2017 – 2020", "repetitive element"),
                "James Friel": ("2019 – 2023", "Asimina"),
                "Victor García-Carpintero Burgos": ("Since 2024", "k-mer"),
                "Alberto Sánchez Soto": ("Since 2024", "artificial intelligence")}
    for name, (period, topic) in expected.items():
        assert period in cards[name] and topic in cards[name], name
    assert "olive" not in cards["James Friel"]


def test_cosupervised_and_msc_students_listed(site_dir):
    html = html_of("people.html")
    sec = {h: html.index(h) for h in ("Current members", "Former members", "Mentoring")}
    current = html[sec["Current members"]:sec["Former members"]]
    former = html[sec["Former members"]:sec["Mentoring"]]
    mentoring = html[sec["Mentoring"]:]
    assert "Victor García-Carpintero Burgos" in current and "Alberto Sánchez Soto" in current
    for n in ("Tomas Hasing", "Haidong Yan", "James Friel"):
        assert n in former, n
    for n in ("Martin Moret Sánchez", "Maximiliano Esteban Díaz León", "Yujie Zhu",
              "Carlos Sauco Carballo", "Azam Soltani", "Venkataramana Kopalli",
              "Lorenzo Camerini", "Larissa De Paola", "Mario Fenech-Torres"):
        assert n in mentoring and n not in current + former, n
    assert "<strong>Moret, M.</strong>" in html_of("publications.html")


def test_team_originals_never_published(site_dir):
    people = html_of("people.html")
    assert re.search(r'<img src="[^"]*assets/people/aureliano_bombarely\.jpg"[^>]*class="person-photo"', people)
    assert not (site_dir / "assets" / "team").exists(), "original photos published"
    assert (site_dir / "assets" / "people" / "aureliano_bombarely.jpg").exists()


def _names_by_heading(html):
    out, key = {}, None
    for m in re.finditer(r'class="people-(?:section|site)[^>]*>\s*([^<]+)|class="person-name[^>]*>\s*([^<]+?)\s*<', html):
        if m.group(1):
            key = m.group(1).strip() if "people-site" not in m.group(0) else f"{key.split(' / ')[0]} / {m.group(1).strip()}"
            out.setdefault(key, [])
        else:
            out[key].append(m.group(2))
    return out


def test_people_sections_full_page(site_dir):
    html = html_of("people.html")
    by = _names_by_heading(html[html.index("<main"):])
    assert by["Current members"] == ["Aureliano Bombarely", "Carolina Cozzi", "Alberto Sánchez Soto",
                                     "Victor García-Carpintero Burgos", "Iñigo De Martin Agirre",
                                     "Cristina Selma", "Iñaki Molla Valls", "Pablo López Aparicio"]
    unimi = [n.replace("’", "'") for n in by["Former members / University of Milan (UNIMI)"]]
    assert unimi == ["Lucio D'Andrea", "Noé Fernández-Pozo", "James Friel"]
    assert list(by)[1] == "Current visiting scholars"
    assert by["Current visiting scholars"] == ["Xiaqing Yu", "Davide Visintainer", "Marco Gobbetto"]
    assert 'href="https://orcid.org/0000-0003-4681-4643"' in html
    assert 'href="https://scholar.google.com/citations?user=72GSV2wAAAAJ"' in html
    assert list(by)[-1].startswith("Former visiting scholars")
    assert sum(len(v) for k, v in by.items() if k.startswith("Former visiting")) == 25
    for n in ("Clara Bravo Jiménez", "Giovanna Giudicelli", "Alicia Talavera Juez",
              "Pietro Gramazio", "Aboozar Soorni", "Luisa Martínez Martínez",
              "Jordi Nonell Remedios", "Geung-Joo Lee", "Fabian Jetzinger",
              "Sebastián Guzmán Rodríguez", "Rafael Postigo-Luque",
              "Maria Alice Machado dos Santos Couto", "Irma Milanese",
              "Paulo Aecyo Francisco da Silva"):
        assert any(n in v for k, v in by.items() if k.startswith("Former visiting")), n
    assert sum(v.count("James Friel") for v in by.values()) == 1
    for oid in ("0000-0003-4672-1244", "0009-0008-3142-8970", "0000-0002-6489-5566", "0009-0005-6962-9936"):
        assert f'href="https://orcid.org/{oid}"' in html, oid
    assert 'href="https://www.linkedin.com/in/aureliano-bombarely-gomez-90209a40/"' in html


def test_all_listed_people_bold_in_publications(site_dir):
    html = html_of("publications.html")
    for n in ("Turchetto, C.", "Fernandez-Pozo, N.", "de Martín-Agirre, I.", "D’Andrea, L.",
              "Soares, L.S.", "Backer, R.", "Manrique, S.", "Campos-Dominguez, L."):
        assert f"<strong>{n}</strong>" in html, n


# --- Teaching (Task 7) ------------------------------------------------------------

import csv as _csv


def test_teaching_courses_separate_from_workshops(site_dir):
    html = html_of("teaching/index.html")
    main = html[html.index("<main"):]
    c, w = main.index(">University courses"), main.index(">Workshops")
    courses, workshops = main[c:w], main[w:]
    for s in ("IBMCP", "University of Milan", "Virginia Tech"):
        assert s in courses, s
    for t in ("Plant Genomics", "Genomics and Transcriptomics", "Introduction to Applied Genomic Analysis"):
        assert t in courses, t
    for t in ("EMBO", "GENOP01", "AI, Claude &amp; Science", "AGCTually Annotating Genomes"):
        assert t in workshops and t not in courses, t
    assert re.search(r'href="[^"]*genomics-2020\.html"', courses)
    assert re.search(r'href="[^"]*i2ta-2020\.html"', workshops)
    assert re.search(r'<a class="nav-link[^"]*" href="[^"]*teaching/index\.html"', html_of("index.html"))


def test_teaching_files_all_present(site_dir):
    manifest = site_dir.parent / "teaching" / "files" / "MANIFEST.tsv"
    rows = list(_csv.DictReader(open(manifest, encoding="utf-8"), delimiter="\t"))
    assert len(rows) == 24, len(rows)
    assert [r["file"] for r in rows] == sorted(r["file"] for r in rows)
    pages = html_of("teaching/genomics-2020.html") + html_of("teaching/i2ta-2020.html")
    for r in rows:
        f = site_dir / "teaching" / "files" / r["file"]
        assert f.exists() and f.stat().st_size == int(r["bytes"]) > 0, r["file"]
        assert r["file"].split("/")[-1] in pages, r["file"]
    assert len(set(re.findall(r'href="https://youtu\.be/[^"]+"', html_of("teaching/i2ta-2020.html")))) == 18


def test_teaching_material_licence_and_no_coming_soon(site_dir):
    for page in ("teaching/genomics-2020.html", "teaching/i2ta-2020.html"):
        assert 'href="https://creativecommons.org/licenses/by/4.0/"' in html_of(page), page
    for page in site_dir.rglob("*.html"):
        assert "coming soon" not in page.read_text(encoding="utf-8").lower(), page.name


EXTERNAL = re.compile(
    r'<(?:script|img|iframe|source)[^>]+src="(?:https?:)?//'
    r'|<link[^>]+rel="(?:stylesheet|preload|preconnect|modulepreload)"[^>]+href="(?:https?:)?//'
    r'|<link[^>]+href="(?:https?:)?//[^"]+"[^>]+rel="(?:stylesheet|preload|preconnect|modulepreload)"'
    r'|<iframe')


def test_no_third_party_resources(site_dir):
    """Privacy: no visitor IP reaches another host (fonts, CDNs, embeds)."""
    for page in site_dir.rglob("*.html"):
        m = EXTERNAL.search(page.read_text(encoding="utf-8"))
        assert not m, f"{page.relative_to(site_dir)}: {m.group(0)[:120]}"
    for css in site_dir.rglob("*.css"):
        text = css.read_text(encoding="utf-8", errors="ignore")
        assert not re.search(r"@import\s+url\(\s*['\"]?(?:https?:)?//", text), css.name
        assert "fonts.googleapis" not in text and "fonts.gstatic" not in text, css.name


def test_fonts_self_hosted(site_dir):
    fonts = sorted(p.name for p in (site_dir / "assets" / "fonts").glob("*.woff2"))
    assert any(f.startswith("ibm-plex-sans-latin-400") for f in fonts), fonts
    assert (site_dir / "assets" / "fonts" / "OFL.txt").exists()


TOP_NAV = ["About", "Research", "Software", "Publications", "Teaching", "Join us"]
NAV_PAGES = ("about.html", "people.html", "research/index.html", "projects.html",
             "software.html", "publications.html", "news/index.html",
             "teaching/index.html", "join.html")


def _nav(html: str) -> str:
    return re.search(r"<nav.*?</nav>", html, re.S).group(0)


def test_navbar_six_items_join_button(site_dir):
    nav = _nav(html_of("index.html"))
    tops = re.findall(r'<a class="nav-link[^"]*"[^>]*>\s*(?:<i[^>]*></i>\s*)?'
                      r'<span class="menu-text">([^<]+)</span>', nav)
    assert tops == TOP_NAV, tops
    assert re.search(r'<a class="nav-link[^"]*"[^>]*href="[^"]*join\.html"', nav)
    right = re.search(r'<ul class="navbar-nav[^"]*ms-auto">.*?</ul>', nav, re.S).group(0)
    assert re.search(r'href="[^"]*join\.html"', right), "Join us sits on the right"
    for page in NAV_PAGES:
        assert re.search(rf'href="[^"]*{re.escape(page)}"', nav), page


def test_contact_in_every_footer(site_dir):
    for page in content_pages(site_dir):
        footer = _footer(page.read_text(encoding="utf-8"))
        assert re.search(r'href="[^"]*contact\.html"', footer), page.name


HERO_TRACKS = {"Sequence": "biodiversity-tools", "Genes": "annotation",
               "Transposons": "genome-evolution", "AI prediction": "annotation",
               "Homeologs": "genome-evolution"}


def test_home_hero_browser_tracks_link_research(site_dir):
    html = html_of("index.html")
    assert "How do genomes change, and how do we read them?" in html
    browser = re.search(r'<div class="genome-browser".*?<!-- /genome-browser -->', html, re.S)
    assert browser, "hero genome browser"
    for label, slug in HERO_TRACKS.items():
        assert re.search(rf'<a class="track" href="[^"]*research/{slug}\.html"[^>]*>\s*'
                         rf'<span class="track-label">{label}</span>', browser.group(0)), label


def test_home_lab_track_from_data(site_dir):
    import yaml
    html = html_of("index.html")
    pubs = yaml.safe_load((ROOT / "data" / "publications.yml").read_text(encoding="utf-8"))
    years = [p["year"] for p in pubs]
    assert html.count('class="cov-bar"') == max(years) - min(years) + 1
    assert f"{len(pubs)} papers, {min(years)}–{max(years)}" in html
    for n in ("Tomas Hasing", "Haidong Yan", "James Friel"):
        assert re.search(rf'class="read"[^>]*>{n}<', html), n
    for n in ("Victor García-Carpintero Burgos", "Alberto Sánchez Soto"):
        assert re.search(rf'class="read read-running"[^>]*>{n}<', html), n


def test_home_tools_band(site_dir):
    import yaml
    tools = [t for t in yaml.safe_load((ROOT / "data" / "software.yml").read_text(encoding="utf-8"))
             if t.get("public") is True]
    assert f"{len(tools)} open-source tools" in html_of("index.html")


def test_lovecraft_only_in_tool_names(site_dir):
    """PI 2026-12-13: the Mythos theme is for the genome annotation and
    analysis tools' names only; the site itself never mentions it."""
    for page in site_dir.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        m = re.search(r"Lovecraft|Mythos|Cthulhu|eldritch|tentacle", text, re.I)
        assert not m, f"{page.relative_to(site_dir)}: {m.group(0)}"


def test_cname_in_site(site_dir):
    assert (site_dir / "CNAME").read_text(encoding="utf-8").strip() == "bombarelylab.com"


def test_404_page(site_dir):
    html = html_of("404.html")
    assert "Page not found" in html
    assert re.search(r'href="/(index\.html)?"', html), "link back home (root-absolute)"
    assert "ibmcp_so.png" in _footer(html)


def test_publish_workflow():
    import yaml
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8"))
    on = wf.get("on") or wf.get(True)          # YAML 1.1 reads `on` as True
    assert on["push"]["branches"] == ["main"]
    assert wf["permissions"] == {"contents": "read", "pages": "write", "id-token": "write"}
    steps = [s.get("uses", "") + s.get("run", "") for job in wf["jobs"].values()
             for s in job.get("steps", [])]
    text = "\n".join(steps)
    for needle in ("quarto-dev/quarto-actions/setup@", "actions/upload-pages-artifact@",
                   "actions/deploy-pages@", "quarto render", "python -m pytest"):
        assert needle in text, needle
    assert all("@" in s for s in steps if s.startswith(("actions/", "quarto-dev/"))), "pin versions"


def test_about_students_follow_consent(tmp_path):
    """Withdrawing consent in people.yml removes a student from About us too."""
    text = (ROOT / "data" / "people.yml").read_text(encoding="utf-8")
    block = text[text.index("- name: Tomas Hasing"):text.index("- name: Haidong Yan")]
    assert "  consent: 2026-12-12\n" in block
    text = text.replace(block, block.replace("  consent: 2026-12-12\n", ""))
    site = render_with_data(tmp_path, {"data/people.yml": text})
    about = (site / "about.html").read_text(encoding="utf-8")
    assert "Tomas Hasing" not in about
    assert re.search(r'class="stage-students".*Haidong Yan', about, re.S)


CLAUDE_COURSE = "teaching/ai-claude-science.html"
CLAUDE_KIT = ("claudia_master_cv_en.md", "claudia_preferences_en.md", "offer_1.docx",
              "offer_2.docx", "offer_3.docx", "cv-tailor.zip", "meeting-minutes.zip",
              "meeting_notes_sample.md")


def test_claude_course_page_syllabus(site_dir):
    html = html_of(CLAUDE_COURSE)
    assert "AI, Claude &amp; Science" in html
    for h in ("Who it is for", "What you will learn", "What you need", "Sessions",
              "Claudia’s kit", "Editions"):
        assert h in html, h
    block = html[html.index('class="course-outcomes"'):]
    block = block[:block.index("</ul>")]
    assert block.count("<li>") == 8
    for s in ("Session 1", "Session 2", "Session 3", "Session 4", "Claudia Ciència"):
        assert s in html, s
    for d in ("21 December 2026", "12 January 2027", "25 January 2027", "2 February 2027"):
        assert d in html, d
    assert 'href="https://creativecommons.org/licenses/by/4.0/"' in html
    workshops = html_of("teaching/index.html")
    workshops = workshops[workshops.index(">Workshops"):]
    assert re.search(r'href="[^"]*ai-claude-science\.html"', workshops)


def test_claude_course_kit_downloads(site_dir):
    html = html_of(CLAUDE_COURSE)
    assert 'id="kit"' in html
    for name in CLAUDE_KIT:
        href = f"files/ai-claude-science/kit/{name}"
        assert f'href="{href}"' in html, name
        assert (site_dir / "teaching" / href).stat().st_size > 0, name
    for href in re.findall(r'href="(files/ai-claude-science/[^"]+)"', html):
        assert (site_dir / "teaching" / href).exists(), href


def test_claude_course_keeps_private_things_out(site_dir):
    html = html_of(CLAUDE_COURSE)
    for s in ("claude.ai/artifact", "drive.google.com", "Edition01_IBMCP", "@ibmcp", "PLANTED"):
        assert s not in html, s
    src = site_dir.parent / "teaching" / "files" / "ai-claude-science"
    assert not any(p.suffix in (".csv", ".json", ".txt") for p in src.rglob("*")), "no participant data"


def test_research_titles_on_cards_and_pages(site_dir):
    index = html_of("research/index.html")
    for slug, (title, subtitle) in RESEARCH_TITLES.items():
        assert title in index and subtitle.lower() in html.unescape(index).lower(), slug
        page = html_of(f"research/{slug}.html")
        assert f"{title}: {subtitle}" in html.unescape(page), slug


def test_renamed_research_urls_redirect(site_dir):
    for old, new in RENAMED.items():
        page = site_dir / "research" / f"{old}.html"
        assert page.exists(), old
        assert f"{new}.html" in page.read_text(encoding="utf-8"), old


def test_research_pages_have_story_sections(site_dir):
    for slug in RESEARCH_SLUGS:
        src = (ROOT / "research" / f"{slug}.qmd").read_text(encoding="utf-8")
        page = html_of(f"research/{slug}.html")
        assert "Why it matters" in page, slug
        assert 'id="listing-line-evidence"' in page, slug
        assert "## The story so far" in src, slug
        for heading in ("The story so far", "What&#8217;s next"):
            assert heading in page or heading.replace("&#8217;", "’") in page, (slug, heading)
        assert re.search(r'href="[^"]*join\.html"', page), slug


def test_research_doi_links_are_verified():
    import yaml
    pubs = yaml.safe_load((ROOT / "data" / "publications.yml").read_text(encoding="utf-8"))
    known = {str(p["doi"]).lower() for p in pubs if p.get("doi")}
    texts = [f.read_text(encoding="utf-8") for f in (ROOT / "research").glob("*.qmd")]
    texts.append((ROOT / "data" / "research_lines.yml").read_text(encoding="utf-8"))
    cited = set()
    for text in texts:
        cited |= {d.rstrip(".,;").lower()
                  for d in re.findall(r'doi\.org/(10\.[^\s)"\]>]+)', text)}
    lines = yaml.safe_load((ROOT / "data" / "research_lines.yml").read_text(encoding="utf-8"))
    cited |= {str(d).lower() for line in lines for d in (line.get("papers") or [])}
    assert cited <= known, sorted(cited - known)


RESEARCH_FIGURES = {"annotation": "annotation_gaqet2.jpg",
                    "biodiversity-tools": "biodiversity_yithcompasm.jpg",
                    "genome-evolution": "genome_evolution_suaveolentes.jpg",
                    "domestication": "domestication_sinningia.jpg"}


def test_research_figures_present_with_alt_text(site_dir):
    for slug, fig in RESEARCH_FIGURES.items():
        page = html_of(f"research/{slug}.html")
        m = re.search(rf'<img[^>]+src="[^"]*assets/research/{re.escape(fig)}"[^>]*>', page)
        assert m, f"{slug}: figure {fig} missing"
        assert re.search(r'alt="[^"]{20,}"', m.group(0)), f"{slug}: alt text"
        assert (site_dir / "assets" / "research" / fig).exists(), fig


def test_software_page_shows_tool_logos(site_dir):
    import yaml
    tools = yaml.safe_load((ROOT / "data" / "software.yml").read_text(encoding="utf-8"))
    page = html_of("software.html")
    with_logo = [t for t in tools if t.get("public") and t.get("logo")]
    assert len(with_logo) >= 10
    for t in with_logo:
        assert re.search(rf'<img[^>]+src="[^"]*{re.escape(t["logo"])}"[^>]*alt="{re.escape(t["name"])} logo"', page), t["name"]
        assert (site_dir / t["logo"]).exists(), t["logo"]


def test_research_cards_same_size():
    """PI 2026-12-17: the four line cards have the same size — each column
    is a flex column whose cards share its height equally."""
    scss = (ROOT / "styles.scss").read_text(encoding="utf-8")
    m = re.search(r"\.research-group\s*\{[^}]*display:\s*flex;[^}]*flex-direction:\s*column", scss)
    assert m, "research-group must be a flex column"
    assert re.search(r"\.research-group \.card\s*\{[^}]*flex:\s*1 1 0", scss)
