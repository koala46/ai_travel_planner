from typing import Literal
from datetime import date
import logging
import json
from openai import OpenAI
from pydantic import BaseModel, Field

from app.models.trip import (
    TripRequest,
    TripState,
    DestinationRecommendations,
)
from app.models.editing import ItineraryEdit
from app.services.geocoding import geocode_attraction
from app.agents.destination import recommend_destinations
from app.agents.research import research_attractions
from app.agents.planning import plan_itinerary
from app.services.routing import get_route_matrix
from app.services.itinerary_editing import (
    edit_itinerary,
    ItineraryEditError,
)

logger = logging.getLogger(__name__)


# Only fields that the user has explicitly provided or changed.
# None means that the field should remain unchanged.
class TripRequestPatch(BaseModel):
    destination: str | None = None
    destination_scope: Literal[
        "city",
        "region",
        "country",
        "multiple_cities",
    ] | None = None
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
    trip_intensity: Literal[
        "leisure",
        "medium",
        "high",
    ] | None = None


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class ConversationState(BaseModel):
    messages: list[ConversationMessage] = Field(
        default_factory=list
    )

    trip_state: TripState = Field(
        default_factory=lambda: TripState(
            request=TripRequest()
        )
    )

    status: Literal[
        "collecting_information",
        "ready",
        "recommending",
        "researching",
        "planning",
        "completed",
        "failed"
    ] = "collecting_information"

    error: str | None = None


class CoordinatorExtraction(BaseModel):

    intent: Literal[
        "update_request",
        "generate_itinerary",
        "edit_itinerary",
        "ask_question",
        "retry",
        "general_conversation",
    ]

    updates: TripRequestPatch = Field(
        default_factory=TripRequestPatch
    )

    edits: list[ItineraryEdit] = Field(
        default_factory=list
    )

    unclear_details: list[str] = Field(
        default_factory=list
    )

    assistant_response: str | None = None



class CoordinatorResult(BaseModel):
    assistant_message: str
    state: ConversationState

DESTINATION_DEPENDENCIES = {
    "destination",
    "interests",
    "duration_days",
    "start_date",
    "end_date",
    "travel_period",
    "preferences",
    "constraints",
    "budget",
    "currency",
}

PLANNING_DEPENDENCIES = {
    "trip_intensity",
    "transport_preferences",
}

def build_itinerary_context(state: ConversationState) -> dict:

    trip = state.trip_state

    context = {
        "available_attractions": [],
        "scheduled_days": [],
    }

    recommendations = trip.destination_recommendations

    if recommendations is not None:

        context["available_attractions"] = [
            {
                "attraction_id": attraction.attraction_id,
                "name": attraction.name,
                "location": attraction.location,
                "category": attraction.category,
            }
            for attraction in recommendations.attractions
        ]

    itinerary = trip.planned_itinerary

    if itinerary is not None:

        context["scheduled_days"] = [
            {
                "day_number": day.day_number,
                "title": day.title,
                "activities": [
                    {
                        "attraction_id": activity.attraction_id,
                        "name": activity.attraction_name,
                        "start_time": str(activity.start_time),
                        "end_time": str(activity.end_time),
                        "duration_minutes": activity.duration_minutes,
                    }
                    for activity in day.activities
                    if activity.activity_type == "attraction"
                ],
            }
            for day in itinerary.days
        ]

    return context

def extract_trip_information(
    user_message: str,
    state: ConversationState,
    model: str = "gpt-4o-mini",
) -> CoordinatorExtraction:

    client = OpenAI()

    current_request = (
        state.trip_state.request.model_dump_json(indent=2)
    )

    itinerary_context = json.dumps(
        build_itinerary_context(state),
        ensure_ascii=False,
        indent=2,
    )

    conversation_history = "\n".join(
        f"{message.role}: {message.content}"
        for message in state.messages[-10:]
    )

    system_prompt = """
    You are the Coordinator Agent of a travel planning system.

    Classify the user's intent and extract the information
    necessary to execute the requested action.

    INTENTS:

    update_request:
        The user changes general trip requirements, such as
        destination, dates, duration, budget, interests,
        transport preferences or trip intensity.

    generate_itinerary:
        The user asks to generate or regenerate an itinerary.

    edit_itinerary:
        The user requests specific modifications to an
        existing itinerary.

    ask_question:
        The user asks a question about the current trip,
        recommendations or itinerary without requesting changes.

    retry:
        The user asks to retry a failed operation.

    general_conversation:
        Greetings, thanks and other conversational messages.

    TRIP REQUIREMENTS:

    - Extract only explicitly provided changes or information
      clearly implied by the conversation.
    - Preserve existing requirements.
    - Use null for fields that should remain unchanged.
    - Do not invent dates, destinations or budgets.
    - Preserve previous interests when adding new interests.

    DESTINATION SCOPE:

    - city: one city or town
    - region: a geographical or administrative region
    - country: an entire country
    - multiple_cities: several cities or towns

    Update destination_scope whenever the destination changes.

    TRIP INTENSITY:

    - leisure: relaxed pace
    - medium: balanced pace
    - high: intensive sightseeing

    TRANSPORT:

    Extract transport preferences only when explicitly stated.
    Normalize them to walking, driving, cycling or public_transport.
    Do not infer transport preferences automatically.

    ITINERARY EDITING:

    Supported operations:

    add_attraction:
        Requires attraction_id and target_day.

    remove_attraction:
        Requires attraction_id.
        Include source_day if known.

    move_attraction:
        Requires attraction_id and target_day.
        Include source_day if known.

    replace_attraction:
        Requires attraction_id and replacement_id.
        Include source_day if known.

    change_visit_duration:
        Requires attraction_id and duration_minutes.
        Include source_day if known.

    EDITING RULES:

    - Use only attraction IDs present in the supplied context.
    - Never invent an attraction ID.
    - Never invent a day number.
    - Resolve attraction names using the supplied context.
    - If a required parameter is ambiguous, ask for
      clarification using unclear_details.
    - If an attraction is not available in the recommendations,
      explain that it is not currently available.
    - Do not silently substitute one attraction for another.
    - Do not execute edits yourself.
    - Return multiple editing operations when requested.
    - If a message mixes trip requirement changes with itinerary
      edits, ask which change should be performed first.
    - Travel period should store travel dates, month, eg. June
      or season, eg. summer. Do not store trip duration there.

    RESPONSES:

    For ask_question and general_conversation, provide a response
    in assistant_response.

    Answer questions using the supplied context. Do not invent
    missing prices, opening hours or other information.

    Do not claim that an itinerary has been modified.
    The Python editing service will perform the modifications.
    """

    user_prompt = f"""
    Current trip request:
    {current_request}

    Workflow status:
    {state.status}

    Itinerary context:
    {itinerary_context}

    Conversation history:
    {conversation_history}

    Latest user message:
    {user_message}
    """

    response = client.responses.parse(
        model=model,
        input=[
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ],
        text_format=CoordinatorExtraction,
    )

    extraction = response.output_parsed

    if extraction is None:
        raise ValueError(
            "Coordinator failed to extract user intent."
        )

    return extraction


def merge_trip_request(
    current_request: TripRequest,
    updates: TripRequestPatch,
) -> TripRequest:

    update_data = updates.model_dump(exclude_unset=True)

    update_data = {
        key: value
        for key, value in update_data.items()
        if value is not None
    }

    date_fields = {"start_date", "end_date"} & update_data.keys()

    if "duration_days" in update_data and not date_fields:

        # A newly specified duration replaces exact dates.
        update_data["start_date"] = None
        update_data["end_date"] = None

    elif date_fields:

        # Duration will be recalculated by TripRequest
        # when both dates are available.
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

def handle_itinerary_edit(
    state: ConversationState,
    extraction: CoordinatorExtraction,
) -> CoordinatorResult:

    trip = state.trip_state

    if trip.planned_itinerary is None:

        return finish_turn(
            state,
            "We need to create an itinerary before editing it.",
        )

    if not extraction.edits:

        return finish_turn(
            state,
            "What would you like to change in your itinerary?",
        )

    try:

        transport_mode = select_transport_mode(trip.request)

        if trip.travel_matrix is None:

            logger.info(
                "Building travel matrix using mode: %s",
                transport_mode,
            )

            trip.travel_matrix = get_route_matrix(
                attractions=trip.destination_recommendations.attractions,
                transport_mode=transport_mode,
            )

        else:
            logger.info("Reusing existing travel matrix.")

        (
            updated_itinerary,
            affected_days,
            automatically_removed_ids,
        ) = edit_itinerary(
            itinerary=trip.planned_itinerary,
            edits=extraction.edits,
            request=trip.request,
            recommendations=trip.destination_recommendations,
            research=trip.research_results,
            travel_matrix=trip.travel_matrix,
        )

    except ItineraryEditError as exc:

        return finish_turn(
            state,
            f"I couldn't apply this change: {exc} "
            "Your previous itinerary remains unchanged.",
        )

    except Exception:

        logger.exception("Itinerary editing failed.")

        return finish_turn(
            state,
            "I encountered a problem while editing the itinerary. "
            "Your previous itinerary remains unchanged.",
        )

    # Commit changes only after successful validation.
    trip.planned_itinerary = updated_itinerary

    trip.budget_analysis = None
    trip.final_itinerary = None

    state.status = "completed"
    state.error = None

    if affected_days:

        days_text = ", ".join(
            str(day)
            for day in sorted(affected_days)
        )

        message = (
            f"I've updated the itinerary. "
            f"Rescheduled days: {days_text}. "
            "The remaining daily attraction schedules "
            "have been preserved."
        )

    else:

        message = "No itinerary changes were necessary."
    if automatically_removed_ids:

        attraction_lookup = {
            attraction.attraction_id: attraction.name
            for attraction in (
                trip.destination_recommendations.attractions
            )
        }

        removed_names = [
            attraction_lookup[attraction_id]
            for attraction_id in sorted(
                automatically_removed_ids
            )
        ]

        message += (
            "\n\nTo accommodate your requested visit, "
            "I removed the following lower-relevance "
            "attractions:\n"
            + "\n".join(
                f"- {name}"
                for name in removed_names
            )
            + "\n\nThey are still available in your "
            "attraction recommendations."
        )

    return finish_turn(state, message)

def invalidate_trip_state(
    trip: TripState,
    previous_request: TripRequest,
    updated_request: TripRequest,
) -> set[str]:

    previous = previous_request.model_dump()
    updated = updated_request.model_dump()

    changed_fields = {
        field
        for field in updated
        if updated[field] != previous.get(field)
    }

    trip.request = updated_request

    if not changed_fields:
        return changed_fields

    logger.info(
        "Changed trip parameters: %s",
        sorted(changed_fields),
    )

    if changed_fields <= PLANNING_DEPENDENCIES:

        trip.planned_itinerary = None

        if "transport_preferences" in changed_fields:
            trip.travel_matrix = None

    else:

        trip.destination_recommendations = None
        trip.research_results = None
        trip.travel_matrix = None
        trip.planned_itinerary = None

    trip.budget_analysis = None
    trip.final_itinerary = None

    return changed_fields

def add_geocoded_coordinates(
    recommendations: DestinationRecommendations,
    destination: str,
) -> DestinationRecommendations:
    """
    Replace LLM-generated coordinates with coordinates
    obtained from the geocoding service.
    """

    updated_attractions = []

    for attraction in recommendations.attractions:

        coordinates = geocode_attraction(
            name=attraction.name,
            location=attraction.location,
            destination=destination,
        )

        if coordinates is None:
            print(f"Could not geocode: {attraction.name}")

            # Keep the attraction, but leave its coordinates empty.
            updated_attractions.append(
                attraction.model_copy(
                    update={
                        "latitude": None,
                        "longitude": None,
                    }
                )
            )
            continue

        latitude, longitude = coordinates

        updated_attractions.append(
            attraction.model_copy(
                update={
                    "latitude": latitude,
                    "longitude": longitude,
                }
            )
        )

    return recommendations.model_copy(
        update={"attractions": updated_attractions}
    )

def select_transport_mode(request: TripRequest) -> str:

    preferences = [
        preference.lower().strip()
        for preference in request.transport_preferences
    ]

    aliases = {
        "walking": "walking",
        "walk": "walking",
        "on foot": "walking",
        "driving": "driving",
        "car": "driving",
        "rental car": "driving",
        "cycling": "cycling",
        "bicycle": "cycling",
        "bike": "cycling",
    }

    # 1. Prioritize explicit user preferences.
    for preference in preferences:
        if preference in aliases:
            return aliases[preference]

    # 2. Select transport based on geographical scope.
    if request.destination_scope == "city":
        return "walking"

    if request.destination_scope in {
        "country",
        "region",
        "multiple_cities",
    }:
        return "driving"

    # 3. Fallback if the scope is unknown.
    return "walking"

def finish_turn(
    state: ConversationState,
    assistant_message: str,
) -> CoordinatorResult:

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

def execute_trip_pipeline(
    state: ConversationState,
    model: str = "gpt-4o-mini",
) -> ConversationState:

    trip = state.trip_state
    state.error = None

    try:

        # ==========================================
        # 1. DESTINATION AGENT
        # ==========================================

        if trip.destination_recommendations is None:

            state.status = "recommending"

            logger.info("Calling Destination Agent...")

            recommendations = recommend_destinations(
                request=trip.request,
                model=model,
            )

            logger.info(
                "Received %s attraction recommendations.",
                len(recommendations.attractions),
            )

            # Geocode attractions before storing recommendations.
            logger.info("Geocoding attractions...")

            recommendations = add_geocoded_coordinates(
                recommendations=recommendations,
                destination=trip.request.destination,
            )

            # Remove attractions that cannot be routed.
            valid_attractions = [
                attraction
                for attraction in recommendations.attractions
                if attraction.latitude is not None
                and attraction.longitude is not None
            ]

            if not valid_attractions:
                raise ValueError(
                    "No attractions could be geocoded."
                )

            logger.info(
                "Successfully geocoded %s out of %s attractions.",
                len(valid_attractions),
                len(recommendations.attractions),
            )

            trip.destination_recommendations = (
                recommendations.model_copy(
                    update={
                        "attractions": valid_attractions
                    }
                )
            )

        else:
            logger.info("Reusing destination recommendations.")

        # ==========================================
        # 2. RESEARCH AGENT
        # ==========================================

        if trip.research_results is None:

            state.status = "researching"

            logger.info("Calling Research Agent...")

            trip.research_results = research_attractions(
                request=trip.request,
                recommendations=trip.destination_recommendations,
                model=model,
            )

            logger.info("Attraction research completed.")

        else:
            logger.info("Reusing attraction research.")

        # ==========================================
        # 3. ROUTING AND PLANNING AGENT
        # ==========================================

        if trip.planned_itinerary is None:

            state.status = "planning"

            transport_mode = select_transport_mode(trip.request)

            if trip.travel_matrix is None:

                logger.info(
                    "Building travel matrix using mode: %s",
                    transport_mode,
                )

                trip.travel_matrix = get_route_matrix(
                    attractions=trip.destination_recommendations.attractions,
                    transport_mode=transport_mode,
                )

            else:
                logger.info("Reusing existing travel matrix.")

            logger.info("Calling Planning Agent...")

            trip.planned_itinerary = plan_itinerary(
                request=trip.request,
                recommendations=trip.destination_recommendations,
                research=trip.research_results,
                travel_matrix=trip.travel_matrix,
                model=model,
            )

            logger.info("Itinerary planning completed.")

        else:
            logger.info("Reusing planned itinerary.")

        # ==========================================
        # COMPLETED
        # ==========================================

        state.status = "completed"

    except Exception as exc:

        logger.exception(
            "Pipeline failed during stage: %s",
            state.status,
        )

        state.error = str(exc)
        state.status = "failed"

    return state

def coordinate_trip(
    user_message: str,
    state: ConversationState | None = None,
    model: str = "gpt-4o-mini",
) -> CoordinatorResult:

    if state is None:
        state = ConversationState()

    trip = state.trip_state

    state.messages.append(
        ConversationMessage(
            role="user",
            content=user_message,
        )
    )

    # ==========================================
    # EXTRACT INTENT
    # ==========================================

    try:

        extraction = extract_trip_information(
            user_message=user_message,
            state=state,
            model=model,
        )

    except Exception as exc:

        logger.exception("Intent extraction failed.")

        state.error = str(exc)

        return finish_turn(
            state,
            "I couldn't understand the request. "
            "Could you try expressing it differently?",
        )

    logger.info(
        "Detected intent: %s",
        extraction.intent,
    )

    # ==========================================
    # CLARIFICATION
    # ==========================================

    if extraction.unclear_details:

        message = (
            "Could you clarify the following?\n\n"
            + "\n".join(
                f"- {detail}"
                for detail in extraction.unclear_details
            )
        )

        return finish_turn(state, message)

    # ==========================================
    # QUESTIONS AND GENERAL CONVERSATION
    # ==========================================

    if extraction.intent in {
        "ask_question",
        "general_conversation",
    }:

        return finish_turn(
            state,
            extraction.assistant_response
            or "How can I help with your trip?",
        )

    # ==========================================
    # ITINERARY EDITING
    # ==========================================

    if extraction.intent == "edit_itinerary":

        return handle_itinerary_edit(
            state=state,
            extraction=extraction,
        )

    # ==========================================
    # UPDATE GENERAL REQUIREMENTS
    # ==========================================

    if extraction.intent in {
        "update_request",
        "generate_itinerary",
    }:

        try:

            previous_request = trip.request.model_copy(
                deep=True
            )

            updated_request = merge_trip_request(
                previous_request,
                extraction.updates,
            )

            changed_fields = invalidate_trip_state(
                trip=trip,
                previous_request=previous_request,
                updated_request=updated_request,
            )

        except Exception as exc:

            logger.exception("Invalid trip requirements.")

            return finish_turn(
                state,
                f"These trip requirements are invalid: {exc}",
            )

    else:
        changed_fields = set()

    # ==========================================
    # CHECK REQUIRED INFORMATION
    # ==========================================

    missing_information = get_missing_information(
        trip.request
    )

    if missing_information:

        state.status = "collecting_information"

        return finish_turn(
            state,
            missing_information,
        )

    # ==========================================
    # DETERMINE WHETHER PLANNING IS REQUIRED
    # ==========================================

    should_plan = (
        extraction.intent in {
            "generate_itinerary",
            "retry",
        }
        or bool(changed_fields)
    )

    if not should_plan:

        return finish_turn(
            state,
            "Your trip requirements are ready. "
            "What would you like to do next?",
        )

    # Explicit regeneration should produce a new plan.
    if extraction.intent == "generate_itinerary":

        trip.planned_itinerary = None
        trip.budget_analysis = None
        trip.final_itinerary = None

    # ==========================================
    # EXECUTE EXISTING PIPELINE
    # ==========================================

    state = execute_trip_pipeline(
        state=state,
        model=model,
    )

    if (
        state.status == "completed"
        and trip.planned_itinerary is not None
    ):

        itinerary = trip.planned_itinerary

        message = (
            f"I've prepared a {len(itinerary.days)}-day "
            f"itinerary for {trip.request.destination}."
        )

    else:

        message = (
            "I encountered a problem while preparing "
            "your itinerary. You can ask me to retry."
        )


    return finish_turn(state, message)

