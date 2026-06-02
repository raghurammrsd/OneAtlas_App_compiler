from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from .appspec_domain import DOMAIN_ENTITY_RULES, domain_consistency_issues
from .appspec_evaluation import evaluate_appspec_dataset
from .ai_gateway import AIGateway
from .appspec_pipeline import run_appspec_pipeline

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
DOMAIN_ACCURACY_PATH = REPORTS / "domain_accuracy_report.json"
FINAL_SUBMISSION_PATH = REPORTS / "final_submission_report.json"
FINAL_REVIEW_PATH = REPORTS / "final_review_report.json"
LIVE_PROVIDER_PATH = REPORTS / "live_provider_verification.json"

ADVERSARIAL_DOMAIN_PROMPTS: list[dict[str, str]] = [
    {"id": "domain_education", "domain": "school_erp", "prompt": "School ERP for students, teachers, attendance, fees, classes, parents, exams, and grades."},
    {"id": "domain_healthcare", "domain": "hospital", "prompt": "Hospital system for patients, doctors, appointments, prescriptions, billing, wards, and medical records."},
    {"id": "domain_veterinary", "domain": "veterinary_clinic", "prompt": "Veterinary clinic app for pets, owners, veterinarians, vaccinations, treatments, and appointments."},
    {"id": "domain_recruitment", "domain": "recruitment", "prompt": "Recruitment CRM for candidates, jobs, interviews, applications, and recruiters."},
    {"id": "domain_logistics", "domain": "logistics", "prompt": "Logistics platform for vehicles, drivers, routes, shipments, deliveries, and warehouses."},
    {"id": "domain_ngo", "domain": "ngo", "prompt": "NGO platform for volunteers, donations, campaigns, beneficiaries, and events."},
    {"id": "domain_legal", "domain": "legal", "prompt": "Legal case management for cases, clients, documents, court dates, and lawyers."},
    {"id": "domain_restaurant", "domain": "restaurant", "prompt": "Restaurant operations system for menu items, tables, orders, reservations, kitchen tickets, and inventory."},
    {"id": "domain_gym", "domain": "gym", "prompt": "Gym management app for members, trainers, workout plans, subscriptions, and attendance."},
    {"id": "domain_manufacturing", "domain": "manufacturing", "prompt": "Manufacturing platform for work orders, machines, materials, production batches, products, and quality checks."},
    {"id": "domain_agriculture", "domain": "agriculture", "prompt": "Agriculture app for farms, fields, crops, harvest planning, equipment, and irrigation schedules."},
    {"id": "domain_real_estate", "domain": "real_estate", "prompt": "Real estate CRM for properties, leads, agents, visits, owners, and deals."},
]


def run_domain_accuracy_suite(write_report: bool = True) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for item in ADVERSARIAL_DOMAIN_PROMPTS:
        result = run_appspec_pipeline(item["prompt"])
        intent = result.get("intent", {})
        intent_entities = set(intent.get("entities", []))
        schema_entities = {entity["name"] for entity in result.get("dataSchema", {}).get("entities", [])}
        all_entities = sorted(intent_entities | schema_entities)
        rule = DOMAIN_ENTITY_RULES[item["domain"]]
        issues = domain_consistency_issues({"domain": item["domain"]}, all_entities)
        domain_correct = intent.get("domain") == item["domain"] and intent.get("appType") == item["domain"]
        required_present = not issues["missing"]
        forbidden_absent = not issues["forbidden"]
        rows.append({
            "id": item["id"],
            "prompt": item["prompt"],
            "expectedDomain": item["domain"],
            "actualDomain": intent.get("domain"),
            "actualAppType": intent.get("appType"),
            "confidence": intent.get("confidence"),
            "domainEvidence": intent.get("domain_evidence", []),
            "domainCorrect": domain_correct,
            "requiredEntitiesPresent": required_present,
            "forbiddenEntitiesAbsent": forbidden_absent,
            "missingRequiredEntities": issues["missing"],
            "forbiddenEntitiesFound": issues["forbidden"],
            "requiredEntities": sorted(rule["required"]),
            "entities": all_entities,
            "runtimePassed": result.get("runtime", {}).get("ok", False),
            "pipelineSucceeded": result.get("ok", False),
            "repairStrategies": sorted({repair["strategy"] for repair in result.get("repairLog", [])}),
            "repairCount": len(result.get("repairLog", [])),
            "latencyMs": result.get("metrics", {}).get("latencyMs", 0),
            "estimatedCostUsd": result.get("costBreakdown", {}).get("estimatedUsd", 0),
        })
    summary = summarize_domain_rows(rows)
    report = {"generatedAt": timestamp(), "summary": summary, "results": rows}
    if write_report:
        REPORTS.mkdir(parents=True, exist_ok=True)
        DOMAIN_ACCURACY_PATH.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report


def generate_final_submission_report(write_report: bool = True) -> dict[str, Any]:
    evaluation = evaluate_appspec_dataset(write_report=True)
    domain_accuracy = run_domain_accuracy_suite(write_report=True)
    eval_summary = evaluation["summary"]
    domain_summary = domain_accuracy["summary"]
    report = {
        "generatedAt": timestamp(),
        "mode": "deterministic offline unless ONEATLAS_LIVE_AI=1 is set",
        "artifacts": {
            "evaluationLog": "reports/oneatlas_evaluation.json",
            "domainAccuracyReport": "reports/domain_accuracy_report.json",
            "finalSubmissionReport": "reports/final_submission_report.json",
        },
        "summary": {
            "successRate": eval_summary["successRate"],
            "runtimePassRate": eval_summary["runtimePassRate"],
            "domainAccuracy": domain_summary["domainAccuracy"],
            "repairCount": eval_summary["repairCount"] + domain_summary["repairCount"],
            "providerStatistics": eval_summary.get("providerStatistics", {}),
            "averageLatencyMs": round(mean([eval_summary["averageLatencyMs"], domain_summary["averageLatencyMs"]]), 2),
            "averageCostUsd": round(mean([eval_summary["averageCostUsd"], domain_summary["averageCostUsd"]]), 6),
        },
        "evaluationSummary": eval_summary,
        "domainAccuracySummary": domain_summary,
        "submissionReadiness": {
            "status": "ready_for_submission_demo",
            "strengths": [
                "Deterministic multi-stage compiler pipeline with isolated intent, schema, AppSpec, validation, repair, and runtime stages.",
                "Config-driven Groq, Gemini, and OpenRouter provider chain with offline determinism and live mode fallback.",
                "Domain-first intent extraction with evidence, confidence, clarification questions, and domain repair.",
                "Evaluation and adversarial reports include actual numbers and are generated from local pipeline runs.",
            ],
            "remainingWeaknesses": [
                "Live provider calls require user-supplied API keys and were not exercised in offline CI.",
                "The compiler uses deterministic builders after provider calls to preserve executable guarantees; live model JSON is advisory rather than the source of truth.",
            ],
        },
    }
    if write_report:
        REPORTS.mkdir(parents=True, exist_ok=True)
        FINAL_SUBMISSION_PATH.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report


def generate_final_review_report(write_report: bool = True) -> dict[str, Any]:
    tests = run_unit_test_probe()
    evaluation = evaluate_appspec_dataset(write_report=True)
    domain_accuracy = run_domain_accuracy_suite(write_report=True)
    live_provider = verify_live_provider_mode(write_report=True)
    eval_summary = evaluation["summary"]
    domain_summary = domain_accuracy["summary"]
    repair_statistics = {
        "evaluationRepairCount": eval_summary["repairCount"],
        "domainRepairCount": domain_summary["repairCount"],
        "totalRepairCount": eval_summary["repairCount"] + domain_summary["repairCount"],
        "evaluationStrategies": eval_summary.get("repairStrategyCounts", {}),
        "domainStrategies": domain_summary.get("repairStrategyCounts", {}),
        "smokeTests": evaluation.get("repairSmokeTests", []),
    }
    report = {
        "generatedAt": timestamp(),
        "tests_passed": tests["passed"],
        "test_command": tests["command"],
        "test_summary": tests,
        "evaluation_score": eval_summary["successRate"],
        "runtime_pass_rate": eval_summary["runtimePassRate"],
        "domain_accuracy": domain_summary["domainAccuracy"],
        "repair_statistics": repair_statistics,
        "provider_statistics": {
            **eval_summary.get("providerStatistics", {}),
            "liveProviderVerification": live_provider["summary"],
        },
        "average_latency_ms": round(mean([eval_summary["averageLatencyMs"], domain_summary["averageLatencyMs"]]), 2),
        "average_cost_usd": round(mean([eval_summary["averageCostUsd"], domain_summary["averageCostUsd"]]), 6),
        "artifacts": {
            "evaluationLog": "reports/oneatlas_evaluation.json",
            "domainAccuracyReport": "reports/domain_accuracy_report.json",
            "liveProviderVerification": "reports/live_provider_verification.json",
            "finalReviewReport": "reports/final_review_report.json",
        },
        "remaining_limitations": [
            "Live provider success depends on GROQ_API_KEY, GEMINI_API_KEY, and OPENROUTER_API_KEY being configured and reachable from the deployment environment.",
            "Deterministic builders remain the source of executable AppSpec guarantees after provider telemetry is recorded.",
        ],
    }
    if write_report:
        REPORTS.mkdir(parents=True, exist_ok=True)
        FINAL_REVIEW_PATH.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report


def verify_live_provider_mode(write_report: bool = True) -> dict[str, Any]:
    gateway = AIGateway(live_mode=True)
    result = gateway.complete("intent", "Return a minimal JSON object: {\"ok\": true}.")
    records = gateway.cost_breakdown()["records"]
    failures = gateway.cost_breakdown()["failures"]
    configured_keys = {
        "groq": bool(os.getenv("GROQ_API_KEY")),
        "gemini": bool(os.getenv("GEMINI_API_KEY")),
        "openrouter": bool(os.getenv("OPENROUTER_API_KEY")),
    }
    attempted_providers = sorted({record["provider"] for record in records})
    successful_live_calls = [
        record for record in records
        if record.get("source") == "llm" and record.get("status") in {"ok", "fallback"} and not record.get("error")
    ]
    summary = {
        "liveModeForcedForVerification": True,
        "configuredKeys": configured_keys,
        "providerChain": gateway.cost_breakdown().get("providerChain", []),
        "attemptedProviders": attempted_providers,
        "fallbackBehaviorVerified": len(attempted_providers) > 1 or any(record.get("fallbackUsed") for record in records),
        "actualProviderCallSucceeded": bool(successful_live_calls),
        "finalStatus": result.get("status"),
        "failureCount": len(failures),
    }
    report = {
        "generatedAt": timestamp(),
        "summary": summary,
        "records": records,
        "failures": failures,
        "note": "If API keys are absent, this verifies live-mode routing/fallback instrumentation but cannot prove successful external provider responses.",
    }
    if write_report:
        REPORTS.mkdir(parents=True, exist_ok=True)
        LIVE_PROVIDER_PATH.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report


def run_unit_test_probe() -> dict[str, Any]:
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=30)
    output = "\n".join(part for part in [completed.stdout, completed.stderr] if part)
    return {
        "passed": completed.returncode == 0,
        "command": " ".join(command),
        "returnCode": completed.returncode,
        "outputPreview": output[-2000:],
    }


def summarize_domain_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    passed = [
        row for row in rows
        if row["domainCorrect"] and row["requiredEntitiesPresent"] and row["forbiddenEntitiesAbsent"] and row["pipelineSucceeded"]
    ]
    return {
        "total": total,
        "passed": len(passed),
        "failed": total - len(passed),
        "domainAccuracy": round(100 * len(passed) / total, 2),
        "domainCorrectRate": rate(rows, "domainCorrect"),
        "requiredEntityPassRate": rate(rows, "requiredEntitiesPresent"),
        "forbiddenEntityPassRate": rate(rows, "forbiddenEntitiesAbsent"),
        "runtimePassRate": rate(rows, "runtimePassed"),
        "repairCount": sum(row["repairCount"] for row in rows),
        "averageLatencyMs": round(mean(row["latencyMs"] for row in rows), 2),
        "averageCostUsd": round(mean(row["estimatedCostUsd"] for row in rows), 6),
        "repairStrategyCounts": dict(Counter(strategy for row in rows for strategy in row["repairStrategies"])),
    }


def rate(rows: list[dict[str, Any]], key: str) -> float:
    if not rows:
        return 0.0
    return round(100 * sum(1 for row in rows if row[key]) / len(rows), 2)


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()
