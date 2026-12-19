
from pydantic import BaseModel, Field
from typing import Literal
from datetime import date

class ItineraryEdit(BaseModel):

    operation: Literal[
        "add_attraction",
        "remove_attraction",
        "move_attraction",
        "replace_attraction",
        "change_visit_duration",
    ]

    attraction_id: str | None = None

    source_day: int | None = None
    target_day: int | None = None

    replacement_id: str | None = None

    duration_minutes: int | None = Field(
        default=None,
        gt=0,
    )

class EditableVisit(BaseModel):

    attraction_id: str

    duration_minutes: int = Field(gt=0)


class EditableDay(BaseModel):

    day_number: int

    visits: list[EditableVisit] = Field(
        default_factory=list
    )

