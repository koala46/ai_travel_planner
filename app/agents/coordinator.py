
from typing import Literal
from datetime import date
from openai import OpenAI
from pydantic import BaseModel, Field

from app.models.trip import (
    TripRequest,
    DestinationRecommendations,
    TripItinerary,
)
from app.agents.destination import recommend_destinations
from app.agents.itinerary import create_itinerary


# Only fields that the user has explicitly provided or changed.
# None means that the field should remain unchanged.
class TripRequestPatch(BaseModel):
    destination: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    travel_period: str | None = None
    duration_days: int | None = None
    budget: float | None = None
    currency: str | None = None
    interests: list[str] | None = None
    preferences: list[str] | None = None
    constraints: list[str] | None = None
    transport_preferences: list[str] | None = None


class CoordinatorExtraction(BaseModel):
    updates: TripRequestPatch = Field(default_factory=TripRequestPatch)
    unclear_details: list[str] = Field(default_factory=list)
    wants_to_plan: bool = False


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ConversationState(BaseModel):
    trip_request: TripRequest = Field(default_factory=TripRequest)
    messages: list[ConversationMessage] = Field(default_factory=list)

    status: Literal[
        "collecting_information",
        "completed",
    ] = "collecting_information"

    recommendations: DestinationRecommendations | None = None
    itinerary: TripItinerary | None = None


class CoordinatorResult(BaseModel):
    assistant_message: str
    state: ConversationState


def merge_trip_request(
    current_request: TripRequest,
    updates: TripRequestPatch,
) -> TripRequest:

    # Get only fields returned by the extraction model.
    update_data = updates.model_dump(exclude_unset=True)

    # Ignore None values: they should not erase existing information.
    update_data = {
        key: value
        for key, value in update_data.items()
        if value is not None
    }

    # If the user changes the duration, use duration instead of
    # previously specified exact dates, unless new dates were provided.
    date_fields = {"start_date", "end_date"} & update_data.keys()

    if "duration_days" in update_data and not date_fields:
        update_data["start_date"] = None
        update_data["end_date"] = None

    # If the user provides new dates, derive duration from those dates.
    elif date_fields and "duration_days" not in update_data:
        update_data["duration_days"] = None

    request_data = current_request.model_dump()
    request_data.update(update_data)

    return TripRequest.model_validate(request_data)


def get_missing_information(request: TripRequest) -> str | None:

    if not request.destination:
        return "Where would you like to travel?"

    has_duration = request.duration_days is not None
    has_dates = (
        request.start_date is not None
        and request.end_date is not None
    )

    if not has_duration and not has_dates:
        return "How long would you like to travel, or what are your travel dates?"

    return None


def coordinate_trip(
    user_message: str,
    state: ConversationState | None = None,
    model: str = "gpt-4o-mini",
) -> CoordinatorResult:

    if not user_message.strip():
        raise ValueError("User message cannot be empty.")

    # Start a new conversation if no state was supplied.
    if state is None:
        state = ConversationState()

    # Save the user's message.
    state.messages.append(
        ConversationMessage(role="user", content=user_message)
    )

    client = OpenAI()

    system_prompt = """
    You are the Coordinator Agent of a travel planning application.

    Your task is to extract trip information from a conversation
    and update an existing TripRequest.

    You will receive:
    1. The current TripRequest.
    2. Recent conversation history.
    3. The user's latest message.

    IMPORTANT RULES:

    - Extract only information that the user explicitly provides
      or that is clearly implied by the conversation.
    - Return only fields that should be added or changed.
    - Leave unchanged fields as null.
    - Never replace previously provided information with null.
    - If the user corrects a previous detail, return the corrected value.
    - Preserve the user's currency.
    - Interpret budget as the total trip budget unless specified otherwise.
    - Do not invent dates or years.
    - If the user mentions a month or season without exact dates,
      preserve it in travel_period.
    - Distinguish interests, preferences, constraints and
      transport preferences.
    - Do not treat an assistant's question as information supplied
      by the user.

      PLANNING DECISION:

    - Set wants_to_plan to true only when the user explicitly asks
    you to prepare, generate, or start the trip plan, or clearly
    confirms that they are ready.
    - Having enough information to plan does NOT mean the user
    wants you to start immediately.
    - If the user is still providing trip details, keep collecting them.
    - Do not interpret answers to clarification questions as
    confirmation to start planning.
    """

    recent_history = [
        message.model_dump()
        for message in state.messages[-10:]
    ]

    user_prompt = f"""
    CURRENT TRIP REQUEST:

    {state.trip_request.model_dump_json(indent=2)}

    RECENT CONVERSATION:

    {recent_history}

    LATEST USER MESSAGE:

    {user_message}

    Extract the new or changed trip details.
    """

    response = client.responses.parse(
        model=model,
        input=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        text_format=CoordinatorExtraction,
    )

    extraction = response.output_parsed

    if extraction is None:
        raise RuntimeError(
            "Coordinator could not extract trip information."
        )

    # Merge new information with the existing request.
    updated_request = merge_trip_request(
        state.trip_request,
        extraction.updates,
    )

    # Check whether anything actually changed.
    old_request = state.trip_request.model_dump()
    new_request = updated_request.model_dump()
    request_changed = old_request != new_request

    state.trip_request = updated_request

    # If information changed, previous results are no longer valid.
    if request_changed:
        state.recommendations = None
        state.itinerary = None
        state.status = "collecting_information"

    # Check whether we have enough information to start planning.
    clarification = get_missing_information(state.trip_request)

    if clarification:
        assistant_message = clarification

        state.status = "collecting_information"

        state.messages.append(
            ConversationMessage(
                role="assistant",
                content=assistant_message,
            )
        )

        return CoordinatorResult(
            assistant_message=assistant_message,
            state=state,
        )

    # If we already have a valid itinerary and nothing changed,
    # do not call the other agents again.
    if state.itinerary is not None:
        
        assistant_message = (
            "Your itinerary is ready! Let me know if you would "
            "like to change any of the trip details."
        )

        state.messages.append(
            ConversationMessage(
                role="assistant",
                content=assistant_message,
            )
        )

        return CoordinatorResult(
            assistant_message=assistant_message,
            state=state,
        )
    # We have enough essential information, but the user
    # has not explicitly asked us to start planning.
    if not extraction.wants_to_plan:
        assistant_message = (
            "I've collected the essential trip details. "
            "You can still tell me about your budget, interests, "
            "preferences or transport. When you're ready, just "
            "ask me to prepare your itinerary."
        )

        state.messages.append(
            ConversationMessage(
                role="assistant",
                content=assistant_message,
            )
        )

        return CoordinatorResult(
            assistant_message=assistant_message,
            state=state,
        )

    # Call Destination Agent.
    print("[Coordinator] Calling Destination Agent...")

    recommendations = recommend_destinations(
        request=state.trip_request,
        model=model,
    )

    state.recommendations = recommendations

    print(
        f"[Coordinator] Received "
        f"{len(recommendations.attractions)} recommendations."
    )

    # Call Itinerary Agent.
    print("[Coordinator] Calling Itinerary Agent...")

    itinerary = create_itinerary(
        request=state.trip_request,
        recommendations=recommendations,
        model=model,
    )

    state.itinerary = itinerary
    state.status = "completed"

    assistant_message = (
        f"I've prepared a {len(itinerary.days)}-day itinerary "
        f"for {itinerary.destination}! You can now explore the "
        f"recommendations and your day-by-day plan."
    )

    state.messages.append(
        ConversationMessage(
            role="assistant",
            content=assistant_message,
        )
    )

    return CoordinatorResult(
        assistant_message=assistant_message,
        state=state,
    )
