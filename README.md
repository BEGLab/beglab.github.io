<img src="assets/logos/lab_badge.png" width="120"/>

# bombarelylab.com

Source of the Bombarely Lab website (IBMCP, CSIC-UPV, Valencia), built with
[Quarto](https://quarto.org) and published on GitHub Pages at
<https://bombarelylab.com>.

Public content only: published papers, released tools, awarded projects, and
people who have given consent to be listed.

## Local setup

```bash
conda env create -f envs/website.yaml          # once
. scripts/qenv.sh                               # puts quarto on PATH
quarto preview                                  # live preview in the browser
pytest                                          # render the site and check it
```

**macOS 12 (Monterey) and older:** conda-forge `dart-sass` ≥ 1.105 needs
macOS 14, so Quarto cannot compile the theme. Install the upstream standalone
dart-sass 1.87.0 (the version Quarto 1.8 bundles) into the env once:

```bash
OPT=~/anaconda3/envs/bombarelylab-website/opt; mkdir -p $OPT
curl -sL https://github.com/sass/dart-sass/releases/download/1.87.0/dart-sass-1.87.0-macos-arm64.tar.gz | tar -xz -C $OPT
```

`scripts/qenv.sh` picks it up automatically (`QUARTO_DART_SASS`).

## Layout

| Path | Content |
|---|---|
| `_quarto.yml` | site config: navbar, footer (IBMCP+SO, CSIC, UPV) |
| `styles.scss` | theme: lab palette (#773E9C, #3B1F4F) + IBMCP colours |
| `assets/logos/` | lab badge/flower; institutional logos (corporate identity files) |
| `tests/` | pytest checks on the rendered `_site/` |
| `scripts/qenv.sh` | activates Quarto from the conda env |

## Licence

Site content © Bombarely Lab; teaching material CC BY 4.0 unless stated.

## Updating the publication list

```bash
. scripts/qenv.sh
python scripts/update_publications.py --output publications_run
# review publications_run/results/mod02_excluded_publications_run.tsv
# and the YAML, then:
cp publications_run/results/mod01_publications_publications_run.yml data/publications.yml
```

The script reads the PI's ORCID works from OpenAlex, checks every DOI in
Crossref, and keeps journal articles, reviews, book chapters and preprints
without a journal version. Rerunning resumes from `publications_run/workdir/`
(use `--force` to fetch everything again).

## Teaching material

`data/courses.yml` and `data/workshops.yml` feed the Teaching page. The 2020
slides were migrated from the old WordPress site with
`python scripts/fetch_wp_teaching.py` (list in `teaching/files/urls.txt`,
checksums in `teaching/files/MANIFEST.tsv`). Material is CC BY 4.0.

**AI, Claude & Science** (`teaching/ai-claude-science.qmd`): syllabus, editions
and Claudia's kit (`teaching/files/ai-claude-science/kit/`, copied from
`docs/teaching/claude_course/session2/Claudia_kit/`; all fictional). Add each
session's slides (current PDFs, EN + ES) and handout only **after** the
session is taught: the check-ins have pre/post tasks that the slides answer.
Check-in pages and anything from `Edition*/` (participants) never go here.
Files under `teaching/files/` are copied as they are, not rendered.

## Share cards

Every page carries Open Graph and Twitter tags, so a link posted on Bluesky,
LinkedIn or Mastodon shows a 1200×630 card. The site-wide card is set in
`_metadata.yml`; each news post sets its own with `image:` and `image-alt:`
in its front matter. After adding or retitling a news post, draw its card
and commit the PNG (rendering the site does not need Pillow):

```bash
python3 scripts/make_cards.py          # only posts newer than their card
python3 scripts/make_cards.py --force  # redraw all
```

A post's first category sets the label on the card (`papers` → Paper,
`jobs` → Job, inverted white card, `software`, `genomes`, `people`,
`events`, `courses`; none → News). The tests fail if a page has no card,
or a card is not 1200×630 or weighs 1 MB or more.

## Publishing (GitHub Pages)

Every push to `main` runs `.github/workflows/publish.yml`: install Quarto
1.8.27 and the Python packages, run the tests (which render and check the
site), render, and deploy `_site/` to GitHub Pages.

One-time setup:

1. In the GitHub organisation `BEGLab`, create a public repository named
   **`beglab.github.io`** (the organisation site). It serves from the root,
   so the site's root paths (`/assets/...`: fonts, logos, share cards) work
   at `https://beglab.github.io/` exactly as on the final domain.
2. Push `main`. In the repository: Settings → Pages → Source: **GitHub
   Actions**. Wait for the first run, then check `https://beglab.github.io/`.
3. Organisation Settings → Pages → **Verify** `bombarelylab.com` (adds a TXT
   record at the DNS provider); this stops anyone else claiming the domain.
4. Repository Settings → Pages → Custom domain: `bombarelylab.com` (the
   `CNAME` file in the site says the same).
5. DNS at WordPress.com (Domains → bombarelylab.com → DNS records):
   four `A` records for `@`: 185.199.108.153, 185.199.109.153,
   185.199.110.153, 185.199.111.153; `CNAME` `www` → `beglab.github.io`.
   Leave MX (email) records untouched.
   Rollback: "Restore default A records".
6. After DNS propagates (minutes to hours), tick **Enforce HTTPS**, then:
   `curl -sI https://bombarelylab.com` → `200` and `server: GitHub.com`.

Before the switch, make sure the 2020 teaching files are in
`teaching/files/` (they live on WordPress.com and vanish with the old site).

## Public repository: what may be committed

The repository is public, so everything committed is published, hidden or
not. Commit only content that may be public:

- People: only after they have agreed to be listed (`consent:` date in
  `data/people.yml`). Never add someone "hidden until they consent"; a test
  fails on any entry without a valid past consent date.
- Projects: only awarded ones (`status: active` or `finished`); never a
  proposal or position under evaluation, not even as hidden text.
- No confidential projects, unpublished results or internal notes.
