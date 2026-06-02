from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, get_args

from .appspec_domain import repair_domain_entities
from .appspec_models import AppType, RepairAttempt
from .appspec_validation import validate_stage
from .integration_registry import action_exists, first_action, integration_exists
from .utils import clone, pluralize, slugify
from .validation import parse_strict_json

VALID_APP_TYPES = set(get_args(AppType))


def repair_stage(stage: str, output: Any, validation: dict[str, Any], context: dict[str, Any] | None = None) -> dict[str, Any]:
    context = context or {}
    current = clone(output)
    attempts: list[dict[str, Any]] = []
    if validation["valid"]:
        return {"output": current, "validation": validation, "repairLog": attempts, "repaired": False}

    structural_codes = {"schema_contract_violation", "invalid_json", "missing_app_name", "invalid_features", "invalid_entities"}
    field_codes = {
        "missing_entities",
        "unregistered_integration",
        "missing_tenant_id",
        "missing_primary_key",
        "invalid_table_name",
        "duplicate_fields",
        "duplicate_entities",
        "duplicate_tables",
        "permission_unknown_role",
        "permission_unknown_entity",
    }
    consistency_codes = {
        "relation_target_missing",
        "relation_foreign_key_missing",
        "relation_not_bidirectional",
        "page_unknown_entity",
        "page_without_api",
        "endpoint_unknown_entity",
        "integration_hook_unknown_entity",
        "integration_unregistered",
        "integration_action_invalid",
        "workflow_unknown_entity",
        "workflow_integration_unregistered",
        "workflow_action_invalid",
        "missing_workflow_for_integration",
        "unreachable_crud_flow",
        "invalid_runtime_flow",
    }
    domain_codes = {"domain_forbidden_entity", "domain_missing_required_entity"}
    error_codes = {item["errorCode"] for item in validation.get("errors", [])}

    if error_codes & structural_codes:
        before = clone(current)
        current = structural_repair(stage, current, context)
        attempts.append(attempt("structural_repair", stage, before, current, "repaired", sorted(error_codes & structural_codes)))
        validation = validate_stage(stage, current, context)
        error_codes = {item["errorCode"] for item in validation.get("errors", [])}

    if error_codes & field_codes:
        before = clone(current)
        current = field_repair(stage, current, context)
        attempts.append(attempt("field_repair", stage, before, current, "repaired", sorted(error_codes & field_codes)))
        validation = validate_stage(stage, current, context)
        error_codes = {item["errorCode"] for item in validation.get("errors", [])}

    if error_codes & domain_codes:
        before = clone(current)
        current = domain_repair(stage, current, context)
        validation_after = validate_stage(stage, current, context)
        outcome = "repaired" if validation_after["valid"] or len(validation_after["errors"]) < len(validation["errors"]) else "escalated"
        attempts.append(attempt(
            "domain_repair",
            stage,
            before,
            current,
            outcome,
            sorted(error_codes & domain_codes),
            "Detected domain entity contract conflicted with generated entities; invalid entities were removed and required domain entities were restored.",
        ))
        validation = validation_after
        error_codes = {item["errorCode"] for item in validation.get("errors", [])}

    if error_codes & consistency_codes:
        before = clone(current)
        current = consistency_repair(stage, current, context)
        validation_after = validate_stage(stage, current, context)
        outcome = "repaired" if validation_after["valid"] or len(validation_after["errors"]) < len(validation["errors"]) else "escalated"
        attempts.append(attempt("consistency_repair", stage, before, current, outcome, sorted(error_codes & consistency_codes)))
        validation = validation_after

    if not attempts and validation.get("errors"):
        attempts.append(attempt("consistency_repair", stage, current, current, "failed", [item["errorCode"] for item in validation["errors"]]))
    return {"output": current, "validation": validation, "repairLog": attempts, "repaired": bool(attempts)}


def structural_repair(stage: str, output: Any, context: dict[str, Any]) -> dict[str, Any]:
    parsed = parse_strict_json(output) if isinstance(output, str) else {"ok": isinstance(output, dict), "value": output}
    current = clone(parsed["value"]) if parsed.get("ok") and isinstance(parsed.get("value"), dict) else {}
    if stage == "intent":
        current.setdefault("appName", "Internal Tool")
        current.setdefault("appType", "custom")
        current.setdefault("domain", "custom")
        current.setdefault("confidence", 0.35)
        current.setdefault("domain_evidence", [])
        current.setdefault("domain_reasoning", "Malformed provider output was repaired with a conservative custom-app domain.")
        current.setdefault("features", ["auth", "dashboard", "crud"])
        current.setdefault("entities", ["Record", "Request"])
        current.setdefault("integrations_requested", [])
        current.setdefault("assumptions", ["Malformed intent output was repaired with safe internal-tool defaults."])
        current.setdefault("clarification_required", True)
        current.setdefault("clarification_question", "Which domain and core records should this app manage?")
        current.setdefault("clarification_questions", [current["clarification_question"]])
        current.setdefault("clarification_answers", [])
        current.setdefault("clarification_reason", "Structural repair could not establish enough domain confidence.")
    elif stage == "schema":
        current.setdefault("entities", [])
        if not current["entities"]:
            for name in context.get("intent", {}).get("entities", ["Record", "Request"]):
                current["entities"].append(minimal_entity(name))
    elif stage == "appspec":
        intent = context.get("intent", {})
        schema = context.get("dataSchema", {"entities": [minimal_entity("Record")]})
        current.setdefault("appName", intent.get("appName", "Internal Tool"))
        current.setdefault("appType", intent.get("appType", "custom"))
        current.setdefault("assumptions", intent.get("assumptions", []))
        current.setdefault("dataSchema", schema)
        current.setdefault("pages", [])
        current.setdefault("apiEndpoints", [])
        current.setdefault("authRules", {"roles": ["admin", "member"], "permissionMatrix": []})
        current.setdefault("integrationHooks", [])
        current.setdefault("workflowStubs", [])
    return current


def field_repair(stage: str, output: Any, context: dict[str, Any]) -> dict[str, Any]:
    current = clone(output if isinstance(output, dict) else {})
    if stage == "intent":
        current["appName"] = str(current.get("appName") or "Internal Tool")
        if current.get("appType") not in VALID_APP_TYPES:
            current["appType"] = "custom"
        current["domain"] = str(current.get("domain") or current.get("appType") or "custom")
        current["confidence"] = float(current.get("confidence") or 0.35)
        current["domain_evidence"] = listify(current.get("domain_evidence"), [])
        current["domain_reasoning"] = str(current.get("domain_reasoning") or "Field repair normalized the domain diagnostics.")
        current["features"] = listify(current.get("features"), ["auth", "dashboard", "crud"])
        current["entities"] = listify(current.get("entities"), ["Record", "Request"])
        current["integrations_requested"] = [item for item in listify(current.get("integrations_requested"), []) if integration_exists(item)]
        current["assumptions"] = listify(current.get("assumptions"), ["Field repair normalized the intent contract."])
        current["clarification_required"] = bool(current.get("clarification_required", False))
        if current["clarification_required"] and not current.get("clarification_question"):
            current["clarification_question"] = "Which domain and core records should this app manage?"
        current["clarification_questions"] = listify(current.get("clarification_questions"), [current["clarification_question"]] if current.get("clarification_question") else [])
        current["clarification_answers"] = listify(current.get("clarification_answers"), [])
        current["clarification_reason"] = str(current.get("clarification_reason") or "Field repair normalized clarification metadata.")
        if not current.get("clarification_question"):
            current["clarification_question"] = None
    elif stage == "schema":
        current.setdefault("entities", [])
        repaired_entities = []
        seen_names: set[str] = set()
        seen_tables: set[str] = set()
        for item in current["entities"]:
            entity = repair_entity(item)
            original_name = entity["name"]
            counter = 2
            while entity["name"] in seen_names:
                entity["name"] = f"{original_name}{counter}"
                counter += 1
            while entity["tableName"] in seen_tables:
                entity["tableName"] = f"{entity['tableName']}_{counter}"
                counter += 1
            seen_names.add(entity["name"])
            seen_tables.add(entity["tableName"])
            repaired_entities.append(entity)
        current["entities"] = repaired_entities or [minimal_entity("Record"), minimal_entity("Request")]
    elif stage == "appspec":
        schema = current.get("dataSchema") or context.get("dataSchema") or {"entities": [minimal_entity("Record")]}
        schema["entities"] = [repair_entity(entity) for entity in schema.get("entities", [])] or [minimal_entity("Record")]
        entities = [entity["name"] for entity in schema.get("entities", [])]
        primary = entities[0] if entities else "Record"
        intent = context.get("intent", {})
        current["appName"] = str(current.get("appName") or intent.get("appName") or "Internal Tool")
        current["appType"] = current.get("appType") if current.get("appType") in VALID_APP_TYPES else intent.get("appType", "custom")
        current["assumptions"] = listify(current.get("assumptions"), intent.get("assumptions", []))
        current["dataSchema"] = schema
        current["pages"] = [repair_page(page, primary, entities) for page in listify(current.get("pages"), [])]
        current["apiEndpoints"] = [repair_endpoint(endpoint, primary, entities) for endpoint in listify(current.get("apiEndpoints"), [])]
        roles = listify(current.get("authRules", {}).get("roles") if isinstance(current.get("authRules"), dict) else None, ["admin", "member"])
        if "admin" not in roles:
            roles.insert(0, "admin")
        current["authRules"] = {
            "roles": roles,
            "permissionMatrix": repair_permission_matrix(current.get("authRules", {}).get("permissionMatrix", []) if isinstance(current.get("authRules"), dict) else [], roles, entities),
        }
        current["integrationHooks"] = [hook for hook in listify(current.get("integrationHooks"), []) if isinstance(hook, dict)]
        current["workflowStubs"] = [workflow for workflow in listify(current.get("workflowStubs"), []) if isinstance(workflow, dict)]
    return current


def consistency_repair(stage: str, output: Any, context: dict[str, Any]) -> dict[str, Any]:
    current = clone(output if isinstance(output, dict) else {})
    if stage == "schema":
        entities = {entity["name"]: entity for entity in current.get("entities", [])}
        for entity in current.get("entities", []):
            entity["relations"] = [relation for relation in entity.get("relations", []) if relation.get("target") in entities]
        for entity in current.get("entities", []):
            fields = {field["name"] for field in entity.get("fields", [])}
            for relation in entity.get("relations", []):
                if relation["type"] in {"belongsTo", "hasOne"} and relation["foreignKey"] not in fields:
                    entity["fields"].append(relation_field(relation["foreignKey"], relation["target"]))
                    fields.add(relation["foreignKey"])
                if relation["type"] == "hasMany":
                    target = entities[relation["target"]]
                    target_fields = {field["name"] for field in target.get("fields", [])}
                    if relation["foreignKey"] not in target_fields:
                        target["fields"].append(relation_field(relation["foreignKey"], entity["name"]))
            ensure_reverse_relations(entity, entities)
    elif stage == "appspec":
        schema = current.get("dataSchema") or context.get("dataSchema") or {"entities": [minimal_entity("Project")]}
        current["dataSchema"] = schema
        entities = [entity["name"] for entity in schema.get("entities", [])]
        primary = entities[0] if entities else "Project"
        current["pages"] = [repair_page(page, primary, entities) for page in current.get("pages", [])]
        current["apiEndpoints"] = [repair_endpoint(endpoint, primary, entities) for endpoint in current.get("apiEndpoints", [])]
        endpoint_entities = {endpoint["boundEntity"] for endpoint in current["apiEndpoints"]}
        for page in current["pages"]:
            if page["boundEntity"] not in endpoint_entities:
                current["apiEndpoints"].extend(crud_endpoints(page["boundEntity"], auth_required=True))
                endpoint_entities.add(page["boundEntity"])
        for entity_name in entities:
            methods = {endpoint["method"] for endpoint in current["apiEndpoints"] if endpoint["boundEntity"] == entity_name}
            if not {"GET", "POST"}.issubset(methods):
                current["apiEndpoints"].extend(crud_endpoints(entity_name, auth_required=True))
        current["apiEndpoints"] = dedupe_routes(current["apiEndpoints"])
        current["integrationHooks"] = repair_integration_hooks(current.get("integrationHooks", []), primary, entities)
        current["workflowStubs"] = repair_workflows(current.get("workflowStubs", []), primary, entities, context.get("intent", {}))
        roles = current.setdefault("authRules", {}).setdefault("roles", ["admin", "member"])
        current["authRules"]["permissionMatrix"] = repair_permission_matrix(current["authRules"].get("permissionMatrix", []), roles, entities)
    return current


def domain_repair(stage: str, output: Any, context: dict[str, Any]) -> dict[str, Any]:
    current = clone(output if isinstance(output, dict) else {})
    if stage == "intent":
        current["entities"] = repair_domain_entities(current, [str(entity) for entity in listify(current.get("entities"), [])])
        current.setdefault("assumptions", [])
        current["assumptions"] = listify(current["assumptions"], [])
        current["assumptions"].append("Domain repair removed entities that conflicted with the detected domain and restored required domain records.")
    elif stage == "schema":
        intent = context.get("intent", {})
        entities = [repair_entity(entity) for entity in current.get("entities", [])]
        by_name = {entity["name"]: entity for entity in entities}
        repaired_names = repair_domain_entities(intent, list(by_name))
        current["entities"] = [by_name.get(name, minimal_entity(name)) for name in repaired_names]
        valid_names = {entity["name"] for entity in current["entities"]}
        for entity in current["entities"]:
            entity["relations"] = [relation for relation in entity.get("relations", []) if relation.get("target") in valid_names]
    elif stage == "appspec":
        intent = context.get("intent", {"appType": current.get("appType"), "domain": current.get("appType")})
        schema = current.get("dataSchema") or context.get("dataSchema") or {"entities": []}
        entities = [repair_entity(entity) for entity in schema.get("entities", [])]
        by_name = {entity["name"]: entity for entity in entities}
        repaired_names = repair_domain_entities(intent, list(by_name))
        schema["entities"] = [by_name.get(name, minimal_entity(name)) for name in repaired_names]
        valid_names = {entity["name"] for entity in schema["entities"]}
        for entity in schema["entities"]:
            entity["relations"] = [relation for relation in entity.get("relations", []) if relation.get("target") in valid_names]
        current["dataSchema"] = schema
        primary = repaired_names[0] if repaired_names else "Record"
        current["pages"] = [page for page in [repair_page(page, primary, repaired_names) for page in listify(current.get("pages"), [])] if page["boundEntity"] in valid_names]
        current["apiEndpoints"] = [endpoint for endpoint in [repair_endpoint(endpoint, primary, repaired_names) for endpoint in listify(current.get("apiEndpoints"), [])] if endpoint["boundEntity"] in valid_names]
        auth_rules = current.setdefault("authRules", {"roles": ["admin", "member"], "permissionMatrix": []})
        roles = listify(auth_rules.get("roles"), ["admin", "member"]) if isinstance(auth_rules, dict) else ["admin", "member"]
        if "admin" not in roles:
            roles.insert(0, "admin")
        current["authRules"] = {
            "roles": roles,
            "permissionMatrix": repair_permission_matrix(auth_rules.get("permissionMatrix", []) if isinstance(auth_rules, dict) else [], roles, repaired_names),
        }
        current["integrationHooks"] = [hook for hook in repair_integration_hooks(current.get("integrationHooks", []), primary, repaired_names) if hook["entity"] in valid_names]
        current["workflowStubs"] = [workflow for workflow in repair_workflows(current.get("workflowStubs", []), primary, repaired_names, intent) if workflow["trigger"]["entity"] in valid_names]
    return current


def minimal_entity(name: str) -> dict[str, Any]:
    table = pluralize(slugify(name))
    return {
        "name": name,
        "tableName": table,
        "fields": [
            {"name": "id", "type": "uuid", "nullable": False, "isRelation": False, "isPrimary": True, "isUnique": True, "references": None},
            {"name": "tenantId", "type": "uuid", "nullable": False, "isRelation": False, "isPrimary": False, "isUnique": False, "references": None},
            {"name": "name", "type": "string", "nullable": False, "isRelation": False, "isPrimary": False, "isUnique": False, "references": None},
            {"name": "status", "type": "enum", "nullable": False, "isRelation": False, "isPrimary": False, "isUnique": False, "references": None},
            {"name": "createdAt", "type": "datetime", "nullable": False, "isRelation": False, "isPrimary": False, "isUnique": False, "references": None},
        ],
        "relations": [],
    }


def repair_entity(item: Any) -> dict[str, Any]:
    entity = item if isinstance(item, dict) else {"name": str(item or "Project")}
    name = str(entity.get("name") or "Project")
    table_name = slugify(entity.get("tableName") or pluralize(name))
    fields = [field for field in entity.get("fields", []) if isinstance(field, dict)]
    field_names = {field.get("name") for field in fields}
    if "id" not in field_names:
        fields.insert(0, {"name": "id", "type": "uuid", "nullable": False, "isRelation": False, "isPrimary": True, "isUnique": True, "references": None})
    if "tenantId" not in field_names:
        fields.insert(1, {"name": "tenantId", "type": "uuid", "nullable": False, "isRelation": False, "isPrimary": False, "isUnique": False, "references": None})
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for field in fields:
        field_name = str(field.get("name") or "field")
        if field_name in seen:
            continue
        seen.add(field_name)
        normalized.append({
            "name": field_name,
            "type": field.get("type") if field.get("type") in {"uuid", "string", "text", "email", "url", "boolean", "integer", "decimal", "datetime", "enum", "json"} else "string",
            "nullable": bool(field.get("nullable", False)),
            "isRelation": bool(field.get("isRelation", False)),
            "isPrimary": bool(field.get("isPrimary", field_name == "id")),
            "isUnique": bool(field.get("isUnique", field_name == "id")),
            "references": field.get("references"),
        })
    relations = [relation for relation in entity.get("relations", []) if isinstance(relation, dict)]
    return {"name": name, "tableName": table_name, "fields": normalized, "relations": relations}


def relation_field(name: str, target: str) -> dict[str, Any]:
    return {"name": name, "type": "uuid", "nullable": False, "isRelation": True, "isPrimary": False, "isUnique": False, "references": target}


def ensure_reverse_relations(entity: dict[str, Any], entities: dict[str, dict[str, Any]]) -> None:
    for relation in list(entity.get("relations", [])):
        target = entities.get(relation.get("target"))
        if not target:
            continue
        reverse_type = "belongsTo" if relation["type"] == "hasMany" else "hasMany"
        exists = any(item.get("target") == entity["name"] and item.get("foreignKey") == relation["foreignKey"] and item.get("type") == reverse_type for item in target.get("relations", []))
        if not exists:
            target.setdefault("relations", []).append({"type": reverse_type, "target": entity["name"], "foreignKey": relation["foreignKey"], "onDelete": relation.get("onDelete", "restrict")})


def repair_page(page: Any, primary: str, entities: list[str]) -> dict[str, Any]:
    item = page if isinstance(page, dict) else {}
    entity = item.get("boundEntity") if item.get("boundEntity") in entities else primary
    return {
        "name": str(item.get("name") or f"{entity} List"),
        "route": str(item.get("route") or f"/{slugify(entity)}"),
        "layout": item.get("layout") if item.get("layout") in {"list", "detail", "dashboard", "settings"} else "list",
        "boundEntity": entity,
        "components": [component for component in listify(item.get("components"), ["table", "form"]) if component in {"table", "form", "chart", "card"}] or ["table"],
    }


def repair_endpoint(endpoint: Any, primary: str, entities: list[str]) -> dict[str, Any]:
    item = endpoint if isinstance(endpoint, dict) else {}
    entity = item.get("boundEntity") if item.get("boundEntity") in entities else primary
    method = item.get("method") if item.get("method") in {"GET", "POST", "PATCH", "PUT", "DELETE"} else "GET"
    path = str(item.get("path") or f"/api/{pluralize(slugify(entity))}")
    if not path.startswith("/api/"):
        path = "/api/" + path.strip("/")
    return {
        "path": path,
        "method": method,
        "handlerDescription": str(item.get("handlerDescription") or f"{method} {entity} records."),
        "boundEntity": entity,
        "authRequired": bool(item.get("authRequired", True)),
        "rateLimit": bool(item.get("rateLimit", method in {"POST", "PATCH", "PUT", "DELETE"})),
    }


def crud_endpoints(entity: str, auth_required: bool) -> list[dict[str, Any]]:
    table = pluralize(slugify(entity))
    return [
        {"path": f"/api/{table}", "method": "GET", "handlerDescription": f"List {entity} records.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": False},
        {"path": f"/api/{table}", "method": "POST", "handlerDescription": f"Create a {entity} record.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": True},
        {"path": f"/api/{table}/{{id}}", "method": "GET", "handlerDescription": f"Read a {entity} record.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": False},
        {"path": f"/api/{table}/{{id}}", "method": "PATCH", "handlerDescription": f"Update a {entity} record.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": True},
        {"path": f"/api/{table}/{{id}}", "method": "DELETE", "handlerDescription": f"Delete a {entity} record.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": True},
    ]


def repair_permission_matrix(matrix: Any, roles: list[str], entities: list[str]) -> list[dict[str, Any]]:
    existing = [item for item in listify(matrix, []) if isinstance(item, dict)]
    seen = {(item.get("role"), item.get("entity")) for item in existing}
    output = [
        {
            "role": item.get("role") if item.get("role") in roles else "admin",
            "entity": item.get("entity") if item.get("entity") in entities else entities[0],
            "read": bool(item.get("read", True)),
            "write": bool(item.get("write", item.get("role") != "viewer")),
            "delete": bool(item.get("delete", item.get("role") == "admin")),
        }
        for item in existing
        if entities
    ]
    for role in roles:
        for entity in entities:
            if (role, entity) not in seen:
                output.append({"role": role, "entity": entity, "read": True, "write": role != "viewer", "delete": role == "admin"})
    return output


def repair_integration_hooks(hooks: Any, primary: str, entities: list[str]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for hook in listify(hooks, []):
        if not isinstance(hook, dict):
            continue
        integration_id = hook.get("integration") if integration_exists(hook.get("integration")) else "webhook"
        action_id = hook.get("action") if action_exists(integration_id, hook.get("action")) else first_action(integration_id)
        entity = hook.get("entity") if hook.get("entity") in entities else primary
        output.append({
            "integration": integration_id,
            "trigger": str(hook.get("trigger") or "record_updated"),
            "action": action_id,
            "entity": entity,
            "payloadSchema": hook.get("payloadSchema") if isinstance(hook.get("payloadSchema"), dict) else {"id": "uuid", "tenantId": "uuid"},
        })
    return output


def repair_workflows(workflows: Any, primary: str, entities: list[str], intent: dict[str, Any]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for workflow in listify(workflows, []):
        if not isinstance(workflow, dict):
            continue
        trigger = workflow.get("trigger") if isinstance(workflow.get("trigger"), dict) else {}
        entity = trigger.get("entity") if trigger.get("entity") in entities else primary
        integration_id = workflow.get("integration") if integration_exists(workflow.get("integration")) else "webhook"
        action_id = workflow.get("action") if action_exists(integration_id, workflow.get("action")) else first_action(integration_id)
        output.append({
            "name": str(workflow.get("name") or f"Run {integration_id} for {entity}"),
            "trigger": {
                "entity": entity,
                "event": trigger.get("event") if trigger.get("event") in {"created", "updated", "deleted", "status_changed"} else "updated",
                "condition": trigger.get("condition"),
            },
            "integration": integration_id,
            "action": action_id,
            "payload": workflow.get("payload") if isinstance(workflow.get("payload"), dict) else {"recordId": f"{entity}.id", "tenantId": f"{entity}.tenantId"},
        })
    existing_integrations = {workflow["integration"] for workflow in output}
    for integration_id in intent.get("integrations_requested", []):
        if integration_id not in existing_integrations and integration_exists(integration_id):
            output.append({
                "name": f"Send {integration_id} workflow for {primary}",
                "trigger": {"entity": primary, "event": "updated", "condition": None},
                "integration": integration_id,
                "action": first_action(integration_id),
                "payload": {"recordId": f"{primary}.id", "tenantId": f"{primary}.tenantId"},
            })
    return output


def dedupe_routes(endpoints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for endpoint in endpoints:
        key = f"{endpoint['method']}:{endpoint['path']}"
        if key not in seen:
            seen.add(key)
            output.append(endpoint)
    return output


def listify(value: Any, default: list[Any]) -> list[Any]:
    if isinstance(value, list):
        return value
    if value is None:
        return list(default)
    return [value]


def attempt(strategy: str, stage: str, before: Any, after: Any, outcome: str, error_codes: list[str], reason: str | None = None) -> dict[str, Any]:
    return RepairAttempt(
        strategy=strategy,  # type: ignore[arg-type]
        stage=stage,  # type: ignore[arg-type]
        before=snapshot(before),
        after=snapshot(after),
        timestamp=datetime.now(timezone.utc).isoformat(),
        outcome=outcome,  # type: ignore[arg-type]
        errorCodes=error_codes,
        reason=reason,
    ).model_dump()


def snapshot(value: Any) -> Any:
    text = json.dumps(value, sort_keys=True, default=str)
    if len(text) <= 3000:
        return value
    return {"truncated": True, "length": len(text), "preview": text[:3000]}
