# OneAtlas AppSpec Compiler

FastAPI-based AI-native software compiler prototype:

```text
natural language -> AppIntent -> validation/repair -> DataSchema -> validation/repair -> AppSpec -> validation/repair -> runtime simulation
```

This is intentionally not a single-prompt script. Each compiler stage is isolated, typed with Pydantic, validated before handoff, repaired locally when possible, and executed through an in-memory runtime simulator.

## Run Locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn src.main:app --reload
```

Open `http://127.0.0.1:8000`.

Useful commands:

```bash
python3 src/evaluate.py
python3 -m unittest discover -s tests
```

## Required API

- `POST /api/generate` accepts `{ "prompt": "..." }` and returns `{ "jobId": "..." }`.
- `GET /api/generate/{job_id}/stream` streams `stage_start`, `stage_complete`, `stage_failed`, `repair_applied`, and `generation_complete` events over SSE. Prior events replay on reconnect.
- `GET /api/generate/{job_id}` returns job status, AppIntent, DataSchema, AppSpec, validation reports, repair log, cost breakdown, latency, runtime diagnostics, agents, and graphs.
- `POST /api/repair` manually repairs `{ jobId?, stage, output?, errorHint? }`.
- `GET /api/integrations` returns the integration registry.
- `GET /api/evaluation` runs the 12-prompt OneAtlas evaluation suite and writes `reports/oneatlas_evaluation.json`.

The older `/api/compile` endpoint is still present for compatibility with the original deterministic compiler path.

## Compiler Stages

1. `intent`
   Produces `AppIntent` with `appName`, `appType`, `domain`, `confidence`, `domain_evidence`, `features`, `entities`, `integrations_requested`, assumptions, and clarification questions.

2. `schema`
   Produces `DataSchema`. Every entity has `tenantId`; relations are bidirectional `hasMany`/`belongsTo`/`hasOne` shapes.

3. `appspec`
   Produces `AppSpec` with pages, API endpoints, auth rules, integration hooks, and workflow stubs.

4. `runtime`
   Simulates auth/session flow, CRUD operations, page-to-endpoint connectivity, endpoint accessibility by role, foreign key integrity, and runtime dead-end flows.

## Validation

`src/app_compiler/appspec_validation.py` returns structured errors:

```json
{
  "errorCode": "page_without_api",
  "stage": "appspec",
  "message": "Page 'Deals' has no API endpoint for entity 'Deal'.",
  "severity": "error"
}
```

Checks include JSON/schema contract, required fields, type safety, tenant fields, duplicate entities, domain consistency, invalid foreign keys, bidirectional relations, page/API consistency, RBAC consistency, workflow validity, integration registry validity, and runtime flow reachability.

## Repair Engine

`src/app_compiler/appspec_repair.py` implements four targeted strategies:

- `structural_repair`: malformed/truncated JSON and missing terminal keys.
- `field_repair`: missing fields, wrong types, invalid enum values, missing `tenantId`.
- `domain_repair`: removes entities that conflict with the detected domain and restores required domain records.
- `consistency_repair`: broken entity references, missing APIs for pages, invalid integrations/actions, workflow mismatches, relation inconsistencies.

Every attempt logs:

```json
{
  "strategy": "consistency_repair",
  "stage": "appspec",
  "before": {},
  "after": {},
  "timestamp": "2026-06-01T00:00:00Z",
  "outcome": "repaired"
}
```

The evaluation log includes repair smoke tests for malformed JSON, missing tenant fields, and missing page APIs.

## AI Gateway

The provider layer is config-driven via `src/app_compiler/routing_config.json`.

Implemented provider adapters:

- OpenAI
- Gemini / Google AI
- Groq

Registered provider placeholders/adapters:

- OpenRouter
- Anthropic
- DeepSeek
- Mistral

Environment variables:

```text
OPENAI_API_KEY
GEMINI_API_KEY
GOOGLE_AI_API_KEY
GROQ_API_KEY
ANTHROPIC_API_KEY
DEEPSEEK_API_KEY
MISTRAL_API_KEY
OPENROUTER_API_KEY
ONEATLAS_LIVE_AI=1
```

By default, `ONEATLAS_LIVE_AI` is off. The compiler runs deterministically and still records provider/model/token/cost entries through the gateway. With live mode enabled, routing uses Groq first, Gemini second, and OpenRouter last. Provider failures retry once and then move down the configured chain.

## Integration Registry

Implemented integrations:

- Slack
- WhatsApp via Twilio
- Gmail / Google Workspace
- Stripe
- Webhook

Stubbed with concrete metadata:

- Salesforce
- HubSpot
- Notion
- Airtable
- Twilio SMS
- Google Sheets
- Jira
- GitHub
- Zapier

Each registry item includes `id`, `displayName`, `authType`, trigger descriptors, action descriptors, input schema, and output schema. Workflow stubs reference concrete actions such as `slack.send_message`, `whatsapp.send_template_message`, `gmail.send_email`, `stripe.manage_subscription`, and `webhook.post_payload`.

## Workbench UI

The FastAPI-served UI at `/` is a dark developer workbench with:

- left-side prompt editor and follow-up prompt support
- right-side AppSpec output
- live SSE stage progress
- agent execution rail
- validation errors
- repair log
- runtime diagnostics
- integration registry panel
- evaluation dashboard
- graph views for entities, API dependencies, RBAC, page-endpoint mappings, and runtime execution

No landing page or marketing layer is used.

## Evaluation

Run:

```bash
python3 src/evaluate.py
```

Latest local run writes:

- `reports/oneatlas_evaluation.json`
- `reports/domain_accuracy_report.json`
- `reports/final_submission_report.json`
- `reports/final_review_report.json`
- `reports/live_provider_verification.json`

```text
prompts: 12
success rate: 100.0%
runtime pass rate: 100.0%
integration detection rate: 100.0%
domain accuracy: 100.0%
average latency: 11.02 ms
average estimated cost: $0.001521
repair strategies observed: domain_repair, plus structural/field/consistency smoke tests
unit tests: 30 passing
```

Summary from the generated report:

```text
Ran 12 OneAtlas evaluation prompts and 12 adversarial domain prompts. Evaluation success rate was 100.0%, runtime pass rate was 100.0%, integration detection was 100.0%, and adversarial domain accuracy was 100.0%. Total repair actions across final reporting were 6. The final review report also records live-provider chain verification for Groq -> Gemini -> OpenRouter and the current environment limitations.
```

## Cost vs Quality

The default path favors deterministic local compilation for stable demos and fast latency. Provider routing still records model/cost metadata so live providers can be enabled without changing stage implementations. The reliability boundary is the same in both modes: stage output must validate, targeted repair runs before fallback, and only executable AppSpecs pass.
