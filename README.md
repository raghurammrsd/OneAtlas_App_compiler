# NL App Compiler

Python/FastAPI prototype for the demo task, shaped as a production-style AI software compiler workbench:

```text
natural language -> structured intent -> architecture -> strict config -> validation/repair -> executable runtime
```

This is intentionally built as a compiler-style system, not a single prompt. The current implementation is deterministic and dependency-light; it can be extended with LLM calls at stage boundaries, but the reliability layer does not depend on an LLM behaving perfectly.

## Run

```bash
python3 -m uvicorn src.main:app --reload
```

Open `http://127.0.0.1:8000`.

Useful commands:

```bash
python3 src/cli.py "Build a CRM with login, contacts, dashboard, role-based access, and premium plan with payments. Admins can see analytics."
python3 -m unittest discover -s tests
python3 src/evaluate.py
```

## Pipeline

1. `intent_extraction`
   Parses domain, features, entities, roles, ambiguity, conflicts, and business rules.

2. `system_design`
   Converts intent into architecture: ownership model, flows, permissions, roles, and primary entities.

3. `schema_generation`
   Generates strict app config: UI pages/components, REST API endpoints, DB tables/relations, auth rules, and business logic.

4. `refinement`
   Normalizes IDs, roles, endpoint links, UI form fields, navigation, and stable build IDs.

5. `validation_repair`
   Validates the Pydantic contract and cross-layer invariants, then repairs specific broken parts.

6. `runtime_execution`
   Executes the config in an in-memory runtime and proves pages, endpoints, auth, tables, and sample CRUD work.

## Production Workbench

The browser UI at `http://127.0.0.1:8000` includes:

- Dark developer-platform workbench with prompt editor and live compiler output.
- Tabs for intent, design, DB schema, API schema, auth, validation, repair, runtime, metrics, and graphs.
- Collapsible JSON tree viewers with syntax-colored values.
- Pipeline progress timeline with stage status badges.
- Multi-agent execution rail for Intent, Design, Schema, Validation, Repair, and Runtime agents.
- Stateful follow-up prompts that evolve the current application instead of discarding it.
- Migration/change logs and architecture diffs for requirement evolution.
- Interactive SVG graphs for entities, API dependencies, RBAC, page-endpoint mappings, and runtime execution.

## Strict Contract

The output contract lives in `src/app_compiler/models.py` using Pydantic with `extra="forbid"`.

Cross-layer checks live in `src/app_compiler/validation.py`, including:

- API handler/output tables must exist in DB schema.
- API input `sourceColumn` fields must resolve to real `table.column` pairs.
- UI `dataSource` and `submitEndpoint` must resolve to generated API endpoints.
- UI form fields must be accepted by the target API endpoint.
- Auth-required apps need `users`, `admin`, and `login`.
- Premium/payment logic requires `plans`, `subscriptions`, `payments`, and `billing_checkout`.
- Advanced checks for orphan endpoints, invalid foreign keys, RBAC gaps, unreachable CRUD flows, broken route mappings, duplicate entities, ownership mismatches, and schema evolution safety.

## Repair Engine

`src/app_compiler/repair.py` repairs locally instead of blindly retrying everything:

- Missing table -> add from catalog template.
- Missing column -> add inferred typed column.
- Missing role -> add role and permission rows.
- Missing endpoint -> regenerate the specific endpoint.
- Missing login page -> regenerate only login UI and login endpoint.
- Broken UI form field -> add/align the endpoint input field.

The UI has a repair demo selector that intentionally injects `missing_table`, `missing_endpoint`, or `bad_role` faults before validation.

## Execution Awareness

`src/app_compiler/runtime.py` is a small in-memory runtime. It checks:

- all pages resolve their endpoints
- all endpoints resolve their tables
- role access is enforceable
- endpoint accessibility by role
- auth/session flow
- a sample create/list/read/update flow executes for a user-owned table
- foreign key integrity
- runtime dead-end flows

A config that validates but cannot execute is marked failed.

## Evaluation Metrics

Dataset: 10 product prompts + 10 edge cases in `src/app_compiler/evaluation.py`.

Latest local run:

```text
total: 20
success rate: 100.0%
runtime pass rate: 100.0%
average latency: 5.13 ms
average repair passes: 0.6
total repair actions: 16
failure types: {}
```

The full report is written to `reports/evaluation.json` by:

```bash
python3 src/evaluate.py
```

## Cost vs Quality

Current prototype uses deterministic local compilation with zero LLM calls, which makes latency and variance low. A production version can add LLMs only at bounded stage interfaces:

- Fast mode: deterministic generation and validation.
- Standard mode: deterministic generation, targeted repair, runtime execution.
- Strict mode: same checks plus stage-specific LLM regeneration only when local repair cannot resolve diagnostics.

This keeps the expensive/non-deterministic part behind strict contracts and lets validation decide exactly what needs regeneration.
