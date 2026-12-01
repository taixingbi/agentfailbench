"""HotpotQA answer evaluation, ported verbatim from the official script.

Source: hotpot_evaluate_v1.py at hotpotqa/hotpot@3635853403a8735609ee997664e1528f4480762a
(normalize_answer, f1_score, exact_match_score). Only the answer metrics are used; supporting-fact
metrics need a supporting-fact prediction, which our agents do not produce.

`success` is answer Exact Match. F1 is reported in `detail` as a secondary metric.
"""

from __future__ import annotations

import re
import string
from collections import Counter

from multiagentfailbench.schemas.result import EvaluationResult
from multiagentfailbench.schemas.task import Reference

EVALUATOR_VERSION = "1.0.0"


def normalize_answer(s: str) -> str:
    def remove_articles(text):
        return re.sub(r"\b(a|an|the)\b", " ", text)

    def white_space_fix(text):
        return " ".join(text.split())

    def remove_punc(text):
        exclude = set(string.punctuation)
        return "".join(ch for ch in text if ch not in exclude)

    def lower(text):
        return text.lower()

    return white_space_fix(remove_articles(remove_punc(lower(s))))


def f1_score(prediction: str, ground_truth: str) -> tuple[float, float, float]:
    normalized_prediction = normalize_answer(prediction)
    normalized_ground_truth = normalize_answer(ground_truth)

    zero_metric = (0.0, 0.0, 0.0)

    if (
        normalized_prediction in ["yes", "no", "noanswer"]
        and normalized_prediction != normalized_ground_truth
    ):
        return zero_metric
    if (
        normalized_ground_truth in ["yes", "no", "noanswer"]
        and normalized_prediction != normalized_ground_truth
    ):
        return zero_metric

    prediction_tokens = normalized_prediction.split()
    ground_truth_tokens = normalized_ground_truth.split()
    common = Counter(prediction_tokens) & Counter(ground_truth_tokens)
    num_same = sum(common.values())
    if num_same == 0:
        return zero_metric
    precision = 1.0 * num_same / len(prediction_tokens)
    recall = 1.0 * num_same / len(ground_truth_tokens)
    f1 = (2 * precision * recall) / (precision + recall)
    return f1, precision, recall


def exact_match_score(prediction: str, ground_truth: str) -> bool:
    return normalize_answer(prediction) == normalize_answer(ground_truth)


def hotpot_answer_em_f1(answer: str, ref: Reference) -> EvaluationResult:
    if ref.answer is None:
        raise ValueError(f"reference {ref.reference_id} has no answer")
    em = exact_match_score(answer, ref.answer)
    f1, precision, recall = f1_score(answer, ref.answer)
    return EvaluationResult(
        evaluator="hotpot_answer_em_f1",
        evaluator_version=EVALUATOR_VERSION,
        success=em,
        detail={"em": float(em), "f1": f1, "precision": precision, "recall": recall},
    )
