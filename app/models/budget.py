from datetime import date as Date
from pydantic import BaseModel, Field, model_validator
from typing import Literal
from datetime import datetime, time

class TransportOption(BaseModel):
    option_id: str
    provider: str
    transport_mode: str

    origin: str
    destination: str

    departure: datetime | None = None
    arrival: datetime | None = None

    total_price: float
    currency: str

    booking_url: str | None = None
    availability_status: Literal[
        "available", "unavailable", "unknown"
    ] = "unknown"

    last_checked: datetime | None = None


class AccommodationOption(BaseModel):
    option_id: str
    name: str
    location: str

    price_per_night: float | None = None
    total_price: float
    currency: str

    rating: float | None = None
    booking_url: str | None = None

    cancellation_policy: str | None = None

    availability_status: Literal[
        "available", "unavailable", "unknown"
    ] = "unknown"

    last_checked: datetime | None = None


class Expense(BaseModel):
    name: str
    category: Literal[
        "transport",
        "accommodation",
        "attractions",
        "food",
        "local_transport",
        "other"
    ]

    amount: float = Field(ge=0)
    currency: str

    price_type: Literal[
        "estimated", "quoted", "confirmed"
    ] = "estimated"

    source: str | None = None


class BudgetAnalysis(BaseModel):
    currency: str

    transport_options: list[TransportOption] = Field(
        default_factory=list
    )

    accommodation_options: list[AccommodationOption] = Field(
        default_factory=list
    )

    expenses: list[Expense] = Field(
        default_factory=list
    )

    estimated_total: float | None = None
    budget_limit: float | None = None
    remaining_budget: float | None = None

    within_budget: bool | None = None

    assumptions: list[str] = Field(
        default_factory=list
    )