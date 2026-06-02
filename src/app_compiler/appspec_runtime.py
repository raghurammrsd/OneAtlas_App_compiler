from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .appspec_models import AppSpec


def execute_appspec_runtime(candidate: dict[str, Any]) -> dict[str, Any]:
    try:
        spec = AppSpec.model_validate(candidate)
    except Exception as exc:  # noqa: BLE001 - runtime diagnostics must not throw to callers.
        return {
            "ok": False,
            "status": "failed",
            "engine": "appspec_in_memory_simulator",
            "checks": [{"name": "appspec_contract_loads", "ok": False, "failures": [str(exc)]}],
            "diagnostics": {"summary": {"totalChecks": 1, "passed": 0, "failed": 1, "successRate": 0}, "failures": []},
            "executedAt": datetime.now(timezone.utc).isoformat(),
        }

    checks = [
        check_auth_session_flow(spec),
        check_page_to_endpoint_connectivity(spec),
        check_endpoint_accessibility_by_role(spec),
        check_crud_operations(spec),
        check_foreign_key_integrity(spec),
        check_runtime_dead_end_flows(spec),
    ]
    ok = all(check["ok"] for check in checks)
    return {
        "ok": ok,
        "status": "passed" if ok else "failed",
        "engine": "appspec_in_memory_simulator",
        "checks": checks,
        "diagnostics": diagnostics(checks),
        "executedAt": datetime.now(timezone.utc).isoformat(),
    }


def check_auth_session_flow(spec: AppSpec) -> dict[str, Any]:
    failures: list[str] = []
    roles = set(spec.authRules.roles)
    if "admin" not in roles:
        failures.append("admin role is missing")
    if not roles:
        failures.append("no roles configured")
    login_required = any(endpoint.authRequired for endpoint in spec.apiEndpoints)
    if login_required and not {"admin", "member"} & roles:
        failures.append("auth-required API has no authenticated user-like role")
    return {"name": "auth_session_flow", "ok": not failures, "failures": failures}


def check_page_to_endpoint_connectivity(spec: AppSpec) -> dict[str, Any]:
    endpoint_entities = {endpoint.boundEntity for endpoint in spec.apiEndpoints}
    failures = [f"{page.name}->{page.boundEntity}" for page in spec.pages if page.boundEntity not in endpoint_entities]
    return {"name": "page_to_endpoint_connectivity", "ok": not failures, "failures": failures}


def check_endpoint_accessibility_by_role(spec: AppSpec) -> dict[str, Any]:
    failures: list[str] = []
    writable_roles = {
        permission.role
        for permission in spec.authRules.permissionMatrix
        if permission.write or permission.delete
    }
    readable_pairs = {(permission.role, permission.entity) for permission in spec.authRules.permissionMatrix if permission.read}
    for endpoint in spec.apiEndpoints:
        if endpoint.authRequired and not writable_roles and endpoint.method in {"POST", "PATCH", "PUT", "DELETE"}:
            failures.append(f"{endpoint.method}:{endpoint.path}:no_writable_role")
        if endpoint.authRequired and not any((role, endpoint.boundEntity) in readable_pairs for role in spec.authRules.roles):
            failures.append(f"{endpoint.method}:{endpoint.path}:no_readable_role")
    return {"name": "endpoint_accessibility_by_role", "ok": not failures, "failures": failures}


def check_crud_operations(spec: AppSpec) -> dict[str, Any]:
    failures: list[str] = []
    methods_by_entity: dict[str, set[str]] = {entity.name: set() for entity in spec.dataSchema.entities}
    for endpoint in spec.apiEndpoints:
        methods_by_entity.setdefault(endpoint.boundEntity, set()).add(endpoint.method)
    for entity in spec.dataSchema.entities:
        methods = methods_by_entity.get(entity.name, set())
        if not {"GET", "POST", "PATCH", "DELETE"} & methods:
            failures.append(f"{entity.name}:no_executable_endpoint")
        if not {"GET", "POST"}.issubset(methods):
            failures.append(f"{entity.name}:missing_basic_create_or_list")
    return {"name": "simulate_crud_operations", "ok": not failures, "failures": failures[:30]}


def check_foreign_key_integrity(spec: AppSpec) -> dict[str, Any]:
    failures: list[str] = []
    entities = {entity.name: entity for entity in spec.dataSchema.entities}
    for entity in spec.dataSchema.entities:
        fields = {field.name for field in entity.fields}
        for relation in entity.relations:
            if relation.target not in entities:
                failures.append(f"{entity.name}->{relation.target}:missing_target")
            elif relation.type in {"belongsTo", "hasOne"} and relation.foreignKey not in fields:
                failures.append(f"{entity.name}.{relation.foreignKey}:missing_fk")
            elif relation.type == "hasMany":
                target_fields = {field.name for field in entities[relation.target].fields}
                if relation.foreignKey not in target_fields:
                    failures.append(f"{relation.target}.{relation.foreignKey}:missing_reverse_fk")
    return {"name": "foreign_key_integrity", "ok": not failures, "failures": failures[:30]}


def check_runtime_dead_end_flows(spec: AppSpec) -> dict[str, Any]:
    endpoint_entities = {endpoint.boundEntity for endpoint in spec.apiEndpoints}
    hook_pairs = {(hook.integration, hook.action, hook.entity) for hook in spec.integrationHooks}
    failures: list[str] = []
    for workflow in spec.workflowStubs:
        if workflow.trigger.entity not in endpoint_entities:
            failures.append(f"{workflow.name}:trigger_entity_without_api")
        if (workflow.integration, workflow.action, workflow.trigger.entity) not in hook_pairs:
            failures.append(f"{workflow.name}:workflow_without_matching_hook")
    return {"name": "runtime_dead_end_flows", "ok": not failures, "failures": failures}


def diagnostics(checks: list[dict[str, Any]]) -> dict[str, Any]:
    failed = [check for check in checks if not check["ok"]]
    passed = len(checks) - len(failed)
    return {
        "summary": {
            "totalChecks": len(checks),
            "passed": passed,
            "failed": len(failed),
            "successRate": round(100 * passed / len(checks), 2) if checks else 0,
        },
        "failures": [{"check": check["name"], "failures": check.get("failures", [])} for check in failed],
    }

