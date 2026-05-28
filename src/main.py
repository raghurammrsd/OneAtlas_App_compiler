from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .app_compiler.evaluation import evaluate_dataset
from .app_compiler.models import CompileRequest, CompileResponse
from .app_compiler.pipeline import compile_app
from .app_compiler.runtime import execute_runtime
from .app_compiler.validation import validate_config

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"

app = FastAPI(
    title="NL App Compiler",
    description="Compiler-style natural-language to executable application configuration system.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=PUBLIC), name="static")

WORKBENCH_STATE: dict[str, Any] = {
    "current_config": None,
    "history": [],
}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(PUBLIC / "index.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "service": "nl-app-compiler", "runtime": "fastapi"}


@app.post("/api/compile", response_model=CompileResponse)
def compile_endpoint(request: CompileRequest) -> dict[str, Any]:
    prompt = request.prompt
    if request.clarification_response:
        prompt = f"{prompt}\nClarification: {request.clarification_response}"
    previous_config = request.previous_config
    if request.use_state and previous_config is None:
        previous_config = WORKBENCH_STATE["current_config"]
    result = compile_app(
        prompt=prompt,
        mode=request.mode,
        previous_config=previous_config,
        simulate_fault=request.simulate_fault,
    )
    if result["ok"]:
        WORKBENCH_STATE["current_config"] = result["config"]
        WORKBENCH_STATE["history"].append({
            "prompt": prompt,
            "buildId": result["config"].get("buildId"),
            "ok": result["ok"],
            "latencyMs": result["metrics"].get("latencyMs"),
            "migrationCount": result["metrics"].get("migrationCount"),
        })
        WORKBENCH_STATE["history"] = WORKBENCH_STATE["history"][-20:]
    return result


@app.post("/api/validate")
def validate_endpoint(config: dict[str, Any]) -> dict[str, Any]:
    return validate_config(config)


@app.post("/api/runtime")
def runtime_endpoint(config: dict[str, Any]) -> dict[str, Any]:
    return execute_runtime(config)


@app.get("/api/evaluate")
def evaluate_endpoint() -> dict[str, Any]:
    return evaluate_dataset(write_report=True)


@app.get("/api/state")
def state_endpoint() -> dict[str, Any]:
    return {
        "hasConfig": WORKBENCH_STATE["current_config"] is not None,
        "currentBuildId": WORKBENCH_STATE["current_config"].get("buildId") if WORKBENCH_STATE["current_config"] else None,
        "history": WORKBENCH_STATE["history"],
    }


@app.post("/api/reset")
def reset_endpoint() -> dict[str, Any]:
    WORKBENCH_STATE["current_config"] = None
    WORKBENCH_STATE["history"] = []
    return {"ok": True, "message": "Workbench state reset."}


@app.get("/api/examples")
def examples_endpoint() -> dict[str, Any]:
    return {
        "examples": [
            "Build a CRM with login, contacts, dashboard, role-based access, and premium plan with payments. Admins can see analytics.",
            "Create an inventory tool for warehouse staff with stock alerts, suppliers, product catalog, and manager reports.",
            "Build a public blog CMS with authors, editors, approval workflow, comments, and analytics for admins.",
            "Make a booking system for clinics with patients, appointments, staff roles, calendar, and reminders.",
        ]
    }
