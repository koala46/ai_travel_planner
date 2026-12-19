import json
import logging
import math
from datetime import timedelta, time
from openai import OpenAI
from app.models.trip import TripRequest
from app.models.attraction import (
    DestinationRecommendations,
    ResearchResults,
)
from app.models.planning import (
    ProposedItinerary,
    PlannedItinerary,
    PlannedDay,
    PlannedActivity,
    TravelLeg,
    TravelMatrix,
    UnplannedAttraction,
)
from app.services.scheduling import (
    INTENSITY_SETTINGS,
    time_to_minutes,
    schedule_day,
    add_interday_travel,
)
from app.services.itinerary_optimizer import (
    optimize_itinerary,
)

client = OpenAI()
logger = logging.getLogger(__name__)



def prepare_planning_data(
    recommendations: DestinationRecommendations,
    research: ResearchResults,
) -> list[dict]:

    research_map = {
        item.attraction_id: item
        for item in research.attractions
    }

    planning_data = []

    for attraction in recommendations.attractions:

        researched = research_map.get(
            attraction.attraction_id
        )

        recommended_duration = (
            researched.recommended_visit_minutes
            if researched
            else None
        )

        minimum_duration = (
            researched.min_visit_minutes
            if researched
            else None
        )

        valid_durations = [
            value
            for value in [
                recommended_duration,
                attraction.estimated_visit_minutes,
                minimum_duration,
            ]
            if value is not None and value > 0
        ]

        visit_duration = (
            valid_durations[0]
            if valid_durations
            else 60
        )

        if minimum_duration and minimum_duration > 0:
            visit_duration = max(
                visit_duration,
                minimum_duration,
            )

        planning_data.append({
            "attraction_id": attraction.attraction_id,
            "name": attraction.name,
            "location": attraction.location,
            "latitude": attraction.latitude,
            "longitude": attraction.longitude,
            "category": attraction.category,
            "description": attraction.description,
            "recommendation_type": (
                attraction.recommendation_type
            ),
            "reason_for_recommendation": (
                attraction.reason_for_recommendation
            ),
            "visit_duration_minutes": visit_duration,
            "duration_is_estimated": not valid_durations,
            "min_visit_minutes": minimum_duration,
            "opening_hours": [
                hours.model_dump(mode="json")
                for hours in researched.opening_hours
            ] if researched else [],
            "reservation_required": (
                researched.reservation_required
                if researched
                else None
            ),
        })

    return planning_data

def get_trip_dates(
    request: TripRequest,
) -> list:

    duration = request.duration_days

    if request.start_date and request.end_date:

        date_duration = (
            request.end_date - request.start_date
        ).days + 1

        if duration and duration != date_duration:
            raise ValueError(
                "Trip duration does not match travel dates."
            )

        duration = date_duration

    if not duration:
        raise ValueError("Trip duration is required.")

    if request.start_date:
        return [
            request.start_date + timedelta(days=i)
            for i in range(duration)
        ]

    if request.end_date:
        start_date = request.end_date - timedelta(
            days=duration - 1
        )

        return [
            start_date + timedelta(days=i)
            for i in range(duration)
        ]

    return [None] * duration




def generate_proposed_itinerary(
    request: TripRequest,
    recommendations: DestinationRecommendations,
    planning_data: list[dict],
    travel_matrix: TravelMatrix,
    model: str = "gpt-4o-mini",
) -> ProposedItinerary:

    settings = INTENSITY_SETTINGS[
        request.trip_intensity
    ]

    trip_dates = get_trip_dates(request)

    dates = [
        date.isoformat() if date else None
        for date in trip_dates
    ]

    prompt = f"""
    You are an experienced travel itinerary planner.

    Your task is to select attractions and organize
    them into geographically efficient daily routes.

    DESTINATION:
    {recommendations.destination}

    TRIP REQUEST:
    {request.model_dump_json(indent=2)}

    TRIP DATES:
    {json.dumps(dates)}

    DAILY PLANNING SETTINGS:
    {json.dumps(settings)}

    AVAILABLE ATTRACTIONS:
    {json.dumps(planning_data)}

    TRAVEL DURATIONS IN MINUTES:
    {json.dumps(travel_matrix.durations_minutes)}

    RULES:

    - Create exactly {len(trip_dates)} days.
    - Number days consecutively starting from 1.
    - Use only the provided attraction IDs.
    - Do not repeat attractions across days.
    - Prioritize attractions matching user interests.
    - Group geographically close attractions together.
    - Order attractions to minimize travel time.
    - Consider opening hours when choosing days
      and visit order.
    - Consider visit durations and travel times.
    - Respect the requested trip intensity.
    - Avoid connections with null travel durations.
    - Leave sufficient time for meals and breaks.
    - Do not force all attractions into the itinerary.
    - Do not generate exact activity times.
    - Do not generate travel legs.
    - Do not generate meals or breaks.
    - Do not calculate totals.

    Return only the proposed daily attraction sequences.
    """

    response = client.responses.parse(
        model=model,
        input=prompt,
        text_format=ProposedItinerary,
    )

    proposal = response.output_parsed

    if proposal is None:
        raise ValueError(
            "Could not generate itinerary proposal."
        )

    return proposal


def build_planned_itinerary(
    request: TripRequest,
    recommendations: DestinationRecommendations,
    proposal: ProposedItinerary,
    planning_data: list[dict],
    travel_matrix: TravelMatrix,
) -> PlannedItinerary:

    trip_dates = get_trip_dates(request)

    settings = INTENSITY_SETTINGS[
        request.trip_intensity
    ]

    attraction_map = {
        item["attraction_id"]: item
        for item in planning_data
    }

    proposed_days = {
        day.day_number: day
        for day in proposal.days
    }

    visited_ids = set()
    planned_days = []

    for index, date in enumerate(trip_dates):

        day_number = index + 1

        proposed_day = proposed_days.get(day_number)

        day = schedule_day(
            day_number=day_number,
            date=date,
            title=(
                proposed_day.title
                if proposed_day
                else f"Day {day_number}"
            ),
            attraction_ids=(
                proposed_day.attraction_ids
                if proposed_day
                else []
            ),
            attraction_map=attraction_map,
            travel_matrix=travel_matrix,
            visited_ids=visited_ids,
            settings=settings,
        )

        planned_days.append(day)

    unplanned_ids = [
        attraction_id
        for attraction_id in attraction_map
        if attraction_id not in visited_ids
    ]

    unplanned_attractions = [
        UnplannedAttraction(
            attraction_id=attraction_id,
            attraction_name=attraction_map[
                attraction_id
            ]["name"],
            reason=(
                "Not included in the proposed route "
                "or could not fit within scheduling constraints."
            ),
        )
        for attraction_id in unplanned_ids
    ]

    return PlannedItinerary(
        destination=recommendations.destination,
        days=planned_days,
        unplanned_attraction_ids=unplanned_ids,
        unplanned_attractions=unplanned_attractions,
    )

def validate_planned_itinerary(
    itinerary: PlannedItinerary,
    request: TripRequest,
    planning_data: list[dict],
    travel_matrix: TravelMatrix,
) -> list[str]:

    errors = []

    expected_dates = get_trip_dates(request)

    settings = INTENSITY_SETTINGS[
        request.trip_intensity
    ]

    day_start = time_to_minutes(
        time.fromisoformat(settings["day_start"])
    )

    day_end = time_to_minutes(
        time.fromisoformat(settings["day_end"])
    )

    attraction_map = {
        item["attraction_id"]: item
        for item in planning_data
    }

    visited_ids = set()

    if len(itinerary.days) != len(expected_dates):
        errors.append(
            f"Expected {len(expected_dates)} days, "
            f"received {len(itinerary.days)}."
        )

    for day_index, day in enumerate(itinerary.days):

        if day.day_number != day_index + 1:
            errors.append("Incorrect day numbering.")

        if day_index < len(expected_dates):
            if day.date != expected_dates[day_index]:
                errors.append(
                    f"Day {day.day_number}: incorrect date."
                )

        previous_end = day_start
        previous_attraction = None
        active_minutes = 0
        break_minutes = 0

        for activity in day.activities:

            start = time_to_minutes(
                activity.start_time
            )

            end = time_to_minutes(
                activity.end_time
            )

            label = (
                f"Day {day.day_number}, "
                f"{activity.attraction_name}"
            )

            available_gap = start - previous_end

            # 1. Check activity duration

            if end <= start:
                errors.append(
                    f"{label}: invalid start/end time."
                )

            if end - start != activity.duration_minutes:
                errors.append(
                    f"{label}: inconsistent duration."
                )

            # 2. Check overlaps and daily limits

            if start < previous_end:
                errors.append(
                    f"{label}: overlapping activities."
                )

            if start < day_start or end > day_end:
                errors.append(
                    f"{label}: outside daily planning hours."
                )

            previous_end = end

            # 3. Handle meals, breaks and free time

            if activity.activity_type != "attraction":

                if activity.attraction_id is not None:
                    errors.append(
                        f"{label}: unexpected attraction ID."
                    )

                if activity.travel_from_previous is not None:
                    errors.append(
                        f"{label}: unexpected travel leg."
                    )

                break_minutes += activity.duration_minutes
                continue

            # 4. Check attraction ID

            attraction_id = activity.attraction_id

            if attraction_id not in attraction_map:
                errors.append(
                    f"{label}: unknown attraction ID."
                )
                continue

            attraction = attraction_map[attraction_id]

            if attraction_id in visited_ids:
                errors.append(
                    f"{label}: attraction scheduled twice."
                )

            visited_ids.add(attraction_id)

            if activity.attraction_name != attraction["name"]:
                errors.append(
                    f"{label}: incorrect attraction name."
                )

            active_minutes += activity.duration_minutes

            # 5. Check visit duration

            expected_duration = attraction[
                "visit_duration_minutes"
            ]

            if activity.duration_minutes != expected_duration:
                errors.append(
                    f"{label}: expected visit duration "
                    f"{expected_duration} minutes."
                )

            # 6. Check opening hours

            if day.date:

                daily_hours = [
                    hours
                    for hours in attraction["opening_hours"]
                    if hours["date"] == day.date.isoformat()
                ]

                if daily_hours:

                    hours = daily_hours[0]

                    if hours["is_closed"]:
                        errors.append(
                            f"{label}: attraction is closed."
                        )

                    elif hours["periods"]:

                        fits_opening_period = any(
                            start >= time_to_minutes(
                                time.fromisoformat(
                                    period["opens_at"]
                                )
                            )
                            and end <= time_to_minutes(
                                time.fromisoformat(
                                    period["closes_at"]
                                )
                            )
                            for period in hours["periods"]
                        )

                        if not fits_opening_period:
                            errors.append(
                                f"{label}: visit outside "
                                "opening hours."
                            )

                    if hours["last_admission"]:

                        last_admission = time_to_minutes(
                            time.fromisoformat(
                                hours["last_admission"]
                            )
                        )

                        if start > last_admission:
                            errors.append(
                                f"{label}: after last admission."
                            )

            # 7. Check travel time

            if previous_attraction is not None:

                expected_travel = (
                    travel_matrix.durations_minutes
                    .get(previous_attraction, {})
                    .get(attraction_id)
                )

                if expected_travel is None:
                    errors.append(
                        f"{label}: route unavailable from "
                        f"{previous_attraction}."
                    )

                else:

                    active_minutes += expected_travel

                    leg = activity.travel_from_previous

                    if leg is None:
                        errors.append(
                            f"{label}: missing travel leg."
                        )

                    else:

                        if leg.duration_minutes != expected_travel:
                            errors.append(
                                f"{label}: expected travel time "
                                f"{expected_travel} minutes."
                            )

                        if leg.transport_mode != (
                            travel_matrix.transport_mode
                        ):
                            errors.append(
                                f"{label}: incorrect transport mode."
                            )

                        expected_origin = attraction_map[
                            previous_attraction
                        ]["name"]

                        if leg.from_location != expected_origin:
                            errors.append(
                                f"{label}: incorrect route origin."
                            )

                        if leg.to_location != attraction["name"]:
                            errors.append(
                                f"{label}: incorrect route destination."
                            )

                    if available_gap < expected_travel:
                        errors.append(
                            f"{label}: insufficient travel time. "
                            f"Required {expected_travel} min, "
                            f"available {available_gap} min."
                        )

            elif activity.travel_from_previous is not None:

                errors.append(
                    f"{label}: first attraction should "
                    "not have an incoming travel leg."
                )

            previous_attraction = attraction_id

        # 8. Check daily workload

        if active_minutes > settings["max_active_minutes"]:

            errors.append(
                f"Day {day.day_number}: active time "
                f"{active_minutes} min exceeds limit "
                f"{settings['max_active_minutes']} min."
            )

        if active_minutes >= 240:
            if break_minutes < settings["min_break_minutes"]:
                errors.append(
                    f"Day {day.day_number}: insufficient breaks."
                )

    # 9. Check unplanned attractions

    expected_unplanned = (
        set(attraction_map) - visited_ids
    )

    if set(itinerary.unplanned_attraction_ids) != expected_unplanned:
        errors.append(
            "Incorrect unplanned_attraction_ids."
        )

    reported_unplanned = [
        item.attraction_id
        for item in itinerary.unplanned_attractions
    ]

    if (
        set(reported_unplanned) != expected_unplanned
        or len(reported_unplanned) != len(expected_unplanned)
    ):
        errors.append(
            "Incorrect unplanned attraction details."
        )

    return errors

def calculate_itinerary_totals(
    itinerary: PlannedItinerary,
    planning_data: list[dict],
    travel_matrix: TravelMatrix,
) -> PlannedItinerary:

    attraction_map = {
        item["attraction_id"]: item
        for item in planning_data
    }

    warnings = list(itinerary.planning_warnings)

    for day in itinerary.days:

        previous_id = None

        for activity in day.activities:

            if activity.activity_type != "attraction":
                continue

            attraction_id = activity.attraction_id
            attraction = attraction_map[attraction_id]

            if attraction["duration_is_estimated"]:
                warnings.append(
                    f"{activity.attraction_name}: "
                    "visit duration is a default estimate."
                )

            if attraction["reservation_required"] is True:
                warnings.append(
                    f"{activity.attraction_name}: "
                    "advance reservation required."
                )

            known_hours = any(
                hours["date"] == day.date.isoformat()
                and bool(hours["periods"])
                for hours in attraction["opening_hours"]
            ) if day.date else False

            if not known_hours:
                warnings.append(
                    f"{activity.attraction_name}: opening "
                    "hours not verified for the planned date."
                )

            # Use the original matrix distance,
            # rather than trusting the generated value.

            if previous_id is not None:

                leg = activity.travel_from_previous

                if leg is not None:
                    leg.distance_km = (
                        travel_matrix.distances_km
                        .get(previous_id, {})
                        .get(attraction_id)
                    )

            previous_id = attraction_id

        day.total_visit_minutes = sum(
            activity.duration_minutes
            for activity in day.activities
            if activity.activity_type == "attraction"
        )

        day.total_travel_minutes = sum(
            activity.travel_from_previous.duration_minutes
            for activity in day.activities
            if activity.travel_from_previous is not None
        )

        day.total_break_minutes = sum(
            activity.duration_minutes
            for activity in day.activities
            if activity.activity_type in [
                "meal",
                "break",
                "free_time",
            ]
        )

    itinerary.total_visit_minutes = sum(
        day.total_visit_minutes
        for day in itinerary.days
    )

    itinerary.total_travel_minutes = sum(
        day.total_travel_minutes
        for day in itinerary.days
    )

    itinerary.planning_warnings = list(
        dict.fromkeys(warnings)
    )

    return itinerary

def plan_itinerary(
    request: TripRequest,
    recommendations: DestinationRecommendations,
    research: ResearchResults,
    travel_matrix: TravelMatrix,
    model: str = "gpt-4o-mini",
    enable_optimization: bool = True,
    travel_penalty: float = 0.02,
) -> PlannedItinerary:

    planning_data = prepare_planning_data(
        recommendations=recommendations,
        research=research,
    )

    logger.info("Generating attraction sequences.")

    proposal = generate_proposed_itinerary(
        request=request,
        recommendations=recommendations,
        planning_data=planning_data,
        travel_matrix=travel_matrix,
        model=model,
    )

    logger.info("Building deterministic schedule.")

    itinerary = build_planned_itinerary(
        request=request,
        recommendations=recommendations,
        proposal=proposal,
        planning_data=planning_data,
        travel_matrix=travel_matrix,
    )

    # Validate the initial itinerary.

    validation_errors = validate_planned_itinerary(
        itinerary=itinerary,
        request=request,
        planning_data=planning_data,
        travel_matrix=travel_matrix,
    )

    if validation_errors:

        raise ValueError(
            "Initial schedule validation failed:\n"
            + "\n".join(validation_errors)
        )

    # Optimize the initial itinerary.

    if enable_optimization:

        logger.info("Optimizing itinerary.")

        optimized_itinerary = optimize_itinerary(
            itinerary=itinerary,
            request=request,
            planning_data=planning_data,
            travel_matrix=travel_matrix,
            travel_penalty=travel_penalty,
        )

        # Validate the optimized itinerary.

        optimization_errors = (
            validate_planned_itinerary(
                itinerary=optimized_itinerary,
                request=request,
                planning_data=planning_data,
                travel_matrix=travel_matrix,
            )
        )

        if optimization_errors:

            logger.warning(
                "Optimized itinerary failed validation. "
                "Keeping initial itinerary. Errors: %s",
                optimization_errors,
            )

        else:

            itinerary = optimized_itinerary

    # Calculate final totals and warnings.
    itinerary = add_interday_travel(
        itinerary=itinerary,
        travel_matrix=travel_matrix,
    )

    return calculate_itinerary_totals(
        itinerary=itinerary,
        planning_data=planning_data,
        travel_matrix=travel_matrix,
    )