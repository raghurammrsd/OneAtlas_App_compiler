from __future__ import annotations

from typing import Any

from .catalog import COMMON_ENTITIES
from .generator import checkout_endpoint, dashboard_endpoint, login_endpoint, non_visitor_roles
from .refinement import refine_config
from .utils import column, pluralize, singularize, slugify, title_case, unique_by
from .validation import parse_strict_json, validate_config

MAX_REPAIR_PASSES = 4
SYSTEM_TABLES = {"users", "plans", "subscriptions", "payments", "analytics_events", "audit_logs"}


def validate_and_repair(candidate: str | dict[str, Any], max_passes: int = MAX_REPAIR_PASSES) -> dict[str, Any]:
    parsed = parse_strict_json(candidate)
    if not parsed["ok"]:
        return {
            "config": None,
            "validation": {
                "valid": False,
                "errors": parsed["diagnostics"],
                "warnings": [],
                "failureTypes": ["invalid_json"],
                "counts": {"errors": 1, "warnings": 0},
            },
            "repaired": False,
            "passes": 0,
            "repairLog": [],
        }

    config = parsed["value"]
    repair_log = [
        {"pass": 0, "target": item["path"], "action": item["meta"].get("repair", "parse_repair"), "reason": item["code"]}
        for item in parsed["diagnostics"]
    ]
    repaired = bool(parsed["repaired"])
    validation = validate_config(config)

    for repair_pass in range(1, max_passes + 1):
        if validation["valid"]:
            break
        actions = apply_repairs(config, validation, repair_pass)
        if not actions:
            break
        repaired = True
        repair_log.extend(actions)
        config, refine_actions = refine_config(config)
        repair_log.extend(
            {"pass": repair_pass, "target": "refinement", "action": action, "reason": "post_repair_normalization"}
            for action in refine_actions
        )
        validation = validate_config(config)

    return {
        "config": config,
        "validation": validation,
        "repaired": repaired,
        "passes": max([entry["pass"] for entry in repair_log], default=0),
        "repairLog": repair_log,
    }


def apply_repairs(config: dict[str, Any], validation: dict[str, Any], repair_pass: int) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    for diagnostic in validation["errors"]:
        code = diagnostic["code"]
        meta = diagnostic.get("meta", {})
        if code in {"missing_referenced_table", "source_column_missing_table", "endpoint_missing_table", "endpoint_output_missing_table", "auth_user_table_missing", "missing_auth_users_table", "payment_schema_incomplete"}:
            table = meta.get("table")
            if table and ensure_table(config, table):
                actions.append(log(repair_pass, f"database.{table}", f"added_table:{table}", code))
        elif code in {"missing_referenced_column", "source_column_missing_column", "ui_field_missing_in_table"}:
            table, col = meta.get("table"), meta.get("column")
            if table and col and ensure_column(config, table, col):
                actions.append(log(repair_pass, f"database.{table}.{col}", f"added_column:{table}.{col}", code))
        elif code in {"endpoint_unknown_role", "page_unknown_role", "missing_admin_role"}:
            role = meta.get("role") or "admin"
            if ensure_role(config, role):
                actions.append(log(repair_pass, f"auth.roles.{role}", f"added_role:{role}", code))
        elif code == "endpoint_empty_roles":
            endpoint = find_endpoint(config, meta.get("endpoint"))
            if endpoint:
                endpoint["roles"] = ["admin"]
                actions.append(log(repair_pass, f"api.{endpoint['id']}.roles", "filled_endpoint_roles:admin", code))
        elif code == "page_empty_roles":
            page = find_page(config, meta.get("page"))
            if page:
                page["allowedRoles"] = ["admin"] if page.get("requiresAuth") else ["visitor"]
                actions.append(log(repair_pass, f"ui.{page['id']}.allowedRoles", "filled_page_roles", code))
        elif code in {"ui_missing_data_source", "ui_missing_submit_endpoint", "missing_billing_endpoint"}:
            endpoint_id = meta.get("endpoint")
            if endpoint_id and ensure_endpoint(config, endpoint_id):
                actions.append(log(repair_pass, f"api.endpoints.{endpoint_id}", f"added_endpoint:{endpoint_id}", code))
        elif code == "ui_form_field_not_in_endpoint":
            endpoint = find_endpoint(config, meta.get("endpoint"))
            if endpoint:
                table = endpoint.get("handler", {}).get("table")
                field = meta.get("field")
                if table and field:
                    ensure_column(config, table, field)
                    endpoint["input"]["fields"].append({"name": field, "type": "string", "required": False, "sourceColumn": f"{table}.{field}"})
                    actions.append(log(repair_pass, f"api.{endpoint['id']}.input.{field}", f"added_input_field:{field}", code))
        elif code == "missing_login_page":
            if ensure_login_page(config):
                actions.append(log(repair_pass, "ui.pages.login", "added_login_page", code))
        elif code == "missing_id_column":
            table = meta.get("table")
            if table and ensure_column(config, table, "id", {"type": "uuid", "required": True, "unique": True}):
                actions.append(log(repair_pass, f"database.{table}.id", "added_id_column", code))
        elif code == "unreachable_crud_flow":
            table = meta.get("table")
            if table:
                created = []
                for endpoint_id in [f"list_{table}", f"create_{table}"]:
                    if ensure_endpoint(config, endpoint_id):
                        created.append(endpoint_id)
                if created:
                    actions.append(log(repair_pass, f"api.endpoints.{table}", f"added_crud_endpoints:{','.join(created)}", code))
    return actions


def ensure_table(config: dict[str, Any], table_name: str) -> bool:
    config.setdefault("database", {"provider": "sqlite-compatible", "migrationMode": "create_if_missing", "tables": []})
    config["database"].setdefault("tables", [])
    if any(table.get("name") == table_name for table in config["database"]["tables"]):
        return False
    config["database"]["tables"].append(table_from_template(table_name, auth_required=bool(config.get("auth", {}).get("required"))))
    if table_name == "users":
        config.setdefault("auth", {})["userTable"] = "users"
    return True


def ensure_column(config: dict[str, Any], table_name: str, col_name: str, overrides: dict[str, Any] | None = None) -> bool:
    overrides = overrides or {}
    ensure_table(config, table_name)
    table = next(table for table in config["database"]["tables"] if table["name"] == table_name)
    if any(existing.get("name") == col_name for existing in table["columns"]):
        return False
    reference = overrides.get("references")
    if not reference and col_name.endswith("_id"):
        reference = f"{pluralize(col_name[:-3])}.id"
    table["columns"].append(column(col_name, **{**overrides, "references": reference}))
    if reference:
        table.setdefault("indexes", []).append({"name": f"{table_name}_{col_name}_idx", "columns": [col_name], "unique": False})
    table["columns"] = unique_by(table["columns"], lambda item: item["name"])
    table["indexes"] = unique_by(table.get("indexes", []), lambda item: item["name"])
    return True


def ensure_role(config: dict[str, Any], role_id: str) -> bool:
    config.setdefault("auth", {"roles": [], "permissionMatrix": []})
    config["auth"].setdefault("roles", [])
    if any(role.get("id") == role_id for role in config["auth"]["roles"]):
        return False
    privileged = role_id == "admin" or "manager" in role_id
    config["auth"]["roles"].append({
        "id": role_id,
        "label": title_case(role_id),
        "privileged": privileged,
        "defaultRoute": "/" if role_id == "visitor" else "/dashboard",
    })
    config["auth"].setdefault("permissionMatrix", [])
    for table in config.get("database", {}).get("tables", []):
        config["auth"]["permissionMatrix"].append({
            "id": f"{role_id}:{table['name']}:read:own",
            "role": role_id,
            "resource": table["name"],
            "actions": ["create", "read", "update"] if role_id != "visitor" else ["read"],
            "scope": "any" if role_id == "admin" else "public" if role_id == "visitor" else "own",
        })
    return True


def ensure_endpoint(config: dict[str, Any], endpoint_id: str) -> bool:
    config.setdefault("api", {"basePath": "/api", "style": "rest", "endpoints": []})
    config["api"].setdefault("endpoints", [])
    if any(endpoint.get("id") == endpoint_id for endpoint in config["api"]["endpoints"]):
        return False
    if endpoint_id == "auth_login":
        ensure_table(config, "users")
        ensure_role(config, "visitor")
        config["api"]["endpoints"].append(login_endpoint())
        return True
    if endpoint_id == "dashboard_summary":
        config["api"]["endpoints"].append(dashboard_endpoint(config["auth"]))
        return True
    if endpoint_id == "billing_checkout":
        ensure_table(config, "plans")
        ensure_table(config, "subscriptions")
        ensure_table(config, "payments")
        config["api"]["endpoints"].append(checkout_endpoint(config["auth"]))
        return True
    match = endpoint_id.split("_", 1)
    if len(match) != 2:
        return False
    action, suffix = match
    table_name = suffix if action in {"list", "create"} else pluralize(suffix)
    ensure_table(config, table_name)
    table = next(table for table in config["database"]["tables"] if table["name"] == table_name)
    config["api"]["endpoints"].append(endpoint_for_action(table, action, config["auth"]))
    return True


def ensure_login_page(config: dict[str, Any]) -> bool:
    config.setdefault("ui", {"renderer": "vanilla_runtime", "theme": {"density": "compact", "colorMode": "light", "primary": "#2457c5", "accent": "#0f766e"}, "navigation": [], "pages": []})
    config["ui"].setdefault("pages", [])
    if any(page.get("id") == "login" for page in config["ui"]["pages"]):
        return False
    ensure_endpoint(config, "auth_login")
    config["ui"]["pages"].append({
        "id": "login",
        "path": "/login",
        "title": "Login",
        "layout": "centered_form",
        "requiresAuth": False,
        "allowedRoles": ["visitor"],
        "components": [{
            "id": "login_form",
            "type": "form",
            "fields": ["email", "password"],
            "dataSource": None,
            "submitEndpoint": "auth_login",
            "state": {"successRoute": "/dashboard"},
        }],
    })
    return True


def table_from_template(table_name: str, auth_required: bool) -> dict[str, Any]:
    template = None
    for entity in COMMON_ENTITIES.values():
        if pluralize(slugify(entity["id"])) == table_name:
            template = entity
            break
    if template is None:
        template = {
            "id": title_case(table_name),
            "description": f"Repaired table '{table_name}'.",
            "fields": [column("name", required=True), column("status", type="enum", default="active")],
        }
    cols = [column("id", type="uuid", required=True, unique=True), *template["fields"]]
    ownership = "system" if table_name in SYSTEM_TABLES else "owner_user" if auth_required else "public"
    if ownership == "owner_user":
        cols.append(column("owner_user_id", type="uuid", references="users.id", required=False))
    cols.extend([column("created_at", type="datetime", required=True, default="now"), column("updated_at", type="datetime", required=True, default="now")])
    return {
        "name": table_name,
        "entity": template["id"],
        "description": template["description"],
        "ownership": ownership,
        "columns": unique_by(cols, lambda item: item["name"]),
        "indexes": [],
        "seed": [{"name": "free", "price": 0, "billing_interval": "monthly", "features": ["core"]}] if table_name == "plans" else [],
    }


def endpoint_for_action(table: dict[str, Any], action: str, auth: dict[str, Any]) -> dict[str, Any]:
    table_name = table["name"]
    singular = singularize(table_name)
    fields = [
        {"name": col["name"], "type": col["type"], "required": bool(col["required"] if action == "create" else False), "sourceColumn": f"{table_name}.{col['name']}"}
        for col in table["columns"]
        if col["name"] not in {"id", "created_at", "updated_at", "owner_user_id"}
    ]
    roles = non_visitor_roles(auth)
    if action == "list":
        return {"id": f"list_{table_name}", "method": "GET", "path": f"/api/{table_name}", "description": f"List {table_name}.", "auth": auth["required"], "roles": roles, "input": {"contentType": "query", "fields": []}, "output": {"type": "collection", "table": table_name}, "handler": {"action": "list", "table": table_name, "recordScope": "own_or_privileged"}, "validations": ["role scope is enforced"]}
    if action == "create":
        return {"id": f"create_{table_name}", "method": "POST", "path": f"/api/{table_name}", "description": f"Create {singular}.", "auth": auth["required"], "roles": roles, "input": {"contentType": "application/json", "fields": fields}, "output": {"type": "record", "table": table_name}, "handler": {"action": "create", "table": table_name, "recordScope": "own"}, "validations": [f"{field['name']} is required" for field in fields if field["required"]]}
    method = "PATCH" if action == "update" else "DELETE" if action == "delete" else "GET"
    handler_action = "read" if action == "get" else action
    return {"id": f"{action}_{singular}", "method": method, "path": f"/api/{table_name}/:id", "description": f"{title_case(action)} {singular}.", "auth": auth["required"], "roles": roles, "input": {"contentType": "application/json" if method == "PATCH" else "path", "fields": [{"name": "id", "type": "uuid", "required": True, "sourceColumn": f"{table_name}.id"}, *(fields if method == "PATCH" else [])]}, "output": {"type": "action" if method == "DELETE" else "record", "table": table_name}, "handler": {"action": handler_action, "table": table_name, "recordScope": "own_or_privileged"}, "validations": ["id must exist"]}


def find_endpoint(config: dict[str, Any], endpoint_id: str | None) -> dict[str, Any] | None:
    return next((endpoint for endpoint in config.get("api", {}).get("endpoints", []) if endpoint.get("id") == endpoint_id), None)


def find_page(config: dict[str, Any], page_id: str | None) -> dict[str, Any] | None:
    return next((page for page in config.get("ui", {}).get("pages", []) if page.get("id") == page_id), None)


def log(repair_pass: int, target: str, action: str, reason: str) -> dict[str, Any]:
    return {"pass": repair_pass, "target": target, "action": action, "reason": reason}
