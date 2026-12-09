
from datetime import date as Date
from pydantic import BaseModel, Field, model_validator
from typing import Literal
from app.models.attraction import (
    DestinationRecommendations,
    ResearchResults,
)
from app.models.planning import PlannedItinerary
from app.models.budget import BudgetAnalysis
from app.models.itinerary import TripItinerary

# --------------------------------------------------
# 1. USER REQUESTS
# --------------------------------------------------



class TripRequest(BaseModel):
    """Structured description of the trip requested by the user."""

    destination: str | None = Field(
        default=None,
        description="Requested destination, e.g. Slovenia or Rome"
    )

    start_date: Date | None = None
    end_date: Date | None = None
    travel_period: str | None = None

    duration_days: int | None = Field(default=None, gt=0)

    budget: float | None = Field(
        default=None,
        ge=0,
        description="Total trip budget"
    )
    currency: str = "EUR"

    interests: list[str] = Field(default_factory=list)
    preferences: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)

    transport_preferences: list[str] = Field(
        default_factory=list
    )
    
    origin: str | None = None
    number_of_travelers: int = Field(default=1, gt=0)
    number_of_rooms: int = Field(default=1, gt=0)

    accommodation_preferences: list[str] = Field(
        default_factory=list
    )

    travel_style: Literal[
        "budget", "balanced", "comfortable"
    ] = "balanced"

    trip_intensity: Literal[
        "leisure", "medium", "high"
    ] = "medium"

    budget_scope: Literal[
        "per_person", "total"
    ] = "total"


    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date:
            if self.end_date < self.start_date:
                raise ValueError("End date cannot precede start date")
        return self


class TripState(BaseModel):
    request: TripRequest

    destination_recommendations: (
        DestinationRecommendations | None
    ) = None

    research_results: ResearchResults | None = None

    planned_itinerary: PlannedItinerary | None = None

    budget_analysis: BudgetAnalysis | None = None

    final_itinerary: TripItinerary | None = None