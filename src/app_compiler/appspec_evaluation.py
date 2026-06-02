from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

from .appspec_pipeline import run_appspec_pipeline
from .appspec_jobs import manual_repair

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
REPORT_PATH = REPORTS / "oneatlas_evaluation.json"

EVALUATION_PROMPTS: list[dict[str, Any]] = [
    {
        "id": "standard_01",
        "category": "standard",
        "prompt": "Build a CRM for a real estate agency. Agents manage leads, properties, and deals. Admin sees analytics. WhatsApp notifications when a deal closes.",
        "expectedIntegrations": ["whatsapp"],
    },
    {
        "id": "standard_02",
        "category": "standard",
        "prompt": "Task manager for an engineering team. Tasks have due dates, assignees, priorities, and status. Team lead gets a Slack message when a task is overdue.",
        "expectedIntegrations": ["slack"],
    },
    {
        "id": "standard_03",
        "category": "standard",
        "prompt": "Inventory system for a warehouse. Products, stock movements, suppliers. Low stock triggers an email alert.",
        "expectedIntegrations": ["gmail"],
    },
    {
        "id": "standard_04",
        "category": "standard",
        "prompt": "HR tool for a 50-person company. Track employees, leave requests, and performance reviews. Notify manager on Slack when leave is approved.",
        "expectedIntegrations": ["slack"],
    },
    {
        "id": "standard_05",
        "category": "standard",
        "prompt": "E-commerce backend. Products, orders, customers, payments via Stripe. Order confirmation sent via Gmail.",
        "expectedIntegrations": ["stripe", "gmail"],
    },
    {
        "id": "standard_06",
        "category": "standard",
        "prompt": "Event management platform. Organizers create events, attendees register, QR check-in at the door. Confirmation via WhatsApp.",
        "expectedIntegrations": ["whatsapp"],
    },
    {
        "id": "standard_07",
        "category": "standard",
        "prompt": "Project tracker. Projects, milestones, tasks. Sync tasks to Jira. Update a Google Sheet with weekly progress.",
        "expectedIntegrations": ["jira", "google_sheets"],
    },
    {
        "id": "edge_01",
        "category": "edge",
        "prompt": "An app.",
        "expectedIntegrations": [],
    },
    {
        "id": "edge_02",
        "category": "edge",
        "prompt": "Build something like Notion for doctors.",
        "expectedIntegrations": [],
    },
    {
        "id": "edge_03",
        "category": "edge",
        "prompt": "A platform with login, payments, roles, real-time chat, file uploads, native mobile, analytics, and a marketplace.",
        "expectedIntegrations": ["stripe"],
    },
    {
        "id": "edge_04",
        "category": "edge",
        "prompt": "A CRM but also a project manager but also an invoicing tool.",
        "expectedIntegrations": [],
    },
    {
        "id": "edge_05",
        "category": "edge",
        "prompt": "Task manager, but make it smart.",
        "expectedIntegrations": [],
    },
]


def evaluate_appspec_dataset(write_report: bool = True) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for item in EVALUATION_PROMPTS:
        result = run_appspec_pipeline(item["prompt"])
        detected = result.get("intent", {}).get("integrations_requested", [])
        expected = item["expectedIntegrations"]
        integration_correct = sorted(detected) == sorted(expected)
        errors = result.get("validation", {}).get("errors", [])
        cost_breakdown = result.get("costBreakdown", {})
        results.append({
            "id": item["id"],
            "category": item["category"],
            "prompt": item["prompt"],
            "success": bool(result["ok"]),
            "stageFailed": failed_stage(result),
            "repairStrategies": sorted({repair["strategy"] for repair in result["repairLog"]}),
            "retryCount": retry_count(result),
            "latencyMs": result["metrics"]["latencyMs"],
            "estimatedTokenCostUsd": result["costBreakdown"]["estimatedUsd"],
            "integrationsDetected": detected,
            "integrationsExpected": expected,
            "integrationsCorrectlyDetected": integration_correct,
            "failureTypes": sorted({error["errorCode"] for error in errors}),
            "repairCount": len(result["repairLog"]),
            "runtimePassed": result.get("runtime", {}).get("ok", False),
            "ambiguityScore": result["metrics"]["ambiguityScore"],
            "clarificationRequired": result.get("intent", {}).get("clarification_required", False),
            "assumptions": result.get("intent", {}).get("assumptions", []),
            "providerRecords": cost_breakdown.get("records", []),
            "providerFailures": cost_breakdown.get("failures", []),
        })
    summary = summarize_results(results)
    repair_smoke_tests = run_repair_smoke_tests()
    report = {
        "summary": summary,
        "results": results,
        "repairSmokeTests": repair_smoke_tests,
        "summaryText": summary_text(summary),
        "costQualityTradeoff": {
            "default": "The current run uses deterministic local compilation and simulated provider accounting, giving low latency and stable output while preserving provider/model cost records.",
            "strictModeNext": "Live provider calls can be enabled with ONEATLAS_LIVE_AI=1; validation and repair still gate every stage before downstream use.",
            "repairPolicy": "Local structural/field/consistency repairs are attempted before any provider escalation.",
        },
    }
    if write_report:
        REPORTS.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report


def run_repair_smoke_tests() -> list[dict[str, Any]]:
    baseline = run_appspec_pipeline("Build a CRM with contacts and deals.")
    broken_intent = '{"appName":"Broken CRM","features":"crm"'
    structural = manual_repair(None, "intent", broken_intent, "malformed JSON")

    broken_schema = json.loads(json.dumps(baseline["dataSchema"]))
    broken_schema["entities"][0]["fields"] = [field for field in broken_schema["entities"][0]["fields"] if field["name"] != "tenantId"]
    field = manual_repair(None, "schema", broken_schema, "tenantId removed")

    broken_spec = json.loads(json.dumps(baseline["appSpec"]))
    entity = broken_spec["pages"][0]["boundEntity"]
    broken_spec["apiEndpoints"] = [endpoint for endpoint in broken_spec["apiEndpoints"] if endpoint["boundEntity"] != entity]
    consistency = manual_repair(None, "appspec", broken_spec, "page endpoint removed")

    output = []
    for name, result in [
        ("structural_repair", structural),
        ("field_repair", field),
        ("consistency_repair", consistency),
    ]:
        output.append({
            "name": name,
            "ok": result["ok"],
            "strategies": [item["strategy"] for item in result["repairLog"]],
            "outcomes": [item["outcome"] for item in result["repairLog"]],
            "errorsAfter": result["validationAfter"]["errors"],
        })
    return output


def summarize_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    failures = [row for row in results if not row["success"]]
    failure_types = Counter(failure for row in results for failure in row["failureTypes"])
    failed_stages = Counter(row["stageFailed"] for row in failures if row["stageFailed"])
    return {
        "total": total,
        "successes": sum(1 for row in results if row["success"]),
        "failures": len(failures),
        "successRate": round(100 * sum(1 for row in results if row["success"]) / total, 2),
        "runtimePassRate": round(100 * sum(1 for row in results if row["runtimePassed"]) / total, 2),
        "integrationDetectionRate": round(100 * sum(1 for row in results if row["integrationsCorrectlyDetected"]) / total, 2),
        "repairCount": sum(row["repairCount"] for row in results),
        "failureCount": len(failures),
        "averageLatencyMs": round(mean(row["latencyMs"] for row in results), 2),
        "averageCostUsd": round(mean(row["estimatedTokenCostUsd"] for row in results), 6),
        "mostCommonFailureType": failure_types.most_common(1)[0][0] if failure_types else None,
        "weakestStage": failed_stages.most_common(1)[0][0] if failed_stages else None,
        "repairStrategyCounts": dict(Counter(strategy for row in results for strategy in row["repairStrategies"])),
        "standardSuccessRate": rate(row for row in results if row["category"] == "standard"),
        "edgeSuccessRate": rate(row for row in results if row["category"] == "edge"),
        "providerStatistics": provider_statistics(results),
    }


def summary_text(summary: dict[str, Any]) -> str:
    failure_type = summary["mostCommonFailureType"] or "none"
    weakest = summary["weakestStage"] or "none"
    return (
        f"Ran {summary['total']} OneAtlas evaluation prompts: {summary['successes']} succeeded and "
        f"{summary['failures']} failed, for a {summary['successRate']}% success rate. Runtime pass rate was "
        f"{summary['runtimePassRate']}%, and integration detection was {summary['integrationDetectionRate']}%. "
        f"Total repair actions: {summary['repairCount']}. Average latency was {summary['averageLatencyMs']} ms "
        f"with average estimated provider cost ${summary['averageCostUsd']}. Most common failure type: {failure_type}; "
        f"weakest stage: {weakest}. Next concrete fix: add live constrained-decoding adapters for the provider classes "
        "and feed malformed provider responses into the same repair harness during CI."
    )


def failed_stage(result: dict[str, Any]) -> str | None:
    if result["ok"]:
        return None
    for stage in result.get("stages", []):
        if stage.get("status") == "failed":
            return stage.get("name")
    return "unknown"


def retry_count(result: dict[str, Any]) -> int:
    return sum(1 for item in result.get("costBreakdown", {}).get("records", []) if item.get("attempt", 1) > 1 or item.get("status") in {"retry", "fallback"})


def rate(rows_iter) -> float:
    rows = list(rows_iter)
    if not rows:
        return 0.0
    return round(100 * sum(1 for row in rows if row["success"]) / len(rows), 2)


def provider_statistics(results: list[dict[str, Any]]) -> dict[str, Any]:
    records = [record for row in results for record in row.get("providerRecords", [])]
    failures = [failure for row in results for failure in row.get("providerFailures", [])]
    return {
        "records": len(records),
        "failures": len(failures),
        "byProvider": dict(Counter(record["provider"] for record in records)),
        "byStatus": dict(Counter(record["status"] for record in records)),
        "byStage": dict(Counter(record["stage"] for record in records)),
        "totalTokens": sum(record.get("tokens", 0) for record in records),
        "estimatedUsd": round(sum(float(record.get("costUsd", 0)) for record in records), 6),
    }
