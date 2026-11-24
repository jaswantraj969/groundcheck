# Limitations

Recorded as they are found (R13). Each entry says where it came from.

- The development machine has 16 GB of RAM shared with the desktop, and about 2.5 GiB was free
  when work started (docs/progress/ENVIRONMENT.md). Model choices are limited by free RAM, not
  only by total RAM.
- RAGTruth's underlying sources (MS MARCO, CNN/DM, Yelp, recent news) carry licences the
  RAGTruth repository does not state (docs/datasets.md). The data is used for evaluation only
  and is not redistributed.
- HHEM-2.1-Open and LettuceDetect were trained on RAGTruth train. GroundCheck therefore measures
  them only on the official RAGTruth test split (ADR-0003), which leaves 450 sources for
  calibration and test together.
- The reranker's training data (MS MARCO) has terms that were not checked (docs/models.md).
- The claim splitter (CS-1) is rule-based: it splits at sentence ends and semicolons, not into
  semantic atomic facts. A sentence ending in a one-letter word ("plan B.") is not split, because
  that pattern is treated as an initial (backend/tests/unit/test_claims.py).
- PDF pages without a text layer are reported but not OCR'd.
