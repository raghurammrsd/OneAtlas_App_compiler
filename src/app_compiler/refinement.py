from __future__ import annotations

from typing import Any

from .generator import build_hash_payload
from .utils import stable_hash, unique_by


def refine_config(config: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    actions: list[str] = []
    config["auth"]["roles"] = sorted(unique_by(config["auth"]["roles"], lambda role: role["id"]), key=lambda role: role["id"])
    known_roles = {role["id"] for role in config["auth"]["roles"]}
    known_endpoints = {endpoint["id"] for endpoint in config["api"]["endpoints"]}

    for endpoint in config["api"]["endpoints"]:
        endpoint["roles"] = sorted(role for role in set(endpoint.get("roles", [])) if role in known_roles)
        if endpoint.get("auth") and not endpoint["roles"]:
            endpoint["roles"] = ["admin"] if "admin" in known_roles else [next(iter(sorted(known_roles)))]
            actions.append(f"endpoint:{endpoint['id']}:filled_empty_roles")
        if endpoint.get("auth") and endpoint["method"] in {"POST", "PATCH", "DELETE"} and "visitor" in endpoint["roles"]:
            endpoint["roles"] = [role for role in endpoint["roles"] if role != "visitor"]
            actions.append(f"endpoint:{endpoint['id']}:removed_visitor_mutation")
        endpoint["validations"] = sorted(set(endpoint.get("validations", [])))
        endpoint["input"]["fields"] = unique_by(endpoint["input"].get("fields", []), lambda field: field["name"])

    for page in config["ui"]["pages"]:
        page["allowedRoles"] = sorted(role for role in set(page.get("allowedRoles", [])) if role in known_roles)
        if not page["allowedRoles"]:
            page["allowedRoles"] = ["admin"] if page.get("requiresAuth") else ["visitor"]
            actions.append(f"page:{page['id']}:filled_empty_roles")
        for component in page.get("components", []):
            if component.get("dataSource") and component["dataSource"] not in known_endpoints:
                component["dataSource"] = "dashboard_summary"
                actions.append(f"component:{component['id']}:fallback_data_source")
            if component.get("submitEndpoint") and component["submitEndpoint"] not in known_endpoints:
                component["submitEndpoint"] = None
                actions.append(f"component:{component['id']}:removed_missing_submit_endpoint")
            if component["type"] == "form" and component.get("submitEndpoint"):
                endpoint = next((item for item in config["api"]["endpoints"] if item["id"] == component["submitEndpoint"]), None)
                accepted = {field["name"] for field in endpoint["input"]["fields"]} if endpoint else set()
                component["fields"] = [field for field in component.get("fields", []) if field in accepted]

    config["database"]["tables"] = sorted(unique_by(config["database"]["tables"], lambda table: table["name"]), key=lambda table: table["name"])
    config["api"]["endpoints"] = sorted(
        unique_by(config["api"]["endpoints"], lambda endpoint: f"{endpoint['method']}:{endpoint['path']}"),
        key=lambda endpoint: f"{endpoint['path']}:{endpoint['method']}",
    )
    config["auth"]["permissionMatrix"] = sorted(unique_by(config["auth"]["permissionMatrix"], lambda item: item["id"]), key=lambda item: item["id"])
    config["ui"]["pages"] = sorted(unique_by(config["ui"]["pages"], lambda page: page["id"]), key=lambda page: page["path"])
    config["ui"]["navigation"] = [
        {"label": page["title"], "path": page["path"], "pageId": page["id"]}
        for page in config["ui"]["pages"]
        if page["id"] != "login"
    ][:8]
    config["logic"]["rules"] = sorted(unique_by(config["logic"]["rules"], lambda rule: rule["id"]), key=lambda rule: rule["id"])
    config["buildId"] = stable_hash(build_hash_payload(config))
    return config, sorted(set(actions))
