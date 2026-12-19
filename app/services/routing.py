
# app/services/routing.py
import importlib.metadata
import openrouteservice
import math

from app.models.attraction import AttractionRecommendation
from app.models.planning import TravelMatrix, TravelLeg



API_KEY = "eyJvcmciOiI1YjNjZTM1OTc4NTExMTAwMDFjZjYyNDgiLCJpZCI6IjlmMTk4NmYwNTNhNTRmOTRiZjJmZDM3NGJlMTMwZDc3IiwiaCI6Im11cm11cjY0In0="

if not API_KEY:
    raise ValueError("ORS_API_KEY is missing from environment variables.")

client = openrouteservice.Client(key=API_KEY)


TRANSPORT_PROFILES = {
    "walking": "foot-walking",
    "cycling": "cycling-regular",
    "driving": "driving-car",
}


def get_route(
    from_location: str,
    to_location: str,
    origin_coordinates: tuple[float, float],
    destination_coordinates: tuple[float, float],
    transport_mode: str = "walking",
) -> TravelLeg:
    """
    Calculate a route between two locations.

    Coordinates must be provided as (latitude, longitude).
    """

    if transport_mode not in TRANSPORT_PROFILES:
        raise ValueError(
            f"Unsupported transport mode: {transport_mode}"
        )

    profile = TRANSPORT_PROFILES[transport_mode]

    # OpenRouteService expects coordinates as (longitude, latitude).
    coordinates = [
        (origin_coordinates[1], origin_coordinates[0]),
        (destination_coordinates[1], destination_coordinates[0]),
    ]

    try:
        response = client.directions(
            coordinates=coordinates,
            profile=profile,
            format="json",
            instructions=False,
        )

    except openrouteservice.exceptions.ApiError as error:
        raise RuntimeError(
            f"Routing API error: {error}"
        ) from error

    except Exception as error:
        raise RuntimeError(
            f"Could not calculate route: {error}"
        ) from error

    route_summary = response["routes"][0]["summary"]

    distance_km = route_summary["distance"] / 1000
    duration_minutes = route_summary["duration"] / 60

    return TravelLeg(
        from_location=from_location,
        to_location=to_location,
        transport_mode=transport_mode,
        duration_minutes=round(duration_minutes),
        distance_km=round(distance_km, 2),
    )



def get_route_matrix(
    attractions: list[AttractionRecommendation],
    transport_mode: str = "walking",
) -> TravelMatrix:
    """
    Calculate travel durations and distances between all attractions.

    Returns matrices indexed by attraction_id.
    Attractions without coordinates are excluded and reported separately.
    """

    if transport_mode not in TRANSPORT_PROFILES:
        raise ValueError(
            f"Unsupported transport mode: {transport_mode}"
        )

    # Check that all attraction IDs are unique.
    attraction_ids = [
        attraction.attraction_id
        for attraction in attractions
    ]

    if len(attraction_ids) != len(set(attraction_ids)):
        raise ValueError("Attraction IDs must be unique.")

    # Separate attractions with and without coordinates.
    valid_attractions = []
    missing_coordinate_ids = []

    for attraction in attractions:
        if (
            attraction.latitude is None
            or attraction.longitude is None
        ):
            missing_coordinate_ids.append(
                attraction.attraction_id
            )
            continue

        if not (
            -90 <= attraction.latitude <= 90
            and -180 <= attraction.longitude <= 180
        ):
            raise ValueError(
                f"Invalid coordinates for {attraction.name}"
            )

        valid_attractions.append(attraction)

    ids = [
        attraction.attraction_id
        for attraction in valid_attractions
    ]

    # Initialize empty matrices.
    durations = {
        origin_id: {
            destination_id: None
            for destination_id in ids
        }
        for origin_id in ids
    }

    distances = {
        origin_id: {
            destination_id: None
            for destination_id in ids
        }
        for origin_id in ids
    }

    # A location has zero distance and duration to itself.
    for attraction_id in ids:
        durations[attraction_id][attraction_id] = 0
        distances[attraction_id][attraction_id] = 0.0

    # No API request is needed for zero or one valid attraction.
    if len(valid_attractions) < 2:
        return TravelMatrix(
            transport_mode=transport_mode,
            durations_minutes=durations,
            distances_km=distances,
            missing_coordinate_ids=missing_coordinate_ids,
        )

    # ORS expects coordinates as (longitude, latitude).
    coordinates = [
        (attraction.longitude, attraction.latitude)
        for attraction in valid_attractions
    ]

    profile = TRANSPORT_PROFILES[transport_mode]

    try:
        response = client.distance_matrix(
            locations=coordinates,
            profile=profile,
            metrics=["duration", "distance"],
            units="km",
        )

    except openrouteservice.exceptions.ApiError as error:
        raise RuntimeError(
            f"ORS Matrix API error: {error}"
        ) from error

    except Exception as error:
        raise RuntimeError(
            f"Could not calculate travel matrix: {error}"
        ) from error

    raw_durations = response.get("durations")
    raw_distances = response.get("distances")

    if raw_durations is None or raw_distances is None:
        raise RuntimeError(
            "ORS did not return both duration and distance matrices."
        )

    if (
        len(raw_durations) != len(ids)
        or len(raw_distances) != len(ids)
    ):
        raise RuntimeError("Unexpected matrix dimensions.")

    # Convert the API matrices into dictionaries indexed by IDs.
    for i, origin_id in enumerate(ids):
        if (
            len(raw_durations[i]) != len(ids)
            or len(raw_distances[i]) != len(ids)
        ):
            raise RuntimeError("Unexpected matrix dimensions.")

        for j, destination_id in enumerate(ids):

            duration_seconds = raw_durations[i][j]
            distance_km = raw_distances[i][j]

            # None means that ORS could not find a route.
            durations[origin_id][destination_id] = (
                math.ceil(duration_seconds / 60)
                if duration_seconds is not None
                else None
            )

            distances[origin_id][destination_id] = (
                round(distance_km, 2)
                if distance_km is not None
                else None
            )

    return TravelMatrix(
        transport_mode=transport_mode,
        durations_minutes=durations,
        distances_km=distances,
        missing_coordinate_ids=missing_coordinate_ids,
    )
