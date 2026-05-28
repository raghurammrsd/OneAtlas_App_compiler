from __future__ import annotations

from typing import Any

from .utils import column, pluralize, singularize, slugify, stable_hash, title_case, unique_by

SYSTEM_TABLES = {"users", "plans", "subscriptions", "payments", "analytics_events", "audit_logs"}


def generate_config(intent: dict[str, Any], architecture: dict[str, Any], mode: str = "standard", previous_config: dict[str, Any] | None = None) -> dict[str, Any]:
    database = generate_database(architecture)
    auth = generate_auth(architecture, database)
    api = generate_api(database, auth)
    ui = generate_ui(database, api, auth)
    logic = generate_logic(intent, architecture, database, api)

    config: dict[str, Any] = {
        "schemaVersion": "1.0.0",
        "compiler": {
            "name": "NL App Compiler",
            "version": "1.0.0",
            "pipeline": [
                "intent_extraction",
                "system_design",
                "schema_generation",
                "refinement",
                "validation",
                "repair",
                "runtime_execution",
            ],
            "deterministic": True,
        },
        "buildId": "pending",
        "source": {
            "inputHash": intent["inputHash"],
            "prompt": intent["rawPrompt"],
            "previousBuildId": previous_config.get("buildId") if isinstance(previous_config, dict) else None,
            "assumptions": architecture["assumptions"],
            "conflicts": architecture["conflicts"],
            "clarificationsNeeded": architecture["clarificationQuestions"],
        },
        "app": {
            "name": architecture["app"]["name"],
            "slug": architecture["app"]["slug"],
            "productType": architecture["app"]["productType"],
            "description": architecture["app"]["description"],
        },
        "intent": {
            "stage": intent["stage"],
            "domain": intent["domain"],
            "features": intent["features"],
            "roles": intent["roles"],
            "entities": [entity["id"] for entity in intent["entities"]],
            "businessRules": intent["businessRules"],
            "ambiguity": intent["ambiguity"],
        },
        "architecture": {
            "domain": architecture["domain"],
            "authRequired": architecture["authRequired"],
            "roles": architecture["roles"],
            "primaryEntities": architecture["primaryEntities"],
            "flows": architecture["flows"],
            "qualityControls": architecture["qualityControls"],
        },
        "database": database,
        "api": api,
        "auth": auth,
        "ui": ui,
        "logic": logic,
        "runtime": {
            "engine": "in_memory_fastapi_simulator",
            "entrypoint": "execute_runtime(config)",
            "requiredChecks": [
                "all_pages_resolve_endpoints",
                "all_endpoints_resolve_tables",
                "role_access_enforced",
                "sample_crud_executes",
            ],
            "status": "not_executed",
        },
        "quality": {
            "mode": mode,
            "costStrategy": "Use deterministic local stages first; reserve expensive model calls for unresolved ambiguity or repeated repair failure.",
            "costProxy": {
                "stageCount": 7,
                "deterministicOperations": len(database["tables"]) + len(api["endpoints"]) + len(ui["pages"]),
                "estimatedLlmCalls": 0,
            },
        },
    }
    config["buildId"] = stable_hash(build_hash_payload(config))
    return config


def build_hash_payload(config: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in config.items()
        if key not in {"buildId"}
    }


def generate_database(architecture: dict[str, Any]) -> dict[str, Any]:
    tables: list[dict[str, Any]] = []
    for entity in architecture["entities"]:
        table_name = pluralize(slugify(entity["id"]))
        columns = [
            column("id", type="uuid", required=True, unique=True),
            *entity["fields"],
        ]
        if entity["ownership"] == "owner_user":
            columns.append(column("owner_user_id", type="uuid", references="users.id", required=True))
        columns.extend([
            column("created_at", type="datetime", required=True, default="now"),
            column("updated_at", type="datetime", required=True, default="now"),
        ])
        columns = unique_by(columns, lambda item: item["name"])
        tables.append({
            "name": table_name,
            "entity": entity["id"],
            "description": entity["description"],
            "ownership": entity["ownership"],
            "columns": columns,
            "indexes": build_indexes(table_name, columns),
            "seed": seed_for_table(table_name),
        })
    return {
        "provider": "sqlite-compatible",
        "migrationMode": "create_if_missing",
        "tables": sorted(tables, key=lambda table: table["name"]),
    }


def build_indexes(table_name: str, columns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    indexes: list[dict[str, Any]] = []
    for col in columns:
        if col.get("unique"):
            indexes.append({"name": f"{table_name}_{col['name']}_unique", "columns": [col["name"]], "unique": True})
        if col.get("references") or col["name"].endswith("_id"):
            indexes.append({"name": f"{table_name}_{col['name']}_idx", "columns": [col["name"]], "unique": False})
    return sorted(unique_by(indexes, lambda item: item["name"]), key=lambda item: item["name"])


def seed_for_table(table_name: str) -> list[dict[str, Any]]:
    if table_name == "plans":
        return [
            {"name": "free", "price": 0, "billing_interval": "monthly", "features": ["core"]},
            {"name": "premium", "price": 29, "billing_interval": "monthly", "features": ["premium", "analytics"]},
        ]
    if table_name == "users":
        return [
            {"email": "admin@example.test", "name": "Admin User", "role": "admin", "plan": "premium", "status": "active"},
            {"email": "member@example.test", "name": "Member User", "role": "member", "plan": "free", "status": "active"},
        ]
    return []


def generate_auth(architecture: dict[str, Any], database: dict[str, Any]) -> dict[str, Any]:
    roles = unique_by(architecture["roles"], lambda role: role["id"])
    if architecture["authRequired"] and not any(role["id"] == "visitor" for role in roles):
        roles.append({"id": "visitor", "label": "Visitor", "privileged": False, "accessModel": "anonymous_read"})
    auth_roles = [
        {
            "id": role["id"],
            "label": role["label"],
            "privileged": bool(role["privileged"]),
            "defaultRoute": "/" if role["id"] == "visitor" else "/dashboard",
        }
        for role in roles
    ]
    permission_matrix = architecture["permissions"]
    user_table = "users" if any(table["name"] == "users" for table in database["tables"]) else None
    return {
        "required": architecture["authRequired"],
        "providers": ["email_password"] if architecture["authRequired"] else ["anonymous"],
        "session": {"strategy": "signed_http_only_cookie", "ttlMinutes": 720},
        "roles": sorted(auth_roles, key=lambda role: role["id"]),
        "permissionMatrix": sorted(permission_matrix, key=lambda item: item["id"]),
        "userTable": user_table,
    }


def generate_api(database: dict[str, Any], auth: dict[str, Any]) -> dict[str, Any]:
    endpoints: list[dict[str, Any]] = []
    if auth["required"]:
        endpoints.append(login_endpoint())
    endpoints.append(dashboard_endpoint(auth))
    for table in database["tables"]:
        if table["name"] == "audit_logs":
            continue
        endpoints.extend(crud_endpoints(table, auth))
    if any(table["name"] == "analytics_events" for table in database["tables"]):
        endpoints.append(analytics_endpoint(auth))
    if any(table["name"] == "payments" for table in database["tables"]):
        endpoints.append(checkout_endpoint(auth))
    return {
        "basePath": "/api",
        "style": "rest",
        "endpoints": sorted(unique_by(endpoints, lambda endpoint: f"{endpoint['method']}:{endpoint['path']}"), key=lambda endpoint: f"{endpoint['path']}:{endpoint['method']}"),
    }


def login_endpoint() -> dict[str, Any]:
    return {
        "id": "auth_login",
        "method": "POST",
        "path": "/api/auth/login",
        "description": "Create a session from email/password credentials.",
        "auth": False,
        "roles": ["visitor"],
        "input": {
            "contentType": "application/json",
            "fields": [
                {"name": "email", "type": "email", "required": True, "sourceColumn": "users.email"},
                {"name": "password", "type": "string", "required": True, "sourceColumn": None},
            ],
        },
        "output": {"type": "record", "table": "users"},
        "handler": {"action": "login", "table": "users", "recordScope": "none"},
        "validations": ["email must be valid", "password is required"],
    }


def dashboard_endpoint(auth: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "dashboard_summary",
        "method": "GET",
        "path": "/api/dashboard/summary",
        "description": "Return dashboard metrics derived from generated tables.",
        "auth": auth["required"],
        "roles": non_visitor_roles(auth) if auth["required"] else ["visitor"],
        "input": {"contentType": "none", "fields": []},
        "output": {"type": "summary", "table": None},
        "handler": {"action": "aggregate", "table": None, "recordScope": "role"},
        "validations": ["role must be allowed to view dashboard"],
    }


def crud_endpoints(table: dict[str, Any], auth: dict[str, Any]) -> list[dict[str, Any]]:
    table_name = table["name"]
    base = f"/api/{table_name}"
    singular = singularize(table_name)
    input_fields = [
        {"name": col["name"], "type": col["type"], "required": bool(col["required"]), "sourceColumn": f"{table_name}.{col['name']}"}
        for col in table["columns"]
        if col["name"] not in {"id", "created_at", "updated_at", "owner_user_id"}
    ]
    update_fields = [{**field, "required": False} for field in input_fields]
    auth_required = auth["required"] and table["ownership"] != "public"
    roles = allowed_roles_for_table(table, auth)
    return [
        {
            "id": f"list_{table_name}",
            "method": "GET",
            "path": base,
            "description": f"List {title_case(table_name)} records.",
            "auth": auth_required,
            "roles": roles,
            "input": {"contentType": "query", "fields": []},
            "output": {"type": "collection", "table": table_name},
            "handler": {"action": "list", "table": table_name, "recordScope": "own_or_privileged" if table["ownership"] == "owner_user" else "any"},
            "validations": ["pagination defaults are applied", "role scope is enforced"],
        },
        {
            "id": f"create_{table_name}",
            "method": "POST",
            "path": base,
            "description": f"Create a {title_case(singular)} record.",
            "auth": auth_required,
            "roles": [role for role in roles if role != "visitor"],
            "input": {"contentType": "application/json", "fields": input_fields},
            "output": {"type": "record", "table": table_name},
            "handler": {"action": "create", "table": table_name, "recordScope": "own" if table["ownership"] == "owner_user" else "any"},
            "validations": [f"{field['name']} is required" for field in input_fields if field["required"]],
        },
        {
            "id": f"get_{singular}",
            "method": "GET",
            "path": f"{base}/:id",
            "description": f"Read one {title_case(singular)} record.",
            "auth": auth_required,
            "roles": roles,
            "input": {"contentType": "path", "fields": [{"name": "id", "type": "uuid", "required": True, "sourceColumn": f"{table_name}.id"}]},
            "output": {"type": "record", "table": table_name},
            "handler": {"action": "read", "table": table_name, "recordScope": "own_or_privileged" if table["ownership"] == "owner_user" else "any"},
            "validations": ["id must exist", "role scope is enforced"],
        },
        {
            "id": f"update_{singular}",
            "method": "PATCH",
            "path": f"{base}/:id",
            "description": f"Update one {title_case(singular)} record.",
            "auth": auth_required,
            "roles": [role for role in roles if role != "visitor"],
            "input": {"contentType": "application/json", "fields": [{"name": "id", "type": "uuid", "required": True, "sourceColumn": f"{table_name}.id"}, *update_fields]},
            "output": {"type": "record", "table": table_name},
            "handler": {"action": "update", "table": table_name, "recordScope": "own_or_privileged" if table["ownership"] == "owner_user" else "any"},
            "validations": ["id must exist", "at least one mutable field is present"],
        },
        {
            "id": f"delete_{singular}",
            "method": "DELETE",
            "path": f"{base}/:id",
            "description": f"Delete one {title_case(singular)} record.",
            "auth": auth_required,
            "roles": [role for role in roles if role in {"admin", "manager", "owner"}],
            "input": {"contentType": "path", "fields": [{"name": "id", "type": "uuid", "required": True, "sourceColumn": f"{table_name}.id"}]},
            "output": {"type": "action", "table": table_name},
            "handler": {"action": "delete", "table": table_name, "recordScope": "own_or_privileged" if table["ownership"] == "owner_user" else "any"},
            "validations": ["id must exist", "delete role must be privileged"],
        },
    ]


def analytics_endpoint(auth: dict[str, Any]) -> dict[str, Any]:
    roles = [role for role in ["admin", "manager", "owner"] if role in {item["id"] for item in auth["roles"]}] or ["admin"]
    return {
        "id": "admin_analytics",
        "method": "GET",
        "path": "/api/admin/analytics",
        "description": "Read admin-only analytics rollups.",
        "auth": True,
        "roles": roles,
        "input": {"contentType": "query", "fields": [{"name": "period", "type": "enum", "required": False, "sourceColumn": None}]},
        "output": {"type": "summary", "table": "analytics_events"},
        "handler": {"action": "aggregate", "table": "analytics_events", "recordScope": "any"},
        "validations": ["role must be privileged"],
    }


def checkout_endpoint(auth: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "billing_checkout",
        "method": "POST",
        "path": "/api/billing/checkout",
        "description": "Create a provider-agnostic checkout session for a paid plan.",
        "auth": True,
        "roles": non_visitor_roles(auth),
        "input": {"contentType": "application/json", "fields": [{"name": "plan_id", "type": "uuid", "required": True, "sourceColumn": "plans.id"}]},
        "output": {"type": "action", "table": "payments"},
        "handler": {"action": "checkout", "table": "payments", "recordScope": "own"},
        "validations": ["plan_id must exist in plans"],
    }


def allowed_roles_for_table(table: dict[str, Any], auth: dict[str, Any]) -> list[str]:
    roles = non_visitor_roles(auth)
    if not auth["required"] or table["ownership"] == "public":
        return sorted(set(["visitor", *roles]))
    return roles


def non_visitor_roles(auth: dict[str, Any]) -> list[str]:
    roles = sorted(role["id"] for role in auth["roles"] if role["id"] != "visitor")
    return roles or ["admin"]


def generate_ui(database: dict[str, Any], api: dict[str, Any], auth: dict[str, Any]) -> dict[str, Any]:
    pages: list[dict[str, Any]] = []
    if auth["required"]:
        pages.append({
            "id": "login",
            "path": "/login",
            "title": "Login",
            "layout": "centered_form",
            "requiresAuth": False,
            "allowedRoles": ["visitor"],
            "components": [{
                "id": "login_form",
                "type": "form",
                "submitEndpoint": "auth_login",
                "dataSource": None,
                "fields": ["email", "password"],
                "state": {"successRoute": "/dashboard"},
            }],
        })
    first_list = next((endpoint["id"] for endpoint in api["endpoints"] if endpoint["id"].startswith("list_")), "dashboard_summary")
    pages.append({
        "id": "dashboard",
        "path": "/dashboard",
        "title": "Dashboard",
        "layout": "workspace",
        "requiresAuth": auth["required"],
        "allowedRoles": non_visitor_roles(auth) if auth["required"] else ["visitor"],
        "components": [
            {"id": "summary_metrics", "type": "metric_grid", "dataSource": "dashboard_summary", "submitEndpoint": None, "fields": [f"{table['name']}_count" for table in database["tables"][:5]], "state": {}},
            {"id": "recent_activity", "type": "activity_feed", "dataSource": first_list, "submitEndpoint": None, "fields": ["created_at", "status", "owner_user_id"], "state": {}},
        ],
    })
    for table in [item for item in database["tables"] if item["name"] not in SYSTEM_TABLES][:6]:
        mutable_fields = [
            col["name"]
            for col in table["columns"]
            if col["name"] not in {"id", "created_at", "updated_at", "owner_user_id"}
        ][:6]
        pages.append({
            "id": f"{table['name']}_list",
            "path": f"/{table['name']}",
            "title": title_case(table["name"]),
            "layout": "workspace",
            "requiresAuth": auth["required"] and table["ownership"] != "public",
            "allowedRoles": non_visitor_roles(auth) if auth["required"] and table["ownership"] != "public" else sorted(set(["visitor", *non_visitor_roles(auth)])),
            "components": [
                {"id": f"{table['name']}_table", "type": "data_table", "dataSource": f"list_{table['name']}", "submitEndpoint": None, "fields": [col["name"] for col in table["columns"] if col["name"] not in {"id", "updated_at"}][:6], "state": {}},
                {"id": f"{table['name']}_create_form", "type": "form", "dataSource": None, "submitEndpoint": f"create_{table['name']}", "fields": mutable_fields, "state": {"successRoute": f"/{table['name']}"}},
            ],
        })
    if any(endpoint["id"] == "admin_analytics" for endpoint in api["endpoints"]):
        pages.append({
            "id": "admin_analytics",
            "path": "/admin/analytics",
            "title": "Analytics",
            "layout": "workspace",
            "requiresAuth": True,
            "allowedRoles": [role for role in ["admin", "manager", "owner"] if role in set(non_visitor_roles(auth))] or ["admin"],
            "components": [{"id": "analytics_report", "type": "report", "dataSource": "admin_analytics", "submitEndpoint": None, "fields": ["event_name", "period", "count"], "state": {}}],
        })
    if any(endpoint["id"] == "billing_checkout" for endpoint in api["endpoints"]):
        pages.append({
            "id": "billing",
            "path": "/billing",
            "title": "Billing",
            "layout": "workspace",
            "requiresAuth": True,
            "allowedRoles": non_visitor_roles(auth),
            "components": [{"id": "plan_picker", "type": "pricing_table", "dataSource": "list_plans", "submitEndpoint": "billing_checkout", "fields": ["name", "price", "billing_interval", "features"], "state": {}}],
        })
    pages = sorted(unique_by(pages, lambda page: page["id"]), key=lambda page: page["path"])
    return {
        "renderer": "vanilla_runtime",
        "theme": {"density": "compact", "colorMode": "light", "primary": "#2457c5", "accent": "#0f766e"},
        "navigation": [{"label": page["title"], "path": page["path"], "pageId": page["id"]} for page in pages if page["id"] != "login"][:8],
        "pages": pages,
    }


def generate_logic(intent: dict[str, Any], architecture: dict[str, Any], database: dict[str, Any], api: dict[str, Any]) -> dict[str, Any]:
    rules = [
        *intent["businessRules"],
        {
            "id": "owner_scope",
            "type": "access",
            "description": "Non-privileged users can only mutate records they own or are assigned to.",
            "appliesTo": [table["entity"] for table in database["tables"] if table["ownership"] == "owner_user"],
            "condition": "record.owner_user_id == current_user.id OR current_user.role in privileged_roles",
            "fallback": "return_403",
        },
        {
            "id": "audit_sensitive_changes",
            "type": "audit",
            "description": "Create audit log entries for privileged mutations and billing changes.",
            "appliesTo": [endpoint["id"] for endpoint in api["endpoints"] if endpoint["method"] in {"POST", "PATCH", "DELETE"}],
            "condition": "mutation succeeds",
            "fallback": "continue_without_audit_when_audit_table_absent",
        },
    ]
    return {
        "rules": sorted(unique_by(rules, lambda rule: rule["id"]), key=lambda rule: rule["id"]),
        "workflows": [
            {"id": flow["id"], "trigger": flow["steps"][0], "steps": flow["steps"], "successState": flow["successState"]}
            for flow in architecture["flows"]
        ],
    }
