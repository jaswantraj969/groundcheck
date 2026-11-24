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
