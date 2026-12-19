from app.models.trip import TripRequest

from app.models.attraction import (
    DestinationRecommendations,
    ResearchResults,
)

from app.models.planning import (
    PlannedItinerary,
    PlannedDay,
    TravelMatrix,
    UnplannedAttraction,
)

from app.models.editing import (
    ItineraryEdit,
    EditableDay,
    EditableVisit,
)

from app.services.scheduling import (
    INTENSITY_SETTINGS,
    schedule_day,
    add_interday_travel,
)

from app.services.itinerary_optimizer import (
    get_day_attraction_ids,
    get_visited_attraction_ids,
    is_candidate_feasible,
    ATTRACTION_WEIGHTS,
    get_day_attraction_ids,
    get_day_travel_minutes,
)


from app.agents.planning import (
    prepare_planning_data,
    validate_planned_itinerary,
    calculate_itinerary_totals,
)
from collections import Counter


class ItineraryEditError(ValueError):
    pass

def get_attraction_relevance(
    attraction_id: str,
    attraction_map: dict,
) -> float:

    recommendation_type = attraction_map[
        attraction_id
    ]["recommendation_type"]

    return ATTRACTION_WEIGHTS.get(
        recommendation_type,
        1.0,
    )

def extract_editable_days(
    itinerary: PlannedItinerary,
) -> dict[int, EditableDay]:

    return {
        day.day_number: EditableDay(
            day_number=day.day_number,
            visits=[
                EditableVisit(
                    attraction_id=str(activity.attraction_id),
                    duration_minutes=activity.duration_minutes,
                )
                for activity in day.activities
                if activity.activity_type == "attraction"
                and activity.attraction_id is not None
            ],
        )
        for day in itinerary.days
    }

def get_day(
    days: dict[int, EditableDay],
    day_number: int | None,
) -> EditableDay:

    if day_number is None:
        raise ItineraryEditError(
            "A target day must be specified."
        )

    if day_number not in days:
        raise ItineraryEditError(
            f"Day {day_number} does not exist."
        )

    return days[day_number]


def find_visit(
    days: dict[int, EditableDay],
    attraction_id: str,
    source_day: int | None = None,
) -> tuple[EditableDay, int]:

    matches = []

    for day in days.values():

        if source_day is not None:
            if day.day_number != source_day:
                continue

        for index, visit in enumerate(day.visits):

            if visit.attraction_id == attraction_id:
                matches.append((day, index))

    if not matches:
        raise ItineraryEditError(
            "The requested attraction is not scheduled."
        )

    if len(matches) > 1:
        raise ItineraryEditError(
            "This attraction has multiple scheduled visits. "
            "Please specify which visit you want to modify."
        )

    return matches[0]


def is_scheduled(
    days: dict[int, EditableDay],
    attraction_id: str,
) -> bool:

    return any(
        visit.attraction_id == attraction_id
        for day in days.values()
        for visit in day.visits
    )

def apply_itinerary_edits(
    itinerary: PlannedItinerary,
    edits: list[ItineraryEdit],
    recommendations: DestinationRecommendations,
    default_durations: dict[str, int],
) -> tuple[dict[int, EditableDay], set[int]]:

    days = extract_editable_days(itinerary)

    available = {
        str(attraction.attraction_id): attraction
        for attraction in recommendations.attractions
    }

    affected_days = set()

    for edit in edits:

        attraction_id = edit.attraction_id

        if attraction_id is None:
            raise ItineraryEditError(
                "No attraction was specified."
            )

        if attraction_id not in available:
            raise ItineraryEditError(
                f"Unknown attraction ID: {attraction_id}"
            )

        # ======================================
        # ADD ATTRACTION
        # ======================================

        if edit.operation == "add_attraction":

            target = get_day(days, edit.target_day)

            if is_scheduled(days, attraction_id):
                raise ItineraryEditError(
                    "This attraction is already scheduled."
                )

            attraction = available[attraction_id]

            duration = (
                edit.duration_minutes
                if edit.duration_minutes is not None
                else default_durations[attraction_id]
            )

            target.visits.append(
                EditableVisit(
                    attraction_id=attraction_id,
                    duration_minutes=duration,
                )
            )

            affected_days.add(target.day_number)

        # ======================================
        # REMOVE ATTRACTION
        # ======================================

        elif edit.operation == "remove_attraction":

            source, index = find_visit(
                days,
                attraction_id,
                edit.source_day,
            )

            source.visits.pop(index)

            affected_days.add(source.day_number)

        # ======================================
        # MOVE ATTRACTION
        # ======================================

        elif edit.operation == "move_attraction":

            source, index = find_visit(
                days,
                attraction_id,
                edit.source_day,
            )

            target = get_day(days, edit.target_day)

            if source.day_number == target.day_number:
                continue

            visit = source.visits.pop(index)

            target.visits.append(visit)

            affected_days.update({
                source.day_number,
                target.day_number,
            })

        # ======================================
        # REPLACE ATTRACTION
        # ======================================

        elif edit.operation == "replace_attraction":

            replacement_id = edit.replacement_id

            if replacement_id not in available:
                raise ItineraryEditError(
                    "The replacement attraction is not available."
                )

            if replacement_id == attraction_id:
                raise ItineraryEditError(
                    "The replacement is the same attraction."
                )

            if is_scheduled(days, replacement_id):
                raise ItineraryEditError(
                    "The replacement is already scheduled."
                )

            source, index = find_visit(
                days,
                attraction_id,
                edit.source_day,
            )

            replacement = available[replacement_id]

            source.visits[index] = EditableVisit(
                attraction_id=replacement_id,
                duration_minutes=(
                    edit.duration_minutes
                    if edit.duration_minutes is not None
                    else default_durations[replacement_id]
                ),
            )

            affected_days.add(source.day_number)

        # ======================================
        # CHANGE VISIT DURATION
        # ======================================

        elif edit.operation == "change_visit_duration":

            if edit.duration_minutes is None:
                raise ItineraryEditError(
                    "A visiting duration must be specified."
                )

            source, index = find_visit(
                days,
                attraction_id,
                edit.source_day,
            )

            source.visits[index].duration_minutes = (
                edit.duration_minutes
            )

            affected_days.add(source.day_number)

    return days, affected_days




def validate_edited_day(
    requested_day: EditableDay,
    scheduled_day,
) -> None:

    expected = Counter(
        (
            visit.attraction_id,
            visit.duration_minutes,
        )
        for visit in requested_day.visits
    )

    actual = Counter(
        (
            str(activity.attraction_id),
            activity.duration_minutes,
        )
        for activity in scheduled_day.activities
        if activity.activity_type == "attraction"
    )

    if expected != actual:
        raise ItineraryEditError(
            f"Day {requested_day.day_number} cannot "
            "accommodate all requested visits with "
            "their specified durations."
        )

def reschedule_day(
    original_day: PlannedDay,
    edited_day: EditableDay,
    attraction_map: dict,
    travel_matrix: TravelMatrix,
    visited_ids: set[str],
    settings: dict,
) -> PlannedDay:

    attraction_ids = [
        visit.attraction_id
        for visit in edited_day.visits
    ]

    # Use a local copy because schedule_day modifies visited_ids.
    local_visited_ids = set(visited_ids)

    updated_day = schedule_day(
        day_number=original_day.day_number,
        date=original_day.date,
        title=original_day.title,
        attraction_ids=attraction_ids,
        attraction_map=attraction_map,
        travel_matrix=travel_matrix,
        visited_ids=local_visited_ids,
        settings=settings,
    )

    # Reuse the optimizer's existing feasibility check.
    if not is_candidate_feasible(
        candidate_day=updated_day,
        expected_ids=attraction_ids,
        settings=settings,
    ):

        actual_ids = get_day_attraction_ids(
            updated_day
        )

        missing_ids = [
            attraction_id
            for attraction_id in attraction_ids
            if attraction_id not in actual_ids
        ]

        if missing_ids:

            missing_names = [
                attraction_map[attraction_id]["name"]
                for attraction_id in missing_ids
            ]

            raise ItineraryEditError(
                f"Day {original_day.day_number} cannot "
                "accommodate all requested attractions. "
                "Unable to schedule: "
                + ", ".join(missing_names)
                + "."
            )

        raise ItineraryEditError(
            f"Day {original_day.day_number} violates "
            "the daily scheduling constraints."
        )

    # Check that all requested visiting durations were preserved.
    expected_visits = [
        (
            visit.attraction_id,
            visit.duration_minutes,
        )
        for visit in edited_day.visits
    ]

    actual_visits = [
        (
            activity.attraction_id,
            activity.duration_minutes,
        )
        for activity in updated_day.activities
        if activity.activity_type == "attraction"
    ]

    if expected_visits != actual_visits:

        raise ItineraryEditError(
            f"Day {original_day.day_number}: "
            "the requested visiting durations "
            "could not be preserved."
        )

    return updated_day

def find_best_insertion_position(
    original_day: PlannedDay,
    existing_visits: list[EditableVisit],
    new_visit: EditableVisit,
    attraction_map: dict,
    travel_matrix: TravelMatrix,
    visited_ids: set[str],
    settings: dict,
) -> PlannedDay | None:

    best_day = None
    best_travel_minutes = float("inf")

    for position in range(len(existing_visits) + 1):

        candidate_visits = (
            existing_visits[:position]
            + [new_visit]
            + existing_visits[position:]
        )

        candidate_day = EditableDay(
            day_number=original_day.day_number,
            visits=candidate_visits,
        )

        try:

            scheduled_day = reschedule_day(
                original_day=original_day,
                edited_day=candidate_day,
                attraction_map=attraction_map,
                travel_matrix=travel_matrix,
                visited_ids=visited_ids,
                settings=settings,
            )

        except ItineraryEditError:
            continue

        travel_minutes = get_day_travel_minutes(
            scheduled_day
        )

        if travel_minutes < best_travel_minutes:

            best_day = scheduled_day
            best_travel_minutes = travel_minutes

    return best_day

def insert_with_optional_replacement(
    original_day: PlannedDay,
    edited_day: EditableDay,
    requested_attraction_id: str,
    attraction_map: dict,
    travel_matrix: TravelMatrix,
    visited_ids: set[str],
    settings: dict,
    protected_ids: set[str] | None = None,
    allow_replacement: bool = True,
) -> tuple[PlannedDay, str | None]:

    protected_ids = set(protected_ids or set())

    protected_ids.add(requested_attraction_id)

    new_visit = next(
        (
            visit
            for visit in edited_day.visits
            if visit.attraction_id == requested_attraction_id
        ),
        None,
    )

    if new_visit is None:
        raise ItineraryEditError(
            "Requested attraction not found."
        )

    existing_visits = [
        visit
        for visit in edited_day.visits
        if visit.attraction_id != requested_attraction_id
    ]

    # ==========================================
    # 1. TRY INSERTION WITHOUT REMOVING ANYTHING
    # ==========================================

    best_day = find_best_insertion_position(
        original_day=original_day,
        existing_visits=existing_visits,
        new_visit=new_visit,
        attraction_map=attraction_map,
        travel_matrix=travel_matrix,
        visited_ids=visited_ids,
        settings=settings,
    )

    if best_day is not None:

        return best_day, None

    if not allow_replacement:

        raise ItineraryEditError(
            "The requested attraction cannot fit "
            "without removing another visit."
        )

    # ==========================================
    # 2. IDENTIFY REMOVABLE ATTRACTIONS
    # ==========================================

    original_ids = set(
        get_day_attraction_ids(original_day)
    )

    removable_visits = [
        visit
        for visit in existing_visits
        if visit.attraction_id in original_ids
        and visit.attraction_id not in protected_ids
    ]

    # ==========================================
    # 3. TEST POSSIBLE REPLACEMENTS
    # ==========================================

    best_replacement_day = None
    best_removed_id = None
    best_score = (float("inf"), float("inf"))

    for removed_visit in removable_visits:

        removed_id = removed_visit.attraction_id

        remaining_visits = [
            visit
            for visit in existing_visits
            if visit.attraction_id != removed_id
        ]

        candidate_day = find_best_insertion_position(
            original_day=original_day,
            existing_visits=remaining_visits,
            new_visit=new_visit,
            attraction_map=attraction_map,
            travel_matrix=travel_matrix,
            visited_ids=visited_ids,
            settings=settings,
        )

        if candidate_day is None:
            continue

        relevance = get_attraction_relevance(
            removed_id,
            attraction_map,
        )

        travel_minutes = get_day_travel_minutes(
            candidate_day
        )

        score = (
            relevance,
            travel_minutes,
        )

        if score < best_score:

            best_score = score
            best_replacement_day = candidate_day
            best_removed_id = removed_id

    # ==========================================
    # 4. RETURN RESULT
    # ==========================================

    if best_replacement_day is not None:

        return (
            best_replacement_day,
            best_removed_id,
        )

    raise ItineraryEditError(
        f"The requested attraction cannot be scheduled "
        f"on Day {original_day.day_number}, even after "
        "removing another attraction."
    )

def update_unplanned_attractions(
    itinerary: PlannedItinerary,
    attraction_map: dict,
    previously_visited: set[str],
) -> PlannedItinerary:

    visited_ids = get_visited_attraction_ids(
        itinerary
    )

    old_unplanned = {
        item.attraction_id: item
        for item in itinerary.unplanned_attractions
    }

    unplanned_ids = [
        attraction_id
        for attraction_id in attraction_map
        if attraction_id not in visited_ids
    ]

    unplanned_attractions = []

    for attraction_id in unplanned_ids:

        if attraction_id in previously_visited:

            reason = "Removed from the itinerary by the user."

        elif attraction_id in old_unplanned:

            reason = old_unplanned[attraction_id].reason

        else:

            reason = "Not included in the current itinerary."

        unplanned_attractions.append(
            UnplannedAttraction(
                attraction_id=attraction_id,
                attraction_name=attraction_map[
                    attraction_id
                ]["name"],
                reason=reason,
            )
        )

    itinerary.unplanned_attraction_ids = unplanned_ids

    itinerary.unplanned_attractions = (
        unplanned_attractions
    )

    return itinerary

def edit_itinerary(
    itinerary: PlannedItinerary,
    edits: list[ItineraryEdit],
    request: TripRequest,
    recommendations: DestinationRecommendations,
    research: ResearchResults,
    travel_matrix: TravelMatrix,
) -> tuple[PlannedItinerary, set[int], set[str]]:

    # ==========================================
    # 1. PREPARE PLANNING DATA
    # ==========================================

    planning_data = prepare_planning_data(
        recommendations=recommendations,
        research=research,
    )

    attraction_map = {
        attraction["attraction_id"]: attraction
        for attraction in planning_data
    }

    default_durations = {
        attraction_id: attraction["visit_duration_minutes"]
        for attraction_id, attraction in attraction_map.items()
    }

    settings = INTENSITY_SETTINGS[
        request.trip_intensity
    ]

    previously_visited = get_visited_attraction_ids(
        itinerary
    )

    # ==========================================
    # 2. APPLY EDITING OPERATIONS
    # ==========================================

    edited_days, affected_days = apply_itinerary_edits(
        itinerary=itinerary,
        edits=edits,
        recommendations=recommendations,
        default_durations=default_durations,
    )

    if not affected_days:
        return (
            itinerary.model_copy(deep=True),
            set(),
            set(),
        )

    protected_ids = {
        attraction_id
        for edit in edits
        for attraction_id in (
            edit.attraction_id,
            edit.replacement_id,
        )
        if attraction_id is not None
    }

    automatically_removed_ids = set()
    # ==========================================
    # 3. UPDATE VISITING DURATIONS
    # ==========================================

    for editable_day in edited_days.values():

        for visit in editable_day.visits:

            attraction = attraction_map[
                visit.attraction_id
            ]

            if (
                attraction["visit_duration_minutes"]
                != visit.duration_minutes
            ):

                attraction["duration_is_estimated"] = False

            attraction["visit_duration_minutes"] = (
                visit.duration_minutes
            )

    # ==========================================
    # 4. COPY THE ORIGINAL ITINERARY
    # ==========================================

    updated_itinerary = itinerary.model_copy(
        deep=True
    )

    # Preserve visits from unaffected days.
    visited_ids = {
        activity.attraction_id
        for day in updated_itinerary.days
        if day.day_number not in affected_days
        for activity in day.activities
        if activity.activity_type == "attraction"
        and activity.attraction_id is not None
    }

    # ==========================================
    # 5. RESCHEDULE AFFECTED DAYS
    # ==========================================

    for index, original_day in enumerate(
    updated_itinerary.days
    ):

        day_number = original_day.day_number

        if day_number not in affected_days:
            continue

        edited_day = edited_days[day_number]

        original_ids = set(
            get_day_attraction_ids(original_day)
        )

        edited_ids = {
            visit.attraction_id
            for visit in edited_day.visits
        }

        # Identify newly added or moved attractions.
        insertion_ids = {
            edit.attraction_id
            for edit in edits
            if edit.operation in {
                "add_attraction",
                "move_attraction",
            }
            and edit.target_day == day_number
            and edit.attraction_id in edited_ids
            and edit.attraction_id not in original_ids
        }

        # Use intelligent insertion for one new attraction.
        if len(insertion_ids) == 1:

            requested_id = next(iter(insertion_ids))

            updated_day, removed_id = (
                insert_with_optional_replacement(
                    original_day=original_day,
                    edited_day=edited_day,
                    requested_attraction_id=requested_id,
                    attraction_map=attraction_map,
                    travel_matrix=travel_matrix,
                    visited_ids=visited_ids,
                    settings=settings,
                    protected_ids=protected_ids,
                    allow_replacement=True,
                )
            )

            if removed_id is not None:

                automatically_removed_ids.add(
                    removed_id
                )

        else:

            # Standard rescheduling for other editing operations.
            updated_day = reschedule_day(
                original_day=original_day,
                edited_day=edited_day,
                attraction_map=attraction_map,
                travel_matrix=travel_matrix,
                visited_ids=visited_ids,
                settings=settings,
            )

        updated_itinerary.days[index] = updated_day

        visited_ids.update(
            get_day_attraction_ids(updated_day)
        )

    # ==========================================
    # 6. UPDATE UNPLANNED ATTRACTIONS
    # ==========================================

    updated_itinerary = update_unplanned_attractions(
        itinerary=updated_itinerary,
        attraction_map=attraction_map,
        previously_visited=previously_visited,
    )
    for attraction in updated_itinerary.unplanned_attractions:

        if attraction.attraction_id in automatically_removed_ids:

            attraction.reason = (
                "Removed to accommodate an attraction "
                "explicitly requested by the user."
            )

    # ==========================================
    # 7. VALIDATE THE ENTIRE ITINERARY
    # ==========================================

    validation_errors = validate_planned_itinerary(
        itinerary=updated_itinerary,
        request=request,
        planning_data=planning_data,
        travel_matrix=travel_matrix,
    )

    if validation_errors:

        raise ItineraryEditError(
            "The modified itinerary is invalid:\n"
            + "\n".join(validation_errors)
        )

    # ==========================================
    # 8. RECALCULATE INTER-DAY TRAVEL
    # ==========================================

    updated_itinerary = add_interday_travel(
        itinerary=updated_itinerary,
        travel_matrix=travel_matrix,
    )

    # ==========================================
    # 9. RECALCULATE TOTALS AND WARNINGS
    # ==========================================

    updated_itinerary.planning_warnings = []

    updated_itinerary = calculate_itinerary_totals(
        itinerary=updated_itinerary,
        planning_data=planning_data,
        travel_matrix=travel_matrix,
    )

    return (
        updated_itinerary,
        affected_days,
        automatically_removed_ids,
    )