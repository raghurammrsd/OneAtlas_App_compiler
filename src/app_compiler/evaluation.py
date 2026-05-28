from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

from .pipeline import compile_app

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"

DATASET: list[dict[str, str]] = [
    {
        "id": "product_01",
        "category": "product",
        "prompt": "Build a CRM with login, contacts, dashboard, role-based access, and premium plan with payments. Admins can see analytics.",
    },
    {
        "id": "product_02",
        "category": "product",
        "prompt": "Create an inventory tool for warehouse staff with products, stock levels, suppliers, reorder alerts, dashboard, and manager reports.",
    },
    {
        "id": "product_03",
        "category": "product",
        "prompt": "Build a project management app with teams, projects, tasks, comments, owners, member permissions, and notifications.",
    },
    {
        "id": "product_04",
        "category": "product",
        "prompt": "Create a support desk with customers, tickets, agents, ticket priorities, internal comments, dashboard, and email alerts.",
    },
    {
        "id": "product_05",
        "category": "product",
        "prompt": "Build a course platform with instructors, students, courses, lessons, enrollments, premium courses, and payments.",
    },
    {
        "id": "product_06",
        "category": "product",
        "prompt": "Make a clinic booking system with patients, appointments, clinicians, staff role permissions, calendar, and reminders.",
    },
    {
        "id": "product_07",
        "category": "product",
        "prompt": "Create a finance dashboard for accounts, transactions, invoices, expense categories, accountants, managers, and analytics.",
    },
    {
        "id": "product_08",
        "category": "product",
        "prompt": "Build a marketplace with vendors, listings, buyers, orders, payments, vendor dashboard, and admin moderation.",
    },
    {
        "id": "product_09",
        "category": "product",
        "prompt": "Create a hiring pipeline with candidates, jobs, recruiters, hiring managers, interview notes, approval workflow, and dashboard.",
    },
    {
        "id": "product_10",
        "category": "product",
        "prompt": "Build a public content CMS with authors, editors, posts, comments, publishing approval, and admin analytics.",
    },
    {
        "id": "edge_01",
        "category": "edge",
        "prompt": "Build an app.",
    },
    {
        "id": "edge_02",
        "category": "edge",
        "prompt": "Make a public no-login portal, but admins need private analytics and role-based access.",
    },
    {
        "id": "edge_03",
        "category": "edge",
        "prompt": "Build a free-only learning platform with premium subscriptions and payments.",
    },
    {
        "id": "edge_04",
        "category": "edge",
        "prompt": "Create something for tracking stuff with reports.",
    },
    {
        "id": "edge_05",
        "category": "edge",
        "prompt": "Build a CRM but only mention a dashboard and payments, no contacts.",
    },
    {
        "id": "edge_06",
        "category": "edge",
        "prompt": "Create a booking app where guests can book without login and staff manage appointments with permissions.",
    },
    {
        "id": "edge_07",
        "category": "edge",
        "prompt": "Build a marketplace with vendors and orders, but don't use payments yet and keep payment tables ready.",
    },
    {
        "id": "edge_08",
        "category": "edge",
        "prompt": "I need a dashboard for leads, tickets, invoices, courses, and patients.",
    },
    {
        "id": "edge_09",
        "category": "edge",
        "prompt": "Make a tool for doctors; patients are public but medical notes are private to staff.",
    },
    {
        "id": "edge_10",
        "category": "edge",
        "prompt": "Build a content app with publishing, approval, comments, export, and no authentication.",
    },
]


def evaluate_dataset(write_report: bool = False) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for item in DATASET:
        result = compile_app(item["prompt"])
        results.append({
            "id": item["id"],
            "category": item["category"],
            "prompt": item["prompt"],
            "ok": result["ok"],
            "runtimePassed": result["runtime"]["ok"],
            "latencyMs": result["metrics"]["latencyMs"],
            "repairPasses": result["metrics"]["repairPasses"],
            "repairActions": result["metrics"]["repairActions"],
            "failureTypes": result["validation"]["failureTypes"],
            "clarifications": result["config"].get("source", {}).get("clarificationsNeeded", []),
            "tables": len(result["config"].get("database", {}).get("tables", [])),
            "endpoints": len(result["config"].get("api", {}).get("endpoints", [])),
            "pages": len(result["config"].get("ui", {}).get("pages", [])),
        })

    summary = summarize(results)
    report = {
        "summary": summary,
        "results": results,
        "tradeoff": {
            "fast": "One deterministic pass, no repair fault injection; lowest latency, acceptable for clear prompts.",
            "standard": "Deterministic generation plus targeted repair and runtime execution; default path used for metrics.",
            "strict": "Same compiler path with room to increase repair pass budget or add external LLM regeneration for unresolved gaps.",
            "currentRun": {
                "estimatedLlmCalls": 0,
                "avgDeterministicOps": round(mean(row["tables"] + row["endpoints"] + row["pages"] for row in results), 2),
            },
        },
    }
    if write_report:
        REPORTS.mkdir(parents=True, exist_ok=True)
        (REPORTS / "evaluation.json").write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    failures = Counter(failure for row in results for failure in row["failureTypes"])
    return {
        "total": total,
        "successes": sum(1 for row in results if row["ok"]),
        "successRate": round(100 * sum(1 for row in results if row["ok"]) / total, 2),
        "runtimePassRate": round(100 * sum(1 for row in results if row["runtimePassed"]) / total, 2),
        "avgLatencyMs": round(mean(row["latencyMs"] for row in results), 2),
        "avgRepairPasses": round(mean(row["repairPasses"] for row in results), 2),
        "totalRepairActions": sum(row["repairActions"] for row in results),
        "failureTypeCounts": dict(sorted(failures.items())),
        "productSuccessRate": rate(row for row in results if row["category"] == "product"),
        "edgeSuccessRate": rate(row for row in results if row["category"] == "edge"),
    }


def rate(rows_iter) -> float:
    rows = list(rows_iter)
    if not rows:
        return 0.0
    return round(100 * sum(1 for row in rows if row["ok"]) / len(rows), 2)
