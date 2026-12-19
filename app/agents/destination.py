
from openai import OpenAI
from typing import Literal

from app.models.trip import (
    TripRequest,
    DestinationRecommendations,
)
import logging

logger = logging.getLogger(__name__)

client = OpenAI()


# --------------------------------------------------
# 1. Search for potential attractions
# --------------------------------------------------

def search_attractions(
    request: TripRequest,
    model: str
) -> str:

    duration = request.duration_days or 1

    candidate_count = min(
        40,
        max(12, duration * 4)
    )

    search_prompt = f"""
    Find potential attractions for the following trip:

    {request.model_dump_json(exclude_none=True, indent=2)}

    Discover approximately {candidate_count} potential attractions.

    SEARCH INSTRUCTIONS:

    1. Actively search the web for attractions in and around
       the requested destination.

    2. Prioritize the user's explicitly stated interests.

    3. Perform multiple targeted searches covering different
       categories of attractions.

    4. Search for lesser-known attractions, not only popular
       tourist destinations.

    5. Look for actual places and activities that can be visited.

    6. Collect information about:
       - Attraction name
       - Location
       - Description
       - Why it might be interesting
       - Estimated visit duration
       - Estimated entrance cost, if available

    7. Do not invent attractions or factual information.

    8. Don't combine multiple attractions into one. If search result
       returns two recommendations connected by "and", for example
       "Colosseum and Roman Forum", split it into two recommendations: 
       "Collosseum" and "Roman Forum".

    9. Avoid duplicates, including alternative names and
       translations of the same attraction.

    10. Return fewer results rather than inventing information.

    Search separately for different categories relevant
    to the user's interests. Assign every attraction a unique attraction_id,
    connected with the attraction name. Use a short, lowercase identifier 
    with underscores, for example: lake_bled or ljubljana_castle.
    """

    response = client.responses.create(
        model=model,
        tools=[
            {
                "type": "web_search",
                "search_context_size": "high",
            }
        ],
        tool_choice="required",
        input=search_prompt,
    )

    if not response.output_text:
        raise RuntimeError(
            "Web search did not return any usable results."
        )

    return response.output_text


# --------------------------------------------------
# 2. Generate personalized recommendations
# --------------------------------------------------

def generate_recommendations(
    request: TripRequest,
    search_results: str,
    model: str
) -> DestinationRecommendations:

    system_prompt = """
    You are a travel recommendation expert.

    Your task is to create personalized attraction
    recommendations based on the user's trip request
    and the supplied web research.

    Prioritize the user's explicitly stated interests
    over general tourist popularity.

    Only recommend real attractions supported by the
    supplied research.

    Avoid duplicates and provide a diverse selection.

    For every attraction, explain why it matches the
    user's interests.

    Do not invent locations, costs or factual information.
    """

    user_prompt = f"""
    Here is the user's trip request:

    {request.model_dump_json(exclude_none=True, indent=2)}

    Here are the results of web research:

    {search_results}

    Based on the research, prepare personalized attraction
    recommendations.

    RECOMMENDATION STRATEGY:

    Your goal is to create a balanced and interesting collection
    of attractions for the entire trip.

    User interests should influence the recommendations,
    but they should NOT act as strict filtering criteria.

    Use three types of recommendations:

    1. DIRECT MATCH:
    Attractions that directly correspond to the user's interests.

    2. RELATED:
    Attractions that offer experiences related to the user's
    interests, even if the connection is not obvious.

    3. DESTINATION HIGHLIGHTS:
    Other interesting attractions that are worth visiting
    in the destination, regardless of the user's interests.

    SELECTION REQUIREMENTS:

    1. Recommend at least 2 attractions per day.
    2. Aim for approximately 3 attractions per day.
    3. Do not impose an arbitrary maximum.
    4. Include all three recommendation types when appropriate.
    5. Prioritize direct matches, but do not exclude other
    interesting attractions.
    6. Ensure variety in attraction categories.
    7. Avoid recommending too many similar attractions.
    8. Consider the destination's most interesting landmarks
    and experiences.
    9. Do not invent attractions or factual information.
    10. Every recommendation must have a clear reason for
        being worth visiting.

    A recommendation does not need to match a user's interests
    to be included.

    The final collection should combine personalized experiences
    with the most interesting things the destination has to offer.

    Only recommend actual attractions supported by the research.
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
        text_format=DestinationRecommendations,
    )

    recommendations = response.output_parsed

    if recommendations is None:
        raise RuntimeError(
            "Could not generate structured recommendations."
        )

    return recommendations


# --------------------------------------------------
# 3. Validate recommendations
# --------------------------------------------------

def validate_recommendations(
    recommendations: DestinationRecommendations,
    request: TripRequest
) -> None:

    minimum = (request.duration_days or 1) * 2

    if len(recommendations.attractions) < minimum:
        raise ValueError(
            f"Too few attractions: "
            f"{len(recommendations.attractions)}. "
            f"Expected at least {minimum}."
        )

    names = [
        attraction.name.lower().strip()
        for attraction in recommendations.attractions
    ]

    if len(names) != len(set(names)):
        raise ValueError("Duplicate attractions detected.")


def supplement_recommendations(
    request: TripRequest,
    recommendations: DestinationRecommendations,
    model: str,
) -> DestinationRecommendations:

    minimum = request.duration_days * 2
    missing_count = minimum - len(recommendations.attractions)

    if missing_count <= 0:
        return recommendations

    existing_attractions = [
        attraction.name
        for attraction in recommendations.attractions
    ]

    system_prompt = """
    You are a knowledgeable travel guide.

    Your task is to supplement an existing list of
    attraction recommendations using your internal knowledge.

    IMPORTANT:
    - Do not use web search.
    - Do not repeat any attractions already in the list.
    - Recommend real, established attractions.
    - Consider the user's interests, but do not treat them
      as strict filtering criteria.
    - Include related experiences and destination highlights
      if direct interest matches are insufficient.
    - Do not invent opening hours, prices, coordinates,
      or other specific factual information.
    """

    user_prompt = f"""
    Trip request:
    {request.model_dump_json(indent=2)}

    Existing recommendations:
    {existing_attractions}

    We currently have {len(existing_attractions)} recommendations,
    but need at least {minimum}.

    Please suggest {missing_count} additional attractions.

    Return only new attractions, following the required
    DestinationRecommendations structure.
    """

    response = client.responses.parse(
        model=model,
        input=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        text_format=DestinationRecommendations,
    )

    additional = response.output_parsed

    if additional is None:
        return recommendations

    recommendations.attractions.extend(
        additional.attractions
    )

    return recommendations

def normalize_recommendations(
    recommendations: DestinationRecommendations,
) -> DestinationRecommendations:

    unique_attractions = []
    seen = set()

    for attraction in recommendations.attractions:

        key = (
            attraction.name.strip().casefold(),
            (attraction.location or "").strip().casefold(),
        )

        if key in seen:

            logger.warning(
                "Removing duplicate attraction: %s",
                attraction.name,
            )

            continue

        seen.add(key)
        unique_attractions.append(attraction)

    updated_attractions = [
        attraction.model_copy(
            update={"attraction_id": str(index)}
        )
        for index, attraction in enumerate(
            unique_attractions,
            start=1,
        )
    ]

    return recommendations.model_copy(
        update={"attractions": updated_attractions}
    )

# --------------------------------------------------
# 4. Main entry point called by the Coordinator
# --------------------------------------------------
def recommend_destinations(
    request: TripRequest,
    model: str = "gpt-4o-mini"
) -> DestinationRecommendations:

    # Stage 1: Search the web
    search_results = search_attractions(request, model)

    # Stage 2: Select recommendations
    recommendations = generate_recommendations(
        request,
        search_results,
        model
    )

    # Stage 3: Supplement using internal knowledge if necessary
    minimum = request.duration_days * 1.5

    if len(recommendations.attractions) < minimum:
        recommendations = supplement_recommendations(
            request,
            recommendations,
            model
        )

    # Final validation
    if len(recommendations.attractions) < minimum:
        raise ValueError(
            f"Too few attractions: "
            f"{len(recommendations.attractions)}. "
            f"Expected at least {minimum}."
        )
    normalize_recommendations(recommendations)

    return recommendations


