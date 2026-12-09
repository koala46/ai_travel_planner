# TravelBot AI – Intelligent Multi-Agent Trip Planner

TravelBot is an AI-powered travel planning application designed to simplify the process of discovering destinations and organizing trips. It uses a multi-agent architecture to interpret user preferences, recommend attractions, research destinations, and generate personalized day-by-day itineraries.

The project combines Large Language Models (LLMs), structured data validation, and an interactive map to create a flexible and user-friendly travel planning experience.

## Features

### 1. Multi-Agent Architecture

The application uses specialized AI agents coordinated by a central Coordinator:

- **Coordinator Agent** – Processes natural-language user requests, extracts relevant travel parameters, validates input, and manages communication between agents.
- **Destination Agent** – Recommends attractions based on the selected destination, travel preferences, and user interests. It combines web-based research with the model's internal knowledge to provide recommendations.
- **Itinerary Agent** – Organizes selected attractions into a structured, day-by-day travel itinerary.

Agents communicate through structured Pydantic models, ensuring consistent data exchange and validation.

### 2. Natural Language Processing

Users can describe their travel plans in natural language rather than filling out predefined forms.

The application extracts relevant information, including:
- Destination and travel dates or preferred travel period.
- Trip duration.
- Budget and currency.
- Interests and travel preferences.
- Additional constraints and transportation preferences.

The extracted information is validated before being passed to the specialized agents.

### 3. Destination Recommendations

The Destination Agent identifies and recommends attractions based on the user's interests and preferences.

Each recommendation includes:
- Attraction name and location.
- Geographic coordinates.
- Category.
- Description and reason for recommendation.
- Estimated visiting time and cost.

The recommendation process combines external search results with the LLM's internal knowledge to provide a broader selection of attractions.

### 4. Personalized Itinerary Generation

The Itinerary Agent creates a structured travel plan based on the recommended attractions and trip duration.

The generated itinerary:
- Organizes activities into individual travel days.
- Includes descriptions and estimated visiting times.
- Takes user preferences into account.
- Uses structured output validation to ensure consistency with the requested trip duration.

### 5. Interactive Map

The application includes an interactive map displaying recommended attractions and itinerary locations.

Users can:
- Explore recommended attractions geographically.
- View attraction markers on the map.
- Select itinerary activities to explore their locations.
- Access additional information about individual attractions.

Geographic coordinates are used to position attractions on the map, with geocoding fallback mechanisms for locations without predefined coordinates.

### 6. User Interface

The application uses Streamlit to provide a conversational interface.

The interface includes:
- A chat-based interaction with the travel planning agents.
- A trip overview presenting the main travel information.
- Attraction recommendations.
- An expandable day-by-day itinerary.
- An interactive map integrated into the planning experience.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| Large Language Models (LLMs) | Natural language understanding, research, and itinerary generation |
| Pydantic | Structured data models and validation |
| Streamlit | User interface |
| Interactive mapping and geocoding tools | Geographic visualization of attractions |
| Web search | External destination and attraction research |

## Project Architecture

The application follows a modular, multi-agent architecture. Each agent has a clearly defined responsibility and communicates through structured data models.

The Coordinator manages the overall workflow, while specialized agents handle individual tasks.

```text
                    USER
                      |
                      v
              COORDINATOR AGENT
                      |
          +-----------+-----------+
          |                       |
          v                       v
     DESTINATION              ITINERARY
       AGENT                    AGENT
          |                       |
          v                       v
     Attraction                 Daily
   Recommendations            Itinerary
          |                       |
          +-----------+-----------+
                      |
                      v
               TRAVEL PLAN
                      |
          +-----------+-----------+
          |                       |
          v                       v
      STREAMLIT UI          INTERACTIVE MAP
```

## Future Development / Possible Enhancements

The project is under active development. Potential improvements include:

- **Research Agent** – Gathers additional information about recommended attractions and generates detailed descriptions that can be displayed to the user.
- **Planning Agent** – Incorporating opening hours, travel times, distances, and visit durations to improve itinerary feasibility.
- **Budget Agent** – Estimating and optimizing travel expenses, including accommodation, transportation, and attraction costs.
- **Advanced Itinerary Optimization** – Improving activity ordering and minimizing unnecessary travel between locations.
- **Real-Time Data Integration** – Retrieving up-to-date information about prices, availability, opening hours, and transportation.
- **Conversational Replanning** – Allowing users to modify their itinerary through follow-up messages without regenerating the entire travel plan.
- **Persistent Storage** – Saving user preferences, previous trips, and generated itineraries.
- **Advanced Multi-Agent Orchestration** – Exploring frameworks such as LangGraph to support more complex agent interactions and workflows.
- **Deployment and Evaluation** – Deploying the application and introducing systematic tests to evaluate recommendation quality and itinerary reliability.

The project was done with help of ChatGPT.
