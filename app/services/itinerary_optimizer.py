import logging

from dataclasses import dataclass

from app.models.planning import (
    PlannedItinerary,
    PlannedDay,
    TravelMatrix,
    UnplannedAttraction,
)

from app.models.trip import TripRequest

from app.services.scheduling import (
    INTENSITY_SETTINGS,
    schedule_day,
)

logger = logging.getLogger(__name__)


ATTRACTION_WEIGHTS = {
    "direct_match": 3.0,
    "related": 2.0,
    "destination_highlight": 2.0,
}

DEFAULT_TRAVEL_PENALTY = 0.02

@dataclass
class InsertionCandidate:

    attraction_id: str

    day_index: int
    position: int

    new_day: PlannedDay

    additional_travel_minutes: int

    score_improvement: float

def get_day_attraction_ids(
    day: PlannedDay,
) -> list[str]:

    return [
        activity.attraction_id
        for activity in day.activities
        if (
            activity.activity_type == "attraction"
            and activity.attraction_id is not None
        )
    ]


def get_visited_attraction_ids(
    itinerary: PlannedItinerary,
) -> set[str]:

    return {
        attraction_id
        for day in itinerary.days
        for attraction_id in get_day_attraction_ids(day)
    }


def get_day_travel_minutes(
    day: PlannedDay,
) -> int:

    return sum(
        activity.travel_from_previous.duration_minutes
        for activity in day.activities
        if activity.travel_from_previous is not None
    )


def get_day_visit_minutes(
    day: PlannedDay,
) -> int:

    return sum(
        activity.duration_minutes
        for activity in day.activities
        if activity.activity_type == "attraction"
    )


def get_day_break_minutes(
    day: PlannedDay,
) -> int:

    return sum(
        activity.duration_minutes
        for activity in day.activities
        if activity.activity_type in (
            "meal",
            "break",
            "free_time",
        )
    )

def is_candidate_feasible(
    candidate_day: PlannedDay,
    expected_ids: list[str],
    settings: dict,
) -> bool:

    actual_ids = get_day_attraction_ids(
        candidate_day
    )

    # Every attraction must remain in the schedule,
    # in the requested order.
    if actual_ids != expected_ids:
        return False

    visit_minutes = get_day_visit_minutes(
        candidate_day
    )

    travel_minutes = get_day_travel_minutes(
        candidate_day
    )

    break_minutes = get_day_break_minutes(
        candidate_day
    )

    active_minutes = (
        visit_minutes + travel_minutes
    )

    if active_minutes > settings["max_active_minutes"]:
        return False

    # Same break rule as in the existing validator.
    if (
        active_minutes >= 240
        and break_minutes < settings["min_break_minutes"]
    ):
        return False

    return True

def evaluate_insertion(
    itinerary: PlannedItinerary,
    attraction_id: str,
    day_index: int,
    position: int,
    attraction_map: dict,
    travel_matrix: TravelMatrix,
    settings: dict,
    travel_penalty: float,
    visited_ids: set[str],
) -> InsertionCandidate | None:

    original_day = itinerary.days[day_index]

    original_ids = get_day_attraction_ids(
        original_day
    )

    candidate_ids = (
        original_ids[:position]
        + [attraction_id]
        + original_ids[position:]
    )

    # Exclude attractions visited on other days.
    #
    # Attractions from the current day must be removed
    # from this set because we are rebuilding that day.
    other_visited_ids = (
        visited_ids - set(original_ids)
    )

    candidate_day = schedule_day(
        day_number=original_day.day_number,
        date=original_day.date,
        title=original_day.title,
        attraction_ids=candidate_ids,
        attraction_map=attraction_map,
        travel_matrix=travel_matrix,
        visited_ids=other_visited_ids,
        settings=settings,
    )

    if not is_candidate_feasible(
        candidate_day=candidate_day,
        expected_ids=candidate_ids,
        settings=settings,
    ):
        return None

    original_travel = get_day_travel_minutes(
        original_day
    )

    candidate_travel = get_day_travel_minutes(
        candidate_day
    )

    additional_travel = (
        candidate_travel - original_travel
    )

    recommendation_type = attraction_map[
        attraction_id
    ]["recommendation_type"]

    attraction_weight = ATTRACTION_WEIGHTS.get(
        recommendation_type,
        1.0,
    )

    score_improvement = (
        attraction_weight
        - travel_penalty * additional_travel
    )

    return InsertionCandidate(
        attraction_id=attraction_id,
        day_index=day_index,
        position=position,
        new_day=candidate_day,
        additional_travel_minutes=additional_travel,
        score_improvement=score_improvement,
    )

def find_best_insertion(
    itinerary: PlannedItinerary,
    attraction_map: dict,
    travel_matrix: TravelMatrix,
    settings: dict,
    travel_penalty: float,
) -> InsertionCandidate | None:

    visited_ids = get_visited_attraction_ids(
        itinerary
    )

    unplanned_ids = [
        attraction_id
        for attraction_id in attraction_map
        if attraction_id not in visited_ids
    ]

    best_candidate = None

    evaluated_candidates = 0
    feasible_candidates = 0

    for attraction_id in unplanned_ids:

        for day_index, day in enumerate(itinerary.days):

            day_ids = get_day_attraction_ids(day)

            for position in range(len(day_ids) + 1):

                evaluated_candidates += 1

                candidate = evaluate_insertion(
                    itinerary=itinerary,
                    attraction_id=attraction_id,
                    day_index=day_index,
                    position=position,
                    attraction_map=attraction_map,
                    travel_matrix=travel_matrix,
                    settings=settings,
                    travel_penalty=travel_penalty,
                    visited_ids=visited_ids,
                )

                if candidate is None:
                    continue

                feasible_candidates += 1

                if candidate.score_improvement <= 0:
                    continue

                if (
                    best_candidate is None
                    or candidate.score_improvement
                    > best_candidate.score_improvement
                ):
                    best_candidate = candidate

    logger.info(
        "Evaluated %s insertion candidates, "
        "%s feasible.",
        evaluated_candidates,
        feasible_candidates,
    )

    return best_candidate

def optimize_itinerary(
    itinerary: PlannedItinerary,
    request: TripRequest,
    planning_data: list[dict],
    travel_matrix: TravelMatrix,
    travel_penalty: float = DEFAULT_TRAVEL_PENALTY,
    max_iterations: int = 50,
) -> PlannedItinerary:

    if travel_penalty < 0:
        raise ValueError(
            "Travel penalty must be non-negative."
        )

    if max_iterations < 0:
        raise ValueError(
            "Maximum iterations must be non-negative."
        )

    # Do not modify the original itinerary.
    optimized = itinerary.model_copy(deep=True)

    settings = INTENSITY_SETTINGS[
        request.trip_intensity
    ]

    attraction_map = {
        item["attraction_id"]: item
        for item in planning_data
    }

    initial_visited = get_visited_attraction_ids(
        optimized
    )

    logger.info(
        "Starting optimization with %s scheduled "
        "and %s unplanned attractions.",
        len(initial_visited),
        len(attraction_map) - len(initial_visited),
    )

    total_improvement = 0.0

    for iteration in range(max_iterations):

        best_candidate = find_best_insertion(
            itinerary=optimized,
            attraction_map=attraction_map,
            travel_matrix=travel_matrix,
            settings=settings,
            travel_penalty=travel_penalty,
        )

        if best_candidate is None:

            logger.info(
                "No beneficial feasible insertions remain."
            )

            break

        optimized.days[
            best_candidate.day_index
        ] = best_candidate.new_day

        total_improvement += (
            best_candidate.score_improvement
        )

        logger.info(
            "Iteration %s: inserted %s into day %s "
            "at position %s. "
            "Additional travel: %s min. "
            "Score improvement: %.2f.",
            iteration + 1,
            attraction_map[
                best_candidate.attraction_id
            ]["name"],
            best_candidate.day_index + 1,
            best_candidate.position,
            best_candidate.additional_travel_minutes,
            best_candidate.score_improvement,
        )

    # Recalculate visited and unplanned attractions.

    final_visited = get_visited_attraction_ids(
        optimized
    )

    unplanned_ids = [
        attraction_id
        for attraction_id in attraction_map
        if attraction_id not in final_visited
    ]

    optimized.unplanned_attraction_ids = (
        unplanned_ids
    )

    optimized.unplanned_attractions = [
        UnplannedAttraction(
            attraction_id=attraction_id,
            attraction_name=attraction_map[
                attraction_id
            ]["name"],
            reason=(
                "Not scheduled by the initial planner "
                "or subsequent insertion optimization."
            ),
        )
        for attraction_id in unplanned_ids
    ]

    # Recalculate daily totals.

    for day in optimized.days:

        day.total_visit_minutes = (
            get_day_visit_minutes(day)
        )

        day.total_travel_minutes = (
            get_day_travel_minutes(day)
        )

        day.total_break_minutes = (
            get_day_break_minutes(day)
        )

    optimized.total_visit_minutes = sum(
        day.total_visit_minutes
        for day in optimized.days
    )

    optimized.total_travel_minutes = sum(
        day.total_travel_minutes
        for day in optimized.days
    )

    logger.info(
        "Optimization finished. "
        "Added %s attractions. "
        "Total score improvement: %.2f.",
        len(final_visited) - len(initial_visited),
        total_improvement,
    )

    return optimized