from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from .models import BuildConfig


def parse_strict_json(candidate: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(candidate, dict):
        return {"ok": True, "value": candidate, "repaired": False, "diagnostics": []}
    try:
        return {"ok": True, "value": json.loads(candidate), "repaired": False, "diagnostics": []}
    except json.JSONDecodeError as first_error:
        repaired = repair_json_text(candidate)
        try:
            return {
                "ok": True,
                "value": json.loads(repaired),
                "repaired": True,
                "diagnostics": [{
                    "severity": "warning",
                    "code": "invalid_json_repaired",
                    "path": "$",
                    "message": str(first_error),
                    "meta": {"repair": "removed markdown fences, comments, and trailing commas"},
                }],
            }
        except json.JSONDecodeError as second_error:
            return {
                "ok": False,
                "value": None,
                "repaired": False,
                "diagnostics": [{
                    "severity": "error",
                    "code": "invalid_json",
                    "path": "$",
                    "message": str(second_error),
                    "meta": {"originalMessage": str(first_error)},
                }],
            }


def repair_json_text(candidate: str) -> str:
    text = str(candidate or "").strip()
    text = re.sub(r"^```(?:json)?", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"```$", "", text).strip()
    text = re.sub(r"/\*[\s\S]*?\*/", "", text)
    text = re.sub(r"(^|\s)//.*$", "", text, flags=re.MULTILINE)
    text = re.sub(r",\s*([}\]])", r"\1", text)
    return text.strip()


def validate_config(config: dict[str, Any]) -> dict[str, Any]:
    diagnostics: list[dict[str, Any]] = []
    try:
        BuildConfig.model_validate(config)
    except ValidationError as exc:
        for error in exc.errors():
            diagnostics.append({
                "severity": "error",
                "code": "contract_violation",
                "path": "$." + ".".join(str(item) for item in error["loc"]),
                "message": error["msg"],
                "meta": {"type": error["type"]},
            })
    diagnostics.extend(cross_layer_diagnostics(config))
    errors = [item for item in diagnostics if item["severity"] == "error"]
    warnings = [item for item in diagnostics if item["severity"] == "warning"]
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "diagnostics": diagnostics,
        "report": build_validation_report(config, diagnostics),
        "failureTypes": sorted(set(item["code"] for item in errors)),
        "counts": {"errors": len(errors), "warnings": len(warnings)},
    }


def cross_layer_diagnostics(config: dict[str, Any]) -> list[dict[str, Any]]:
    diagnostics: list[dict[str, Any]] = []

    def add(severity: str, code: str, path: str, message: str, meta: dict[str, Any] | None = None) -> None:
        diagnostics.append({"severity": severity, "code": code, "path": path, "message": message, "meta": meta or {}})

    if not isinstance(config, dict):
        add("error", "not_object", "$", "Config must be a JSON object.")
        return diagnostics
    if not all(key in config for key in ["database", "api", "auth", "ui", "logic"]):
        return diagnostics

    table_columns = database_lookup(config)
    tables = set(table_columns)
    roles = {role.get("id") for role in config.get("auth", {}).get("roles", [])}
    endpoints = {endpoint.get("id"): endpoint for endpoint in config.get("api", {}).get("endpoints", [])}
    pages = {page.get("id") for page in config.get("ui", {}).get("pages", [])}

    table_names = [table.get("name") for table in config.get("database", {}).get("tables", [])]
    duplicate_tables = sorted({name for name in table_names if table_names.count(name) > 1 and name})
    for table in duplicate_tables:
        add("error", "duplicate_entities", "$.database.tables", f"Duplicate table/entity mapping '{table}'.", {"table": table})

    for table_index, table in enumerate(config.get("database", {}).get("tables", [])):
        table_name = table.get("name")
        columns = {col.get("name") for col in table.get("columns", [])}
        if "id" not in columns:
            add("error", "missing_id_column", f"$.database.tables[{table_index}].columns", f"Table '{table_name}' must include id.", {"table": table_name, "column": "id"})
        if table.get("ownership") == "owner_user" and "owner_user_id" not in columns:
            add("error", "inconsistent_ownership_model", f"$.database.tables[{table_index}].ownership", f"Owner-scoped table '{table_name}' needs owner_user_id.", {"table": table_name})
        if table.get("ownership") == "public" and "owner_user_id" in columns:
            add("warning", "inconsistent_ownership_model", f"$.database.tables[{table_index}].ownership", f"Public table '{table_name}' should not require owner_user_id.", {"table": table_name})
        for column_index, col in enumerate(table.get("columns", [])):
            ref = col.get("references")
            if ref:
                parsed = parse_column_ref(ref)
                if not parsed:
                    add("error", "invalid_reference_format", f"$.database.tables[{table_index}].columns[{column_index}].references", f"Reference '{ref}' must use table.column format.", {"reference": ref})
                elif parsed["table"] not in tables:
                    add("error", "missing_referenced_table", f"$.database.tables[{table_index}].columns[{column_index}].references", f"Column '{table_name}.{col.get('name')}' references missing table '{parsed['table']}'.", {"table": parsed["table"], "column": parsed["column"]})
                elif parsed["column"] not in table_columns[parsed["table"]]:
                    add("error", "missing_referenced_column", f"$.database.tables[{table_index}].columns[{column_index}].references", f"Column '{table_name}.{col.get('name')}' references missing column '{parsed['table']}.{parsed['column']}'.", {"table": parsed["table"], "column": parsed["column"]})

    if config.get("auth", {}).get("required"):
        if "admin" not in roles:
            add("error", "missing_admin_role", "$.auth.roles", "Auth-required apps need an admin role.", {"role": "admin"})
        if "users" not in tables:
            add("error", "missing_auth_users_table", "$.database.tables", "Auth-required apps need a users table.", {"table": "users"})
        if "login" not in pages:
            add("error", "missing_login_page", "$.ui.pages", "Auth-required apps need a login page.", {"page": "login"})
    user_table = config.get("auth", {}).get("userTable")
    if user_table and user_table not in tables:
        add("error", "auth_user_table_missing", "$.auth.userTable", f"auth.userTable '{user_table}' does not exist.", {"table": user_table})

    permission_roles = {permission.get("role") for permission in config.get("auth", {}).get("permissionMatrix", [])}
    for role in roles:
        if role != "visitor" and role not in permission_roles:
            add("warning", "rbac_inconsistency", "$.auth.permissionMatrix", f"Role '{role}' has no permission matrix entries.", {"role": role})

    route_keys: set[str] = set()
    for endpoint_index, endpoint in enumerate(config.get("api", {}).get("endpoints", [])):
        endpoint_id = endpoint.get("id")
        route_key = f"{endpoint.get('method')}:{endpoint.get('path')}"
        if route_key in route_keys:
            add("error", "duplicate_route", f"$.api.endpoints[{endpoint_index}]", f"Duplicate route '{route_key}'.", {"endpoint": endpoint_id})
        route_keys.add(route_key)
        if not str(endpoint.get("path", "")).startswith("/api/"):
            add("error", "invalid_endpoint_path", f"$.api.endpoints[{endpoint_index}].path", f"Endpoint '{endpoint_id}' path must start with /api/.", {"endpoint": endpoint_id})
        for role in endpoint.get("roles", []):
            if role not in roles:
                add("error", "endpoint_unknown_role", f"$.api.endpoints[{endpoint_index}].roles", f"Endpoint '{endpoint_id}' references missing role '{role}'.", {"endpoint": endpoint_id, "role": role})
        if endpoint.get("auth") and not endpoint.get("roles"):
            add("error", "endpoint_empty_roles", f"$.api.endpoints[{endpoint_index}].roles", f"Authenticated endpoint '{endpoint_id}' needs roles.", {"endpoint": endpoint_id})
        handler_table = endpoint.get("handler", {}).get("table")
        if handler_table and handler_table not in tables:
            add("error", "endpoint_missing_table", f"$.api.endpoints[{endpoint_index}].handler.table", f"Endpoint '{endpoint_id}' references missing table '{handler_table}'.", {"endpoint": endpoint_id, "table": handler_table})
        output_table = endpoint.get("output", {}).get("table")
        if output_table and output_table not in tables:
            add("error", "endpoint_output_missing_table", f"$.api.endpoints[{endpoint_index}].output.table", f"Endpoint '{endpoint_id}' outputs missing table '{output_table}'.", {"endpoint": endpoint_id, "table": output_table})
        for field_index, field in enumerate(endpoint.get("input", {}).get("fields", [])):
            source_column = field.get("sourceColumn")
            if source_column:
                validate_source_column(source_column, table_columns, f"$.api.endpoints[{endpoint_index}].input.fields[{field_index}].sourceColumn", endpoint_id, add)

    endpoint_ids = set(endpoints)
    used_endpoint_ids = set()

    for page_index, page in enumerate(config.get("ui", {}).get("pages", [])):
        for role in page.get("allowedRoles", []):
            if role not in roles:
                add("error", "page_unknown_role", f"$.ui.pages[{page_index}].allowedRoles", f"Page '{page.get('id')}' references missing role '{role}'.", {"page": page.get("id"), "role": role})
        if page.get("requiresAuth") and not page.get("allowedRoles"):
            add("error", "page_empty_roles", f"$.ui.pages[{page_index}].allowedRoles", f"Authenticated page '{page.get('id')}' needs roles.", {"page": page.get("id")})
        for component_index, component in enumerate(page.get("components", [])):
            base = f"$.ui.pages[{page_index}].components[{component_index}]"
            if component.get("dataSource") and component["dataSource"] not in endpoints:
                add("error", "ui_missing_data_source", f"{base}.dataSource", f"Component '{component.get('id')}' references missing endpoint '{component['dataSource']}'.", {"component": component.get("id"), "endpoint": component["dataSource"]})
            elif component.get("dataSource"):
                used_endpoint_ids.add(component["dataSource"])
            if component.get("submitEndpoint") and component["submitEndpoint"] not in endpoints:
                add("error", "ui_missing_submit_endpoint", f"{base}.submitEndpoint", f"Component '{component.get('id')}' references missing submit endpoint '{component['submitEndpoint']}'.", {"component": component.get("id"), "endpoint": component["submitEndpoint"]})
            elif component.get("submitEndpoint"):
                used_endpoint_ids.add(component["submitEndpoint"])
            endpoint = endpoints.get(component.get("submitEndpoint"))
            if component.get("type") == "form" and endpoint:
                accepted = {field.get("name") for field in endpoint.get("input", {}).get("fields", [])}
                for field in component.get("fields", []):
                    if field not in accepted:
                        add("error", "ui_form_field_not_in_endpoint", f"{base}.fields", f"Form field '{field}' is not accepted by endpoint '{endpoint.get('id')}'.", {"component": component.get("id"), "endpoint": endpoint.get("id"), "field": field})
            if component.get("type") == "data_table" and component.get("dataSource") in endpoints:
                endpoint = endpoints[component["dataSource"]]
                output_table = endpoint.get("output", {}).get("table")
                if output_table and output_table in table_columns:
                    for field in component.get("fields", []):
                        if field not in table_columns[output_table]:
                            add("error", "ui_field_missing_in_table", f"{base}.fields", f"Table component field '{field}' is not in '{output_table}'.", {"component": component.get("id"), "table": output_table, "column": field})

    nav_page_ids = pages
    for nav_index, item in enumerate(config.get("ui", {}).get("navigation", [])):
        if item.get("pageId") not in nav_page_ids:
            add("warning", "navigation_missing_page", f"$.ui.navigation[{nav_index}].pageId", f"Navigation references missing page '{item.get('pageId')}'.", {"page": item.get("pageId")})

    for table in config.get("database", {}).get("tables", []):
        if table.get("ownership") == "owner_user":
            if f"list_{table['name']}" not in endpoint_ids or f"create_{table['name']}" not in endpoint_ids:
                add("error", "unreachable_crud_flow", "$.api.endpoints", f"Owner-scoped table '{table['name']}' needs list/create endpoints.", {"table": table["name"]})

    for endpoint in config.get("api", {}).get("endpoints", []):
        if endpoint["id"].startswith(("list_", "create_")) and endpoint["handler"].get("table") not in {"users", "plans", "subscriptions", "payments", "analytics_events"} and endpoint["id"] not in used_endpoint_ids:
            add("warning", "orphan_endpoint", "$.api.endpoints", f"Endpoint '{endpoint['id']}' is not mapped to a visible page component.", {"endpoint": endpoint["id"]})

    premium = "billing_checkout" in endpoint_ids or any(rule.get("id") == "premium_gate" for rule in config.get("logic", {}).get("rules", []))
    if premium:
        for table in ["plans", "subscriptions", "payments"]:
            if table not in tables:
                add("error", "payment_schema_incomplete", "$.database.tables", f"Premium/payment behavior requires '{table}' table.", {"table": table})
        if "billing_checkout" not in endpoint_ids:
            add("error", "missing_billing_endpoint", "$.api.endpoints", "Payment behavior requires billing_checkout endpoint.", {"endpoint": "billing_checkout"})
    if "dashboard_summary" not in endpoint_ids:
        add("warning", "missing_dashboard_endpoint", "$.api.endpoints", "No dashboard_summary endpoint was generated.", {"endpoint": "dashboard_summary"})
    return diagnostics


def build_validation_report(config: dict[str, Any], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    groups = [
        ("strict_contract", ["contract_violation"]),
        ("foreign_key_integrity", ["invalid_reference_format", "missing_referenced_table", "missing_referenced_column", "invalid_source_column", "source_column_missing_table", "source_column_missing_column"]),
        ("api_database_consistency", ["endpoint_missing_table", "endpoint_output_missing_table", "payment_schema_incomplete", "missing_billing_endpoint"]),
        ("ui_route_mapping", ["ui_missing_data_source", "ui_missing_submit_endpoint", "ui_form_field_not_in_endpoint", "ui_field_missing_in_table", "navigation_missing_page"]),
        ("auth_dependencies", ["missing_admin_role", "missing_auth_users_table", "missing_login_page", "auth_user_table_missing", "missing_user_table_binding"]),
        ("rbac_consistency", ["endpoint_unknown_role", "page_unknown_role", "endpoint_empty_roles", "page_empty_roles", "rbac_inconsistency"]),
        ("crud_reachability", ["unreachable_crud_flow", "orphan_endpoint"]),
        ("ownership_models", ["inconsistent_ownership_model"]),
        ("duplicate_entities", ["duplicate_entities", "duplicate_route"]),
        ("schema_evolution", ["invalid_schema_evolution"]),
    ]
    checks = []
    for name, codes in groups:
        related = [item for item in diagnostics if item["code"] in codes]
        errors = [item for item in related if item["severity"] == "error"]
        warnings = [item for item in related if item["severity"] == "warning"]
        checks.append({
            "name": name,
            "status": "failed" if errors else "warning" if warnings else "passed",
            "errors": len(errors),
            "warnings": len(warnings),
            "diagnostics": related,
        })
    return {
        "summary": {
            "totalChecks": len(checks),
            "passed": sum(1 for check in checks if check["status"] == "passed"),
            "warnings": sum(1 for check in checks if check["status"] == "warning"),
            "failed": sum(1 for check in checks if check["status"] == "failed"),
            "tables": len(config.get("database", {}).get("tables", [])) if isinstance(config, dict) else 0,
            "endpoints": len(config.get("api", {}).get("endpoints", [])) if isinstance(config, dict) else 0,
            "pages": len(config.get("ui", {}).get("pages", [])) if isinstance(config, dict) else 0,
        },
        "checks": checks,
    }


def database_lookup(config: dict[str, Any]) -> dict[str, set[str]]:
    lookup: dict[str, set[str]] = {}
    for table in config.get("database", {}).get("tables", []):
        lookup[table.get("name")] = {column.get("name") for column in table.get("columns", [])}
    return lookup


def parse_column_ref(reference: str) -> dict[str, str] | None:
    match = re.match(r"^([a-z0-9_]+)\.([a-z0-9_]+)$", str(reference or ""))
    if not match:
        return None
    return {"table": match.group(1), "column": match.group(2)}


def validate_source_column(source_column: str, table_columns: dict[str, set[str]], path: str, endpoint: str, add) -> None:
    parsed = parse_column_ref(source_column)
    if not parsed:
        add("error", "invalid_source_column", path, f"Endpoint '{endpoint}' sourceColumn '{source_column}' must use table.column format.", {"endpoint": endpoint, "sourceColumn": source_column})
    elif parsed["table"] not in table_columns:
        add("error", "source_column_missing_table", path, f"Endpoint '{endpoint}' references missing source table '{parsed['table']}'.", {"endpoint": endpoint, "table": parsed["table"], "column": parsed["column"]})
    elif parsed["column"] not in table_columns[parsed["table"]]:
        add("error", "source_column_missing_column", path, f"Endpoint '{endpoint}' references missing source column '{parsed['table']}.{parsed['column']}'.", {"endpoint": endpoint, "table": parsed["table"], "column": parsed["column"]})
