# ADR-0015: Demo corpus: The Twelve-Factor App instead of a Kubernetes documentation subset

Status: Accepted (2026-12-01). Deviation from docs/datasets.md (D3, chosen in P1).

## Context

P1 chose a fixed subset of the Kubernetes documentation (CC BY 4.0) as the demo corpus. The
subset was never fixed, and the Kubernetes Markdown sources are written for Hugo: front matter
and shortcodes such as `{{< glossary_tooltip >}}` appear inline in the text. Passages shown to
users and in screenshots would contain that markup unless a Hugo-specific cleaner were written.

## Decision

Use The Twelve-Factor App (https://github.com/heroku/12factor): 15 short plain-Markdown pages
(33,846 bytes in total) at pinned commit 5d2c4da9b8886d5284000c273fac40cacc4f31a1, MIT licence
(verified from the repository's LICENSE and README on 2026-12-01; docs/datasets.md). Each page
is pinned by URL and sha256 in backend/src/groundcheck/data/demo_corpus.json and downloaded by
`python -m groundcheck.demo download`. The demo workspace is seeded by
`python -m groundcheck.demo seed`.

## Consequences

- The whole corpus is used, so no subset has to be chosen.
- The corpus is small and on one topic (building web services); the demo shows both answers
  (questions the pages cover) and abstentions (questions they do not cover). It says nothing
  about quality on other documents; the measured numbers shown in the app come from SQuAD 2.0
  test (ADR-0014).
- The Kubernetes subset remains a possible larger corpus; it is not used.
