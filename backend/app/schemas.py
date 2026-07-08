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
    birth_longitude: float | None = Field(default=None, ge=-180, le=180)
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


class ChartPillar(BaseModel):
    gan: str
    zhi: str
    hidden_stems: list[str]
    ten_god_gan: str
    ten_god_zhi: list[str]

    @property
    def gan_zhi(self) -> str:
        return f"{self.gan}{self.zhi}"


class Chart(BaseModel):
    year: ChartPillar
    month: ChartPillar
    day: ChartPillar
    time: ChartPillar

    @property
    def pillars(self) -> str:
        return " ".join([self.year.gan_zhi, self.month.gan_zhi, self.day.gan_zhi, self.time.gan_zhi])


class DaYunEntry(BaseModel):
    index: int
    gan_zhi: str
    start_year: int
    end_year: int
    start_age: int
    end_age: int


class ChartContext(BaseModel):
    policy: Literal["true_solar_time", "clock_time"]
    input_datetime: str
    calculation_datetime: str
    birthplace: str
    chart: Chart
    da_yun: list[DaYunEntry]
    current_year_solar: str
    source: str
    time_correction: dict


class ChartCheck(BaseModel):
    day_anchor_recalculation: bool
    expected_day_pillar: str
    year_month_day_combination: bool
    solar_term_boundary: dict
    hour_stem_wu_shu_dun: bool
    expected_hour_gan: str
    hidden_stems_valid: bool
    luck_cycle_count: int
    passed: bool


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
    chart_contexts: dict[str, ChartContext] = {}
    chart_checks: dict[str, ChartCheck] = {}
    approved_findings: list[Finding] = []
    advice: list[Advice] = []
    final_report: dict | None = None
