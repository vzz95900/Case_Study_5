"""Shared schemas, closed-set taxonomy definitions, and Pydantic models."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator

CAUSE_LABELS: tuple[str, ...] = (
    "Fall from height",
    "Struck by object",
    "Caught in/between",
    "Electrocution",
    "Trench/cave-in",
    "Slip/trip",
    "Chemical/burn",
    "Other",
)

ACTIVITY_LABELS: tuple[str, ...] = (
    "Shuttering/formwork",
    "Scaffolding",
    "Excavation",
    "Lifting/rigging",
    "Electrical work",
    "Welding/cutting",
    "Roofing",
    "Concreting",
    "Other",
)

MISSING_CONTROL_LABELS: tuple[str, ...] = (
    "Fall protection/harness",
    "Guardrails/edge protection",
    "LOTO/de-energization",
    "Trench shoring",
    "Crane exclusion zone",
    "PPE",
    "Inspection/supervision",
    "None stated",
)

CANONICAL_EQUIPMENT: tuple[str, ...] = (
    "scaffold",
    "extension ladder",
    "step ladder",
    "ladder",
    "aerial lift",
    "scissor lift",
    "roof edge",
    "skylight",
    "floor opening",
    "mobile crane",
    "tower crane",
    "crane",
    "excavator",
    "backhoe",
    "forklift",
    "dump truck",
    "bulldozer",
    "skid steer",
    "concrete pump",
    "formwork",
    "rebar",
    "steel beam",
    "trench wall",
    "trench box",
    "overhead power line",
    "electrical panel",
    "circular saw",
    "nail gun",
    "angle grinder",
    "welding torch",
    "air compressor",
    "none / not specified",
)

CauseType = Literal[
    "Fall from height",
    "Struck by object",
    "Caught in/between",
    "Electrocution",
    "Trench/cave-in",
    "Slip/trip",
    "Chemical/burn",
    "Other",
]

ActivityType = Literal[
    "Shuttering/formwork",
    "Scaffolding",
    "Excavation",
    "Lifting/rigging",
    "Electrical work",
    "Welding/cutting",
    "Roofing",
    "Concreting",
    "Other",
]

MissingControlType = Literal[
    "Fall protection/harness",
    "Guardrails/edge protection",
    "LOTO/de-energization",
    "Trench shoring",
    "Crane exclusion zone",
    "PPE",
    "Inspection/supervision",
    "None stated",
]


def normalize_equipment(raw: str | None) -> str:
    """Normalize equipment strings into concise lowercase canonical phrases."""
    if not raw or not str(raw).strip():
        return "none / not specified"
    text = " ".join(str(raw).strip().lower().split())
    aliases = {
        "none": "none / not specified",
        "n/a": "none / not specified",
        "na": "none / not specified",
        "not specified": "none / not specified",
        "unknown": "none / not specified",
        "none stated": "none / not specified",
        "scaffolding": "scaffold",
        "tubular scaffold": "scaffold",
        "rolling scaffold": "scaffold",
        "power line": "overhead power line",
        "powerline": "overhead power line",
        "high voltage line": "overhead power line",
        "shuttering": "formwork",
        "form panel": "formwork",
        "forms": "formwork",
        "trench": "trench wall",
        "excavation wall": "trench wall",
        "breaker panel": "electrical panel",
        "distribution panel": "electrical panel",
        "boom lift": "aerial lift",
        "manlift": "aerial lift",
        "harness": "none / not specified",
    }
    if text in aliases:
        return aliases[text]
    for canonical in CANONICAL_EQUIPMENT:
        if canonical != "none / not specified" and canonical in text:
            return canonical
    # Keep concise 1-4 word lowercase phrase
    words = text.split()[:4]
    return " ".join(words)


class AccidentExtraction(BaseModel):
    """Strict Pydantic schema for structured OSHA narrative extraction."""

    cause: CauseType = Field(..., description="Primary proximate hazard mechanism.")
    activity: ActivityType = Field(..., description="Standardized construction task.")
    equipment_involved: str = Field(
        ...,
        min_length=2,
        max_length=80,
        description="Normalized short lowercase equipment/structure phrase.",
    )
    missing_control: MissingControlType = Field(
        ..., description="Highest-priority missing or failed control."
    )
    evidence_span: str = Field(
        ...,
        min_length=5,
        max_length=400,
        description="Verbatim quote from the narrative supporting cause and missing_control.",
    )

    @field_validator("equipment_involved", mode="before")
    @classmethod
    def _clean_equipment(cls, value: str) -> str:
        return normalize_equipment(value)

    @field_validator("evidence_span", mode="before")
    @classmethod
    def _clean_evidence(cls, value: str) -> str:
        return " ".join(str(value or "").strip().split())


class GroundedWarningItem(BaseModel):
    """Single pre-task warning and preventive control grounded in specific Record IDs."""

    hazard_summary: str = Field(..., min_length=5, max_length=300)
    preventive_control: str = Field(..., min_length=5, max_length=300)
    cited_record_ids: list[str] = Field(..., min_length=1)
    verbatim_quote: str = Field(..., min_length=5, max_length=500)


class PreTaskWarningResponse(BaseModel):
    """Strict Pydantic schema for grounded pre-task safety briefing."""

    planned_activity: str
    overall_risk_note: str = Field(..., min_length=10, max_length=500)
    warnings: list[GroundedWarningItem] = Field(..., min_length=1, max_length=5)
