import math

from datetime import time

from app.models.planning import (
    PlannedActivity,
    PlannedDay,
    PlannedItinerary,
    TravelLeg,
    TravelMatrix,
)

INTENSITY_SETTINGS = {
    "leisure": {
        "day_start": "11:00",
        "day_end": "18:00",
        "max_active_minutes": 300,
        "min_break_minutes": 90,
    },
    "medium": {
        "day_start": "10:00",
        "day_end": "19:00",
        "max_active_minutes": 420,
        "min_break_minutes": 60,
    },
    "high": {
        "day_start": "09:00",
        "day_end": "20:00",
        "max_active_minutes": 600,
        "min_break_minutes": 45,
    },
}




def find_feasible_start(
    attraction: dict,
    date,
    earliest_start: int,
    latest_end: int,
) -> int | None:

    duration = attraction["visit_duration_minutes"]

    daily_hours = [
        hours
        for hours in attraction["opening_hours"]
        if date is not None
        and hours["date"] == date.isoformat()
    ]

    # Unknown opening hours:
    # allow a provisional visit.
    if not daily_hours:

        if earliest_start + duration <= latest_end:
            return earliest_start

        return None

    hours = daily_hours[0]

    if hours["is_closed"]:
        return None

    last_admission = (
        time_to_minutes(
            time.fromisoformat(hours["last_admission"])
        )
        if hours["last_admission"]
        else None
    )

    if not hours["periods"]:

        if (
            earliest_start + duration <= latest_end
            and (
                last_admission is None
                or earliest_start <= last_admission
            )
        ):
            return earliest_start

        return None

    feasible_starts = []

    for period in hours["periods"]:

        opens_at = time_to_minutes(
            time.fromisoformat(period["opens_at"])
        )

        closes_at = time_to_minutes(
            time.fromisoformat(period["closes_at"])
        )

        start = math.ceil(
            max(earliest_start, opens_at)
        )

        end = start + duration

        if end > min(closes_at, latest_end):
            continue

        if (
            last_admission is not None
            and start > last_admission
        ):
            continue

        feasible_starts.append(start)

    return min(feasible_starts) if feasible_starts else None


def schedule_day(
    day_number: int,
    date,
    title: str,
    attraction_ids: list[str],
    attraction_map: dict,
    travel_matrix: TravelMatrix,
    visited_ids: set[str],
    settings: dict,
) -> PlannedDay:

    day_start = int(time_to_minutes(
        time.fromisoformat(settings["day_start"])
    ))

    day_end = int(time_to_minutes(
        time.fromisoformat(settings["day_end"])
    ))

    max_active = settings["max_active_minutes"]
    lunch_duration = settings["min_break_minutes"]

    current_time = day_start
    active_minutes = 0

    previous_id = None
    lunch_added = False

    activities = []

    for attraction_id in attraction_ids:

        # Prevent duplicate visits and invalid IDs.
        if attraction_id in visited_ids:
            continue

        if attraction_id not in attraction_map:
            continue

        attraction = attraction_map[attraction_id]

        duration = attraction[
            "visit_duration_minutes"
        ]

        travel_minutes = 0
        travel_leg = None

        # Calculate the journey from the previous attraction.
        if previous_id is not None:

            travel_minutes = (
                travel_matrix.durations_minutes
                .get(previous_id, {})
                .get(attraction_id)
            )

            if travel_minutes is None:
                continue

            travel_leg = TravelLeg(
                from_location=attraction_map[
                    previous_id
                ]["name"],
                to_location=attraction["name"],
                transport_mode=travel_matrix.transport_mode,
                duration_minutes=travel_minutes,
                distance_km=(
                    travel_matrix.distances_km
                    .get(previous_id, {})
                    .get(attraction_id)
                ),
            )

        projected_active = (
            active_minutes
            + travel_minutes
            + duration
        )

        if projected_active > max_active:
            continue

        # Insert lunch before the next visit when needed.
        add_lunch = (
            not lunch_added
            and (
                current_time + travel_minutes + duration
                > 13 * 60
                or projected_active >= 240
            )
        )

        departure_time = current_time

        if add_lunch:
            departure_time += lunch_duration

        arrival_time = (
            departure_time + travel_minutes
        )

        start = find_feasible_start(
            attraction=attraction,
            date=date,
            earliest_start=arrival_time,
            latest_end=day_end,
        )

        if start is None:
            continue

        # Only commit lunch after confirming
        # that the next attraction is feasible.
        if add_lunch:

            activities.append(
                PlannedActivity(
                    activity_type="meal",
                    attraction_id=None,
                    attraction_name="Lunch",
                    description="Time for lunch and rest.",
                    start_time=minutes_to_time(
                        current_time
                    ),
                    end_time=minutes_to_time(
                        departure_time
                    ),
                    duration_minutes=lunch_duration,
                    travel_from_previous=None,
                )
            )

            lunch_added = True

        end = start + duration

        activities.append(
            PlannedActivity(
                activity_type="attraction",
                attraction_id=attraction_id,
                attraction_name=attraction["name"],
                description=attraction["description"],
                start_time=minutes_to_time(start),
                end_time=minutes_to_time(end),
                duration_minutes=duration,
                travel_from_previous=travel_leg,
            )
        )

        current_time = end
        active_minutes = projected_active

        previous_id = attraction_id
        visited_ids.add(attraction_id)

    return PlannedDay(
        day_number=day_number,
        date=date,
        title=title,
        activities=activities,
    )

def time_to_minutes(value: time) -> float:

    return (
        value.hour * 60
        + value.minute
        + value.second / 60
    )
def minutes_to_time(minutes: int) -> time:

    return time(
        hour=minutes // 60,
        minute=minutes % 60,
    )

def add_interday_travel(
    itinerary: PlannedItinerary,
    travel_matrix: TravelMatrix,
) -> PlannedItinerary:

    updated_days = []

    total_duration = 0
    total_distance = 0.0
    distance_complete = True

    for index, day in enumerate(itinerary.days):

        travel = None

        if index > 0:

            previous_day = itinerary.days[index - 1]

            previous_attractions = [
                activity
                for activity in previous_day.activities
                if activity.activity_type == "attraction"
                and activity.attraction_id is not None
            ]

            current_attractions = [
                activity
                for activity in day.activities
                if activity.activity_type == "attraction"
                and activity.attraction_id is not None
            ]

            if previous_attractions and current_attractions:

                last_attraction = previous_attractions[-1]
                first_attraction = current_attractions[0]

                travel = get_interday_travel_leg(
                    origin=last_attraction,
                    destination=first_attraction,
                    travel_matrix=travel_matrix,
                )

                if travel is not None:

                    total_duration += travel.duration_minutes

                    if travel.distance_km is not None:
                        total_distance += travel.distance_km
                    else:
                        distance_complete = False

                else:
                    distance_complete = False

        updated_days.append(
            day.model_copy(
                update={
                    "travel_from_previous_day": travel
                }
            )
        )

    return itinerary.model_copy(
        update={
            "days": updated_days,
            "total_interday_travel_minutes": total_duration,
            "total_interday_travel_distance_km": (
                round(total_distance, 2)
                if distance_complete else None
            ),
        }
    )

def get_interday_travel_leg(
    origin: PlannedActivity,
    destination: PlannedActivity,
    travel_matrix: TravelMatrix,
) -> TravelLeg | None:

    origin_id = origin.attraction_id
    destination_id = destination.attraction_id

    if origin_id == destination_id:

        return TravelLeg(
            from_location=origin.attraction_name,
            to_location=destination.attraction_name,
            transport_mode=travel_matrix.transport_mode,
            duration_minutes=0,
            distance_km=0.0,
        )

    duration = (
        travel_matrix.durations_minutes
        .get(origin_id, {})
        .get(destination_id)
    )

    distance = (
        travel_matrix.distances_km
        .get(origin_id, {})
        .get(destination_id)
    )

    if duration is None:
        return None

    return TravelLeg(
        from_location=origin.attraction_name,
        to_location=destination.attraction_name,
        transport_mode=travel_matrix.transport_mode,
        duration_minutes=round(duration),
        distance_km=distance,
    )