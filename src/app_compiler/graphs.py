from __future__ import annotations

from typing import Any


def build_graphs(config: dict[str, Any], runtime: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "entityRelationships": entity_relationship_graph(config),
        "apiDependencies": api_dependency_graph(config),
        "rbac": rbac_graph(config),
        "pageEndpointMappings": page_endpoint_graph(config),
        "runtimeExecution": runtime_graph(runtime or {}),
    }


def entity_relationship_graph(config: dict[str, Any]) -> dict[str, Any]:
    nodes = [{"id": table["name"], "label": table["entity"], "type": "table", "status": table["ownership"]} for table in config.get("database", {}).get("tables", [])]
    edges: list[dict[str, str]] = []
    for table in config.get("database", {}).get("tables", []):
        for column in table.get("columns", []):
            if column.get("references"):
                target = column["references"].split(".")[0]
                edges.append({"from": table["name"], "to": target, "label": column["name"]})
    return {"nodes": nodes, "edges": sorted(edges, key=lambda item: f"{item['from']}:{item['to']}:{item['label']}")}


def api_dependency_graph(config: dict[str, Any]) -> dict[str, Any]:
    nodes: list[dict[str, str]] = []
    edges: list[dict[str, str]] = []
    for endpoint in config.get("api", {}).get("endpoints", []):
        nodes.append({"id": endpoint["id"], "label": f"{endpoint['method']} {endpoint['path']}", "type": "endpoint", "status": "auth" if endpoint["auth"] else "public"})
        table = endpoint.get("handler", {}).get("table") or endpoint.get("output", {}).get("table")
        if table:
            nodes.append({"id": table, "label": table, "type": "table", "status": "resource"})
            edges.append({"from": endpoint["id"], "to": table, "label": endpoint["handler"]["action"]})
    return dedupe_graph(nodes, edges)


def rbac_graph(config: dict[str, Any]) -> dict[str, Any]:
    nodes: list[dict[str, str]] = []
    edges: list[dict[str, str]] = []
    for role in config.get("auth", {}).get("roles", []):
        nodes.append({"id": role["id"], "label": role["label"], "type": "role", "status": "privileged" if role["privileged"] else "standard"})
    for endpoint in config.get("api", {}).get("endpoints", []):
        nodes.append({"id": endpoint["id"], "label": endpoint["id"], "type": "endpoint", "status": endpoint["method"]})
        for role in endpoint.get("roles", []):
            edges.append({"from": role, "to": endpoint["id"], "label": endpoint["method"]})
    return dedupe_graph(nodes, edges[:120])


def page_endpoint_graph(config: dict[str, Any]) -> dict[str, Any]:
    nodes: list[dict[str, str]] = []
    edges: list[dict[str, str]] = []
    for page in config.get("ui", {}).get("pages", []):
        nodes.append({"id": page["id"], "label": page["title"], "type": "page", "status": "auth" if page["requiresAuth"] else "public"})
        for component in page.get("components", []):
            component_id = f"{page['id']}:{component['id']}"
            nodes.append({"id": component_id, "label": component["id"], "type": "component", "status": component["type"]})
            edges.append({"from": page["id"], "to": component_id, "label": component["type"]})
            for key in ["dataSource", "submitEndpoint"]:
                endpoint_id = component.get(key)
                if endpoint_id:
                    nodes.append({"id": endpoint_id, "label": endpoint_id, "type": "endpoint", "status": key})
                    edges.append({"from": component_id, "to": endpoint_id, "label": key})
    return dedupe_graph(nodes, edges)


def runtime_graph(runtime: dict[str, Any]) -> dict[str, Any]:
    nodes: list[dict[str, str]] = []
    edges: list[dict[str, str]] = []
    previous = "runtime_start"
    nodes.append({"id": previous, "label": "runtime start", "type": "runtime", "status": "passed"})
    for check in runtime.get("checks", []):
        node_id = check["name"]
        nodes.append({"id": node_id, "label": check["name"], "type": "check", "status": "passed" if check.get("ok") else "failed"})
        edges.append({"from": previous, "to": node_id, "label": "then"})
        previous = node_id
    return dedupe_graph(nodes, edges)


def dedupe_graph(nodes: list[dict[str, str]], edges: list[dict[str, str]]) -> dict[str, Any]:
    node_map = {node["id"]: node for node in nodes}
    edge_map = {f"{edge['from']}->{edge['to']}:{edge['label']}": edge for edge in edges}
    return {"nodes": list(node_map.values()), "edges": list(edge_map.values())}
