# app/agents/research.py

from openai import OpenAI

from app.models.trip import TripRequest
from app.models.attraction import (
    AttractionDescriptions,
    DestinationRecommendations,
    ResearchResults,
)

client = OpenAI()


def search_attraction_research(
    request: TripRequest,
    recommendations: DestinationRecommendations,
    model: str = "gpt-4o-mini",
) -> str:
    """
    Search the web for practical information about recommended attractions.
    """

    attractions = "\n".join(
        f"- {attraction.attraction_id}: {attraction.name}, "
        f"{attraction.location}"
        for attraction in recommendations.attractions
    )

    if request.start_date and request.end_date:
        travel_dates = (
            f"{request.start_date} to {request.end_date}"
        )
    elif request.travel_period:
        travel_dates = request.travel_period
    else:
        travel_dates = "Not specified"

    search_prompt = f"""
    Research the following attractions in {recommendations.destination}:

    {attractions}

    Trip information:
    - Travel dates: {travel_dates}
    - Trip duration: {request.duration_days} days

    Find reliable and up-to-date information about each attraction.

    For each attraction, investigate:

    1. A detailed description of the attraction, including its main
       features, history, and what visitors can experience there.
    2. Opening hours, preferably applicable to the travel dates.
    3. Whether it is closed on particular days or dates.
    4. Ticket types and admission prices.
    5. Minimum and recommended visiting duration.
    6. Whether advance reservations are required or recommended.

    Prioritize official attraction websites, official tourism websites,
    and other reliable sources.

    Important:
    - Research every attraction in the list.
    - Do not invent opening hours, prices, or reservation requirements.
    - If information cannot be verified, explicitly say so.
    - Distinguish between information confirmed for the travel dates
      and general published information.
    - Include the URLs of sources used for each attraction.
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

    return response.output_text





def generate_attraction_descriptions(
    recommendations: DestinationRecommendations,
    research_results: ResearchResults,
    model: str = "gpt-4o-mini",
) -> ResearchResults:
    """
    Generate detailed descriptions for researched attractions.
    Uses existing information without performing another web search.
    """

    prompt = f"""
    You are an experienced travel guide.

    Your task is to write detailed, engaging descriptions of tourist
    attractions that will be displayed to travelers in a trip-planning app.

    Destination: {recommendations.destination}

    Original attraction recommendations:
    {recommendations.model_dump_json(indent=2)}

    Additional researched information:
    {research_results.model_dump_json(indent=2)}

    INSTRUCTIONS:

    1. Generate one description for every attraction in the research results.
    2. Each description should be approximately 150-200 words.
    3. Preserve the attraction_id exactly as provided.
    4. Explain what the attraction is and why it is interesting.
    5. Describe its main highlights and distinctive features.
    6. Explain what visitors can see or experience there.
    7. Make the descriptions informative, engaging and useful for
       someone deciding whether to visit the attraction.

    FACTUAL ACCURACY:
    - Use the provided information as your factual basis.
    - Do not invent historical events, architectural details,
      activities or other specific facts.
    - Do not include opening hours, ticket prices or other practical
      information in the descriptions.
    - If the available information is limited, write a shorter,
      accurate description rather than adding unsupported details.
    - Avoid generic promotional language and repetitive introductions.

    Return exactly one description for each attraction.
    """

    response = client.responses.parse(
        model=model,
        input=prompt,
        text_format=AttractionDescriptions,
    )

    descriptions = response.output_parsed

    if descriptions is None:
        raise ValueError("Could not generate attraction descriptions.")

    description_map = {
        item.attraction_id: item.attraction_description
        for item in descriptions.descriptions
    }

    expected_ids = {
        attraction.attraction_id
        for attraction in research_results.attractions
    }

    if set(description_map) != expected_ids:
        raise ValueError(
            "Generated descriptions do not match the researched attractions."
        )

    updated_attractions = [
        attraction.model_copy(
            update={
                "attraction_description": description_map[
                    attraction.attraction_id
                ]
            }
        )
        for attraction in research_results.attractions
    ]

    return research_results.model_copy(
        update={"attractions": updated_attractions}
    )




def generate_research_results(
    search_results: str,
    recommendations: DestinationRecommendations,
    model: str = "gpt-4o-mini",
) -> ResearchResults:
    """
    Convert web search results into structured research data.
    """

    prompt = f"""
    You are a travel research assistant.

    Convert the following research into the required structured format.

    Destination: {recommendations.destination}

    Original attractions:
    {recommendations.model_dump_json(indent=2)}

    Web research:
    {search_results}

    Instructions:

    - Return one research entry for every original attraction.
    - Preserve the attraction_id and name from the original list.
    - Write a detailed, user-friendly attraction_description.
    - Use opening_hours only when the information is supported
      by the research.
    - Use an empty opening_hours list if opening hours are unavailable.
    - Use None for unknown prices, durations, and reservation information.
    - Do not infer that a reservation is required merely because
      online booking is available.
    - Include only URLs that appear in the research.
    - Set confidence according to the quality and consistency
      of the available sources.
    - Do not add attractions that were not in the original list.
    """

    response = client.responses.parse(
        model=model,
        input=prompt,
        text_format=ResearchResults,
    )

    return response.output_parsed

def research_attractions(
    request: TripRequest,
    recommendations: DestinationRecommendations,
    model: str = "gpt-4o-mini",
) -> ResearchResults:

    # Step 1: Search for factual information
    search_results = search_attraction_research(
        request=request,
        recommendations=recommendations,
        model=model,
    )

    # Step 2: Structure the research results
    research_results = generate_research_results(
        search_results=search_results,
        recommendations=recommendations,
        model=model,
    )

    # Step 3: Generate detailed descriptions
    research_results = generate_attraction_descriptions(
        recommendations=recommendations,
        research_results=research_results,
        model=model,
    )

    return research_results
