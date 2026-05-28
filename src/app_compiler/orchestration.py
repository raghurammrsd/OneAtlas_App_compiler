from __future__ import annotations

from typing import Any


AGENT_META = {
    "intent_extraction": {"id": "intent_agent", "name": "Intent Agent", "specialty": "natural language understanding"},
    "system_design": {"id": "design_agent", "name": "Design Agent", "specialty": "architecture and ownership modeling"},
    "schema_generation": {"id": "schema_agent", "name": "Schema Agent", "specialty": "UI/API/DB/auth schema synthesis"},
    "validation_repair": {"id": "validation_agent", "name": "Validation Agent", "specialty": "contract and cross-layer checks"},
    "repair": {"id": "repair_agent", "name": "Repair Agent", "specialty": "localized deterministic repair"},
    "runtime_execution": {"id": "runtime_agent", "name": "Runtime Agent", "specialty": "executable config simulation"},
}


def build_agent_trace(stages: list[dict[str, Any]], repair_log: list[dict[str, Any]], validation: dict[str, Any], runtime: dict[str, Any]) -> dict[str, Any]:
    agents: list[dict[str, Any]] = []
    for stage in stages:
        name = stage["name"]
        if name in {"refinement", "fault_injection"}:
            continue
        meta = AGENT_META.get(name, {"id": name, "name": name.replace("_", " ").title(), "specialty": "compiler stage"})
        failures = failure_summary(name, validation, runtime)
        agents.append({
            **meta,
            "stage": name,
            "status": "failed" if failures else "passed",
            "latencyMs": stage["latencyMs"],
            "input": agent_input(name, stages),
            "output": stage["output"],
            "failures": failures,
            "repairActions": [],
        })
    repair_agent = {
        **AGENT_META["repair"],
        "stage": "repair",
        "status": "passed" if not validation.get("errors") else "failed",
        "latencyMs": next((stage["latencyMs"] for stage in stages if stage["name"] == "validation_repair"), 0),
        "input": {"diagnostics": validation.get("failureTypes", [])},
        "output": {"actions": repair_log, "count": len(repair_log)},
        "failures": [],
        "repairActions": repair_log,
    }
    agents.insert(max(0, len(agents) - 1), repair_agent)
    edges = [
        {"from": agents[index]["id"], "to": agents[index + 1]["id"], "label": "handoff"}
        for index in range(len(agents) - 1)
    ]
    return {
        "agents": agents,
        "edges": edges,
        "summary": {
            "totalAgents": len(agents),
            "passed": sum(1 for agent in agents if agent["status"] == "passed"),
            "failed": sum(1 for agent in agents if agent["status"] == "failed"),
            "totalLatencyMs": round(sum(float(agent["latencyMs"]) for agent in agents), 2),
            "repairActions": len(repair_log),
        },
    }


def agent_input(name: str, stages: list[dict[str, Any]]) -> dict[str, Any]:
    previous = None
    for stage in stages:
        if stage["name"] == name:
            break
        previous = stage
    if not previous:
        return {"source": "user_prompt"}
    return {"fromStage": previous["name"], "payload": previous["output"]}


def failure_summary(name: str, validation: dict[str, Any], runtime: dict[str, Any]) -> list[str]:
    if name == "validation_repair":
        return [error["code"] for error in validation.get("errors", [])]
    if name == "runtime_execution":
        return [check["name"] for check in runtime.get("checks", []) if not check.get("ok")]
    return []
