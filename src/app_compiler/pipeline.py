
from __future__ import annotations

from time import perf_counter
from typing import Any

from .ambiguity import analyze_ambiguity
from .design import design_system
from .evolution import evolve_config
from .generator import generate_config
from .graphs import build_graphs
from .intent import extract_intent
from .orchestration import build_agent_trace
from .refinement import refine_config
from .repair import validate_and_repair
from .runtime import execute_runtime
from .validation import validate_config


def compile_app(prompt: str, mode: str = "standard", previous_config: dict[str, Any] | None = None, simulate_fault: str = "none") -> dict[str, Any]:
    start = perf_counter()
    stages: list[dict[str, Any]] = []

    intent, elapsed = timed(lambda: extract_intent(prompt, previous_config))
    stages.append(stage("intent_extraction", elapsed, {
        "domain": intent["domain"],
        "features": intent["features"],
        "roles": intent["roles"],
        "entities": [entity["id"] for entity in intent["entities"]],
        "clarificationsNeeded": intent["ambiguity"]["clarificationQuestions"],
    }))

    ambiguity = analyze_ambiguity(intent, mode, previous_config)
    stages.append(stage("ambiguity_planning", 0, {
        "score": ambiguity["score"],
        "blocked": ambiguity["blocked"],
        "questions": ambiguity["questions"],
        "policy": ambiguity["policy"],
    }, status="blocked" if ambiguity["blocked"] else "passed"))
    if ambiguity["blocked"]:
        total_ms = round((perf_counter() - start) * 1000, 2)
        validation = {
            "valid": False,
            "errors": [{
                "severity": "error",
                "code": "ambiguity_blocked",
                "path": "$.source.prompt",
                "message": "Prompt ambiguity is too high for deterministic generation.",
                "meta": {"questions": ambiguity["questions"], "score": ambiguity["score"]},
            }],
            "warnings": [],
            "diagnostics": [],
            "report": {"summary": {"totalChecks": 0, "passed": 0, "warnings": 0, "failed": 1}, "checks": []},
            "failureTypes": ["ambiguity_blocked"],
            "counts": {"errors": 1, "warnings": 0},
        }
        runtime = {"ok": False, "status": "blocked", "engine": "in_memory_fastapi_simulator", "checks": [], "diagnostics": {"summary": {"totalChecks": 0, "passed": 0, "failed": 0, "successRate": 0}, "failures": []}}
        metrics = base_metrics(total_ms, stages, 0, 0, False, validation, runtime, 0, 0, ambiguity, None)
        agents = build_agent_trace(stages, [], validation, runtime)
        return {
            "ok": False,
            "config": {},
            "stages": stages,
            "validation": validation,
            "runtime": runtime,
            "metrics": metrics,
            "repairLog": [],
            "agents": agents,
            "evolution": {},
            "ambiguity": ambiguity,
            "graphs": {},
            "observability": build_observability(metrics, agents, validation, runtime, ambiguity, {}),
        }

    architecture, elapsed = timed(lambda: design_system(intent))
    stages.append(stage("system_design", elapsed, {
        "authRequired": architecture["authRequired"],
        "flows": [flow["id"] for flow in architecture["flows"]],
        "primaryEntities": architecture["primaryEntities"],
    }))

    config, elapsed = timed(lambda: generate_config(intent, architecture, mode=mode, previous_config=previous_config))
    stages.append(stage("schema_generation", elapsed, {
        "tables": len(config["database"]["tables"]),
        "endpoints": len(config["api"]["endpoints"]),
        "pages": len(config["ui"]["pages"]),
    }))

    config, evolution = evolve_config(previous_config, config)
    stages.append(stage("schema_evolution", 0, {
        "enabled": evolution["enabled"],
        "strategy": evolution["strategy"],
        "migrationCount": len(evolution["migrationLog"]),
        "metrics": evolution["metrics"],
    }))

    refined, refine_actions, elapsed = timed3(lambda: (*refine_config(config),))
    config = refined
    stages.append(stage("refinement", elapsed, {"actions": refine_actions}))

    injected_fault = inject_fault(config, simulate_fault)
    if injected_fault:
        stages.append(stage("fault_injection", 0, {"fault": injected_fault}))

    repaired, elapsed = timed(lambda: validate_and_repair(config, max_passes=config["architecture"]["qualityControls"]["maxRepairPasses"]))
    config = repaired["config"]
    stages.append(stage("validation_repair", elapsed, {
        "valid": repaired["validation"]["valid"],
        "repairPasses": repaired["passes"],
        "repairActions": len(repaired["repairLog"]),
        "failureTypes": repaired["validation"]["failureTypes"],
    }))

    runtime = {"ok": False, "status": "failed", "checks": [{"name": "runtime_skipped", "ok": False, "failures": ["config failed validation"]}]}
    if config and repaired["validation"]["valid"]:
        runtime, elapsed = timed(lambda: execute_runtime(config))
        config["runtime"]["status"] = runtime["status"]
        stages.append(stage("runtime_execution", elapsed, {
            "ok": runtime["ok"],
            "checks": [{"name": check["name"], "ok": check["ok"]} for check in runtime["checks"]],
        }))
        final_validation = validate_config(config)
    else:
        final_validation = repaired["validation"]

    total_ms = round((perf_counter() - start) * 1000, 2)
    metrics = base_metrics(
        total_ms,
        stages,
        repaired["passes"],
        len(repaired["repairLog"]),
        config is not None,
        final_validation,
        runtime,
        config["quality"]["costProxy"]["estimatedLlmCalls"] if config else 0,
        config["quality"]["costProxy"]["deterministicOperations"] if config else 0,
        ambiguity,
        evolution,
    )
    graphs = build_graphs(config or {}, runtime)
    agents = build_agent_trace(stages, repaired["repairLog"], final_validation, runtime)
    return {
        "ok": bool(config and final_validation["valid"] and runtime["ok"]),
        "config": config or {},
        "stages": stages,
        "validation": final_validation,
        "runtime": runtime,
        "metrics": metrics,
        "repairLog": repaired["repairLog"],
        "agents": agents,
        "evolution": evolution,
        "ambiguity": ambiguity,
        "graphs": graphs,
        "observability": build_observability(metrics, agents, final_validation, runtime, ambiguity, evolution),
    }


def timed(fn):
    start = perf_counter()
    value = fn()
    return value, round((perf_counter() - start) * 1000, 2)


def timed3(fn):
    start = perf_counter()
    first, second = fn()
    return first, second, round((perf_counter() - start) * 1000, 2)


def stage(name: str, latency_ms: float, output: dict[str, Any], status: str = "passed") -> dict[str, Any]:
    return {"name": name, "status": status, "latencyMs": latency_ms, "output": output}


def base_metrics(
    total_ms: float,
    stages: list[dict[str, Any]],
    repair_passes: int,
    repair_actions: int,
    valid_json: bool,
    validation: dict[str, Any],
    runtime: dict[str, Any],
    estimated_llm_calls: int,
    deterministic_operations: int,
    ambiguity: dict[str, Any],
    evolution: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "latencyMs": total_ms,
        "stageCount": len(stages),
        "repairPasses": repair_passes,
        "repairActions": repair_actions,
        "validJson": valid_json,
        "contractValid": validation["valid"],
        "runtimePassed": runtime["ok"],
        "estimatedLlmCalls": estimated_llm_calls,
        "deterministicOperations": deterministic_operations,
        "validationFailures": validation["counts"]["errors"],
        "validationWarnings": validation["counts"]["warnings"],
        "runtimeSuccessRate": runtime.get("diagnostics", {}).get("summary", {}).get("successRate", 0),
        "ambiguityScore": ambiguity["score"],
        "migrationCount": len((evolution or {}).get("migrationLog", [])),
        "destructiveChangesPrevented": (evolution or {}).get("metrics", {}).get("destructiveChangesPrevented", 0),
        "agentLatencyMs": round(sum(float(stage["latencyMs"]) for stage in stages), 2),
    }


def build_observability(
    metrics: dict[str, Any],
    agents: dict[str, Any],
    validation: dict[str, Any],
    runtime: dict[str, Any],
    ambiguity: dict[str, Any],
    evolution: dict[str, Any],
) -> dict[str, Any]:
    return {
        "serviceLevel": {
            "compilerOk": validation["valid"] and runtime["ok"],
            "latencyMs": metrics["latencyMs"],
            "runtimeSuccessRate": metrics["runtimeSuccessRate"],
            "ambiguityScore": ambiguity["score"],
        },
        "counters": {
            "repairActions": metrics["repairActions"],
            "validationFailures": metrics["validationFailures"],
            "validationWarnings": metrics["validationWarnings"],
            "migrationCount": metrics["migrationCount"],
            "estimatedLlmCalls": metrics["estimatedLlmCalls"],
        },
        "agentTimings": [
            {"agent": agent["name"], "stage": agent["stage"], "latencyMs": agent["latencyMs"], "status": agent["status"]}
            for agent in agents.get("agents", [])
        ],
        "validation": validation.get("report", {}),
        "runtime": runtime.get("diagnostics", {}),
        "evolution": evolution.get("metrics", {}),
    }


def inject_fault(config: dict[str, Any], fault: str) -> str | None:
    if fault == "missing_table" and config["database"]["tables"]:
        removable = next((table for table in config["database"]["tables"] if table["name"] not in {"users"}), config["database"]["tables"][0])
        config["database"]["tables"] = [table for table in config["database"]["tables"] if table["name"] != removable["name"]]
        return f"removed database table {removable['name']}"
    if fault == "missing_endpoint" and config["api"]["endpoints"]:
        removable = next((endpoint for endpoint in config["api"]["endpoints"] if endpoint["id"].startswith("list_")), config["api"]["endpoints"][0])
        config["api"]["endpoints"] = [endpoint for endpoint in config["api"]["endpoints"] if endpoint["id"] != removable["id"]]
        return f"removed API endpoint {removable['id']}"
    if fault == "bad_role" and config["api"]["endpoints"]:
        target = config["api"]["endpoints"][0]
        target["roles"].append("ghost_role")
        return f"added unknown role to endpoint {target['id']}"
    return None
