from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from typing import Any, Generator
from uuid import uuid4

from .appspec_pipeline import run_appspec_pipeline
from .appspec_repair import repair_stage
from .appspec_validation import validate_stage

JOBS: dict[str, dict[str, Any]] = {}
CURRENT_APPSPEC: dict[str, Any] | None = None
LOCK = threading.RLock()


def create_generation_job(prompt: str, previous_spec: dict[str, Any] | None = None) -> dict[str, str]:
    job_id = uuid4().hex
    now = timestamp()
    with LOCK:
        JOBS[job_id] = {
            "jobId": job_id,
            "prompt": prompt,
            "status": "queued",
            "events": [],
            "result": None,
            "error": None,
            "createdAt": now,
            "updatedAt": now,
            "previousSpec": previous_spec,
        }
    thread = threading.Thread(target=run_job, args=(job_id,), daemon=True)
    thread.start()
    return {"jobId": job_id}


def run_job(job_id: str) -> None:
    global CURRENT_APPSPEC
    with LOCK:
        job = JOBS[job_id]
        job["status"] = "running"
        job["updatedAt"] = timestamp()
        prompt = job["prompt"]
        previous_spec = job.get("previousSpec")

    def sink(event: dict[str, Any]) -> None:
        with LOCK:
            JOBS[job_id]["events"].append(event)
            JOBS[job_id]["updatedAt"] = timestamp()

    try:
        result = run_appspec_pipeline(prompt, previous_spec=previous_spec, event_sink=sink)
        with LOCK:
            JOBS[job_id]["status"] = "complete" if result["ok"] else "failed"
            JOBS[job_id]["result"] = result
            JOBS[job_id]["updatedAt"] = timestamp()
            if result["ok"]:
                CURRENT_APPSPEC = result["appSpec"]
    except Exception as exc:  # noqa: BLE001 - job status endpoint must capture failures.
        failure = {"event": "stage_failed", "stage": "compiler", "timestamp": timestamp(), "payload": {"error": str(exc)}}
        with LOCK:
            JOBS[job_id]["events"].append(failure)
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["error"] = str(exc)
            JOBS[job_id]["updatedAt"] = timestamp()


def get_generation_job(job_id: str) -> dict[str, Any] | None:
    with LOCK:
        job = JOBS.get(job_id)
        return clone_job(job) if job else None


def get_current_appspec() -> dict[str, Any] | None:
    with LOCK:
        return json.loads(json.dumps(CURRENT_APPSPEC)) if CURRENT_APPSPEC else None


def reset_jobs() -> None:
    global CURRENT_APPSPEC
    with LOCK:
        JOBS.clear()
        CURRENT_APPSPEC = None


def sse_event_stream(job_id: str) -> Generator[str, None, None]:
    last_index = 0
    while True:
        with LOCK:
            job = JOBS.get(job_id)
            if not job:
                yield format_sse("stage_failed", {"stage": "compiler", "error": "job not found"})
                return
            events = job["events"][last_index:]
            last_index = len(job["events"])
            status = job["status"]
        for event in events:
            yield format_sse(event["event"], event)
        if status in {"complete", "failed"} and not events:
            return
        time.sleep(0.1)


def manual_repair(job_id: str | None, stage: str, output: Any = None, error_hint: str | None = None) -> dict[str, Any]:
    context: dict[str, Any] = {}
    if job_id:
        job = get_generation_job(job_id)
        if not job:
            return {"ok": False, "error": "job not found"}
        result = job.get("result") or {}
        context = {
            "intent": result.get("intent", {}),
            "dataSchema": result.get("dataSchema", {}),
            "prompt": job.get("prompt"),
        }
        if output is None:
            if stage == "intent":
                output = result.get("intent", {})
            elif stage == "schema":
                output = result.get("dataSchema", {})
            elif stage == "appspec":
                output = result.get("appSpec", {})
    validation = validate_stage(stage, output, context)
    repaired = repair_stage(stage, output, validation, context)
    return {
        "ok": repaired["validation"]["valid"],
        "stage": stage,
        "errorHint": error_hint,
        "validationBefore": validation,
        "validationAfter": repaired["validation"],
        "repairLog": repaired["repairLog"],
        "output": repaired["output"],
    }


def format_sse(event_name: str, data: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data, sort_keys=True)}\n\n"


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def clone_job(job: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(job))

