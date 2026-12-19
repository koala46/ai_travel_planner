# Agents

This directory contains the specialized agents responsible for processing user requests, discovering attractions, researching destinations, and generating personalized travel itineraries.

TravelMind follows a hybrid multi-agent architecture that combines Large Language Models (LLMs) with deterministic Python algorithms. Each agent is responsible for a specific stage of the travel planning process and communicates with other application components through structured Pydantic models.

## Directory Structure

```text
agents/
├── __init__.py
├── coordinator.py
├── destination.py
├── research.py
├── planning.py
└── README.md
```

## Design Principles

The agent architecture is based on the following principles:

- **Separation of responsibilities** – Each agent handles a specific part of the travel planning process.
- **Centralized orchestration** – The Coordinator Agent manages the execution workflow and shared application state.
- **Structured communication** – Agents exchange information through validated Pydantic models rather than unstructured text.
- **Modularity** – Individual agents can be developed, tested, and improved independently.
- **Hybrid reasoning** – LLMs handle semantic reasoning and information extraction, while deterministic algorithms handle numerical calculations and scheduling.
- **External information grounding** – Web search and external services supplement the internal knowledge of language models.
- **Extensibility** – Additional agents can be integrated without redesigning the entire application.

## Agent Overview

| Agent | Module | Responsibility |
|---|---|---|
| Coordinator Agent | `coordinator.py` | User request processing, state management, and orchestration |
| Destination Agent | `destination.py` | Attraction discovery and personalized recommendations |
| Research Agent | `research.py` | Attraction research and information enrichment |
| Planning Agent | `planning.py` | Itinerary generation and deterministic scheduling |

## 1. Coordinator Agent

**Module:** `coordinator.py`

The Coordinator Agent serves as the central entry point of the multi-agent system. It connects the conversational user interface with specialized agents and manages the overall travel planning workflow.

### Responsibilities

- Interpret natural-language user messages.
- Extract structured travel requirements.
- Identify relevant travel preferences and constraints.
- Validate extracted information.
- Maintain conversation and trip state.
- Invoke specialized agents.
- Collect and integrate agent outputs.
- Provide results to the user interface.

### Input

Natural-language user requests and the current conversation state.

Example:

> I would like to spend five days in Rome in July. I am interested in architecture, history, and local food. I prefer a medium-intensity trip.

### Output

A structured `TripRequest` containing relevant travel parameters, such as:

- Destination.
- Travel dates or preferred travel period.
- Trip duration.
- Budget and currency.
- Interests.
- Travel preferences.
- Transportation preferences.
- Additional constraints.
- Trip intensity.

The Coordinator also collects the results returned by specialized agents and stores them in the shared application state.

### State Management

The Coordinator acts as the central manager of the shared trip state.

Individual agents receive the information required to perform their tasks and return structured results. They are not responsible for directly modifying the entire application state.

This approach:

- Reduces dependencies between agents.
- Prevents unintended modifications of other agents' results.
- Simplifies debugging.
- Supports independent agent testing.
- Provides a foundation for selective agent execution and itinerary modification.

## 2. Destination Agent

**Module:** `destination.py`

The Destination Agent discovers attractions and generates personalized recommendations based on the user's travel requirements.

It combines web-based information retrieval with LLM-based reasoning to identify relevant places and evaluate their suitability.

### Responsibilities

- Search for attractions within the requested destination.
- Identify popular landmarks and less obvious points of interest.
- Evaluate attractions against user preferences.
- Determine an appropriate number of recommendations.
- Generate structured attraction descriptions.
- Estimate visit durations and attraction costs.
- Supplement insufficient search results using internal LLM knowledge.

### Input

`TripRequest`

The most relevant input fields include:

- Destination.
- Trip duration.
- Interests.
- Preferences.
- Constraints.
- Trip intensity.

### Output

`DestinationRecommendations`

The output contains a destination overview and a collection of `AttractionRecommendation` objects.

Each attraction recommendation includes information such as:

- Attraction name.
- Location.
- Geographic coordinates, when available.
- Attraction category.
- Short description.
- Reason for recommendation.
- Estimated visit duration.
- Estimated cost.

### Recommendation Pipeline

```text
TripRequest
     │
     ▼
Determine candidate count
     │
     ▼
Web-based attraction search
     │
     ▼
Candidate attractions
     │
     ▼
LLM-based evaluation and selection
     │
     ▼
Recommendation validation
     │
     ▼
Internal knowledge fallback
(if insufficient recommendations)
     │
     ▼
DestinationRecommendations
```

### Adaptive Candidate Selection

The number of attraction candidates depends on the requested trip duration.

Longer trips require a larger candidate pool to provide sufficient flexibility during itinerary generation.

The recommendation process does not require every attraction to match the user's interests exactly. Instead, it considers:

- Direct matches with user interests.
- Partial matches.
- Important destination landmarks.
- General tourist relevance.
- Compatibility with travel preferences.

This prevents overly restrictive filtering from producing an insufficient number of recommendations.

### Fallback Mechanism

When web search does not provide enough suitable attractions, the agent can supplement the results using the language model's internal knowledge.

This improves recommendation coverage when external search results are incomplete.

Recommendations generated through this fallback may require additional verification during the research stage.

## 3. Research Agent

**Module:** `research.py`

The Research Agent enriches attraction recommendations with additional information required for itinerary generation and presentation in the user interface.

While the Destination Agent focuses on identifying suitable attractions, the Research Agent focuses on gathering more detailed information about them.

### Responsibilities

- Retrieve additional attraction information.
- Generate extended attraction descriptions.
- Enrich recommendations with planning-related information.
- Support geographic identification of attractions.
- Prepare structured research results for the Planning Agent.

### Input

Attraction recommendations generated by the Destination Agent, together with relevant destination context.

### Output

Structured attraction research data represented by `AttractionResearch` models.

The research results complement the initial attraction recommendations and provide additional context for itinerary generation.

### Research Pipeline

```text
Attraction recommendations
          │
          ▼
External information retrieval
          │
          ▼
Information extraction
          │
          ▼
Detailed description generation
          │
          ▼
Structured research results
```

### Attraction Descriptions

The Research Agent generates extended attraction descriptions independently of the shorter descriptions returned by the Destination Agent.

These descriptions are intended to provide useful information about:

- Historical and cultural significance.
- Main attraction features.
- Visitor experience.
- Relevant destination context.
- Reasons to visit.

Separating recommendation generation from detailed research allows the Destination Agent to focus on selecting suitable attractions without producing unnecessarily large outputs.

### Integration with External Services

Research results are complemented by supporting application services, including geocoding and caching.

Geographic coordinates obtained through external geocoding services provide a more reliable basis for routing and itinerary generation than coordinates generated exclusively by an LLM.

## 4. Planning Agent

**Module:** `planning.py`

The Planning Agent transforms attraction recommendations and research results into a structured day-by-day travel itinerary.

It uses a hybrid planning approach that combines LLM-based reasoning with deterministic scheduling algorithms.

The objective is to generate itineraries that are not only relevant to the user's interests but also geographically and temporally feasible.

### Responsibilities

- Organize attractions into individual travel days.
- Determine activity ordering.
- Account for estimated visit durations.
- Incorporate travel times between attractions.
- Assign activity start and end times.
- Include meals and breaks.
- Respect the requested trip intensity.
- Prevent overlapping scheduled activities.
- Calculate daily visit and travel time totals.
- Track attractions that cannot be accommodated within the available schedule.

### Input

The Planning Agent uses information from several application components:

| Input | Purpose |
|---|---|
| `TripRequest` | Trip duration, dates, preferences, and constraints |
| `DestinationRecommendations` | Candidate attractions |
| Attraction research results | Additional attraction information |
| Geographic coordinates | Spatial representation of attractions |
| Routing matrix | Estimated travel durations and distances |

### Output

A structured itinerary composed of daily schedules and individual planned activities.

The planning-related data models include:

- `PlannedDay`
- `PlannedActivity`
- `TravelLeg`

Each planned activity contains scheduling information, while travel legs describe transportation between consecutive locations.

### Planning Pipeline

```text
TripRequest
Attraction recommendations
Attraction research
Geographic coordinates
          │
          ▼
Routing matrix
          │
          ▼
Initial planning proposal
          │
          ▼
Attraction grouping and ordering
          │
          ▼
Deterministic scheduling
          │
          ▼
Schedule validation
          │
          ▼
Structured daily itinerary
```

### Hybrid Planning Approach

LLMs are useful for qualitative planning decisions but are not always reliable when performing numerical calculations or satisfying multiple scheduling constraints.

The Planning Agent therefore separates qualitative planning from deterministic schedule construction.

| LLM-based planning | Deterministic planning |
|---|---|
| Attraction relevance assessment | Time arithmetic |
| Qualitative activity selection | Start and end time assignment |
| Initial itinerary proposals | Travel duration calculation |
| Thematic day organization | Activity overlap prevention |
| Day title generation | Daily time totals |

This separation improves itinerary consistency and reduces the risk of numerical errors.

### Routing Matrix

Travel durations and distances between attractions are obtained through the routing service.

For a collection of attractions, the routing matrix represents estimated travel costs between individual locations.

Conceptually:

```text
             A       B       C       D
         ┌─────────────────────────────┐
    A    │   0      15      25      10 │
    B    │  15       0      12      20 │
    C    │  25      12       0      18 │
    D    │  10      20      18       0 │
         └─────────────────────────────┘
```

The example matrix represents travel durations in minutes.

The matrix allows the planning algorithm to evaluate travel between different attractions without making a separate routing request for every scheduling decision.

Routing results can be cached to reduce redundant API calls.

### Deterministic Scheduling

The scheduling algorithm constructs daily itineraries using estimated visit durations and travel times.

For consecutive activities, the start time of the next activity must account for the end time of the previous activity and the required travel duration.

```text
Next activity start =
    Previous activity end + Travel duration
```

The end time is then calculated using the estimated visit duration.

```text
Activity end =
    Activity start + Visit duration
```

This ensures that activity times are calculated consistently rather than generated independently by the language model.

### Trip Intensity

The Planning Agent supports three trip intensity levels:

| Intensity | Planning characteristics |
|---|---|
| `leisure` | Fewer attractions, longer breaks, and a relaxed schedule |
| `medium` | Balanced sightseeing and free time |
| `high` | More intensive sightseeing and greater use of available time |

Trip intensity influences the number of attractions and the density of activities included in daily schedules.

The default intensity is `medium`.

### Activity Types

Daily itineraries support different types of activities:

| Activity type | Description |
|---|---|
| `attraction` | Visiting a recommended attraction |
| `meal` | Scheduled meal |
| `break` | Rest period |
| `free_time` | Unallocated time for independent activities |

Travel between locations is represented separately using `TravelLeg` objects.

### Schedule Validation

Deterministic scheduling provides a foundation for verifying:

- Consistency of activity start and end times.
- Correct calculation of activity durations.
- Absence of overlapping activities.
- Inclusion of travel time between relevant locations.
- Consistency of daily visit and travel time totals.
- Compatibility with available daily planning time.

Attractions that cannot be included within the available schedule can be considered during subsequent optimization.

## Agent Communication

Agents communicate through structured data models defined in the `models` directory.

```text
                     Coordinator
                          │
                          ▼
                     TripRequest
                          │
                          ▼
                   Destination Agent
                          │
                          ▼
              DestinationRecommendations
                          │
                          ▼
                     Research Agent
                          │
                          ▼
                  Attraction Research
                          │
                          ▼
                     Planning Agent
                          │
                          ▼
                  Structured Itinerary
```

The Coordinator manages the transfer of data between agents and collects their outputs.

Agents do not need direct knowledge of the internal implementation of other agents. Their interfaces are defined by input requirements and structured output models.

This reduces coupling between components and allows individual implementations to evolve independently.

## Agent and Service Separation

Agents are responsible for reasoning, decision-making, and task-specific application logic.

External API integrations and reusable supporting operations are implemented in the `services` directory.

| Agents | Services |
|---|---|
| Interpret user requirements | Communicate with external APIs |
| Select relevant attractions | Retrieve geographic coordinates |
| Evaluate information | Calculate routing matrices |
| Generate research results | Retrieve attraction images |
| Construct itineraries | Cache external results |

This separation prevents agent modules from becoming tightly coupled to specific external providers.

For more information, see the [Services documentation](../services/README.md).


## Related Documentation

- [Project overview](../../../README.md)
- [Application architecture](../README.md)
- [Data models](../models/README.md)
- [External services](../services/README.md)
