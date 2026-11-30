# GroundCheck: summary

GroundCheck is a retrieval-augmented question-answering system that cites a source for every
claim and abstains when retrieval is not confident enough. I built it end to end: hybrid
retrieval, cited generation with a local 3B model, claim checking, an answer/abstain policy, a
multi-tenant web application and a pre-registered evaluation.

The evaluation was frozen before the test data was read. On 2000 SQuAD 2.0 test questions,
hallucination detectors that reach ROC-AUC 0.8143 on RAGTruth did not predict answer
correctness: error stayed between 43.5% and 56.9% at every coverage point. Retrieval confidence
did better, at 31.8% error when answering 24.2% of questions. No deployable system met a 5%,
10% or 20% error target, so the application shows its measured error instead of promising one.

Research prototype evaluated on public datasets. Not validated for production use.
