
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
from app.models.planning import TravelMatrix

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
    travel_period: str | None = Field(
        default=None,
        description="Additional information about travel period, e.g winter or may"
    )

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
    destination_scope: Literal[
        "city",
        "region",
        "country",
        "multiple_cities",
    ] | None = None

    
    @model_validator(mode="after")
    def validate_travel_dates(self):

        if self.start_date is not None and self.end_date is not None:

            if self.end_date < self.start_date:
                raise ValueError(
                    "End date cannot be earlier than start date."
                )

            self.duration_days = (
                self.end_date - self.start_date
            ).days + 1

        if self.duration_days is not None:
            if self.duration_days <= 0:
                raise ValueError(
                    "Trip duration must be positive."
                )

        return self


class TripState(BaseModel):
    request: TripRequest

    destination_recommendations: (
        DestinationRecommendations | None
    ) = None

    research_results: ResearchResults | None = None

    travel_matrix: TravelMatrix | None = None

    planned_itinerary: PlannedItinerary | None = None

    budget_analysis: BudgetAnalysis | None = None

    final_itinerary: TripItinerary | None = None