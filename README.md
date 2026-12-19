# TravelMind AI – Multi-Agent Travel Planner

TravelMind is an AI-powered travel planning application that combines multi-agent systems, web-based information retrieval, geographic data, and deterministic scheduling algorithms to generate personalized travel itineraries.

The application allows users to describe their travel plans in natural language, discover attractions tailored to their interests, explore destinations on an interactive map, and generate structured daily travel plans.

The project explores a hybrid approach to AI agent orchestration, combining the flexibility of Large Language Models (LLMs) with traditional algorithms to improve the reliability and practicality of generated travel plans.

Folder images contains screenshots from the application's interface.

## Key Features

- **Multi-agent architecture** – Specialized agents responsible for understanding user requests, recommending attractions, conducting research, and planning itineraries.
- **Conversational interface** – Natural-language interaction with the application through a Streamlit chat interface.
- **Personalized recommendations** – Attraction discovery based on destination, travel duration, interests, and individual preferences.
- **Web-based research** – Retrieval of external information to support attraction recommendations and detailed descriptions.
- **Geocoding** – Geographic coordinate retrieval for recommended attractions.
- **Routing and distance estimation** – Calculation of travel distances and durations between attractions using external routing services.
- **Deterministic itinerary scheduling** – Generation of structured daily schedules using algorithmic planning rather than relying exclusively on LLM-generated schedules.
- **Adjustable trip intensity** – Support for leisure, medium, and high-intensity travel preferences.
- **Interactive map** – Geographic visualization of attractions and travel itineraries.
- **Attraction photography** – Retrieval of destination and attraction images from external image sources.
- **Structured data validation** – Consistent communication between application components using Pydantic models.
- **Caching mechanisms** – Reduction of redundant external API requests.

## Multi-Agent Architecture

TravelMind follows a modular architecture in which each agent has a clearly defined responsibility.

### Coordinator Agent

Acts as the central orchestration component of the application.

- Interprets natural-language user requests.
- Extracts and validates travel parameters.
- Manages conversation and trip state.
- Coordinates communication between specialized agents.
- Determines which application components are required to process a request.

### Destination Agent

Responsible for discovering and recommending attractions.

- Searches the web for relevant attractions.
- Evaluates attractions against user interests and preferences.
- Selects recommendations appropriate for the trip duration.
- Supplements search results with LLM knowledge when insufficient recommendations are available.
- Returns structured attraction recommendations.

### Research Agent

Enriches attraction recommendations with additional information required for travel planning.

- Retrieves detailed attraction information.
- Generates extended attraction descriptions.
- Supports the preparation of geographic and planning-related data.
- Provides structured research results for downstream components.

### Planning Agent

Transforms attraction recommendations and research results into structured travel schedules.

Unlike a purely LLM-based itinerary generator, the Planning Agent uses a hybrid approach combining AI-generated planning proposals with deterministic Python algorithms.

Its responsibilities include:

- Organizing attractions into individual travel days.
- Assigning activity start and end times.
- Incorporating estimated visit durations.
- Accounting for travel times between attractions.
- Including meals and breaks.
- Respecting the preferred trip intensity.
- Preventing overlapping activities and duplicate visits.
- Calculating daily visit and travel time totals.
- Identifying attractions that cannot be accommodated within the generated schedule.

## Hybrid AI and Algorithmic Planning

One of the main architectural principles of TravelMind is the separation of tasks requiring semantic reasoning from tasks requiring mathematical precision.

Large Language Models are used for:

- Natural-language understanding.
- User preference interpretation.
- Attraction discovery and recommendation.
- Information extraction and summarization.
- Qualitative travel planning decisions.

Deterministic algorithms are used for:

- Data validation.
- Geographic processing.
- Travel distance and duration calculations.
- Activity scheduling.
- Time constraint verification.
- Itinerary consistency checks.

This approach reduces dependence on LLM-generated numerical calculations and improves the consistency, reliability, and extensibility of the application.

## Application Workflow

The following diagram illustrates the target workflow of the implemented application components.

```text
                    User
                      │
                      ▼
              Streamlit Interface
                      │
                      ▼
              Coordinator Agent
                      │
                      ▼
                 Trip Request
                      │
                      ▼
              Destination Agent
                      │
                      ▼
          Attraction Recommendations
                      │
                      ▼
               Research Agent
                      │
                      ▼
             Enriched Attractions
                      │
                      ▼
         Geocoding & Routing Services
                      │
                      ▼
                Routing Matrix
                      │
                      ▼
               Planning Agent
                      │
                      ▼
           Deterministic Scheduling
                      │
                      ▼
             Structured Itinerary
                      │
                      ▼
         ┌────────────┴────────────┐
         ▼                         ▼
    Daily Schedule           Interactive Map
```

## User Interface

The application provides a Streamlit-based interface that combines conversational interaction with geographic visualization.

The interface supports:

- Natural-language travel requests.
- Travel parameter extraction.
- Attraction recommendations and descriptions.
- Attraction photographs.
- Expandable itinerary sections.
- Interactive geographic markers.
- Map-based exploration of recommended locations.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core application logic and algorithms |
| OpenAI API | LLM-powered agents and natural-language processing |
| Pydantic | Structured data models and validation |
| Streamlit | Interactive user interface |
| Folium | Interactive geographic visualization |
| OpenRouteService | Routing, travel distances, and duration estimation |
| OpenStreetMap | Geographic data and geocoding |
| Openverse API | Attraction image retrieval |
| Web Search | External information retrieval |
| Caching | Optimization of external API requests |

## Project Structure

The application is organized into modular components, separating agent logic, data models, external services, and user interaction.

```text
backend/
└── app/
    ├── agents/
    ├── models/
    ├── services/
    └── README.md
```

Detailed technical documentation is available in the corresponding directories:

| Directory | Description |
|---|---|
| [app](backend/app/README.md) | Application architecture, execution flow, and component integration |
| [agents](backend/app/agents/README.md) | Agent responsibilities, inputs, outputs, and orchestration |
| [models](backend/app/models/README.md) | Pydantic models, shared state, and data validation |
| [services](backend/app/services/README.md) | External API integrations, geocoding, routing, image retrieval, and supporting utilities |

## Future Development

TravelMind is under active development. Planned enhancements focus on improving itinerary quality, expanding travel planning capabilities, and increasing system reliability.

### Advanced Itinerary Optimization

- Optimization of attraction ordering.
- Improved geographic clustering of attractions.
- Redistribution of activities between travel days.
- Minimization of unnecessary travel.
- More comprehensive handling of opening hours and access restrictions.
- Improved handling of attractions that cannot be accommodated in the initial schedule.

### Conversational Itinerary Modification

- Adding and removing attractions through natural-language requests.
- Rescheduling individual activities.
- Recalculating affected travel days without regenerating the entire itinerary.
- Protecting explicitly requested attractions during optimization.
- Intelligent insertion and replacement of activities.

### Transportation Planning

- Planning journeys from the user's starting location to the destination.
- Searching for available flight, train, bus, and car travel options.
- Comparing transportation costs and travel durations.
- Incorporating arrival and departure times into itineraries.

### Accommodation Planning

- Searching for hotels and other accommodation options.
- Evaluating accommodation based on price, location, and user preferences.
- Selecting accommodation with convenient access to planned attractions.
- Incorporating accommodation locations into daily routing calculations.

### Budget Agent

- Estimating total trip costs.
- Combining transportation, accommodation, attraction, and meal expenses.
- Comparing travel alternatives.
- Optimizing travel plans according to budget constraints.

### Critic Agent

- Evaluating generated travel plans.
- Identifying scheduling conflicts and impractical recommendations.
- Verifying consistency with user preferences.
- Suggesting improvements before presenting the final itinerary.

### Information Retrieval and Reliability

- Improved attraction image relevance and ranking.
- More robust external API error handling and rate-limit management.
- Integration of additional travel data providers.
- Retrieval-Augmented Generation (RAG) using dedicated travel knowledge sources.
- Improved source tracking and information verification.

### Application Development

- Persistent storage of trips and user preferences.
- Enhanced conversation memory.
- Improved interactive map functionality.
- Parallel execution of independent agent tasks.
- Automated testing and agent performance evaluation.
- Monitoring of API usage, execution time, and operational costs.
- Application deployment.

## Project Objectives

TravelMind is a portfolio project designed to explore the practical application of:

- Large Language Models and AI agents.
- Multi-agent system architecture.
- Hybrid AI and deterministic algorithm design.
- Agent orchestration and shared state management.
- External API integration.
- Information retrieval and structured data extraction.
- Geographic data processing.
- Scheduling and optimization algorithms.
- Interactive application development.

The long-term objective is to develop an intelligent travel planning system capable of managing the entire travel planning process, from destination discovery and transportation selection to accommodation, budgeting, and personalized itinerary generation.
