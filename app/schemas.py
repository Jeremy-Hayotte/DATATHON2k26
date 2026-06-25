from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


Unit = Literal["posts", "unique_texts", "authors"]


class Scope(BaseModel):
    start: datetime | None = None
    end: datetime | None = None
    unit: Unit = "posts"


class ToolRequest(BaseModel):
    start: datetime | None = None
    end: datetime | None = None
    unit: Unit = "posts"
    frequency: Literal["15min", "hour", "day"] = "hour"
    limit: int = Field(default=10, ge=1, le=20)
    author: str | None = None
    post_id: str | None = None
    source_url: str | None = None
    query: str | None = None
    narrative_ids: list[str] = Field(default_factory=list)
    post_types: list[str] = Field(default_factory=list)
    window_a_start: datetime | None = None
    window_a_end: datetime | None = None
    window_b_start: datetime | None = None
    window_b_end: datetime | None = None
    sensitivity: float = Field(default=3.5, ge=0.1, le=20)


class ToolResponse(BaseModel):
    status: Literal["success", "error"] = "success"
    scope: Scope
    result: dict[str, Any]
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    method: dict[str, str] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class NarrativeItem(BaseModel):
    text_id: str
    labels: list[str]
    uncertain: bool = False
    justification_short: str = ""


class NarrativeBatch(BaseModel):
    items: list[NarrativeItem]


class CaseCreate(BaseModel):
    question: str
    requested_output: Literal["analysis", "strategy", "draft"] = "analysis"
    channel: Literal["x_post", "x_thread", "communique", "faq", "talking_points"] | None = None


class ApprovalRequest(BaseModel):
    approved: bool
    selected_option: str | None = None
    comment: str = ""


class AgentRequest(BaseModel):
    question: str
    case_id: str | None = None
    channel: Literal["x_post", "x_thread", "communique", "faq", "talking_points"] | None = None


class FactItem(BaseModel):
    statement: str
    value: str | int | float | None = None
    source_tool: str
    evidence_ids: list[str] = Field(default_factory=list)


class AnalystReport(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    direct_answer: str
    scope: dict[str, Any]
    computed_facts: list[FactItem] = Field(default_factory=list)
    model_results: list[dict[str, Any]] = Field(default_factory=list)
    interpretations: list[str] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)


class GeneratedFact(BaseModel):
    statement: str
    value: str = ""
    source_tool: str
    evidence_ids: list[str] = Field(default_factory=list)


class AnalystSynthesis(BaseModel):
    direct_answer: str
    computed_facts: list[GeneratedFact] = Field(default_factory=list)
    interpretations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class StrategyOption(BaseModel):
    option_id: str
    name: str
    objective: str
    target_audience: list[str]
    channel: str
    timing: str
    benefits: list[str]
    risks: list[str]
    required_evidence: list[str]
    monitoring_metrics: list[str]


class StrategyReport(BaseModel):
    risk_score: int = Field(ge=0, le=100)
    risk_level: Literal["LOW", "MODERATE", "HIGH", "CRITICAL"]
    risk_drivers: list[str]
    options: list[StrategyOption]
    recommended_option_id: str
    requires_human_approval: bool = True


class DraftReport(BaseModel):
    channel: str
    content: str
    facts_used: list[str]
    warnings: list[str]
    claim_check_status: Literal["PASS", "PASS_WITH_WARNINGS", "FAIL"]
    requires_human_approval: bool = True
