# Progress log

Newest entries at the bottom. Dates are local (UTC+05:00).

## 2026-11-24 — P0 setup started

- Repository initialised with the local commit identity. Environment captured in
  `docs/progress/logs/environment.txt`.
- Found: GPU present although the brief says CPU only; Docker Desktop stopped; machine on battery;
  about 2.5 to 3.4 GiB RAM free with the editor open. Recorded in ENVIRONMENT.md.

## 2026-11-24 — P0 and P1 done

- P0: skeleton, CI, hooks, runtime safeguards. Local CI mirror passes (docs/progress/logs/ci-local.txt).
- P1: licences checked and logged (docs/progress/logs/sources-check.txt); related work written;
  ADR-0002 (narrower contribution), ADR-0003 (RAGTruth contamination), ADR-0004 (threshold rule).
- Reports: docs/progress/reports/phase-0.md, phase-1.md.

## 2026-11-24 — P2 done

- Datasets downloaded with pinned URLs and sha256; splits frozen (IDs only) in d161a8a.
- Duplicate check before any test read: 0 SQuAD paragraph pairs, 1 exact SQuAD question (kept),
  0 RAGTruth source pairs at Jaccard >= 0.8.
- Found and fixed: `.gitignore` hid evals/data/ (commit 6b34a25 is incomplete). Report:
  docs/progress/reports/phase-2.md.

## 2026-11-24 — P3 code done; blocked on free RAM

- Ingestion, hybrid retrieval, Compose services, migration; generator client and claim splitter.
  Tests pass at 191ec44.
- The first retrieval run was refused and then aborted by the memory guard (0.318 GiB free).
  Stopped to ask the owner to free RAM. Report: docs/progress/reports/phase-3-blocked.md.
