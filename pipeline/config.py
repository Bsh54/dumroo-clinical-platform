"""Configuration and the cohort question specification."""

from __future__ import annotations

from dataclasses import asdict, dataclass


A1C_CODE = "4548-4"
T2D_CODE = "44054006"
METFORMIN = "metformin"
HEIGHT_CODE = "8302-2"
WEIGHT_CODE = "29463-7"
EGFR_CODE = "33914-3"
NEGATIVE_OK_CODES = frozenset({"38265-5"})
DEFAULT_MIN_CELL = 10


@dataclass(frozen=True)
class CohortSpec:
    """A reusable cohort question.

    The default is the Dumroo Problem 3 question.  The same engine answers any
    question of the form: patients aged ``age_min`` or more at the first
    ``drug``, with ``condition``, and at least one ``lab`` value in
    ``[lab_min, lab_max]`` on a later day (or the same day if ``same_day``).
    """

    drug: str = METFORMIN
    condition: str = T2D_CODE
    lab: str = A1C_CODE
    lab_min: float | None = 5.7
    lab_max: float | None = None
    lab_strict: bool = True
    age_min: int = 18
    age_max: int | None = None
    same_day: bool = False
    condition_before_drug: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "CohortSpec":
        allowed = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in allowed})


DEFAULT_COHORT = CohortSpec()
