# P11: documentation and portfolio content

Status: **VERIFIED**. Prepared for the project supervisor on 2026-12-01.

## Status

| Item | Status | Evidence |
|---|---|---|
| README: what it is, how it works, quickstart, security, results, limitations, data licences | VERIFIED | README.md |
| Architecture page with Mermaid diagrams | VERIFIED | docs/architecture.md |
| Summary (at most 150 words) | VERIFIED: 133 words | docs/portfolio/summary.md |
| Upwork entry (title at most 70 characters, role, description at most 600 characters including the prototype line, exactly 5 skills, repository link) | VERIFIED, except the repository link, which is pending G2 | docs/portfolio/upwork-entry.md |
| Case study | VERIFIED | docs/portfolio/case-study.md |
| 4 screenshots, demo corpus only, with captions and attributions | VERIFIED | docs/portfolio/screenshots/ |
| Every number checked by a script against the result files | VERIFIED | scripts/check_numbers.py, docs/progress/logs/check-numbers.txt (NUMBERS_CHECK=PASS) |

## How numbers are checked

`bash scripts/tasks.sh check-numbers` checks every number in README.md, docs/architecture.md and
docs/portfolio/. A number passes in one of these ways:

1. **It is computed from a result file.** The checker reads the value from a result file, formats
   it, and the text must match. Examples are 24.2% and 31.8% from
   test_squad_selective.json, and 0.8143 from test_ragtruth_verifiers.json.
2. **It appears in a traced text.** The traced texts are:
   - the generated results tables, which are first confirmed to be exactly what the generator
     writes;
   - the committed result logs;
   - docs/models.md and docs/datasets.md.
3. **It is structural, with a stated reason.** Examples are model versions, target levels and
   the UI port. Small integers that are not percentages are also treated as structural.

I tested the checker by planting a wrong number (29.8% instead of 31.8%) in the summary. The
checker failed, and it passed again once the summary was restored.

## Changes made while writing

- **Rounding in the UI.** The settings page showed one calibration error as 40.3%, against 40.2%
  in the tables: the source value is 0.4025, and JavaScript and Python round it differently. The
  backend now sends preformatted strings with the tables' rounding, so the UI no longer rounds
  numbers itself.
- **The admin evaluation page** showed raw Markdown, with sentences broken across lines. Its JSON
  copy now has whole paragraphs with no Markdown syntax.
- **Compose and `.env`.** Compose commands now read the root `.env`. Before this, the containers
  and the database connection URLs could have used different passwords.
- **The e2e test** now deletes the document it uploads, so the demo workspace keeps only the demo
  corpus.

## Deviations

- The repository link in the Upwork entry is a marked placeholder until the owner gives the URL
  at G2.

## Next phase

P12:
- the pre-push audit;
- the fresh-clone check that follows the README;
- the local CI mirror;
- the v1.0.0 tag, CHANGELOG and final report;
- then STOP at G2.
