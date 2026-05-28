from __future__ import annotations

import re
from typing import Any

from .catalog import COMMON_ENTITIES, DOMAIN_PROFILES, ENTITY_KEYWORDS, FEATURE_PATTERNS, ROLE_KEYWORDS, common_entity
from .utils import contains_any, includes_term, normalize_text, stable_hash, title_case, words

CONTRADICTIONS = [
    {
        "id": "no_login_with_roles",
        "message": "Prompt asks for no login while also requiring roles or authenticated access.",
        "repairPolicy": "Keep public pages anonymous and require login only for privileged/admin pages.",
        "when": lambda text, features: "no_login" in features and ("auth" in features or "rbac" in features),
    },
    {
        "id": "free_only_with_payments",
        "message": "Prompt asks for free-only access while also requesting paid or premium behavior.",
        "repairPolicy": "Keep free access by default and model payments as an optional module.",
        "when": lambda text, features: contains_any(text, ["free only", "no payments"]) and ("payments" in features or "premium" in features),
    },
    {
        "id": "public_private_analytics",
        "message": "Prompt mixes public access with admin-only analytics.",
        "repairPolicy": "Make public pages anonymous and analytics admin-only.",
        "when": lambda text, features: "public_access" in features and "analytics" in features,
    },
]


def extract_intent(prompt: str, previous_config: dict[str, Any] | None = None) -> dict[str, Any]:
    raw_prompt = str(prompt or "").strip()
    normalized = normalize_text(raw_prompt)
    token_list = words(raw_prompt)
    domain = choose_domain(normalized)
    features = extract_features(normalized, domain["id"])
    roles = extract_roles(normalized, domain["id"], features)
    entities = extract_entities(normalized, domain["id"], features)
    if previous_config and domain["id"] == "generic" and not contains_any(normalized, ["project", "projects", "task", "tasks", "todo", "todos"]):
        entities = [entity for entity in entities if entity["id"] not in {"Project", "Task"}]
    app = infer_app(raw_prompt, domain)
    business_rules = infer_business_rules(features, roles, entities)
    conflicts = [
        {
            "id": rule["id"],
            "severity": "medium",
            "message": rule["message"],
            "repairPolicy": rule["repairPolicy"],
        }
        for rule in CONTRADICTIONS
        if rule["when"](normalized, features)
    ]
    assumptions = infer_assumptions(normalized, token_list, features, roles, entities, domain["id"], bool(previous_config))
    clarifications = infer_clarifications(normalized, token_list, conflicts, features)

    return {
        "stage": "intent_extraction",
        "inputHash": stable_hash(normalized),
        "rawPrompt": raw_prompt,
        "normalizedPrompt": normalized,
        "app": app,
        "domain": {
            "id": domain["id"],
            "label": domain["profile"]["label"],
            "confidence": domain["confidence"],
            "matchedKeywords": domain["matchedKeywords"],
        },
        "features": sorted(features),
        "roles": sorted(roles),
        "entities": sorted(entities, key=lambda entity: entity["id"]),
        "businessRules": business_rules,
        "ambiguity": {
            "vague": len(token_list) < 5 or normalized in {"build app", "build an app", "make app"},
            "conflicts": sorted(conflicts, key=lambda item: item["id"]),
            "clarificationQuestions": clarifications,
            "assumptions": assumptions,
        },
    }


def choose_domain(text: str) -> dict[str, Any]:
    scored = []
    for identifier, profile in DOMAIN_PROFILES.items():
        matches = sorted(keyword for keyword in profile["keywords"] if includes_term(text, keyword))
        score = len(matches) + (0.1 if identifier == "generic" else 0)
        scored.append({"id": identifier, "profile": profile, "score": score, "matchedKeywords": matches})
    scored.sort(key=lambda item: (-item["score"], item["id"]))
    winner = scored[0] if scored[0]["score"] > 0.1 else {
        "id": "generic",
        "profile": DOMAIN_PROFILES["generic"],
        "score": 0.1,
        "matchedKeywords": [],
    }
    return {
        **winner,
        "confidence": round(min(0.95, max(0.35, 0.35 + winner["score"] * 0.2)), 2),
    }


def extract_features(text: str, domain_id: str) -> set[str]:
    profile = DOMAIN_PROFILES.get(domain_id, DOMAIN_PROFILES["generic"])
    features = {"crud", *profile["features"]}
    for feature, patterns in FEATURE_PATTERNS.items():
        if contains_any(text, patterns):
            features.add(feature)
    if {"rbac", "payments", "premium", "analytics", "approval"} & features:
        features.add("auth")
    if "premium" in features:
        features.add("payments")
    if "analytics" in features:
        features.add("dashboard")
    if "no_login" in features:
        features.add("public_access")
    return features


def extract_roles(text: str, domain_id: str, features: set[str]) -> set[str]:
    profile = DOMAIN_PROFILES.get(domain_id, DOMAIN_PROFILES["generic"])
    roles = {"admin", *profile["roles"]}
    if "auth" in features or "rbac" in features:
        roles.add("member")
    if "public_access" in features:
        roles.add("visitor")
    for role, patterns in ROLE_KEYWORDS.items():
        if contains_any(text, patterns):
            roles.add(role)
    return roles


def extract_entities(text: str, domain_id: str, features: set[str]) -> list[dict[str, Any]]:
    profile = DOMAIN_PROFILES.get(domain_id, DOMAIN_PROFILES["generic"])
    identifiers = set(profile["entities"])
    for entity_id, patterns in ENTITY_KEYWORDS.items():
        if contains_any(text, patterns):
            identifiers.add(entity_id)
    if "auth" in features or "rbac" in features:
        identifiers.add("user")
    if "payments" in features or "premium" in features:
        identifiers.update({"plan", "subscription", "payment"})
    if "analytics" in features:
        identifiers.add("analytics_event")
    if "approval" in features:
        identifiers.add("audit_log")
    return [common_entity(identifier) for identifier in identifiers if identifier in COMMON_ENTITIES]


def infer_app(prompt: str, domain: dict[str, Any]) -> dict[str, str]:
    normalized = normalize_text(prompt)
    match = re.search(r"(?:build|create|make)\s+(?:a|an|the)?\s*([a-z0-9\s-]{2,50}?)(?:\s+with|\s+for|\s+that|$)", normalized)
    candidate = match.group(1).strip() if match else ""
    fallback = f"{domain['profile']['label']} App"
    name = title_case(candidate) if candidate and candidate not in {"app", "tool", "system"} else fallback
    return {
        "name": name or fallback,
        "slug": normalize_text(name or fallback).replace(" ", "-"),
        "productType": domain["profile"]["label"],
        "description": prompt or "Generated application from a vague product request.",
    }


def infer_business_rules(features: set[str], roles: set[str], entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    if "premium" in features:
        rules.append({
            "id": "premium_gate",
            "type": "gating",
            "description": "Premium-only capabilities require an active paid subscription.",
            "appliesTo": [entity["id"] for entity in entities if entity["id"] not in {"User", "Plan", "Subscription", "Payment"}],
            "condition": "current_user.plan in ['premium','pro','enterprise']",
            "fallback": "show_upgrade_prompt",
        })
    if "analytics" in features:
        privileged = sorted(role for role in roles if role in {"admin", "manager", "owner"})
        rules.append({
            "id": "admin_analytics_only",
            "type": "access",
            "description": "Analytics are visible to administrators and manager-like roles only.",
            "appliesTo": ["AnalyticsEvent"],
            "condition": f"current_user.role in {privileged or ['admin']}",
            "fallback": "return_403",
        })
    if "approval" in features:
        rules.append({
            "id": "approval_before_publish",
            "type": "workflow",
            "description": "Published or approved states require a privileged approval action.",
            "appliesTo": [entity["id"] for entity in entities],
            "condition": "status transitions to approved require role admin or manager",
            "fallback": "queue_for_review",
        })
    return sorted(rules, key=lambda item: item["id"])


def infer_assumptions(
    text: str,
    token_list: list[str],
    features: set[str],
    roles: set[str],
    entities: list[dict[str, Any]],
    domain_id: str,
    has_previous_config: bool,
) -> list[str]:
    assumptions: list[str] = []
    if len(token_list) < 5:
        assumptions.append("Prompt is vague, so a standard authenticated dashboard application was selected.")
    if "auth" not in features and "public_access" not in features:
        assumptions.append("Email/password authentication is included because generated business apps usually need user ownership.")
    if "payments" in features:
        assumptions.append("Payments are represented as provider-agnostic checkout endpoints and billing tables.")
    if "dashboard" in features:
        assumptions.append("Dashboard metrics are derived from generated database tables.")
    if domain_id == "generic":
        assumptions.append("No precise product category was detected, so a generic internal-tool architecture was used.")
    if has_previous_config:
        assumptions.append("The previous config is treated as context, but this prototype recompiles deterministically from the latest request.")
    if len(entities) > 7:
        assumptions.append("The entity model was kept broad enough to support the requested product surface.")
    return sorted(set(assumptions))


def infer_clarifications(text: str, token_list: list[str], conflicts: list[dict[str, Any]], features: set[str]) -> list[str]:
    questions: list[str] = []
    if len(token_list) < 5:
        questions.append("Which domain, primary users, and core records should this app manage?")
    if conflicts:
        questions.append("Should privileged/admin areas require login even if the public experience does not?")
    if "payments" in features and not contains_any(text, ["stripe", "paypal", "razorpay", "checkout provider"]):
        questions.append("Which payment provider should be used in production?")
    return sorted(questions)
