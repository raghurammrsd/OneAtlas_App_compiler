# OneAtlas AppSpec Compiler

AI-Native Multi-Stage Software Generation System

## Overview

OneAtlas AppSpec Compiler transforms natural language product requirements into validated, executable application specifications through a structured compiler pipeline.

Unlike single-prompt AI generators, the system decomposes application generation into multiple validated stages with repair mechanisms, runtime verification, integration awareness, and provider routing.

Pipeline:

Natural Language
→ AppIntent
→ DataSchema
→ AppSpec
→ Runtime Verification

Each stage is independently validated, repaired when necessary, and only allowed to progress when consistency requirements are satisfied.

---

## Key Features

### Multi-Stage Compiler Architecture

The platform generates software through four independent stages:

| Stage         | Output                 |
| ------------- | ---------------------- |
| Intent Agent  | AppIntent              |
| Schema Agent  | DataSchema             |
| Design Agent  | AppSpec                |
| Runtime Agent | Execution Verification |

---

### Validation Engine

Automatic validation includes:

* Schema contract validation
* Entity consistency checks
* Tenant isolation enforcement
* Foreign key verification
* Workflow validation
* API/Page consistency checks
* RBAC validation
* Integration validation
* Runtime reachability verification

---

### Automated Repair Engine

The compiler automatically repairs generation failures using:

* Structural Repair
* Field Repair
* Domain Repair
* Consistency Repair

Every repair action is fully logged and auditable.

---

### AI Gateway & Provider Routing

Provider routing is configuration-driven.

Supported Providers:

* Groq
* Gemini
* OpenAI

Configured Fallback Chain:

```text
Groq
→ Gemini
→ OpenRouter
```

Routing supports:

* Retry handling
* Cost tracking
* Latency tracking
* Provider transparency
* Automatic failover

---

### Integration Registry

Implemented Integrations:

* Slack
* WhatsApp
* Gmail
* Stripe
* Webhooks

Additional Registry Support:

* Jira
* GitHub
* Google Sheets
* Notion
* Airtable
* Salesforce
* HubSpot
* Zapier

---

### Runtime Simulation

Generated applications are executed inside a runtime simulator which validates:

* Authentication flow
* CRUD operations
* Role access
* Entity relationships
* Workflow execution
* Endpoint connectivity

Only executable AppSpecs pass runtime validation.

---

## Architecture

```text
User Prompt
      │
      ▼
Intent Agent
      │
      ▼
Schema Agent
      │
      ▼
Design Agent
      │
      ▼
Validation Engine
      │
      ▼
Repair Engine
      │
      ▼
Runtime Simulator
      │
      ▼
Executable AppSpec
```

---

## Technology Stack

### Backend

* Python
* FastAPI
* Pydantic

### AI Layer

* Groq
* Gemini
* OpenAI
* OpenRouter

### Infrastructure

* SSE Streaming
* Runtime Simulation
* Config Driven Routing
* Integration Registry

---

## API Endpoints

### Generate Application

```http
POST /api/generate
```

### Stream Compiler Progress

```http
GET /api/generate/{jobId}/stream
```

### Fetch Generation Output

```http
GET /api/generate/{jobId}
```

### Manual Repair

```http
POST /api/repair
```

### Integration Registry

```http
GET /api/integrations
```

### Evaluation Suite

```http
GET /api/evaluation
```

---

## Local Development

Clone:

```bash
git clone https://github.com/raghurammrsd/OneAtlas_App_compiler.git
cd OneAtlas_App_compiler
```

Install:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run:

```bash
uvicorn src.main:app --reload
```

Open:

```text
http://localhost:8000
```

---

## Environment Variables

```env
ONEATLAS_LIVE_AI=1

OPENAI_API_KEY=
GROQ_API_KEY=
GEMINI_API_KEY=
GOOGLE_AI_API_KEY=
OPENROUTER_API_KEY=
ANTHROPIC_API_KEY=
DEEPSEEK_API_KEY=
MISTRAL_API_KEY=
```

---

## Evaluation Results

Latest Evaluation:

| Metric                | Result     |
| --------------------- | ---------- |
| Evaluation Prompts    | 12         |
| Success Rate          | 100%       |
| Runtime Pass Rate     | 100%       |
| Integration Detection | 100%       |
| Domain Accuracy       | 100%       |
| Unit Tests            | 30 Passing |
| Repair Actions        | 6          |

Generated Reports:

* oneatlas_evaluation.json
* final_submission_report.json
* final_review_report.json
* domain_accuracy_report.json
* live_provider_verification.json

---

## Design Principles

* Reliability before generation speed
* Validation before execution
* Repair before fallback
* Deterministic behavior when possible
* Runtime verification before acceptance
* Transparent provider routing

---

## Author

Sri Raghuram

AI Engineer Trial Submission — OneAtlas

