
from datetime import date as Date
from pydantic import BaseModel, Field, model_validator
from typing import Literal
from datetime import datetime, time


class OpeningPeriod(BaseModel):
    opens_at: time
    closes_at: time


class DailyOpeningHours(BaseModel):
    date: Date
    is_closed: bool = False
    periods: list[OpeningPeriod] = Field(
        default_factory=list
    )
    last_admission: time | None = None


class TicketInformation(BaseModel):
    ticket_type: str
    price: float | None = None
    currency: str = "EUR"
    description: str | None = None


class AttractionResearch(BaseModel):
    attraction_id: str
    name: str

    attraction_description: str

    opening_hours: list[DailyOpeningHours] = Field(
        default_factory=list
    )

    min_visit_minutes: int | None = None
    recommended_visit_minutes: int | None = None

    tickets: list[TicketInformation] = Field(
        default_factory=list
    )

    reservation_required: bool | None = None

    source_urls: list[str] = Field(
        default_factory=list
    )

    last_verified: datetime | None = None

    confidence: Literal[
        "high", "medium", "low", "unknown"
    ] = "unknown"


class ResearchResults(BaseModel):
    attractions: list[AttractionResearch] = Field(
        default_factory=list
    )

class AttractionDescription(BaseModel):
    attraction_id: str
    attraction_description: str


class AttractionDescriptions(BaseModel):
    descriptions: list[AttractionDescription] = Field(default_factory=list)

# --------------------------------------------------
# 2. DESTINATION AGENT OUTPUT
# --------------------------------------------------

class AttractionRecommendation(BaseModel):
    """One attraction recommended by the Destination Agent."""
    attraction_id: str
    name: str
    location: str
    latitude: float | None = None
    longitude: float | None = None
    category: str

    description: str
    reason_for_recommendation: str
    recommendation_type: Literal[
        "direct_match",
        "related",
        "destination_highlight"
    ]

    estimated_visit_minutes: int | None = Field(
        default=None,
        gt=0
    )

    estimated_cost: float | None = Field(
        default=None,
        ge=0
    )


class DestinationRecommendations(BaseModel):
    """Recommendations produced by the Destination Agent."""

    destination: str
    overview: str

    attractions: list[AttractionRecommendation] = Field(
        default_factory=list
    )
