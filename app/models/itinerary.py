from datetime import date as Date
from pydantic import BaseModel, Field, model_validator
from typing import Literal
from datetime import datetime, time

# --------------------------------------------------
# 3. ITINERARY AGENT OUTPUT
# --------------------------------------------------

class ItineraryActivity(BaseModel):
    """One activity scheduled during a particular day."""

    attraction_name: str
    description: str

    start_time: str | None = None
    duration_minutes: int | None = Field(
        default=None,
        gt=0
    )

    estimated_cost: float | None = Field(
        default=None,
        ge=0
    )


class ItineraryDay(BaseModel):
    """Activities planned for one day of the trip."""

    day_number: int = Field(gt=0)
    date: Date | None = None
    title: str

    activities: list[ItineraryActivity] = Field(
        default_factory=list
    )


class TripItinerary(BaseModel):
    """Complete itinerary produced by the Itinerary Agent."""

    destination: str
    summary: str

    days: list[ItineraryDay] = Field(
        default_factory=list
    )

    estimated_total_cost: float | None = Field(
        default=None,
        ge=0
    )
    currency: str = "EUR"
