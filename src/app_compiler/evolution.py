from __future__ import annotations

from typing import Any

from .generator import build_hash_payload
from .utils import clone, stable_hash, unique_by


def evolve_config(previous: dict[str, Any] | None, current: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    if not previous:
        return current, empty_evolution(current)

    before = snapshot(previous)
    generated = snapshot(current)
    evolved = clone(current)
    migration_log: list[dict[str, Any]] = []

    evolved["app"] = {**current["app"], "name": previous.get("app", {}).get("name", current["app"]["name"]), "slug": previous.get("app", {}).get("slug", current["app"]["slug"])}
    evolved["source"]["previousBuildId"] = previous.get("buildId")

    merge_tables(previous, evolved, migration_log)
    merge_api(previous, evolved, migration_log)
    merge_auth(previous, evolved, migration_log)
    merge_ui(previous, evolved, migration_log)
    merge_logic(previous, evolved, migration_log)

    evolved["quality"]["costProxy"]["deterministicOperations"] = (
        len(evolved["database"]["tables"]) + len(evolved["api"]["endpoints"]) + len(evolved["ui"]["pages"])
    )
    evolved["buildId"] = stable_hash(build_hash_payload(evolved))

    after = snapshot(evolved)
    diff = {
        "tables": diff_sets(before["tables"], after["tables"]),
        "endpoints": diff_sets(before["endpoints"], after["endpoints"]),
        "pages": diff_sets(before["pages"], after["pages"]),
        "roles": diff_sets(before["roles"], after["roles"]),
        "features": diff_sets(before["features"], after["features"]),
        "generatedWithoutMerge": {
            "removedTablesPrevented": sorted(before["tables"] - generated["tables"]),
            "removedEndpointsPrevented": sorted(before["endpoints"] - generated["endpoints"])[:50],
            "removedPagesPrevented": sorted(before["pages"] - generated["pages"]),
        },
    }
    for table in diff["tables"]["added"]:
        migration_log.append({"type": "create_table", "target": table, "safety": "additive", "description": f"Create table '{table}'."})
    for endpoint in diff["endpoints"]["added"]:
        migration_log.append({"type": "create_endpoint", "target": endpoint, "safety": "additive", "description": f"Expose endpoint '{endpoint}'."})
    for page in diff["pages"]["added"]:
        migration_log.append({"type": "create_page", "target": page, "safety": "additive", "description": f"Add UI page '{page}'."})
    for role in diff["roles"]["added"]:
        migration_log.append({"type": "add_role", "target": role, "safety": "additive", "description": f"Add auth role '{role}'."})
    for table in diff["generatedWithoutMerge"]["removedTablesPrevented"]:
        migration_log.append({"type": "destructive_change_prevented", "target": table, "safety": "protected", "description": f"Preserved existing table '{table}' during follow-up evolution."})

    return evolved, {
        "enabled": True,
        "previousBuildId": previous.get("buildId"),
        "currentBuildId": evolved.get("buildId"),
        "strategy": "additive_safe_merge",
        "diff": diff,
        "migrationLog": sorted(unique_by(migration_log, lambda item: f"{item['type']}:{item['target']}"), key=lambda item: f"{item['type']}:{item['target']}"),
        "metrics": {
            "tablesAdded": len(diff["tables"]["added"]),
            "endpointsAdded": len(diff["endpoints"]["added"]),
            "pagesAdded": len(diff["pages"]["added"]),
            "rolesAdded": len(diff["roles"]["added"]),
            "destructiveChangesPrevented": len(diff["generatedWithoutMerge"]["removedTablesPrevented"]) + len(diff["generatedWithoutMerge"]["removedPagesPrevented"]),
        },
    }


def empty_evolution(current: dict[str, Any]) -> dict[str, Any]:
    return {
        "enabled": False,
        "previousBuildId": None,
        "currentBuildId": current.get("buildId"),
        "strategy": "fresh_compile",
        "diff": {"tables": {"added": [], "removed": [], "preserved": []}, "endpoints": {"added": [], "removed": [], "preserved": []}, "pages": {"added": [], "removed": [], "preserved": []}, "roles": {"added": [], "removed": [], "preserved": []}, "features": {"added": [], "removed": [], "preserved": []}},
        "migrationLog": [],
        "metrics": {"tablesAdded": 0, "endpointsAdded": 0, "pagesAdded": 0, "rolesAdded": 0, "destructiveChangesPrevented": 0},
    }


def snapshot(config: dict[str, Any]) -> dict[str, set[str]]:
    return {
        "tables": {table["name"] for table in config.get("database", {}).get("tables", [])},
        "endpoints": {endpoint["id"] for endpoint in config.get("api", {}).get("endpoints", [])},
        "pages": {page["id"] for page in config.get("ui", {}).get("pages", [])},
        "roles": {role["id"] for role in config.get("auth", {}).get("roles", [])},
        "features": set(config.get("intent", {}).get("features", [])),
    }


def diff_sets(before: set[str], after: set[str]) -> dict[str, list[str]]:
    return {
        "added": sorted(after - before),
        "removed": sorted(before - after),
        "preserved": sorted(before & after),
    }


def merge_tables(previous: dict[str, Any], evolved: dict[str, Any], migration_log: list[dict[str, Any]]) -> None:
    table_map = {table["name"]: table for table in evolved["database"]["tables"]}
    for prev_table in previous.get("database", {}).get("tables", []):
        table = table_map.get(prev_table["name"])
        if not table:
            evolved["database"]["tables"].append(clone(prev_table))
            table_map[prev_table["name"]] = evolved["database"]["tables"][-1]
            continue
        table["columns"] = merge_named(prev_table.get("columns", []), table.get("columns", []), "name")
        table["indexes"] = merge_named(prev_table.get("indexes", []), table.get("indexes", []), "name")
        table["seed"] = merge_records(prev_table.get("seed", []), table.get("seed", []))
        if prev_table.get("ownership") != table.get("ownership"):
            migration_log.append({"type": "ownership_review", "target": table["name"], "safety": "manual_review", "description": f"Ownership evolved from {prev_table.get('ownership')} to {table.get('ownership')}."})
    evolved["database"]["tables"] = sorted(unique_by(evolved["database"]["tables"], lambda item: item["name"]), key=lambda item: item["name"])


def merge_api(previous: dict[str, Any], evolved: dict[str, Any], migration_log: list[dict[str, Any]]) -> None:
    evolved["api"]["endpoints"] = sorted(
        unique_by([*evolved["api"]["endpoints"], *previous.get("api", {}).get("endpoints", [])], lambda item: f"{item['method']}:{item['path']}"),
        key=lambda item: f"{item['path']}:{item['method']}",
    )


def merge_auth(previous: dict[str, Any], evolved: dict[str, Any], migration_log: list[dict[str, Any]]) -> None:
    evolved["auth"]["roles"] = sorted(unique_by([*evolved["auth"]["roles"], *previous.get("auth", {}).get("roles", [])], lambda item: item["id"]), key=lambda item: item["id"])
    evolved["auth"]["permissionMatrix"] = sorted(unique_by([*evolved["auth"]["permissionMatrix"], *previous.get("auth", {}).get("permissionMatrix", [])], lambda item: item["id"]), key=lambda item: item["id"])
    if previous.get("auth", {}).get("required"):
        evolved["auth"]["required"] = True
        evolved["auth"]["providers"] = ["email_password"]
        evolved["auth"]["userTable"] = previous.get("auth", {}).get("userTable") or evolved["auth"].get("userTable")


def merge_ui(previous: dict[str, Any], evolved: dict[str, Any], migration_log: list[dict[str, Any]]) -> None:
    evolved["ui"]["pages"] = sorted(unique_by([*evolved["ui"]["pages"], *previous.get("ui", {}).get("pages", [])], lambda item: item["id"]), key=lambda item: item["path"])
    evolved["ui"]["navigation"] = [{"label": page["title"], "path": page["path"], "pageId": page["id"]} for page in evolved["ui"]["pages"] if page["id"] != "login"][:8]


def merge_logic(previous: dict[str, Any], evolved: dict[str, Any], migration_log: list[dict[str, Any]]) -> None:
    evolved["logic"]["rules"] = sorted(unique_by([*evolved["logic"]["rules"], *previous.get("logic", {}).get("rules", [])], lambda item: item["id"]), key=lambda item: item["id"])
    evolved["logic"]["workflows"] = sorted(unique_by([*evolved["logic"]["workflows"], *previous.get("logic", {}).get("workflows", [])], lambda item: item["id"]), key=lambda item: item["id"])


def merge_named(previous_items: list[dict[str, Any]], current_items: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    return sorted(unique_by([*current_items, *previous_items], lambda item: item[key]), key=lambda item: item[key])


def merge_records(previous_items: list[dict[str, Any]], current_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return unique_by([*current_items, *previous_items], lambda item: str(sorted(item.items())))
