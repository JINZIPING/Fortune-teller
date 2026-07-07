from typing import Literal

from pydantic import BaseModel, Field, field_validator


Paradigm = Literal["ziping", "blind", "dual"]
PrimaryAxis = Literal["ziping", "blind"]
Depth = Literal["focused", "full"]
SolarTimeStatus = Literal["corrected", "uncorrected", "uncertain"]


class KnownEvent(BaseModel):
    year: int = Field(ge=1900, le=2100)
    category: str = Field(min_length=1)
    description: str = Field(min_length=1, max_length=120)


class ReadingRequest(BaseModel):
    access_password: str | None = Field(default=None, exclude=True)
    paradigm: Paradigm
    primary_axis: PrimaryAxis
    gender: Literal["female", "male"]
    birth_datetime: str = Field(min_length=1)
    birthplace: str = Field(min_length=1)
    current_age: int = Field(ge=0, le=130)
    solar_time_status: SolarTimeStatus
    known_events: list[KnownEvent]
    analysis_areas: list[str]
    question: str | None = Field(default=None, max_length=500)
    depth: Depth = "focused"

    @field_validator("analysis_areas")
    @classmethod
    def validate_analysis_areas(cls, value: list[str]) -> list[str]:
        if not 1 <= len(value) <= 3:
            raise ValueError("请选择 1–3 个想问方向")
        return value


class ValidationIssue(BaseModel):
    field: str
    message: str


class Finding(BaseModel):
    category: str
    claim: str
    paradigm: PrimaryAxis
    role: Literal["primary", "secondary"]
    confidence: Literal["high", "medium", "low"]
    chart_evidence: list[str]
    source_sections: list[str]
    known_event_evidence: list[str]


class Advice(BaseModel):
    advice: str
    finding_refs: list[str]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    knowledge_loaded: bool
    knowledge_version: str
    deepseek_configured: bool
    access_control_enabled: bool
    flash_model: str
    pro_model: str


class ReadingResponse(BaseModel):
    status: Literal["needs_input", "completed", "chart_failed", "reasoning_failed", "quality_failed"]
    message: str
    knowledge_version: str
    primary_axis: PrimaryAxis | None = None
    input_issues: list[ValidationIssue] = []
    approved_findings: list[Finding] = []
    advice: list[Advice] = []
    final_report: dict | None = None
