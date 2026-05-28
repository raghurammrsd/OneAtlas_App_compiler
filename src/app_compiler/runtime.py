from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .utils import singularize, stable_hash

PRIVILEGED = {"admin", "manager", "owner", "staff", "operator", "recruiter", "hiring_manager", "agent", "clinician", "accountant", "editor"}
SYSTEM_TABLES = {"users", "plans", "subscriptions", "payments", "analytics_events", "audit_logs"}


def execute_runtime(config: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    db = InMemoryRuntime(config)
    endpoints = {endpoint["id"]: endpoint for endpoint in config["api"]["endpoints"]}
    tables = {table["name"] for table in config["database"]["tables"]}

    checks.append(check_pages_resolve_endpoints(config, endpoints))
    checks.append(check_endpoints_resolve_tables(config, tables))
    checks.append(check_role_access(config))
    checks.append(check_auth_session_flow(config, db, endpoints))
    checks.append(check_endpoint_accessibility_by_role(config, endpoints))
    checks.append(check_crud_executes(config, db, endpoints))
    checks.append(check_foreign_key_integrity(config, db))
    checks.append(check_runtime_dead_end_flows(config, endpoints))

    ok = all(check["ok"] for check in checks)
    return {
        "ok": ok,
        "status": "passed" if ok else "failed",
        "engine": "in_memory_fastapi_simulator",
        "checks": checks,
        "diagnostics": runtime_diagnostics(checks),
        "executedAt": datetime.now(timezone.utc).isoformat(),
        "sampleRows": {table: len(rows) for table, rows in db.rows.items()},
    }


def check_pages_resolve_endpoints(config: dict[str, Any], endpoints: dict[str, dict[str, Any]]) -> dict[str, Any]:
    failures: list[str] = []
    for page in config["ui"]["pages"]:
        for component in page["components"]:
            for field in ["dataSource", "submitEndpoint"]:
                endpoint_id = component.get(field)
                if endpoint_id and endpoint_id not in endpoints:
                    failures.append(f"{page['id']}.{component['id']}.{field}->{endpoint_id}")
    return {"name": "all_pages_resolve_endpoints", "ok": not failures, "failures": failures}


def check_endpoints_resolve_tables(config: dict[str, Any], tables: set[str]) -> dict[str, Any]:
    failures: list[str] = []
    for endpoint in config["api"]["endpoints"]:
        for table in [endpoint.get("handler", {}).get("table"), endpoint.get("output", {}).get("table")]:
            if table and table not in tables:
                failures.append(f"{endpoint['id']}->{table}")
    return {"name": "all_endpoints_resolve_tables", "ok": not failures, "failures": failures}


def check_role_access(config: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    roles = {role["id"] for role in config["auth"]["roles"]}
    for endpoint in config["api"]["endpoints"]:
        if endpoint["auth"] and not endpoint["roles"]:
            failures.append(f"{endpoint['id']}:empty_roles")
        for role in endpoint["roles"]:
            if role not in roles:
                failures.append(f"{endpoint['id']}:unknown_role:{role}")
        if endpoint["auth"] and endpoint["method"] in {"POST", "PATCH", "DELETE"} and "visitor" in endpoint["roles"]:
            failures.append(f"{endpoint['id']}:visitor_mutation")
    return {"name": "role_access_enforced", "ok": not failures, "failures": failures}


def check_crud_executes(config: dict[str, Any], db: "InMemoryRuntime", endpoints: dict[str, dict[str, Any]]) -> dict[str, Any]:
    candidate_tables = [item for item in config["database"]["tables"] if item["name"] not in SYSTEM_TABLES]
    table = next(
        (
            item
            for item in candidate_tables
            if f"create_{item['name']}" in endpoints and f"list_{item['name']}" in endpoints
        ),
        None,
    )
    if not table and not candidate_tables:
        return {"name": "sample_crud_executes", "ok": True, "details": "No user-owned table; seed/runtime checks were sufficient.", "failures": []}
    if not table:
        return {"name": "sample_crud_executes", "ok": False, "failures": ["no user-owned table has executable create/list endpoints"]}
    table_name = table["name"]
    create_endpoint = endpoints.get(f"create_{table_name}")
    list_endpoint = endpoints.get(f"list_{table_name}")
    if not create_endpoint or not list_endpoint:
        return {"name": "sample_crud_executes", "ok": False, "failures": [f"missing CRUD endpoints for {table_name}"]}
    actor = runtime_user_for_endpoint(config, create_endpoint)
    payload = {
        field["name"]: sample_value(field["type"], field["name"])
        for field in create_endpoint["input"]["fields"]
        if field["name"] != "id" and field.get("required")
    }
    try:
        created = db.invoke(create_endpoint, actor, payload)
        listed = db.invoke(list_endpoint, actor, {})
        singular = singularize(table_name)
        read_endpoint = endpoints.get(f"get_{singular}")
        update_endpoint = endpoints.get(f"update_{singular}")
        if read_endpoint:
            db.invoke(read_endpoint, actor, {"id": created["id"]})
        if update_endpoint:
            db.invoke(update_endpoint, actor, {"id": created["id"]})
        ok = bool(created.get("id")) and any(row["id"] == created["id"] for row in listed)
        return {"name": "sample_crud_executes", "ok": ok, "details": {"table": table_name, "createdId": created.get("id")}, "failures": [] if ok else ["created record was not listable"]}
    except RuntimeError as exc:
        return {"name": "sample_crud_executes", "ok": False, "failures": [str(exc)]}


def check_auth_session_flow(config: dict[str, Any], db: "InMemoryRuntime", endpoints: dict[str, dict[str, Any]]) -> dict[str, Any]:
    if not config["auth"]["required"]:
        return {"name": "auth_session_flow", "ok": True, "details": "Anonymous runtime allowed.", "failures": []}
    login = endpoints.get("auth_login")
    if not login:
        return {"name": "auth_session_flow", "ok": False, "failures": ["auth required but auth_login endpoint is missing"]}
    try:
        session = db.invoke(login, {"id": "visitor", "role": "visitor", "plan": "free"}, {"email": "member@example.test", "password": "demo-password"})
        ok = bool(session.get("id") and session.get("role"))
        return {"name": "auth_session_flow", "ok": ok, "details": {"role": session.get("role")}, "failures": [] if ok else ["login did not return a session user"]}
    except RuntimeError as exc:
        return {"name": "auth_session_flow", "ok": False, "failures": [str(exc)]}


def check_endpoint_accessibility_by_role(config: dict[str, Any], endpoints: dict[str, dict[str, Any]]) -> dict[str, Any]:
    failures: list[str] = []
    matrix_roles = {permission["role"] for permission in config["auth"]["permissionMatrix"]}
    role_ids = {role["id"] for role in config["auth"]["roles"]}
    for endpoint in endpoints.values():
        for role in endpoint.get("roles", []):
            if role not in role_ids:
                failures.append(f"{endpoint['id']}:unknown_role:{role}")
            if endpoint["auth"] and role != "visitor" and role not in matrix_roles:
                failures.append(f"{endpoint['id']}:role_without_permissions:{role}")
        if endpoint["auth"] and not endpoint.get("roles"):
            failures.append(f"{endpoint['id']}:unreachable_no_roles")
    return {"name": "endpoint_accessibility_by_role", "ok": not failures, "failures": failures}


def check_foreign_key_integrity(config: dict[str, Any], db: "InMemoryRuntime") -> dict[str, Any]:
    failures: list[str] = []
    for table in config["database"]["tables"]:
        table_name = table["name"]
        for column in table["columns"]:
            reference = column.get("references")
            if not reference:
                continue
            target_table, target_column = reference.split(".", 1)
            target_values = {row.get(target_column) for row in db.rows.get(target_table, [])}
            for row in db.rows.get(table_name, []):
                value = row.get(column["name"])
                if value is not None and value not in target_values:
                    failures.append(f"{table_name}.{column['name']}={value} missing {reference}")
    return {"name": "foreign_key_integrity", "ok": not failures, "failures": failures[:25]}


def check_runtime_dead_end_flows(config: dict[str, Any], endpoints: dict[str, dict[str, Any]]) -> dict[str, Any]:
    failures: list[str] = []
    table_entities = {table["entity"]: table["name"] for table in config["database"]["tables"]}
    for flow in config["logic"]["workflows"]:
        if flow["id"].startswith("manage_"):
            entity_name = flow["steps"][0].replace("list_", "")
            table_name = table_entities.get(entity_name)
            if table_name and f"list_{table_name}" not in endpoints:
                failures.append(f"{flow['id']}:missing_list_endpoint:{table_name}")
            if table_name and f"create_{table_name}" not in endpoints:
                failures.append(f"{flow['id']}:missing_create_endpoint:{table_name}")
        if flow["id"] == "billing_upgrade" and "billing_checkout" not in endpoints:
            failures.append("billing_upgrade:missing_billing_checkout")
        if flow["id"] == "admin_analytics" and "admin_analytics" not in endpoints:
            failures.append("admin_analytics:missing_admin_analytics")
    return {"name": "runtime_dead_end_flows", "ok": not failures, "failures": failures}


def runtime_diagnostics(checks: list[dict[str, Any]]) -> dict[str, Any]:
    failed = [check for check in checks if not check.get("ok")]
    return {
        "summary": {
            "totalChecks": len(checks),
            "passed": sum(1 for check in checks if check.get("ok")),
            "failed": len(failed),
            "successRate": round(100 * sum(1 for check in checks if check.get("ok")) / len(checks), 2) if checks else 0,
        },
        "failures": [{"check": check["name"], "failures": check.get("failures", [])} for check in failed],
    }


def runtime_user_for_endpoint(config: dict[str, Any], endpoint: dict[str, Any]) -> dict[str, Any]:
    role = "admin" if "admin" in endpoint["roles"] else endpoint["roles"][0]
    user_id = "users-1" if role == "admin" else "users-2"
    return {"id": user_id, "role": role, "plan": "premium", "email": "runtime@example.test"}


def sample_value(field_type: str, name: str) -> Any:
    if field_type == "uuid":
        return stable_hash(name)
    if field_type == "email":
        return "sample@example.test"
    if field_type == "url":
        return "https://example.test"
    if field_type == "boolean":
        return True
    if field_type == "integer":
        return 1
    if field_type == "decimal":
        return 10.0
    if field_type == "datetime":
        return datetime.now(timezone.utc).isoformat()
    if field_type == "json":
        return []
    if field_type == "enum":
        return "active"
    return f"Sample {name.replace('_', ' ')}"


class InMemoryRuntime:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.tables = {table["name"]: table for table in config["database"]["tables"]}
        self.rows: dict[str, list[dict[str, Any]]] = {table_name: [] for table_name in self.tables}
        self.load_seed_rows()

    def load_seed_rows(self) -> None:
        for table_name, table in self.tables.items():
            for index, row in enumerate(table.get("seed", []), start=1):
                self.rows[table_name].append(self.complete_row(table_name, {**row, "id": row.get("id") or f"{table_name}-{index}"}))

    def invoke(self, endpoint: dict[str, Any], user: dict[str, Any], payload: dict[str, Any]) -> Any:
        self.assert_allowed(endpoint, user)
        handler = endpoint["handler"]
        table_name = handler.get("table")
        action = handler["action"]
        if action == "aggregate":
            return {f"{table}_count": len(rows) for table, rows in self.rows.items()}
        if action == "checkout":
            return {"status": "checkout_created", "provider": "demo", "plan_id": payload.get("plan_id")}
        if not table_name or table_name not in self.rows:
            raise RuntimeError(f"endpoint {endpoint['id']} has no executable table")
        if action == "list":
            return list(self.visible_rows(table_name, handler["recordScope"], user))
        if action == "create":
            self.assert_required_fields(endpoint, payload)
            row = self.complete_row(table_name, payload, user)
            self.rows[table_name].append(row)
            return row
        if action == "read":
            row = self.find_row(table_name, payload.get("id"))
            self.assert_record_scope(row, handler["recordScope"], user)
            return row
        if action == "update":
            row = self.find_row(table_name, payload.get("id"))
            self.assert_record_scope(row, handler["recordScope"], user)
            for key, value in payload.items():
                if key != "id" and key in row:
                    row[key] = value
            row["updated_at"] = datetime.now(timezone.utc).isoformat()
            return row
        if action == "delete":
            row = self.find_row(table_name, payload.get("id"))
            self.assert_record_scope(row, handler["recordScope"], user)
            self.rows[table_name] = [item for item in self.rows[table_name] if item["id"] != row["id"]]
            return {"deleted": True, "id": row["id"]}
        if action == "login":
            return {"id": "runtime-user-1", "email": payload.get("email"), "role": "member", "plan": "free"}
        raise RuntimeError(f"unsupported action {action}")

    def assert_allowed(self, endpoint: dict[str, Any], user: dict[str, Any]) -> None:
        if endpoint["auth"] and user["role"] not in endpoint["roles"]:
            raise RuntimeError(f"role {user['role']} cannot call {endpoint['id']}")

    def assert_required_fields(self, endpoint: dict[str, Any], payload: dict[str, Any]) -> None:
        missing = [field["name"] for field in endpoint["input"]["fields"] if field["required"] and field["name"] not in payload]
        if missing:
            raise RuntimeError(f"missing required fields for {endpoint['id']}: {', '.join(missing)}")

    def complete_row(self, table_name: str, payload: dict[str, Any], user: dict[str, Any] | None = None) -> dict[str, Any]:
        table = self.tables[table_name]
        now = datetime.now(timezone.utc).isoformat()
        row: dict[str, Any] = {}
        for col in table["columns"]:
            if col["name"] in payload:
                row[col["name"]] = payload[col["name"]]
            elif col["name"] == "id":
                row["id"] = stable_hash({"table": table_name, "payload": payload, "count": len(self.rows[table_name])})
            elif col["name"] == "owner_user_id" and user:
                row["owner_user_id"] = user["id"]
            elif col["name"] in {"created_at", "updated_at"}:
                row[col["name"]] = now
            elif col.get("default") is not None:
                row[col["name"]] = col["default"]
            elif col["required"]:
                row[col["name"]] = sample_value(col["type"], col["name"])
            else:
                row[col["name"]] = None
        return row

    def visible_rows(self, table_name: str, scope: str, user: dict[str, Any]) -> list[dict[str, Any]]:
        if scope == "own_or_privileged" and user["role"] not in PRIVILEGED:
            return [row for row in self.rows[table_name] if row.get("owner_user_id") in {None, user["id"]}]
        return self.rows[table_name]

    def find_row(self, table_name: str, row_id: str | None) -> dict[str, Any]:
        for row in self.rows[table_name]:
            if row["id"] == row_id:
                return row
        raise RuntimeError(f"row {row_id} not found in {table_name}")

    def assert_record_scope(self, row: dict[str, Any], scope: str, user: dict[str, Any]) -> None:
        if scope == "own_or_privileged" and user["role"] not in PRIVILEGED and row.get("owner_user_id") not in {None, user["id"]}:
            raise RuntimeError("record scope violation")
