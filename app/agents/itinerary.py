
from openai import OpenAI

from app.models.trip import (
    TripRequest,
    DestinationRecommendations,
    TripItinerary,
)


def create_itinerary(
    request: TripRequest,
    recommendations: DestinationRecommendations,
    model: str = "gpt-4o-mini",
) -> TripItinerary:
    """
    Create a day-by-day itinerary based on a trip request
    and a list of recommended attractions.

    Args:
        request: Original user trip request.
        recommendations: Output of the Destination Agent.
        model: OpenAI model to use.

    Returns:
        Validated TripItinerary object.
    """

    # Check that the inputs describe the same destination.
    if (
        request.destination
        and request.destination.lower()
        != recommendations.destination.lower()
    ):
        raise ValueError(
            "The trip request and recommendations "
            "refer to different destinations."
        )

    # Determine the expected trip duration.
    duration = request.duration_days

    if duration is None and request.start_date and request.end_date:
        duration = (request.end_date - request.start_date).days + 1

    if duration is None:
        raise ValueError(
            "Trip duration or both start and end dates must be specified."
        )

    if duration <= 0:
        raise ValueError("Trip duration must be positive.")

    # Initialize the OpenAI client.
    client = OpenAI()

    # Instructions defining the agent's role.
    system_prompt = """
    You are the Itinerary Agent in an AI travel planning system.

    Your task is to create a practical day-by-day itinerary
    using the user's trip request and the attractions provided
    by the Destination Agent.

    Follow these guidelines:

    1. The itinerary MUST contain exactly the requested number
   of days.

    2. Create a separate ItineraryDay object for every day.
    For a five-day trip, return five separate objects with
    day_number values 1, 2, 3, 4 and 5.

    3. Never combine multiple days into one ItineraryDay object.

    4. Even if there are not enough attractions for every day,
    create all requested days. Some days may contain fewer
    activities or even have an empty activities list.
    5. Use only the attractions supplied by the Destination Agent.
    6. Do not schedule every attraction if doing so would make
       the itinerary too busy.
    7. Organize activities in a sensible order.
    8. Consider estimated visit durations when planning each day.
    9. Respect the user's interests, preferences and constraints.
    10. Avoid scheduling too many activities in one day.
    11. Use the requested dates if they are available.
    12. Do not invent opening hours, transport times or ticket prices.
    13. Treat attraction costs as estimates, not verified prices.
    14. The estimated total cost should reflect the activities
        included in the itinerary, not flights or accommodation,
        unless these are explicitly provided.
    15. Do not add attractions that were not recommended.

    Return the itinerary in the required structured format.
    """

    # Prepare the information for the model.
    user_prompt = f"""
    USER'S TRIP REQUEST:

    {request.model_dump_json(exclude_none=True, indent=2)}

    DESTINATION RECOMMENDATIONS:

    {recommendations.model_dump_json(indent=2)}

    Create an itinerary containing EXACTLY {duration} days.

    IMPORTANT:
    - Return exactly {duration} objects in the "days" array.
    - Number them consecutively from 1 to {duration}.
    - Do not omit any days.
    - Do not combine several days into one object.
    - Each object must represent exactly one calendar day.

    If the trip dates are provided, assign the corresponding
    calendar date to each day. Otherwise, leave dates unspecified.
    """

     # Generate the itinerary, retrying if validation fails.
    max_attempts = 3
    validation_feedback = ""

    for attempt in range(max_attempts):

        current_input = [
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ]

        # If a previous attempt failed, explain the problem.
        if validation_feedback:
            current_input.append({
                "role": "user",
                "content": validation_feedback,
            })

        response = client.responses.parse(
            model=model,
            input=current_input,
            text_format=TripItinerary,
        )

        itinerary = response.output_parsed

        if itinerary is None:
            raise RuntimeError(
                "The model did not return a valid itinerary."
            )

        # Validate the number of days.
        if len(itinerary.days) != duration:
            validation_feedback = (
                f"Your previous response contained "
                f"{len(itinerary.days)} days, but exactly "
                f"{duration} days are required. "
                f"Return the complete itinerary again, "
                f"with exactly {duration} separate day objects."
            )

            print(
                f"Attempt {attempt + 1}: Incorrect number of days. "
                "Retrying..."
            )
            continue

        # Validate day numbering.
        expected_numbers = list(range(1, duration + 1))
        actual_numbers = [
            day.day_number for day in itinerary.days
        ]

        if actual_numbers != expected_numbers:
            validation_feedback = (
                f"Your day numbers were {actual_numbers}. "
                f"They must be exactly {expected_numbers}. "
                "Return the complete corrected itinerary."
            )

            print(
                f"Attempt {attempt + 1}: Incorrect day numbering. "
                "Retrying..."
            )
            continue

        # Validate destination.
        if (
            request.destination
            and itinerary.destination.lower()
            != request.destination.lower()
        ):
            raise ValueError(
                "The itinerary destination does not match the request."
            )

        # All checks passed.
        break

    else:
        raise ValueError(
            f"Could not generate a valid {duration}-day itinerary "
            f"after {max_attempts} attempts."
        )

    return itinerary

