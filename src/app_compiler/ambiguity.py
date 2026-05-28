from __future__ import annotations

from typing import Any

from .utils import normalize_text, words


def analyze_ambiguity(intent: dict[str, Any], mode: str, previous_config: dict[str, Any] | None = None) -> dict[str, Any]:
    token_count = len(words(intent.get("rawPrompt", "")))
    domain_confidence = float(intent.get("domain", {}).get("confidence", 0.35))
    feature_count = len(intent.get("features", []))
    entity_count = len(intent.get("entities", []))
    conflict_count = len(intent.get("ambiguity", {}).get("conflicts", []))
    normalized = normalize_text(intent.get("rawPrompt", ""))

    detail_score = min(1.0, token_count / 18)
    feature_score = min(1.0, feature_count / 6)
    entity_score = min(1.0, entity_count / 4)
    score = (
        domain_confidence * 0.34
        + detail_score * 0.26
        + feature_score * 0.22
        + entity_score * 0.18
        - min(0.3, conflict_count * 0.1)
    )
    if previous_config:
        score = min(1.0, score + 0.12)

    blocker_threshold = 0.22 if mode != "strict" else 0.38
    too_short_without_action = token_count <= 2 and not any(verb in normalized.split() for verb in ["build", "create", "make", "add"])
    blocked = score < blocker_threshold or too_short_without_action

    questions = list(intent.get("ambiguity", {}).get("clarificationQuestions", []))
    if score < 0.55 and "What is the primary workflow this app must support?" not in questions:
        questions.append("What is the primary workflow this app must support?")
    if score < 0.48 and "Who are the main user roles?" not in questions:
        questions.append("Who are the main user roles?")

    return {
        "score": round(max(0.0, min(1.0, score)), 2),
        "threshold": blocker_threshold,
        "blocked": blocked,
        "mode": mode,
        "tokenCount": token_count,
        "confidenceInputs": {
            "domainConfidence": domain_confidence,
            "detailScore": round(detail_score, 2),
            "featureScore": round(feature_score, 2),
            "entityScore": round(entity_score, 2),
            "conflictPenalty": round(min(0.3, conflict_count * 0.1), 2),
            "hasPreviousConfig": bool(previous_config),
        },
        "questions": sorted(set(questions)),
        "policy": "blocked_until_clarified" if blocked else "assumptions_documented",
    }
