"""RAGAS integration (offline evaluation). Needs an LLM + embeddings wrapper supplied by the caller
(use the shared gateway; we do NOT create another OpenAI client here). Written against ragas 0.4.x legacy metric API.
Not executed in unit tests (requires a real LLM); sample building is tested."""
from __future__ import annotations

from typing import Any, Sequence

from ..models import GroundedContext
from .dataset import EvalExample

METRIC_NAMES = ("context_precision", "context_recall", "faithfulness", "answer_relevancy", "context_entity_recall")


def build_samples(examples: Sequence[EvalExample], contexts: Sequence[GroundedContext], answers: Sequence[str]) -> list[dict[str, Any]]:
    """Return RAGAS-ready dicts. `answers` are produced by Account 3's generator from `contexts` (we never fabricate them)."""
    if not (len(examples) == len(contexts) == len(answers)):
        raise ValueError("examples, contexts and answers must align 1:1")
    return [{"user_input": ex.question, "retrieved_contexts": [p.text for p in ctx.passages], "response": ans,
             "reference": ex.ground_truth, "reference_contexts": list(ex.relevant_evidence)}
            for ex, ctx, ans in zip(examples, contexts, answers)]


def run_ragas(samples: Sequence[dict[str, Any]], llm: Any, embeddings: Any, metrics: Sequence[str] = METRIC_NAMES) -> Any:
    """llm / embeddings: ragas-compatible wrappers (e.g. LangchainLLMWrapper). Returns ragas EvaluationResult."""
    from ragas import EvaluationDataset, evaluate
    from ragas.metrics import ContextEntityRecall, Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall, ResponseRelevancy
    table = {"context_precision": LLMContextPrecisionWithReference, "context_recall": LLMContextRecall, "faithfulness": Faithfulness,
             "answer_relevancy": ResponseRelevancy, "context_entity_recall": ContextEntityRecall}
    unknown = [m for m in metrics if m not in table]
    if unknown:
        raise ValueError(f"Unknown metrics {unknown}; choose from {sorted(table)}")
    ds = EvaluationDataset.from_list(list(samples))
    return evaluate(ds, metrics=[table[m]() for m in metrics], llm=llm, embeddings=embeddings)
