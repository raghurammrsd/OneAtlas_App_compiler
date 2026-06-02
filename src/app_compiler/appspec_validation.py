from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from .appspec_models import AppIntent, AppSpec, DataSchema, StageValidationError, StageValidationReport
from .appspec_domain import domain_consistency_issues
from .integration_registry import action_exists, integration_exists


def validate_stage(stage: str, output: Any, context: dict[str, Any] | None = None) -> dict[str, Any]:
    context = context or {}
    if stage == "intent":
        return validate_intent(output)
    if stage == "schema":
        return validate_data_schema(output, context.get("intent"))
    if stage == "appspec":
        return validate_appspec(output, context.get("dataSchema"), context.get("intent"))
    if stage == "runtime":
        return validate_runtime(output)
    return report(stage, [error("unknown_stage", stage, f"No validator is registered for stage '{stage}'.")])


def validate_intent(candidate: Any) -> dict[str, Any]:
    diagnostics: list[StageValidationError] = []
    intent: AppIntent | None = None
    try:
        intent = AppIntent.model_validate(candidate)
    except ValidationError as exc:
        diagnostics.extend(from_pydantic("intent", exc))
    if isinstance(candidate, dict):
        if not candidate.get("appName"):
            diagnostics.append(error("missing_app_name", "intent", "AppIntent.appName is required.", "$.appName"))
        if not isinstance(candidate.get("features"), list):
            diagnostics.append(error("invalid_features", "intent", "AppIntent.features must be a list.", "$.features"))
        if not isinstance(candidate.get("entities"), list):
            diagnostics.append(error("invalid_entities", "intent", "AppIntent.entities must be a list.", "$.entities"))
    if intent:
        if not intent.entities:
            diagnostics.append(error("missing_entities", "intent", "Intent must include at least one entity.", "$.entities"))
        for integration_id in intent.integrations_requested:
            if not integration_exists(integration_id):
                diagnostics.append(error("unregistered_integration", "intent", f"Requested integration '{integration_id}' is not in the registry.", "$.integrations_requested", {"integration": integration_id}))
        diagnostics.extend(domain_errors("intent", intent.model_dump(), intent.entities, "$.entities"))
        if intent.clarification_required and not intent.clarification_question and not intent.clarification_questions:
            diagnostics.append(error("missing_clarification_question", "intent", "A clarification_required intent must include at least one question.", "$.clarification_questions"))
    return report("intent", diagnostics)


def validate_data_schema(candidate: Any, intent: Any | None = None) -> dict[str, Any]:
    diagnostics: list[StageValidationError] = []
    schema: DataSchema | None = None
    try:
        schema = DataSchema.model_validate(candidate)
    except ValidationError as exc:
        diagnostics.extend(from_pydantic("schema", exc))
    if not schema:
        return report("schema", diagnostics)

    names = [entity.name for entity in schema.entities]
    tables = [entity.tableName for entity in schema.entities]
    entity_by_name = {entity.name: entity for entity in schema.entities}
    duplicate_names = sorted({name for name in names if names.count(name) > 1})
    duplicate_tables = sorted({name for name in tables if tables.count(name) > 1})
    for name in duplicate_names:
        diagnostics.append(error("duplicate_entities", "schema", f"Duplicate entity '{name}'.", "$.entities", {"entity": name}))
    for table in duplicate_tables:
        diagnostics.append(error("duplicate_tables", "schema", f"Duplicate tableName '{table}'.", "$.entities", {"tableName": table}))

    diagnostics.extend(domain_errors("schema", intent, names, "$.entities"))

    for index, entity in enumerate(schema.entities):
        if not re.match(r"^[a-z][a-z0-9_]*$", entity.tableName):
            diagnostics.append(error("invalid_table_name", "schema", f"Entity '{entity.name}' tableName must be snake_case.", f"$.entities[{index}].tableName", {"entity": entity.name}))
        fields = [field.name for field in entity.fields]
        for field_name in sorted({field for field in fields if fields.count(field) > 1}):
            diagnostics.append(error("duplicate_fields", "schema", f"Entity '{entity.name}' has duplicate field '{field_name}'.", f"$.entities[{index}].fields", {"entity": entity.name, "field": field_name}))
        if "tenantId" not in fields:
            diagnostics.append(error("missing_tenant_id", "schema", f"Entity '{entity.name}' must include tenantId.", f"$.entities[{index}].fields", {"entity": entity.name}))
        if not any(field.isPrimary for field in entity.fields):
            diagnostics.append(error("missing_primary_key", "schema", f"Entity '{entity.name}' must have a primary key.", f"$.entities[{index}].fields", {"entity": entity.name}))
        for relation_index, relation in enumerate(entity.relations):
            if relation.target not in entity_by_name:
                diagnostics.append(error("relation_target_missing", "schema", f"Relation from '{entity.name}' references missing entity '{relation.target}'.", f"$.entities[{index}].relations[{relation_index}]", {"entity": entity.name, "target": relation.target}))
                continue
            if relation.type in {"belongsTo", "hasOne"} and relation.foreignKey not in fields:
                diagnostics.append(error("relation_foreign_key_missing", "schema", f"Relation '{entity.name}->{relation.target}' requires field '{relation.foreignKey}'.", f"$.entities[{index}].relations[{relation_index}].foreignKey", {"entity": entity.name, "field": relation.foreignKey}))
            if relation.type == "hasMany":
                target_fields = {field.name for field in entity_by_name[relation.target].fields}
                if relation.foreignKey not in target_fields:
                    diagnostics.append(error("relation_foreign_key_missing", "schema", f"hasMany relation '{entity.name}->{relation.target}' requires target field '{relation.foreignKey}'.", f"$.entities[{index}].relations[{relation_index}].foreignKey", {"entity": relation.target, "field": relation.foreignKey}))
            if not has_reverse_relation(schema, entity.name, relation.target, relation.foreignKey, relation.type):
                diagnostics.append(error("relation_not_bidirectional", "schema", f"Relation '{entity.name}->{relation.target}' is not bidirectionally consistent.", f"$.entities[{index}].relations[{relation_index}]", {"entity": entity.name, "target": relation.target, "foreignKey": relation.foreignKey}))
    return report("schema", diagnostics)


def validate_appspec(candidate: Any, data_schema: Any | None = None, intent: Any | None = None) -> dict[str, Any]:
    diagnostics: list[StageValidationError] = []
    spec: AppSpec | None = None
    try:
        spec = AppSpec.model_validate(candidate)
    except ValidationError as exc:
        diagnostics.extend(from_pydantic("appspec", exc))
    if not spec:
        return report("appspec", diagnostics)

    schema_report = validate_data_schema(spec.dataSchema.model_dump(), intent or {"appType": spec.appType})
    diagnostics.extend(
        StageValidationError(**{**item, "stage": "appspec"})
        for item in [*schema_report["errors"], *schema_report["warnings"]]
    )
    entities = {entity.name for entity in spec.dataSchema.entities}
    routes = [f"{endpoint.method}:{endpoint.path}" for endpoint in spec.apiEndpoints]
    for route_key in sorted({route for route in routes if routes.count(route) > 1}):
        diagnostics.append(error("duplicate_route", "appspec", f"Duplicate API route '{route_key}'.", "$.apiEndpoints", {"route": route_key}))

    roles = set(spec.authRules.roles)
    if "admin" not in roles:
        diagnostics.append(error("missing_admin_role", "appspec", "authRules.roles must include admin.", "$.authRules.roles"))
    for permission_index, permission in enumerate(spec.authRules.permissionMatrix):
        if permission.role not in roles:
            diagnostics.append(error("permission_unknown_role", "appspec", f"Permission references unknown role '{permission.role}'.", f"$.authRules.permissionMatrix[{permission_index}]", {"role": permission.role}))
        if permission.entity not in entities:
            diagnostics.append(error("permission_unknown_entity", "appspec", f"Permission references unknown entity '{permission.entity}'.", f"$.authRules.permissionMatrix[{permission_index}]", {"entity": permission.entity}))

    page_entities = {page.boundEntity for page in spec.pages}
    endpoint_entities = {endpoint.boundEntity for endpoint in spec.apiEndpoints}
    for page_index, page in enumerate(spec.pages):
        if page.boundEntity not in entities:
            diagnostics.append(error("page_unknown_entity", "appspec", f"Page '{page.name}' references unknown entity '{page.boundEntity}'.", f"$.pages[{page_index}].boundEntity", {"entity": page.boundEntity, "page": page.name}))
        if not page.route.startswith("/"):
            diagnostics.append(error("invalid_page_route", "appspec", f"Page '{page.name}' route must start with '/'.", f"$.pages[{page_index}].route", {"page": page.name}))
        if page.boundEntity not in endpoint_entities:
            diagnostics.append(error("page_without_api", "appspec", f"Page '{page.name}' has no API endpoint for entity '{page.boundEntity}'.", f"$.pages[{page_index}]", {"entity": page.boundEntity, "page": page.name}))

    methods_by_entity: dict[str, set[str]] = {entity: set() for entity in entities}
    for endpoint_index, endpoint in enumerate(spec.apiEndpoints):
        if endpoint.boundEntity not in entities:
            diagnostics.append(error("endpoint_unknown_entity", "appspec", f"Endpoint '{endpoint.path}' references unknown entity '{endpoint.boundEntity}'.", f"$.apiEndpoints[{endpoint_index}].boundEntity", {"entity": endpoint.boundEntity}))
        if not endpoint.path.startswith("/api/"):
            diagnostics.append(error("invalid_endpoint_path", "appspec", f"Endpoint '{endpoint.path}' must start with /api/.", f"$.apiEndpoints[{endpoint_index}].path"))
        if endpoint.authRequired and not roles:
            diagnostics.append(error("missing_auth_dependencies", "appspec", f"Authenticated endpoint '{endpoint.path}' has no roles configured.", f"$.apiEndpoints[{endpoint_index}]", {"endpoint": endpoint.path}))
        methods_by_entity.setdefault(endpoint.boundEntity, set()).add(endpoint.method)
        if endpoint.boundEntity not in page_entities:
            diagnostics.append(warning("orphan_endpoint", "appspec", f"Endpoint '{endpoint.path}' is not mapped to any page.", f"$.apiEndpoints[{endpoint_index}]", {"endpoint": endpoint.path, "entity": endpoint.boundEntity}))

    for entity_name, methods in methods_by_entity.items():
        if entity_name in entities and not {"GET", "POST"}.issubset(methods):
            diagnostics.append(error("unreachable_crud_flow", "appspec", f"Entity '{entity_name}' needs GET and POST endpoints.", "$.apiEndpoints", {"entity": entity_name, "methods": sorted(methods)}))

    for hook_index, hook in enumerate(spec.integrationHooks):
        if hook.entity not in entities:
            diagnostics.append(error("integration_hook_unknown_entity", "appspec", f"Integration hook references missing entity '{hook.entity}'.", f"$.integrationHooks[{hook_index}].entity", {"entity": hook.entity}))
        if not integration_exists(hook.integration):
            diagnostics.append(error("integration_unregistered", "appspec", f"Integration '{hook.integration}' is not registered.", f"$.integrationHooks[{hook_index}].integration", {"integration": hook.integration}))
        elif not action_exists(hook.integration, hook.action):
            diagnostics.append(error("integration_action_invalid", "appspec", f"Integration '{hook.integration}' does not support action '{hook.action}'.", f"$.integrationHooks[{hook_index}].action", {"integration": hook.integration, "action": hook.action}))

    for workflow_index, workflow in enumerate(spec.workflowStubs):
        if workflow.trigger.entity not in entities:
            diagnostics.append(error("workflow_unknown_entity", "appspec", f"Workflow '{workflow.name}' references missing entity '{workflow.trigger.entity}'.", f"$.workflowStubs[{workflow_index}].trigger.entity", {"entity": workflow.trigger.entity}))
        if workflow.trigger.entity not in endpoint_entities:
            diagnostics.append(error("invalid_runtime_flow", "appspec", f"Workflow '{workflow.name}' has no executable API for trigger entity '{workflow.trigger.entity}'.", f"$.workflowStubs[{workflow_index}]", {"entity": workflow.trigger.entity}))
        if not integration_exists(workflow.integration):
            diagnostics.append(error("workflow_integration_unregistered", "appspec", f"Workflow '{workflow.name}' references unregistered integration '{workflow.integration}'.", f"$.workflowStubs[{workflow_index}].integration", {"integration": workflow.integration}))
        elif not action_exists(workflow.integration, workflow.action):
            diagnostics.append(error("workflow_action_invalid", "appspec", f"Workflow '{workflow.name}' action '{workflow.action}' is not valid for integration '{workflow.integration}'.", f"$.workflowStubs[{workflow_index}].action", {"integration": workflow.integration, "action": workflow.action}))

    requested = set(intent.get("integrations_requested", []) if isinstance(intent, dict) else [])
    workflow_integrations = {workflow.integration for workflow in spec.workflowStubs}
    for integration_id in requested:
        if integration_id not in workflow_integrations:
            diagnostics.append(error("missing_workflow_for_integration", "appspec", f"Requested integration '{integration_id}' needs at least one workflowStub.", "$.workflowStubs", {"integration": integration_id}))
    return report("appspec", diagnostics)


def validate_runtime(candidate: Any) -> dict[str, Any]:
    diagnostics: list[StageValidationError] = []
    if not isinstance(candidate, dict):
        diagnostics.append(error("runtime_not_object", "runtime", "Runtime report must be an object."))
    elif not candidate.get("ok"):
        diagnostics.append(error("runtime_failed", "runtime", "Runtime simulator did not pass.", "$", {"status": candidate.get("status")}))
    return report("runtime", diagnostics)


def domain_errors(stage: str, intent: Any | None, entities: list[str], path: str) -> list[StageValidationError]:
    if not intent:
        return []
    issues = domain_consistency_issues(intent, entities)
    diagnostics: list[StageValidationError] = []
    for entity in issues["forbidden"]:
        diagnostics.append(error(
            "domain_forbidden_entity",
            stage,
            f"Entity '{entity}' conflicts with detected domain '{domain_label(intent)}'.",
            path,
            {"entity": entity, "domain": domain_label(intent)},
        ))
    for entity in issues["missing"]:
        diagnostics.append(error(
            "domain_missing_required_entity",
            stage,
            f"Detected domain '{domain_label(intent)}' requires entity '{entity}'.",
            path,
            {"entity": entity, "domain": domain_label(intent)},
        ))
    return diagnostics


def domain_label(intent: Any) -> str:
    if isinstance(intent, dict):
        return str(intent.get("domain") or intent.get("appType") or "custom")
    return str(getattr(intent, "domain", "") or getattr(intent, "appType", "custom"))


def has_reverse_relation(schema: DataSchema, source: str, target: str, foreign_key: str, relation_type: str) -> bool:
    target_entity = next((entity for entity in schema.entities if entity.name == target), None)
    if not target_entity:
        return False
    expected = "belongsTo" if relation_type == "hasMany" else "hasMany"
    return any(relation.target == source and relation.foreignKey == foreign_key and relation.type == expected for relation in target_entity.relations)


def from_pydantic(stage: str, exc: ValidationError) -> list[StageValidationError]:
    output: list[StageValidationError] = []
    for item in exc.errors():
        path = "$." + ".".join(str(part) for part in item["loc"])
        output.append(error("schema_contract_violation", stage, item["msg"], path, {"type": item["type"]}))
    return output


def error(code: str, stage: str, message: str, path: str = "$", meta: dict[str, Any] | None = None) -> StageValidationError:
    return StageValidationError(errorCode=code, stage=stage, message=message, severity="error", path=path, meta=meta or {})  # type: ignore[arg-type]


def warning(code: str, stage: str, message: str, path: str = "$", meta: dict[str, Any] | None = None) -> StageValidationError:
    return StageValidationError(errorCode=code, stage=stage, message=message, severity="warning", path=path, meta=meta or {})  # type: ignore[arg-type]


def report(stage: str, diagnostics: list[StageValidationError]) -> dict[str, Any]:
    errors = [item for item in diagnostics if item.severity == "error"]
    warnings = [item for item in diagnostics if item.severity == "warning"]
    return StageValidationReport(
        stage=stage,  # type: ignore[arg-type]
        valid=not errors,
        errors=errors,
        warnings=warnings,
    ).model_dump()
