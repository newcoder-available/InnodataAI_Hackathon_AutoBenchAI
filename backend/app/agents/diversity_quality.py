"""Agent 6: Task Diversity & Quality Agent — semantic + structural deduplication & ambiguity guard."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from app.agents.base import BaseAgent
from app.schemas.agents import (
    CandidateTaskSpec,
    DiversityReviewResult,
    TaskDiversityVerdict,
)

STOP_WORDS: Set[str] = {
    "the", "and", "for", "with", "that", "this", "from", "into", "must", "should", "when", "where",
    "have", "will", "their", "them", "they", "also", "only", "been", "being", "than", "then",
    "are", "was", "were", "can", "all", "any", "not", "but", "use", "using", "support", "add",
}

AMBIGUOUS_PHRASES = [
    "etc.",
    "and so on",
    "somehow",
    "as appropriate",
    "make it better",
    "improve performance",
    "do something",
    "tbd",
    "to be determined",
]


def _tokenize(text: str) -> List[str]:
    tokens = re.findall(r"[a-z][a-z0-9_]{2,}", text.lower())
    return [t for t in tokens if t not in STOP_WORDS]


def _task_document(spec: CandidateTaskSpec) -> str:
    parts = [
        spec.title,
        spec.category,
        spec.business_scenario,
        spec.problem_statement,
        " ".join(spec.functional_requirements),
        " ".join(ac.description for ac in spec.acceptance_criteria),
    ]
    return " ".join(parts)


def _tfidf_cosine_similarity(doc_a: str, doc_b: str, corpus_docs: List[str]) -> float:
    toks_a = _tokenize(doc_a)
    toks_b = _tokenize(doc_b)
    if not toks_a or not toks_b:
        return 0.0

    all_docs = corpus_docs if corpus_docs else [doc_a, doc_b]
    num_docs = len(all_docs)
    df: Counter[str] = Counter()
    for d in all_docs:
        for term in set(_tokenize(d)):
            df[term] += 1

    def vec(tokens: List[str]) -> Dict[str, float]:
        tf = Counter(tokens)
        total = len(tokens)
        out: Dict[str, float] = {}
        for term, cnt in tf.items():
            idf = math.log((1 + num_docs) / (1 + df.get(term, 0))) + 1.0
            out[term] = (cnt / total) * idf
        return out

    va = vec(toks_a)
    vb = vec(toks_b)
    common = set(va.keys()) & set(vb.keys())
    dot = sum(va[k] * vb[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in va.values()))
    norm_b = math.sqrt(sum(v * v for v in vb.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return round(min(1.0, max(0.0, dot / (norm_a * norm_b))), 4)


def _structural_requirement_overlap(a: CandidateTaskSpec, b: CandidateTaskSpec) -> float:
    """Combines module overlap, category match, complexity match, and requirement-verb Jaccard."""
    mods_a = set(a.relevant_modules)
    mods_b = set(b.relevant_modules)
    mod_jaccard = len(mods_a & mods_b) / max(1, len(mods_a | mods_b))

    req_a = set(_tokenize(" ".join(a.functional_requirements)))
    req_b = set(_tokenize(" ".join(b.functional_requirements)))
    req_jaccard = len(req_a & req_b) / max(1, len(req_a | req_b))

    cat_match = 1.0 if a.category.lower() == b.category.lower() else 0.0
    comp_match = 1.0 if a.complexity.lower() == b.complexity.lower() else 0.0

    # Weighted structural overlap beyond raw text similarity
    overlap = 0.45 * req_jaccard + 0.25 * mod_jaccard + 0.20 * cat_match + 0.10 * comp_match
    return round(min(1.0, max(0.0, overlap)), 4)


@dataclass
class DiversityReviewInput:
    candidates: List[CandidateTaskSpec]
    existing_tasks: List[CandidateTaskSpec] = field(default_factory=list)
    repo_module_paths: List[str] = field(default_factory=list)
    max_duplicate_similarity: float = 0.78
    min_clarity_score: float = 60.0


class TaskDiversityQualityAgent(BaseAgent[DiversityReviewInput, DiversityReviewResult]):
    """Evaluates uniqueness, ambiguity, complexity balance, and meaningful variation."""

    agent_name = "TaskDiversityQualityAgent"
    prompt_version = "v1.0.0"

    def __init__(self) -> None:
        super().__init__(max_retries=1, timeout_seconds=30)

    def _summarize_input(self, payload: DiversityReviewInput) -> Dict[str, Any]:
        return {
            "candidate_count": len(payload.candidates),
            "existing_reference_count": len(payload.existing_tasks),
            "max_duplicate_similarity": payload.max_duplicate_similarity,
        }

    def _summarize_output(self, result: DiversityReviewResult) -> Dict[str, Any]:
        return {
            "accepted": result.accepted_count,
            "rejected": result.rejected_count,
            "categories": result.category_distribution,
            "complexities": result.complexity_distribution,
        }

    def _evaluate_clarity(self, spec: CandidateTaskSpec, repo_paths: Set[str]) -> tuple[float, List[str], List[str]]:
        score = 100.0
        flags: List[str] = []
        suggestions: List[str] = []

        combined_text = (spec.problem_statement + " " + " ".join(spec.functional_requirements)).lower()
        for phrase in AMBIGUOUS_PHRASES:
            if phrase in combined_text:
                score -= 15.0
                flags.append(f"Ambiguous wording detected: '{phrase}'")
                suggestions.append(f"Replace vague phrase '{phrase}' with concrete deterministic behavior.")

        if len(spec.problem_statement.strip()) < 40:
            score -= 25.0
            flags.append("Problem statement is too brief or underspecified.")
            suggestions.append("Expand problem statement with concrete inputs, outputs, and invariants.")

        if len(spec.acceptance_criteria) < 3:
            score -= 12.0
            flags.append("Fewer than 3 structured acceptance criteria.")
            suggestions.append("Add edge-case and error-handling acceptance criteria.")

        if not spec.edge_cases:
            score -= 15.0
            flags.append("No edge cases defined.")
            suggestions.append("Specify boundary conditions and failure modes.")

        if repo_paths:
            grounded = [m for m in spec.relevant_modules if m in repo_paths]
            if not grounded and not any(m.endswith(".py") for m in spec.relevant_modules):
                score -= 20.0
                flags.append("Relevant modules are not grounded in repository file paths.")
                suggestions.append("Reference exact module paths from the repository snapshot.")

        return max(0.0, round(score, 2)), flags, suggestions

    def _execute(self, payload: DiversityReviewInput) -> DiversityReviewResult:
        repo_paths = set(payload.repo_module_paths)
        accepted_pool: List[CandidateTaskSpec] = list(payload.existing_tasks)
        corpus_docs = [_task_document(t) for t in accepted_pool + payload.candidates]

        verdicts: List[TaskDiversityVerdict] = []
        comp_dist: Counter[str] = Counter()
        cat_dist: Counter[str] = Counter()

        for cand in payload.candidates:
            cand_doc = _task_document(cand)
            clarity_score, ambiguity_flags, suggestions = self._evaluate_clarity(cand, repo_paths)

            max_sem = 0.0
            max_struct = 0.0
            max_combined = 0.0
            most_similar_code: Optional[str] = None

            for ref in accepted_pool:
                sem = _tfidf_cosine_similarity(cand_doc, _task_document(ref), corpus_docs)
                struct = _structural_requirement_overlap(cand, ref)
                # Combine semantic similarity AND requirement-level structural comparison
                combined = round(0.55 * sem + 0.45 * struct, 4)
                if combined > max_combined:
                    max_combined = combined
                    max_sem = sem
                    max_struct = struct
                    most_similar_code = ref.task_code

            diversity_score = round((1.0 - max_combined) * 100.0, 2)
            rejection_reasons: List[str] = []

            if max_combined >= payload.max_duplicate_similarity:
                rejection_reasons.append(
                    f"Duplicate or superficial variation of {most_similar_code} "
                    f"(combined similarity {max_combined:.2f} >= {payload.max_duplicate_similarity:.2f}; "
                    f"semantic={max_sem:.2f}, structural={max_struct:.2f})."
                )
                suggestions.append("Target a distinct business scenario, module surface, or error-handling pattern.")

            if clarity_score < payload.min_clarity_score:
                rejection_reasons.append(
                    f"Task clarity score {clarity_score:.1f} is below threshold {payload.min_clarity_score:.1f}."
                )

            accepted = len(rejection_reasons) == 0
            if accepted:
                accepted_pool.append(cand)
                comp_dist[cand.complexity] += 1
                cat_dist[cand.category] += 1

            verdicts.append(
                TaskDiversityVerdict(
                    task_code=cand.task_code,
                    accepted=accepted,
                    diversity_score=diversity_score,
                    clarity_score=clarity_score,
                    max_semantic_similarity=max_sem,
                    structural_overlap=max_struct,
                    combined_similarity=max_combined,
                    most_similar_task_code=most_similar_code,
                    ambiguity_flags=ambiguity_flags,
                    rejection_reasons=rejection_reasons,
                    improvement_suggestions=suggestions,
                )
            )

        accepted_count = sum(1 for v in verdicts if v.accepted)
        return DiversityReviewResult(
            verdicts=verdicts,
            accepted_count=accepted_count,
            rejected_count=len(verdicts) - accepted_count,
            complexity_distribution=dict(comp_dist),
            category_distribution=dict(cat_dist),
        )
