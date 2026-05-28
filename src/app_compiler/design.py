from __future__ import annotations

from typing import Any

from .utils import pluralize, slugify, title_case

PRIVILEGED_ROLES = {
    "admin",
    "manager",
    "owner",
    "hiring_manager",
    "recruiter",
    "staff",
    "agent",
    "clinician",
    "accountant",
    "editor",
    "operator",
}
SYSTEM_ENTITIES = {"User", "Plan", "Subscription", "Payment", "AuditLog", "AnalyticsEvent"}


def design_system(intent: dict[str, Any]) -> dict[str, Any]:
    auth_required = bool({"auth", "rbac", "payments", "analytics", "approval"} & set(intent["features"]))
    roles = [
        {
            "id": role,
            "label": title_case(role),
            "privileged": role in PRIVILEGED_ROLES,
            "accessModel": "anonymous_read" if role == "visitor" else "full_access" if role == "admin" else "owned_or_assigned",
        }
        for role in sorted(set(intent["roles"]) | ({"visitor"} if auth_required else set()))
    ]
    entities = [
        {
            "id": entity["id"],
            "table": pluralize(slugify(entity["id"])),
            "label": title_case(entity["id"]),
            "description": entity["description"],
            "ownership": "system" if entity["id"] in SYSTEM_ENTITIES else "owner_user" if auth_required else "public",
            "fields": entity["fields"],
        }
        for entity in intent["entities"]
    ]
    primary_entities = choose_primary_entities(entities)
    flows = build_flows(intent, roles, primary_entities, auth_required)
    return {
        "stage": "system_design",
        "app": intent["app"],
        "domain": intent["domain"],
        "authRequired": auth_required,
        "roles": roles,
        "entities": entities,
        "primaryEntities": [entity["id"] for entity in primary_entities],
        "flows": flows,
        "permissions": build_permissions(roles, entities),
        "assumptions": intent["ambiguity"]["assumptions"],
        "conflicts": intent["ambiguity"]["conflicts"],
        "clarificationQuestions": intent["ambiguity"]["clarificationQuestions"],
        "qualityControls": {
            "deterministic": True,
            "localRepairOnly": True,
            "maxRepairPasses": 4,
            "executionRequired": True,
        },
    }


def choose_primary_entities(entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    primary = [entity for entity in entities if entity["id"] not in SYSTEM_ENTITIES]
    return (primary or entities)[:4]


def build_flows(intent: dict[str, Any], roles: list[dict[str, Any]], primary_entities: list[dict[str, Any]], auth_required: bool) -> list[dict[str, Any]]:
    flows: list[dict[str, Any]] = []
    if auth_required:
        flows.append({
            "id": "auth_onboarding",
            "actor": "visitor",
            "steps": ["open_login", "submit_credentials", "create_session", "route_to_dashboard"],
            "successState": "authenticated_user",
        })
    flows.append({
        "id": "dashboard_review",
        "actor": "admin" if any(role["id"] == "admin" for role in roles) else roles[0]["id"],
        "steps": ["load_summary_endpoint", "render_key_metrics", "open_recent_records"],
        "successState": "dashboard_loaded",
    })
    for entity in primary_entities:
        plural = pluralize(slugify(entity["id"]))
        flows.append({
            "id": f"manage_{plural}",
            "actor": "member",
            "steps": [f"list_{entity['id']}", f"create_{entity['id']}", f"update_{entity['id']}", f"archive_{entity['id']}"],
            "successState": f"{plural}_managed",
        })
    if "payments" in intent["features"]:
        flows.append({
            "id": "billing_upgrade",
            "actor": "member",
            "steps": ["view_plans", "start_checkout", "record_payment", "activate_subscription"],
            "successState": "premium_access_enabled",
        })
    if "analytics" in intent["features"]:
        flows.append({
            "id": "admin_analytics",
            "actor": "admin",
            "steps": ["load_admin_metrics", "filter_by_period", "inspect_activity"],
            "successState": "analytics_loaded",
        })
    return sorted(flows, key=lambda flow: flow["id"])


def build_permissions(roles: list[dict[str, Any]], entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    permissions: list[dict[str, Any]] = []
    for role in roles:
        for entity in entities:
            resource = entity["table"]
            if role["id"] == "admin":
                actions, scope = ["create", "read", "update", "delete", "export"], "any"
            elif role["id"] == "visitor":
                actions, scope = ["read"], "public" if entity["ownership"] == "public" else "none"
            elif role["privileged"]:
                actions, scope = ["create", "read", "update", "export"], "assigned_or_any"
            else:
                actions, scope = ["create", "read", "update"], "own"
            permissions.append({
                "id": f"{role['id']}:{resource}:{'_'.join(actions)}:{scope}",
                "role": role["id"],
                "resource": resource,
                "actions": actions,
                "scope": scope,
            })
    return sorted(permissions, key=lambda item: item["id"])
