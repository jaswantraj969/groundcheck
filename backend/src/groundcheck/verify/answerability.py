"""Answerability verifiers (ADR-0012).

V4a, question-aware NLI (claim level): premise = the claim's evidence, hypothesis =
'The answer to the question "<question>" is: <claim>'. Support = P(entailment) from
cross-encoder/nli-deberta-v3-small, with the same 300-word evidence windows as V1.

V4b, extractive QA no-answer score (question level). IN-DOMAIN UPPER BOUND: the model
(deepset/roberta-base-squad2) was trained on SQuAD 2.0 and will not transfer to real documents.
For each retrieved chunk: null score = start + end logit at position 0; best span = the highest
start + end logit over context-token spans with start <= end and length <= 30 tokens; chunk score
= sigmoid(best span - null). Question score = the highest chunk score. The generated answer is
not used.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any, cast

from groundcheck.models import registry
from groundcheck.runtime.memory import check_step
from groundcheck.verify.nli import NliVerifier

HYPOTHESIS = 'The answer to the question "{question}" is: {claim}'
MAX_ANSWER_TOKENS = 30
MAX_LENGTH = 384


def hypothesis(question: str, claim: str) -> str:
    return HYPOTHESIS.format(question=question.strip(), claim=claim.strip())


class QuestionNliVerifier(NliVerifier):
    """V4a. `support` expects claims already turned into hypotheses with `hypothesis`."""

    name = "V4a-qnli-deberta-v3-small"
    version = "1"

    def __init__(self, threads: int | None = None) -> None:
        super().__init__(model_dir=registry.ensure("nli-deberta-v3-small"), threads=threads)


def best_span(
    start: Sequence[float], end: Sequence[float], context: Sequence[int], max_len: int
) -> tuple[float, int, int]:
    """(best start+end minus the null score, start token, end token) over context spans with
    start <= end < start + max_len. The first best span wins ties (scan order)."""
    null = start[0] + end[0]
    best, best_i, best_j = -math.inf, -1, -1
    for a_pos, i in enumerate(context):
        for j in context[a_pos : a_pos + max_len]:
            value = start[i] + end[j]
            if value > best:
                best, best_i, best_j = value, i, j
    return best - null, best_i, best_j


def best_span_minus_null(
    start: Sequence[float], end: Sequence[float], context: Sequence[int], max_len: int
) -> float:
    """best start+end over context spans (start <= end < start + max_len) minus the null score."""
    return best_span(start, end, context, max_len)[0]


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


class NoAnswerScorer:
    """V4b. In-domain upper bound (trained on SQuAD 2.0)."""

    name = "V4b-roberta-base-squad2-noanswer"
    version = "1"

    def __init__(self, threads: int | None = None) -> None:
        import torch
        from transformers import AutoModelForQuestionAnswering, AutoTokenizer

        if threads:
            torch.set_num_threads(threads)
        directory = registry.ensure("roberta-base-squad2")
        self.tokenizer: Any = AutoTokenizer.from_pretrained(str(directory))
        self.model: Any = cast(Any, AutoModelForQuestionAnswering.from_pretrained(str(directory)))
        self.model.eval()
        self.torch = torch

    def read(self, question: str, chunks: Sequence[str]) -> tuple[float, str, int]:
        """(question score, reader span text, index of the chunk the score comes from).

        The question score is V4b; the span is V5's reference answer (ADR-0013): the best span of
        the chunk with the highest chunk score, cut from the chunk text by character offsets."""
        if not chunks:
            return 0.0, "", -1
        check_step()
        torch = self.torch
        enc = self.tokenizer(
            [question] * len(chunks),
            list(chunks),
            truncation="only_second",
            max_length=MAX_LENGTH,
            padding=True,
            return_tensors="pt",
            return_offsets_mapping=True,
        )
        with torch.no_grad():
            out = self.model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"])
        best_score, best_chunk, span = -1.0, -1, ""
        for b in range(len(chunks)):
            context = [i for i, s in enumerate(enc.sequence_ids(b)) if s == 1]
            start = out.start_logits[b].tolist()
            end = out.end_logits[b].tolist()
            margin, i, j = best_span(start, end, context, MAX_ANSWER_TOKENS)
            score = sigmoid(margin)
            if score > best_score:
                char_start = int(enc["offset_mapping"][b][i][0])
                char_end = int(enc["offset_mapping"][b][j][1])
                best_score, best_chunk, span = score, b, chunks[b][char_start:char_end]
        return best_score, span, best_chunk

    def question_score(self, question: str, chunks: Sequence[str]) -> float:
        return self.read(question, chunks)[0]
