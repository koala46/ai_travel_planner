# Services

This directory contains reusable services that support the TravelMind multi-agent system by providing access to external APIs, geographic information, routing calculations, and attraction images.

The service layer separates external integrations and supporting operations from agent-specific reasoning and decision-making. This allows agents to focus on their primary responsibilities without directly managing API requests, response processing, or caching mechanisms.

## Design Principles

The service layer follows several architectural principles:

- **Separation of concerns** – External API integrations are separated from agent logic.
- **Reusability** – Services can be accessed by multiple agents and application components.
- **Modularity** – Individual service implementations can be modified or replaced independently.
- **Efficiency** – Caching reduces redundant API requests and improves application performance.
- **Reliability** – Fallback mechanisms and error handling improve resilience to incomplete external data.
- **Extensibility** – Additional external data providers can be integrated without significantly modifying agent implementations.

## Service Overview

| Service | Technology / Provider | Responsibility |
|---|---|---|
| Geocoding | OpenStreetMap / Nominatim | Geographic coordinate retrieval |
| Routing | OpenRouteService | Travel distance and duration estimation |
| Image retrieval | Openverse API | Attraction photography retrieval |
| Caching | Python / Streamlit | Reduction of redundant operations and API requests |

## 1. Geocoding Service

**Module:** `geocoding.py`

The Geocoding Service converts attraction names and textual location descriptions into geographic coordinates.

Although language models can provide approximate coordinates, their accuracy is not always sufficient for geographic visualization and routing. External geocoding provides a more reliable source of location data.

### Responsibilities

- Construct geographic search queries.
- Retrieve latitude and longitude coordinates.
- Resolve attraction names into geographic locations.
- Apply fallback search strategies when the initial query fails.
- Cache previously retrieved coordinates.
- Handle unsuccessful geocoding requests.

### Input

The service uses available attraction information, including:

- Attraction name.
- Attraction location.
- Destination context.

### Output

Geographic coordinates:

```python
latitude: float
longitude: float
```

If an attraction cannot be located, the service returns an unsuccessful result that can be handled by the calling component.

### Geocoding Workflow

```text
Attraction information
         │
         ▼
Construct search query
         │
         ▼
Check cache
         │
         ▼
External geocoding request
         │
         ▼
Location found?
    │          │
   Yes         No
    │          │
    │          ▼
    │    Simplify search query
    │          │
    │          ▼
    │    Retry geocoding
    │          │
    ▼          ▼
 Geographic coordinates
 or unsuccessful result
```

### Fallback Strategy

Detailed location queries may fail when attraction names or geographic information are duplicated, ambiguous, or formatted differently from the geocoding provider's records.

The service therefore attempts alternative, simplified queries when the initial search is unsuccessful.

For example:

```text
Initial query:
Lake Bled, Bled, Slovenia, Slovenia

Fallback query:
Lake Bled, Slovenia
```

Simplifying the search query improves the probability of identifying the correct geographic location.

### Application Integration

Geographic coordinates are used for:

- Interactive map visualization.
- Attraction location identification.
- Routing matrix generation.
- Geographic itinerary planning.
- Travel distance and duration estimation.

## 2. Routing Service

**Provider:** OpenRouteService (ORS)

The Routing Service calculates estimated travel distances and durations between attractions using geographic coordinates.

Unlike straight-line distance calculations, route-based estimates account for the transportation network and the selected travel mode.

This information is particularly important for the Planning Agent, which uses travel durations to construct realistic daily schedules.

### Responsibilities

- Prepare geographic coordinates for routing requests.
- Communicate with the OpenRouteService API.
- Retrieve travel distances and durations.
- Construct routing matrices.
- Support transportation profiles.
- Cache routing results.
- Handle routing request failures.

### Input

The routing service requires:

- Geographic coordinates of attractions.
- Selected transportation mode.
- Locations included in the routing request.

### Output

Routing information containing:

- Estimated travel duration.
- Estimated travel distance.
- Pairwise routing matrices.

Travel durations are converted into minutes and distances into kilometers for use by application components.

### Routing Matrix

The routing matrix represents estimated travel durations or distances between pairs of attractions.

For a collection of N attractions, the service constructs an N × N matrix.

An example travel duration matrix:

| Origin / Destination | Attraction A | Attraction B | Attraction C | Attraction D |
|---|---:|---:|---:|---:|
| Attraction A | 0 | 15 | 25 | 10 |
| Attraction B | 17 | 0 | 12 | 20 |
| Attraction C | 24 | 14 | 0 | 18 |
| Attraction D | 11 | 21 | 19 | 0 |

All values represent estimated travel durations in minutes.

The matrix is not necessarily symmetric because travel conditions and transportation networks may differ depending on the direction of travel.

### Matrix-Based Routing Approach

Instead of requesting a separate route for every possible pair of attractions during itinerary construction, the service retrieves routing information in advance.

```text
Attraction coordinates
          │
          ▼
Select routing profile
          │
          ▼
OpenRouteService Matrix API
          │
          ▼
Process API response
          │
          ▼
Distance and duration matrices
          │
          ▼
Cache routing results
          │
          ▼
Planning Agent
```

This approach provides several advantages:

- Reduces the number of external API requests.
- Allows efficient comparison of alternative activity sequences.
- Supports repeated scheduling calculations.
- Provides a foundation for itinerary optimization.
- Separates geographic calculations from scheduling logic.

### Transportation Modes

OpenRouteService provides routing profiles for different transportation modes, including:

| Transportation mode | ORS profile |
|---|---|
| Walking | `foot-walking` |
| Cycling | `cycling-regular` |
| Driving | `driving-car` |

Public transportation requires a separate routing provider and is not natively supported by the OpenRouteService Matrix API.

### Application Integration

The Planning Agent uses routing information to:

- Estimate travel time between consecutive attractions.
- Construct daily activity schedules.
- Calculate total daily travel durations.
- Evaluate alternative attraction sequences.
- Represent transportation between activities using `TravelLeg` models.

The routing service provides geographic travel estimates but does not determine which attractions should be visited or how activities should be distributed between travel days. These decisions belong to the Planning Agent.

## 3. Itinerary Optimization Service

The Itinerary Optimization Service improves the quality and efficiency of generated travel itineraries through deterministic algorithms.

While the Planning Agent is responsible for constructing the initial itinerary, the optimization service evaluates and improves the arrangement of attractions within the available travel time.

The service operates on structured itinerary data and routing information rather than relying exclusively on LLM-generated decisions.

### Responsibilities

- Evaluate the initial itinerary.
- Improve attraction ordering.
- Reduce unnecessary travel between attractions.
- Identify opportunities to improve daily schedules.
- Consider attractions that were not included in the initial itinerary.
- Evaluate alternative activity arrangements.
- Preserve relevant scheduling constraints.
- Recalculate activity times following itinerary modifications.

### Input

| Input | Purpose |
|---|---|
| Planned itinerary | Initial schedule to be optimized |
| Attraction recommendations | Available attraction candidates |
| Attraction research | Additional attraction information |
| Routing matrix | Travel durations and distances |
| Trip requirements | User preferences and scheduling constraints |

### Output

An updated structured itinerary containing revised daily schedules, activity ordering, and travel information.

### Optimization Objectives

The optimization process aims to improve several aspects of the itinerary:

- **Travel efficiency** – Reduce unnecessary movement between attractions.
- **Time utilization** – Make better use of available sightseeing time.
- **Attraction coverage** – Include suitable attractions when sufficient time is available.
- **Schedule feasibility** – Maintain valid activity durations and travel times.
- **Personalization** – Preserve user preferences and requested trip intensity.

These objectives may compete with each other. For example, including an additional attraction may increase the total travel duration while improving the overall sightseeing experience.

### Optimization Workflow

```text
Initial itinerary
        │
        ▼
Evaluate current schedule
        │
        ▼
Identify optimization opportunities
        │
        ▼
Generate alternative arrangements
        │
        ▼
Recalculate travel and activity times
        │
        ▼
Verify scheduling constraints
        │
        ▼
Optimized itinerary
```

### Routing Matrix Integration

The optimization service uses previously calculated routing matrices to evaluate alternative attraction sequences.

For an ordered sequence of attractions, the total travel duration is calculated as the sum of travel durations between consecutive locations.

The routing matrix allows the optimizer to compare alternative sequences without repeatedly requesting routing information from external APIs.

### Scheduling Constraints

Optimization must preserve the consistency of the itinerary.

Relevant constraints include:

- Available daily planning time.
- Estimated attraction visit durations.
- Travel durations between locations.
- Activity ordering.
- Non-overlapping activities.
- Trip duration.
- User preferences.
- Requested trip intensity.

The optimizer should also distinguish between optional recommendations and attractions explicitly requested by the user, preventing important user-selected activities from being removed solely to improve travel efficiency.

### Relationship with the Planning Agent

The Planning Agent and the optimization service have complementary responsibilities.

| Planning Agent | Optimization Service |
|---|---|
| Constructs the initial itinerary | Improves an existing itinerary |
| Selects and organizes activities | Evaluates alternative arrangements |
| Creates daily schedules | Refines activity ordering |
| Applies initial planning constraints | Verifies constraints after modifications |
| Produces a feasible schedule | Improves schedule efficiency |

Separating optimization from initial itinerary generation allows the optimization logic to be reused when the user modifies an existing travel plan.

## 4. Itinerary Editing Service

The Itinerary Editing Service provides functionality for modifying an existing travel itinerary without requiring the entire travel planning pipeline to be executed again.

It supports the conversational nature of TravelMind by allowing itinerary modifications after the initial travel plan has been generated.

The service operates directly on structured itinerary data and performs deterministic modifications based on instructions received from the Coordinator.

### Responsibilities

- Modify existing itinerary activities.
- Update the selection of attractions.
- Adjust affected daily schedules.
- Recalculate activity start and end times.
- Update travel information between consecutive attractions.
- Preserve unaffected parts of the itinerary where possible.
- Maintain consistency between the itinerary and available attraction data.

### Input

| Input | Purpose |
|---|---|
| Current itinerary | Existing travel plan |
| Requested modification | Operation to perform |
| Attraction information | Data required for modified activities |
| Routing information | Travel durations and distances |
| Trip requirements | Constraints that must remain satisfied |

### Output

An updated itinerary reflecting the requested modification.

### Itinerary Modification Operations

The editing service is designed around operations such as:

- Adding an attraction to an existing itinerary.
- Removing an attraction.
- Replacing an attraction with another recommendation.
- Changing the position of an activity.
- Adjusting the distribution of attractions between travel days.

Individual operations may require additional scheduling, routing, or research information.

### Editing Workflow

```text
User modification request
          │
          ▼
Coordinator Agent
          │
          ▼
Identify requested modification
          │
          ▼
Itinerary Editing Service
          │
          ▼
Modify itinerary structure
          │
          ▼
Recalculate affected schedule
          │
          ▼
Optimization and validation
          │
          ▼
Updated itinerary
```

### Partial Itinerary Modification

Regenerating an entire itinerary after every user request can introduce unnecessary changes, increase API usage, and remove activities that the user previously accepted.

The editing service provides a foundation for localized modifications by operating on an existing itinerary.

For example, when a user requests an additional attraction, the application can evaluate the affected daily schedule rather than repeating destination discovery and research for every existing attraction.

### Schedule Recalculation

Changing one activity may affect all subsequent activities within the same day.

After an itinerary modification, the scheduling logic must account for:

- The duration of newly added or modified activities.
- Changes in travel durations.
- Updated start and end times.
- Available daily planning time.
- Potential scheduling conflicts.

The editing service works together with the scheduling and optimization logic to maintain itinerary consistency.

### Explicitly Requested Attractions

Attractions explicitly requested by the user should be treated differently from automatically generated recommendations.

Protecting these attractions during subsequent modifications and optimization helps preserve user intent.

When a requested attraction cannot be accommodated within the existing schedule, the system should identify the conflict rather than silently removing the attraction.

## 5. Image Retrieval Service

**Provider:** Openverse API

The Image Retrieval Service searches for photographs associated with recommended attractions and destinations.

The retrieved images are displayed in the user interface to provide additional visual context and improve the destination exploration experience.

### Responsibilities

- Generate attraction-specific image search queries.
- Retrieve candidate images from external sources.
- Process image search results.
- Select suitable images from available candidates.
- Cache image search results.
- Handle unsuccessful API requests.

### Input

Image search queries are constructed using available attraction information, such as:

- Attraction name.
- Destination.
- Location.
- Relevant descriptive keywords.

Example:

```text
Lake Bled Slovenia landscape
```

```text
Ljubljana Castle Slovenia exterior
```

### Output

Image information retrieved from the external provider, including available image URLs and associated metadata.

The retrieved image URLs can be used by the Streamlit interface to display attraction photographs.

### Image Retrieval Workflow

```text
Attraction information
          │
          ▼
Construct image search query
          │
          ▼
Check cache
          │
          ▼
Openverse API request
          │
          ▼
Candidate image results
          │
          ▼
Image filtering and selection
          │
          ▼
Selected image information
          │
          ▼
Streamlit interface
```


### Image Licensing

Openverse provides access to openly licensed and public-domain media.

Individual images may have different licensing and attribution requirements. Image metadata should therefore be preserved where available to support appropriate attribution in the application.

### Known Limitations

External image retrieval is subject to provider availability and API restrictions.

Potential issues include:

- Irrelevant image search results.
- Incorrect attraction identification.
- Unavailable image URLs.
- Low-quality photographs.
- API rate limits.
- Gateway timeouts.
- Incomplete image metadata.

The application should remain functional even when attraction photographs cannot be retrieved.

## 4. Caching Mechanisms

External API requests introduce additional latency and may be subject to usage limits.

TravelMind uses caching mechanisms to reduce repeated requests for information that does not need to be retrieved every time the application runs.

### Cached Operations

| Operation | Cached information |
|---|---|
| Geocoding | Attraction coordinates |
| Routing | Travel distance and duration matrices |
| Image retrieval | Image search results |

### General Caching Workflow

```text
Service request
       │
       ▼
Check cache
       │
       ▼
Cached result available?
    │              │
   Yes             No
    │              │
    │              ▼
    │        External API request
    │              │
    │              ▼
    │        Store successful result
    │              │
    ▼              ▼
       Return result
```

### Benefits

- Reduced external API usage.
- Faster application response times.
- Reduced redundant calculations.
- Improved performance during Streamlit reruns.
- Reduced exposure to API rate limits.
- More efficient repeated itinerary generation.

Cache keys should include the relevant request parameters to prevent incorrect reuse of results.

For example, routing results depend not only on attraction coordinates but also on the selected transportation mode.

## Error Handling and Logging

External services may fail due to network issues, invalid requests, unavailable data, or provider-side restrictions.

The service layer includes logging and fallback mechanisms to support debugging and application reliability.

Typical logged operations include:

- External API requests.
- Geocoding attempts.
- Successful location retrieval.
- Failed location searches.
- Routing request failures.
- Image retrieval failures.

Example geocoding logs:

```text
INFO:app.services.geocoding:
Geocoding: Lake Bled, Bled, Slovenia, Slovenia

WARNING:app.services.geocoding:
No location found for query

INFO:app.services.geocoding:
Geocoding: Lake Bled, Slovenia

INFO:app.services.geocoding:
Found coordinates for Lake Bled
```

The service layer must distinguish between successful results and unavailable information so that calling components can respond appropriately.


## External Dependencies

| Provider | Purpose | Documentation |
|---|---|---|
| OpenStreetMap | Geographic data | [Documentation](https://www.openstreetmap.org/) |
| Nominatim | Geocoding | [Documentation](https://nominatim.org/release-docs/latest/api/Overview/) |
| OpenRouteService | Routing and matrix calculations | [Documentation](https://openrouteservice.org/) |
| Openverse | Openly licensed image retrieval | [Documentation](https://docs.openverse.org/) |

API credentials should be managed through environment variables or application configuration rather than hardcoded into service implementations.

## Future Development

### Geocoding Improvements

- Improved handling of ambiguous attraction names.
- Geographic validation of retrieved coordinates.
- Detection of duplicate attraction locations.
- Integration of alternative geocoding providers.
- Improved geographic search boundaries.

### Routing Improvements

- Integration of public transportation routing.
- Time-dependent travel duration estimation.
- Multi-modal transportation support.
- Route geometry retrieval for map visualization.
- Improved handling of unreachable destinations.
- More advanced routing matrix caching.
- Accommodation-aware routing.

### Image Retrieval Improvements

- Openverse API authentication and rate-limit management.
- Improved image relevance ranking.
- More advanced filtering of interior and low-quality photographs.
- Semantic image ranking using multimodal models.
- Automatic image attribution.
- Integration of alternative image providers.
- Retry mechanisms with exponential backoff.

### Transportation Search Service

A planned service responsible for retrieving transportation options between the user's starting location and destination.

Potential functionality:

- Flight search.
- Train and bus connection search.
- Long-distance driving route estimation.
- Transportation price retrieval.
- Arrival and departure time retrieval.
- Comparison of transportation alternatives.

### Accommodation Search Service

A planned service responsible for retrieving accommodation options.

Potential functionality:

- Hotel and accommodation search.
- Price and availability retrieval.
- Accommodation location retrieval.
- Hotel rating and amenity information.
- Geographic comparison with planned attractions.

### Attraction Information Service

Potential functionality:

- Structured opening-hours retrieval.
- Ticket price retrieval.
- Seasonal availability information.
- Reservation requirement detection.
- Temporary closure verification.
- Integration of official attraction information sources.

### Infrastructure Improvements

- Persistent caching using SQLite or Redis.
- Centralized API configuration.
- Standardized service interfaces.
- Asynchronous API requests.
- Parallel retrieval of independent data.
- Centralized rate-limit management.
- API usage and cost monitoring.
- Automated service testing using mocked API responses.

## Related Documentation

- [Project overview](../../../README.md)
- [Application architecture](../README.md)
- [Agents](../agents/README.md)
- [Data models](../models/README.md)
