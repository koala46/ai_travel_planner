# Application

This directory contains the core implementation of TravelMind, an AI-powered multi-agent travel planning application.

The application combines LLM-based reasoning, deterministic planning algorithms, and external API integrations to generate personalized travel itineraries and support their subsequent optimization and modification.

## Directory Structure

```text
app/
├── agents/       # Specialized AI agents and orchestration
├── models/       # Structured data models and validation
├── services/     # External integrations and algorithmic services
└── README.md
```

## Application Components

| Component | Description |
|---|---|
| [Agents](agents/README.md) | User request processing, attraction recommendations, research, itinerary planning, and agent orchestration. |
| [Models](models/README.md) | Pydantic data models, structured communication, validation, and shared application state. |
| [Services](services/README.md) | Geocoding, routing, image retrieval, caching, itinerary optimization, and itinerary editing. |

## Application Workflow

The Coordinator manages communication between specialized agents and supporting services throughout the travel planning process.

```text
User Request
     │
     ▼
Coordinator Agent
     │
     ▼
Destination Agent
     │
     ▼
Research Agent
     │
     ▼
Planning Agent
     │
     ▼
Itinerary Optimization
     │
     ▼
Travel Itinerary
```

Once an itinerary has been generated, subsequent user requests can be processed through the Coordinator and itinerary editing services to modify the existing travel plan.

## Architectural Principles

- **Modularity** – Application components have clearly defined responsibilities and can be developed independently.
- **Hybrid AI architecture** – LLM-based reasoning is combined with deterministic scheduling and optimization algorithms.
- **Centralized orchestration** – The Coordinator manages agent execution and shared application state.
- **Structured communication** – Components exchange validated data through Pydantic models.
- **Separation of concerns** – Agent logic, data structures, external integrations, and algorithmic operations are maintained separately.
- **Extensibility** – The architecture supports the integration of additional agents and services.

## Documentation

For detailed implementation information, refer to the documentation within each directory:

- [Agents](agents/README.md)
- [Data models](models/README.md)
- [Services](services/README.md)

For a general project overview, technology stack, and development roadmap, see the [main project README](../../README.md).
