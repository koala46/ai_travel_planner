# app/models/planning.py

from datetime import date as Date, time
from typing import Literal

from pydantic import BaseModel, Field


class TravelLeg(BaseModel):
    from_location: str
    to_location: str
    transport_mode: Literal[
        "walking",
        "cycling",
        "driving",
        "public_transport",
        "unknown",
    ] = "unknown"
    duration_minutes: int = Field(ge=0)
    distance_km: float | None = Field(default=None, ge=0)


class PlannedActivity(BaseModel):
    activity_type: Literal[
        "attraction",
        "meal",
        "break",
        "free_time",
    ]

    attraction_id: str | None = None
    attraction_name: str
    description: str

    start_time: time
    end_time: time

    duration_minutes: int = Field(gt=0)

    travel_from_previous: TravelLeg | None = None


class PlannedDay(BaseModel):
    day_number: int = Field(gt=0)
    date: Date | None = None
    title: str

    activities: list[PlannedActivity] = Field(default_factory=list)

    total_visit_minutes: int = Field(default=0, ge=0)
    total_travel_minutes: int = Field(default=0, ge=0)
    total_break_minutes: int = Field(default=0, ge=0)

    travel_from_previous_day: TravelLeg | None = None

class UnplannedAttraction(BaseModel):
    attraction_id: str
    attraction_name: str
    reason: str

class ProposedDay(BaseModel):
    day_number: int = Field(gt=0)
    title: str
    attraction_ids: list[str] = Field(
        default_factory=list
    )


class ProposedItinerary(BaseModel):
    days: list[ProposedDay] = Field(
        default_factory=list
    )

class PlannedItinerary(BaseModel):
    destination: str
    days: list[PlannedDay] = Field(default_factory=list)

    total_visit_minutes: int = Field(default=0, ge=0)
    total_travel_minutes: int = Field(default=0, ge=0)

    unplanned_attraction_ids: list[str] = Field(
        default_factory=list
    )

    unplanned_attractions: list[UnplannedAttraction] = Field(
        default_factory=list
    )

    planning_warnings: list[str] = Field(
        default_factory=list
    )
    total_interday_travel_minutes: int = 0
    total_interday_travel_distance_km: float | None = None

class TravelMatrix(BaseModel):
    transport_mode: Literal[
        "walking",
        "cycling",
        "driving",
    ]

    # Matrix values are indexed by origin and destination attraction IDs.
    durations_minutes: dict[str, dict[str, int | None]]
    distances_km: dict[str, dict[str, float | None]]

    missing_coordinate_ids: list[str] = Field(default_factory=list)