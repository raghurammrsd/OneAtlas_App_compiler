from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


AppType = Literal[
    "school_erp",
    "hospital",
    "veterinary_clinic",
    "restaurant",
    "gym",
    "recruitment",
    "real_estate",
    "logistics",
    "legal",
    "ngo",
    "manufacturing",
    "agriculture",
    "crm",
    "project_management",
    "ecommerce",
    "hr_tool",
    "inventory",
    "content_platform",
    "analytics",
    "custom",
]
FieldType = Literal["uuid", "string", "text", "email", "url", "boolean", "integer", "decimal", "datetime", "enum", "json"]
RelationType = Literal["hasMany", "belongsTo", "hasOne"]
DeleteAction = Literal["cascade", "restrict", "setNull"]
HttpMethod = Literal["GET", "POST", "PATCH", "PUT", "DELETE"]
PageLayout = Literal["list", "detail", "dashboard", "settings"]
ComponentKind = Literal["table", "form", "chart", "card"]
TriggerEvent = Literal["created", "updated", "deleted", "status_changed"]
AuthType = Literal["oauth2", "api_key", "webhook_secret", "none"]
Severity = Literal["error", "warning"]
StageName = Literal["intent", "schema", "appspec", "repair", "runtime"]
RepairStrategy = Literal["structural_repair", "field_repair", "consistency_repair", "domain_repair"]
GenerationSource = Literal["llm", "deterministic_fallback"]


class AppIntent(StrictModel):
    appName: str
    appType: AppType
    domain: str = "custom"
    confidence: float = 0.0
    domain_evidence: list[str] = Field(default_factory=list)
    domain_reasoning: str | None = None
    features: list[str]
    entities: list[str]
    integrations_requested: list[str]
    assumptions: list[str]
    clarification_required: bool = False
    clarification_question: str | None = None
    clarification_questions: list[str] = Field(default_factory=list)
    clarification_answers: list[str] = Field(default_factory=list)
    clarification_reason: str | None = None


class FieldSchema(StrictModel):
    name: str
    type: FieldType
    nullable: bool
    isRelation: bool
    isPrimary: bool
    isUnique: bool
    references: str | None = None


class RelationSchema(StrictModel):
    type: RelationType
    target: str
    foreignKey: str
    onDelete: DeleteAction = "restrict"


class EntitySchema(StrictModel):
    name: str
    tableName: str
    fields: list[FieldSchema]
    relations: list[RelationSchema] = Field(default_factory=list)


class DataSchema(StrictModel):
    entities: list[EntitySchema]


class PageSpec(StrictModel):
    name: str
    route: str
    layout: PageLayout
    boundEntity: str
    components: list[ComponentKind]


class ApiEndpointSpec(StrictModel):
    path: str
    method: HttpMethod
    handlerDescription: str
    boundEntity: str
    authRequired: bool
    rateLimit: bool


class EntityPermission(StrictModel):
    role: str
    entity: str
    read: bool
    write: bool
    delete: bool


class AuthRules(StrictModel):
    roles: list[str]
    permissionMatrix: list[EntityPermission]


class IntegrationTriggerDescriptor(StrictModel):
    event: str
    description: str
    entityHints: list[str] = Field(default_factory=list)


class IntegrationActionDescriptor(StrictModel):
    id: str
    description: str
    inputSchema: dict[str, str]
    outputSchema: dict[str, str]


class IntegrationDescriptor(StrictModel):
    id: str
    displayName: str
    authType: AuthType
    implemented: bool
    triggers: list[IntegrationTriggerDescriptor]
    actions: list[IntegrationActionDescriptor]
    notes: str | None = None


class IntegrationHook(StrictModel):
    integration: str
    trigger: str
    action: str
    entity: str
    payloadSchema: dict[str, str]


class WorkflowTrigger(StrictModel):
    entity: str
    event: TriggerEvent
    condition: str | None = None


class WorkflowStub(StrictModel):
    name: str
    trigger: WorkflowTrigger
    integration: str
    action: str
    payload: dict[str, str]


class AppSpec(StrictModel):
    appName: str
    appType: AppType
    assumptions: list[str]
    dataSchema: DataSchema
    pages: list[PageSpec]
    apiEndpoints: list[ApiEndpointSpec]
    authRules: AuthRules
    integrationHooks: list[IntegrationHook]
    workflowStubs: list[WorkflowStub]


class StageValidationError(StrictModel):
    errorCode: str
    stage: StageName
    message: str
    severity: Severity
    path: str = "$"
    meta: dict[str, Any] = Field(default_factory=dict)


class StageValidationReport(StrictModel):
    stage: StageName
    valid: bool
    errors: list[StageValidationError]
    warnings: list[StageValidationError] = Field(default_factory=list)


class RepairAttempt(StrictModel):
    strategy: RepairStrategy
    stage: StageName
    before: Any
    after: Any
    timestamp: str
    outcome: Literal["repaired", "escalated", "failed"]
    errorCodes: list[str] = Field(default_factory=list)
    reason: str | None = None


class CostRecord(StrictModel):
    stage: StageName
    provider: str
    model: str
    tokens: int
    latencyMs: float
    costUsd: float
    attempt: int
    status: Literal["ok", "retry", "fallback", "unavailable", "failed", "simulated"]
    error: str | None = None
    source: GenerationSource = "deterministic_fallback"
    fallbackUsed: bool = False
    providerChain: list[str] = Field(default_factory=list)


class PipelineEvent(StrictModel):
    event: Literal["stage_start", "stage_complete", "stage_failed", "repair_applied", "generation_complete"]
    stage: str
    timestamp: str
    payload: dict[str, Any] = Field(default_factory=dict)


class GenerateRequest(StrictModel):
    prompt: str = Field(..., min_length=1)
    clarification_response: str | None = None
    previous_job_id: str | None = None
    use_state: bool = True


class ManualRepairRequest(StrictModel):
    jobId: str | None = None
    stage: StageName
    output: Any = None
    errorHint: str | None = None
