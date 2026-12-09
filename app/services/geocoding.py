
import logging
from functools import lru_cache

from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

geolocator = Nominatim(
    user_agent="travelmind_trip_planner",
    timeout=10,
)

geocode = RateLimiter(
    geolocator.geocode,
    min_delay_seconds=1.1,
    max_retries=1,
    swallow_exceptions=False,
)


@lru_cache(maxsize=256)
def geocode_attraction(
    name: str,
    location: str,
    destination: str,
):
    queries = [
        f"{name}, {destination}",
        f"{location}, {destination}"
    ]

    for query in queries:
        try:
            logger.info("Geocoding: %s", query)

            result = geocode(
                query,
                exactly_one=True,
            )

            if result is not None:
                coordinates = (
                    float(result.latitude),
                    float(result.longitude),
                )

                logger.info(
                    "Found coordinates for %s: %s",
                    name,
                    coordinates,
                )

                return coordinates

            logger.warning(
                "No location found for query: %s",
                query,
            )

        except Exception:
            logger.exception(
                "Geocoding failed for query: %s",
                query,
            )

    return None
