from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


ColumnType = Literal["uuid", "string", "text", "email", "url", "boolean", "integer", "decimal", "datetime", "enum", "json"]
HttpMethod = Literal["GET", "POST", "PATCH", "PUT", "DELETE"]
ComponentType = Literal["form", "data_table", "metric_grid", "activity_feed", "report", "pricing_table"]


class Column(StrictModel):
    name: str
    type: ColumnType
    required: bool = False
    unique: bool = False
    references: str | None = None
    default: Any = None
    enum: list[str] | None = None


class Index(StrictModel):
    name: str
    columns: list[str]
    unique: bool = False


class Table(StrictModel):
    name: str
    entity: str
    description: str
    ownership: Literal["system", "owner_user", "public"]
    columns: list[Column]
    indexes: list[Index] = Field(default_factory=list)
    seed: list[dict[str, Any]] = Field(default_factory=list)


class DatabaseConfig(StrictModel):
    provider: Literal["sqlite-compatible"]
    migrationMode: Literal["create_if_missing"]
    tables: list[Table]


class EndpointField(StrictModel):
    name: str
    type: ColumnType
    required: bool = False
    sourceColumn: str | None = None


class EndpointInput(StrictModel):
    contentType: Literal["none", "query", "path", "application/json"]
    fields: list[EndpointField] = Field(default_factory=list)


class EndpointOutput(StrictModel):
    type: Literal["record", "collection", "summary", "action"]
    table: str | None = None


class Handler(StrictModel):
    action: Literal["login", "aggregate", "list", "create", "read", "update", "delete", "checkout"]
    table: str | None = None
    recordScope: Literal["none", "role", "any", "own", "own_or_privileged"]


class Endpoint(StrictModel):
    id: str
    method: HttpMethod
    path: str
    description: str
    auth: bool
    roles: list[str]
    input: EndpointInput
    output: EndpointOutput
    handler: Handler
    validations: list[str] = Field(default_factory=list)


class ApiConfig(StrictModel):
    basePath: Literal["/api"]
    style: Literal["rest"]
    endpoints: list[Endpoint]


class Role(StrictModel):
    id: str
    label: str
    privileged: bool
    defaultRoute: str


class Permission(StrictModel):
    id: str
    role: str
    resource: str
    actions: list[Literal["create", "read", "update", "delete", "export"]]
    scope: Literal["none", "public", "own", "assigned_or_any", "any"]


class SessionConfig(StrictModel):
    strategy: Literal["signed_http_only_cookie"]
    ttlMinutes: int


class AuthConfig(StrictModel):
    required: bool
    providers: list[Literal["email_password", "anonymous"]]
    session: SessionConfig
    roles: list[Role]
    permissionMatrix: list[Permission]
    userTable: str | None


class Component(StrictModel):
    id: str
    type: ComponentType
    fields: list[str] = Field(default_factory=list)
    dataSource: str | None = None
    submitEndpoint: str | None = None
    state: dict[str, Any] = Field(default_factory=dict)


class Page(StrictModel):
    id: str
    path: str
    title: str
    layout: Literal["centered_form", "workspace"]
    requiresAuth: bool
    allowedRoles: list[str]
    components: list[Component]


class Theme(StrictModel):
    density: Literal["compact", "comfortable"]
    colorMode: Literal["light", "dark"]
    primary: str
    accent: str


class NavigationItem(StrictModel):
    label: str
    path: str
    pageId: str


class UiConfig(StrictModel):
    renderer: Literal["vanilla_runtime"]
    theme: Theme
    navigation: list[NavigationItem]
    pages: list[Page]


class LogicRule(StrictModel):
    id: str
    type: Literal["access", "gating", "workflow", "audit"]
    description: str
    appliesTo: list[str]
    condition: str
    fallback: str


class Workflow(StrictModel):
    id: str
    trigger: str
    steps: list[str]
    successState: str


class LogicConfig(StrictModel):
    rules: list[LogicRule]
    workflows: list[Workflow]


class RuntimeConfig(StrictModel):
    engine: Literal["in_memory_fastapi_simulator"]
    entrypoint: Literal["execute_runtime(config)"]
    requiredChecks: list[str]
    status: Literal["not_executed", "passed", "failed"]


class QualityConfig(StrictModel):
    mode: Literal["fast", "standard", "strict"]
    costStrategy: str
    costProxy: dict[str, int]


class CompilerMeta(StrictModel):
    name: Literal["NL App Compiler"]
    version: str
    pipeline: list[str]
    deterministic: bool


class SourceMeta(StrictModel):
    inputHash: str
    prompt: str
    previousBuildId: str | None = None
    assumptions: list[str]
    conflicts: list[dict[str, Any]]
    clarificationsNeeded: list[str]


class AppMeta(StrictModel):
    name: str
    slug: str
    productType: str
    description: str


class IntentSummary(StrictModel):
    stage: Literal["intent_extraction"]
    domain: dict[str, Any]
    features: list[str]
    roles: list[str]
    entities: list[str]
    businessRules: list[dict[str, Any]]
    ambiguity: dict[str, Any]


class ArchitectureSummary(StrictModel):
    domain: dict[str, Any]
    authRequired: bool
    roles: list[dict[str, Any]]
    primaryEntities: list[str]
    flows: list[dict[str, Any]]
    qualityControls: dict[str, Any]


class BuildConfig(StrictModel):
    schemaVersion: Literal["1.0.0"]
    compiler: CompilerMeta
    buildId: str
    source: SourceMeta
    app: AppMeta
    intent: IntentSummary
    architecture: ArchitectureSummary
    database: DatabaseConfig
    api: ApiConfig
    auth: AuthConfig
    ui: UiConfig
    logic: LogicConfig
    runtime: RuntimeConfig
    quality: QualityConfig


class CompileRequest(StrictModel):
    prompt: str = Field(..., min_length=1)
    mode: Literal["fast", "standard", "strict"] = "standard"
    previous_config: dict[str, Any] | None = None
    use_state: bool = True
    clarification_response: str | None = None
    simulate_fault: Literal["none", "missing_table", "missing_endpoint", "bad_role"] = "none"


class CompileResponse(StrictModel):
    ok: bool
    config: dict[str, Any]
    stages: list[dict[str, Any]]
    validation: dict[str, Any]
    runtime: dict[str, Any]
    metrics: dict[str, Any]
    repairLog: list[dict[str, Any]]
    agents: dict[str, Any] = Field(default_factory=dict)
    evolution: dict[str, Any] = Field(default_factory=dict)
    ambiguity: dict[str, Any] = Field(default_factory=dict)
    graphs: dict[str, Any] = Field(default_factory=dict)
    observability: dict[str, Any] = Field(default_factory=dict)
